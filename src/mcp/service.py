"""MCP operations for durable, resumable NewsRadar runs."""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import Awaitable, Callable, Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import cached_property, wraps
from pathlib import Path
from threading import Lock
from typing import Any, ParamSpec, TypeVar
from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urlsplit, urlunsplit

from rich.console import Console

from ..ai.errors import AIProviderUnavailableError
from ..ai.summarizer import DailySummarizer
from ..models import AIProvider, AISettings, Config, ContentItem, configured_models
from ..orchestrator import NewsRadarOrchestrator
from ..processing import ProfileRegistry
from ..processing.collection_window import collection_hours
from ..services.publisher import localized_items
from ..services.webhook import WebhookNotifier
from ..storage.manager import StorageManager
from .errors import NewsRadarMcpError
from .newsradar_adapter import (
    apply_source_filter,
    dicts_to_items,
    get_enabled_sources,
    get_source_counts,
    items_to_dicts,
    load_config,
    load_environment,
    make_storage,
    resolve_config_path,
    resolve_newsradar_path,
)
from .run_store import InvalidStageError, RunStore

_REDACTED = "<redacted>"
_SENSITIVE_NAME = re.compile(
    r"(?:^|[_-])(?:api[_-]?key|key|authorization|cookie|credential|token|password|secret|signature|sig)(?=$|[_-])",
    re.I,
)
_URL = re.compile(r"""https?://[^\s"'<>]+""", re.I)
_HEADER = re.compile(r"^([ \t]*[\w-]+[ \t]*):[ \t]*(.*)$", re.M)
_ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z_0-9]*)\}")


def _public_link(match: re.Match[str]) -> str:
    try:
        parts = urlsplit(match[0])
    except ValueError:
        return _REDACTED
    authority = parts.netloc
    if "@" in authority:
        authority = f"{_REDACTED}@{authority.rsplit('@', 1)[1]}"

    def hide_params(query: str) -> str:
        return urlencode([
            (name, _REDACTED if _SENSITIVE_NAME.search(name) else value)
            for name, value in parse_qsl(query, keep_blank_values=True)
        ])

    fragment = parts.fragment
    if "=" in fragment:
        fragment = hide_params(fragment)
    return urlunsplit((parts.scheme, authority, parts.path, hide_params(parts.query), fragment))


def _public_header(match: re.Match[str]) -> str:
    name = match[1]
    return f"{name}: {_REDACTED}" if _SENSITIVE_NAME.search(name.strip()) else match[0]


def _redact_config(value: Any, key: str = "") -> Any:
    """Produce a separate display value. Keep environment variable names visible."""
    if _SENSITIVE_NAME.search(key) and not key.lower().endswith("_env"):
        return _REDACTED
    if isinstance(value, dict):
        return {
            _URL.sub(_public_link, name): _redact_config(child, name)
            for name, child in value.items()
        }
    if isinstance(value, list):
        return [_redact_config(child) for child in value]
    if not isinstance(value, str):
        return value
    if key == "request_body" and value.lstrip().startswith(("{", "[")):
        try:
            body = json.loads(value)
        except ValueError:
            pass
        else:
            public = _redact_config(body)
            if public != body:
                return json.dumps(public, ensure_ascii=False)
    return _URL.sub(_public_link, _HEADER.sub(_public_header, value))


def _display_config(config: Config, path: Path) -> dict[str, Any]:
    public = _redact_config(config.model_dump(mode="json"))
    # A credential can be interpolated into a free-form field or URL path
    # whose own name gives no hint of its contents.
    names = set(_ENV_REF.findall(path.read_text(encoding="utf-8")))
    masks = set()
    for name in names:
        if _SENSITIVE_NAME.search(name) and (value := os.getenv(name)):
            masks.update((value, quote(value, safe=""), quote_plus(value)))
    if not masks:
        return public
    pattern = re.compile("|".join(re.escape(value) for value in sorted(masks, key=len, reverse=True)))

    def hide(value: Any) -> Any:
        if isinstance(value, str):
            return pattern.sub(_REDACTED, value)
        if isinstance(value, list):
            return [hide(part) for part in value]
        if isinstance(value, dict):
            return {k: hide(v) for k, v in value.items()}
        return value

    return hide(public)


# Source and provider clients look up credentials lazily. Keep a workspace's
# environment installed until its last await, including cancellation paths.
_ENV_GATE = Lock()
_ENV_SCOPE: ContextVar[ExitStack | None] = ContextVar("mcp_environment", default=None)
_P = ParamSpec("_P")
_R = TypeVar("_R")


@contextmanager
def _workspace_scope(*, acquired: bool = False) -> Iterator[ExitStack]:
    if not acquired and not _ENV_GATE.acquire(blocking=False):
        raise NewsRadarMcpError("HZ_BUSY", "Another workspace is active. Retry shortly.")
    with ExitStack() as scope:
        scope.callback(_ENV_GATE.release)
        scope.callback(_ENV_SCOPE.reset, _ENV_SCOPE.set(scope))
        yield scope


def _workspace_call(method: Callable[_P, Awaitable[_R]]) -> Callable[_P, Awaitable[_R]]:
    @wraps(method)
    async def invoke(*args: _P.args, **kwargs: _P.kwargs) -> _R:
        while not _ENV_GATE.acquire(blocking=False):
            await asyncio.sleep(0.05)
        with _workspace_scope(acquired=True):
            return await method(*args, **kwargs)

    return invoke


def _install_environment(root: Path, scope: ExitStack) -> None:
    # The adapter only supplies missing or empty variables. Register rollback
    # for precisely the entries it changed, including a partially failed load.
    present = set(os.environ)
    empty = {name for name in present if not os.environ.get(name)}
    try:
        load_environment(root)
    finally:
        for name in set(os.environ) - present:
            scope.callback(os.environ.pop, name, None)
        for name in empty:
            if os.environ.get(name):
                scope.callback(os.environ.__setitem__, name, "")


def _validated_collection_hours(hours: int) -> int:
    try:
        return collection_hours(hours)
    except ValueError as exc:
        raise NewsRadarMcpError("HZ_INVALID_INPUT", "hours must be greater than 0.") from exc


def _summary_language(config: Config, override: str | None) -> str:
    if override is not None:
        return override
    return next(iter(config.ai.languages), "en")


def _default_runs_root() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "mcp-runs"


@dataclass
class PipelineContext:
    newsradar_path: Path
    config_path: Path
    config: Config

    def paths(self) -> dict[str, str]:
        return {"newsradar_path": str(self.newsradar_path), "config_path": str(self.config_path)}


def _check_connections(config: Config, enabled: list[str], ai: dict[str, Any]) -> tuple[list[str], list[str]]:
    models = configured_models(config.ai)
    required = [
        model.api_key_env for model in models
        if model.provider not in (AIProvider.OLLAMA, AIProvider.OPENAI_CHATGPT)
    ]
    if config.email and config.email.enabled:
        required.append(config.email.password_env)
    if config.webhook and config.webhook.enabled and config.webhook.url_env:
        required.append(config.webhook.url_env)

    warnings = []
    first = models[0]
    if first.provider == AIProvider.OPENAI_CHATGPT:
        from ..ai.chatgpt_auth import ChatGPTAuth

        try:
            status = ChatGPTAuth().status(first.chatgpt_account)
        except AIProviderUnavailableError:
            # Preflight reports missing registrations without switching accounts.
            status = {"client_id": None, "connected": False, "plan_usage": False}
        ai["auth"] = {key: status.get(key) for key in ("client_id", "connected", "plan_usage")}
        if not status.get("plan_usage"):
            warnings.append("ChatGPT plan usage is not connected. Run newsradar-chatgpt login.")
    if "github" in enabled and not os.getenv("GITHUB_TOKEN"):
        warnings.append("GITHUB_TOKEN is not set. GitHub fetching may hit strict rate limits.")
    missing = [key for key in dict.fromkeys(required) if key and not os.getenv(key)]
    return missing, warnings


class NewsRadarPipelineService:
    def __init__(self, runs_root: Path | None = None, console: Console | None = None):
        self.runs_root = (runs_root or _default_runs_root()).resolve()
        self.console = console if console is not None else Console(stderr=True)

    @cached_property
    def run_store(self) -> RunStore:
        return RunStore(self.runs_root)

    def list_runs(self, limit: int = 20) -> dict[str, Any]:
        entries = self.run_store.list_runs(limit)
        return {"count": len(entries), "items": entries}

    def get_run_meta(self, run_id: str) -> dict[str, Any]:
        try:
            metadata = self.run_store.load_meta(run_id)
        except FileNotFoundError as exc:
            raise NewsRadarMcpError(
                "HZ_RUN_NOT_FOUND", f"run_id={run_id} does not exist.", {"run_id": run_id}
            ) from exc
        return {"run_id": run_id, "meta": metadata}

    def _read_stage_payload(self, run_id: str, stage: str) -> list[dict[str, Any]]:
        try:
            return self.run_store.load_items(run_id, stage)
        except InvalidStageError as exc:
            raise NewsRadarMcpError("HZ_INVALID_STAGE", str(exc), {"stage": stage}) from exc
        except FileNotFoundError as exc:
            raise NewsRadarMcpError(
                "HZ_STAGE_NOT_FOUND",
                f"run_id={run_id} is missing stage artifact: {stage}",
                {"run_id": run_id, "stage": stage},
            ) from exc

    def get_run_stage(self, run_id: str, stage: str, max_items: int = 200) -> dict[str, Any]:
        if max_items < 1:
            raise NewsRadarMcpError("HZ_INVALID_INPUT", "max_items must be greater than 0.")
        entries = self._read_stage_payload(run_id, stage)
        return {
            "run_id": run_id, "stage": stage, "count": len(entries),
            "items": entries[:max_items], "truncated": len(entries) > max_items,
        }

    def get_run_summary(self, run_id: str, language: str | None = None) -> dict[str, Any]:
        try:
            if language is None:
                language = self.run_store.load_meta(run_id).get("summary_language") or "zh"
            markdown = self.run_store.load_summary(run_id, language)
        except FileNotFoundError as exc:
            raise NewsRadarMcpError(
                "HZ_SUMMARY_NOT_FOUND",
                f"run_id={run_id} is missing summary for language={language}.",
                {"run_id": run_id, "language": language},
            ) from exc
        return {"run_id": run_id, "language": language, "summary": markdown}

    def _build_context(
        self, newsradar_path: str | None, config_path: str | None, sources: list[str] | None,
    ) -> tuple[PipelineContext, list[str], list[str]]:
        with ExitStack() as local:
            scope = _ENV_SCOPE.get() or local.enter_context(_workspace_scope())
            workspace = resolve_newsradar_path(newsradar_path)
            _install_environment(workspace, scope)
            location = resolve_config_path(workspace, config_path)
            config, selected, unknown = apply_source_filter(load_config(location), sources)
            return PipelineContext(workspace, location, config), selected, unknown

    def _load_stage_items(
        self, run_id: str, stage: str, newsradar_path: str | None, config_path: str | None,
    ) -> tuple[list[ContentItem], PipelineContext]:
        records = self._read_stage_payload(run_id, stage)
        meta = self.run_store.load_meta(run_id)
        original = meta.get("newsradar_path")
        workspace = newsradar_path or original
        if config_path is None and (
            not newsradar_path or (original and Path(newsradar_path).expanduser().resolve() == Path(original))
        ):
            config_path = meta.get("config_path")
        ctx, _, _ = self._build_context(
            newsradar_path=workspace, config_path=config_path, sources=None
        )
        # Deduplication during a resumed filter can also invoke the provider.
        primary = configured_models(ctx.config.ai)[0]
        if primary.provider == AIProvider.OPENAI_CHATGPT and meta.get("chatgpt_account"):
            primary.chatgpt_account = meta["chatgpt_account"]
        return dicts_to_items(records), ctx

    def _bind_chatgpt_account(self, config: Config, run_id: str) -> None:
        primary = configured_models(config.ai)[0]
        if primary.provider != AIProvider.OPENAI_CHATGPT:
            return
        from ..ai.chatgpt_auth import ChatGPTAuth

        saved = self.run_store.load_meta(run_id).get("chatgpt_account")
        state = ChatGPTAuth().status(saved or primary.chatgpt_account)
        account = state.get("client_id")
        if not state.get("plan_usage") or not account or (saved and account != saved):
            raise AIProviderUnavailableError(
                "ChatGPT plan usage is not connected. Run newsradar-chatgpt login."
            )
        primary.chatgpt_account = account
        if not saved:
            self.run_store.update_meta(run_id, {"chatgpt_account": account})

    def _orchestrator(self, ctx: PipelineContext) -> NewsRadarOrchestrator:
        return NewsRadarOrchestrator(
            ctx.config, make_storage(ctx.config_path),
            console=self.console, base_dir=ctx.newsradar_path,
        )

    @staticmethod
    def _profiles(ctx: PipelineContext) -> ProfileRegistry:
        try:
            return ProfileRegistry.from_config(ctx.config, base_dir=ctx.newsradar_path)
        except (ValueError, OSError) as exc:
            raise NewsRadarMcpError(
                "HZ_CONFIG_INVALID", "Invalid processing profile configuration.",
                {"config_path": str(ctx.config_path), "error": _redact_config(str(exc))},
            ) from exc

    def get_effective_config(
        self, newsradar_path: str | None = None, config_path: str | None = None,
        sources: list[str] | None = None,
    ) -> dict[str, Any]:
        with _workspace_scope():
            ctx, selected, unknown = self._build_context(
                newsradar_path=newsradar_path, config_path=config_path, sources=sources,
            )
            return {
                **ctx.paths(), "selected_sources": selected, "unknown_sources": unknown,
                "config": _display_config(ctx.config, ctx.config_path),
            }

    @_workspace_call
    async def validate_config(
        self, newsradar_path: str | None = None, config_path: str | None = None,
        sources: list[str] | None = None, check_env: bool = True,
    ) -> dict[str, Any]:
        ctx, selected, unknown = self._build_context(
            newsradar_path=newsradar_path, config_path=config_path, sources=sources,
        )
        self._profiles(ctx)
        config = ctx.config
        enabled = get_enabled_sources(config)
        first = configured_models(config.ai)[0]
        ai = {
            "provider": first.provider.value, "model": first.model,
            "languages": config.ai.languages, "api_key_env": first.api_key_env,
        }
        missing, warnings = _check_connections(config, enabled, ai) if check_env else ([], [])
        return {
            **ctx.paths(), "ai": ai,
            "collection": config.collection.model_dump(mode="json"),
            "digest": config.digest.model_dump(mode="json"),
            "processing": config.processing.model_dump(
                mode="json", include={"profiles_dir", "default_profile"}
            ),
            "enabled_sources": enabled, "selected_sources": selected,
            "unknown_sources": unknown, "missing_env": missing, "warnings": warnings,
        }

    def _save_stage(
        self, run_id: str, stage: str, items: list[ContentItem],
        stats: dict[str, Any], **result: Any,
    ) -> dict[str, Any]:
        # RunStore invalidates later stages on a successful replacement.
        path = self.run_store.save_items(run_id, stage, items_to_dicts(items))
        return {
            "run_id": run_id, **result, "artifact": str(path),
            "meta": self.run_store.update_meta(run_id, stats),
        }

    @_workspace_call
    async def fetch_items(
        self, hours: int | None = None, run_id: str | None = None,
        newsradar_path: str | None = None, config_path: str | None = None,
        sources: list[str] | None = None,
    ) -> dict[str, Any]:
        response, _, _ = await self._fetch(hours, run_id, newsradar_path, config_path, sources)
        return response

    async def _fetch(
        self, hours: int | None, run_id: str | None, newsradar_path: str | None,
        config_path: str | None, sources: list[str] | None,
    ) -> tuple[dict[str, Any], list[ContentItem], NewsRadarOrchestrator]:
        if hours is not None:
            hours = _validated_collection_hours(hours)
        ctx, chosen, unknown = self._build_context(
            newsradar_path=newsradar_path, config_path=config_path, sources=sources,
        )
        if hours is None:
            hours = _validated_collection_hours(ctx.config.collection.time_window_hours)
        try:
            since = datetime.now(timezone.utc) - timedelta(hours=hours)
        except OverflowError as exc:
            raise NewsRadarMcpError("HZ_INVALID_INPUT", "Collection window exceeds the date range.") from exc
        try:
            identifier = self.run_store.create_run(run_id)
        except FileExistsError as exc:
            raise NewsRadarMcpError(
                "HZ_RUN_ID_EXISTS", "The requested run_id already exists. Choose an unused run_id.",
                {"run_id": run_id},
            ) from exc

        engine = self._orchestrator(ctx)
        report, unique = await engine.collect_for_digest(since)
        diagnostics = {"fetch_status": report.status, "fetch_report": _redact_config(report.to_dict())}
        stats = {
            **ctx.paths(), "hours": hours, "since": since.isoformat(),
            "source_selection": chosen, "unknown_sources": unknown,
            "raw_count_before_merge": report.total_fetched, "raw_count": len(unique),
            **diagnostics,
        }
        response = self._save_stage(
            identifier, "raw", unique, stats,
            fetched=len(unique), raw_before_merge=report.total_fetched,
            source_counts=get_source_counts(unique), **diagnostics,
        )
        return response, unique, engine

    @staticmethod
    def _score_distribution(items: list[ContentItem]) -> dict[str, int]:
        labels = ("0-2", "3-4", "5-6", "7-8", "9-10")
        counts = dict.fromkeys(("unscored", *labels), 0)
        for item in items:
            analysis = item.processing.analysis if item.processing else None
            score = analysis.score if analysis else None
            band = "unscored" if score is None else labels[sum(score >= n for n in (3, 5, 7, 9))]
            counts[band] += 1
        return counts

    @_workspace_call
    async def score_items(
        self, run_id: str, source_stage: str = "raw",
        newsradar_path: str | None = None, config_path: str | None = None,
    ) -> dict[str, Any]:
        items, ctx = self._load_stage_items(
            run_id=run_id, stage=source_stage, newsradar_path=newsradar_path, config_path=config_path,
        )
        if items:
            self._bind_chatgpt_account(ctx.config, run_id)
        response, _ = await self._score(run_id, items, self._orchestrator(ctx))
        return response

    async def _score(
        self, run_id: str, items: list[ContentItem], orchestrator: NewsRadarOrchestrator,
    ) -> tuple[dict[str, Any], list[ContentItem]]:
        if not items:
            raise NewsRadarMcpError("HZ_EMPTY_INPUT", "No items available for scoring.")
        scored = await orchestrator.analyze_items(items)
        selected = sum(1 for entry in scored if orchestrator.passes_profile_filter(entry))
        response = self._save_stage(
            run_id, "scored", scored, {"scored_count": len(scored), "selected_count": selected},
            scored=len(scored), selected=selected, score_distribution=self._score_distribution(scored),
        )
        return response, scored

    @_workspace_call
    async def filter_items(
        self, run_id: str, threshold: float | None = None, source_stage: str = "scored",
        topic_dedup: bool = True, newsradar_path: str | None = None, config_path: str | None = None,
    ) -> dict[str, Any]:
        items, ctx = self._load_stage_items(
            run_id=run_id, stage=source_stage, newsradar_path=newsradar_path, config_path=config_path,
        )
        response, _ = await self._filter(
            run_id, items, self._orchestrator(ctx), threshold, topic_dedup
        )
        return response

    async def _filter(
        self, run_id: str, items: list[ContentItem], orchestrator: NewsRadarOrchestrator,
        threshold: float | None, topic_dedup: bool,
    ) -> tuple[dict[str, Any], list[ContentItem]]:
        selection = await orchestrator.select_digest_items(
            items, threshold=threshold, topic_dedup=topic_dedup, log=False,
        )
        kept = selection.items
        balance = selection.balanced_digest
        stats = {
            "filtered_count": len(kept), "filter_threshold_override": threshold,
            "topic_dedup_enabled": topic_dedup, "topic_dedup_removed": selection.topic_dedup_removed,
            "reanalysis_filtered_count": selection.reanalysis_removed,
            "balanced_digest_enabled": balance.enabled, "balanced_digest_group_counts": balance.group_counts,
            "balanced_digest_removed": selection.balanced_digest_removed,
        }
        response = self._save_stage(
            run_id, "filtered", kept, stats, kept=len(kept), threshold_override=threshold,
            removed_by_topic_dedup=selection.topic_dedup_removed,
            removed_after_reanalysis=selection.reanalysis_removed,
            removed_by_balanced_digest=selection.balanced_digest_removed,
            balanced_digest_enabled=balance.enabled, group_counts=balance.group_counts,
            source_counts=get_source_counts(kept),
        )
        return response, kept

    @_workspace_call
    async def enrich_items(
        self, run_id: str, source_stage: str = "filtered",
        newsradar_path: str | None = None, config_path: str | None = None,
    ) -> dict[str, Any]:
        items, ctx = self._load_stage_items(
            run_id=run_id, stage=source_stage, newsradar_path=newsradar_path, config_path=config_path,
        )
        if not items:
            raise NewsRadarMcpError("HZ_EMPTY_INPUT", "No items available for enrichment.")
        self._bind_chatgpt_account(ctx.config, run_id)
        return await self._enrich(run_id, items, self._orchestrator(ctx))

    async def _enrich(
        self, run_id: str, items: list[ContentItem], orchestrator: NewsRadarOrchestrator,
    ) -> dict[str, Any]:
        batch = await orchestrator.enrich_items(items)
        citations = sum(
            len(artifact.sources)
            for entry in items if entry.processing
            for artifact in entry.processing.artifacts.values()
        )
        stats = {
            "enrichment_status": batch.status, "enriched_count": batch.succeeded_count,
            "enrichment_failed_count": batch.failed_count, "enrichment_failed_ids": batch.failed_ids,
            "citation_count": citations,
        }
        if batch.status == "failure":
            self.run_store.invalidate_from(run_id, "enriched")
            self.run_store.update_meta(run_id, stats)
            self._check_enrichment(run_id, stats)
        return self._save_stage(
            run_id, "enriched", items, stats, status=batch.status, enriched=batch.succeeded_count,
            failed=batch.failed_count, failed_ids=batch.failed_ids, citation_count=citations,
        )

    @staticmethod
    def _check_enrichment(run_id: str, meta: dict[str, Any]) -> None:
        if meta.get("enrichment_status") == "failure":
            raise NewsRadarMcpError(
                "HZ_ENRICHMENT_FAILED",
                f"Enrichment failed for all selected items in run_id={run_id}. "
                "Retry enrichment before generating a summary.",
                {"run_id": run_id, "failed_ids": meta.get("enrichment_failed_ids", [])},
            )

    def _run_date(self, run_id: str) -> str:
        timestamp = self.run_store.load_meta(run_id).get("created_at")
        try:
            created = datetime.fromisoformat(timestamp)
        except (ValueError, TypeError):
            created = datetime.now(timezone.utc)
        # Retain the calendar date recorded by the producer, including its local offset.
        return created.date().isoformat()

    def _total_fetched(self, run_id: str, fallback: int) -> int:
        count = self.run_store.load_meta(run_id).get("raw_count_before_merge")
        if type(count) is int and count >= 0:
            return count
        try:
            return len(self.run_store.load_items(run_id, "raw"))
        except FileNotFoundError:
            return fallback

    @_workspace_call
    async def generate_summary(
        self, run_id: str, language: str | None = None, source_stage: str | None = None,
        newsradar_path: str | None = None, config_path: str | None = None,
        save_to_newsradar_data: bool = False,
    ) -> dict[str, Any]:
        self._check_enrichment(run_id, self.get_run_meta(run_id)["meta"])
        stage = source_stage if source_stage is not None else self.run_store.latest_stage(run_id)
        if stage is None:
            raise NewsRadarMcpError(
                "HZ_STAGE_NOT_FOUND", f"run_id={run_id} has no usable stage for summary generation.",
                {"run_id": run_id},
            )
        items, ctx = self._load_stage_items(
            run_id=run_id, stage=stage, newsradar_path=newsradar_path, config_path=config_path,
        )
        profiles = self._profiles(ctx)
        renderer = DailySummarizer(
            profile_names=profiles.names,
            profile_order=profiles.digest_order(ctx.config.digest),
        )
        return await self._render_summary(
            run_id, stage, items, _summary_language(ctx.config, language),
            total_fetched=self._total_fetched(run_id, len(items)),
            summarizer=renderer, storage=make_storage(ctx.config_path) if save_to_newsradar_data else None,
        )

    async def _render_summary(
        self, run_id: str, stage: str, items: list[ContentItem], language: str,
        *, total_fetched: int, summarizer: DailySummarizer, storage: StorageManager | None,
    ) -> dict[str, Any]:
        visible = localized_items(items, language) if stage == "enriched" else items
        if items and not visible and storage is not None:
            raise NewsRadarMcpError(
                "HZ_EMPTY_INPUT", f"No enriched items in {language} are available for publication.",
                {"run_id": run_id, "language": language},
            )
        date = self._run_date(run_id)
        text = await summarizer.generate_summary(visible, date, total_fetched, language=language)
        local_path = str(self.run_store.save_summary(run_id, language, text))
        published = None
        if storage is not None:
            published = str(storage.save_daily_summary(date, text, language=language))
        meta = self.run_store.update_meta(run_id, {
            "summary_stage": stage, "summary_language": language,
            "summary_generated_at": datetime.now(timezone.utc).isoformat(),
            "summary_artifact": local_path, "summary_published_path": published,
        })
        return {
            "run_id": run_id, "language": language, "source_stage": stage, "total_fetched": total_fetched,
            "items_used": len(visible), "summary_path": local_path, "published_path": published,
            "preview": text[:1200], "meta": meta,
        }

    @_workspace_call
    async def run_pipeline(
        self, hours: int | None = None, languages: list[str] | None = None,
        threshold: float | None = None, newsradar_path: str | None = None,
        config_path: str | None = None, sources: list[str] | None = None, enrich: bool = True,
        topic_dedup: bool = True, save_to_newsradar_data: bool = False,
    ) -> dict[str, Any]:
        """Use one configuration and in-memory batch while checkpointing every step."""
        requested = AISettings.validate_languages(languages) if languages else None
        fetch, items, engine = await self._fetch(hours, None, newsradar_path, config_path, sources)
        run_id = fetch["run_id"]
        if fetch["fetch_status"] == "failure":
            raise NewsRadarMcpError(
                "HZ_FETCH_FAILED",
                f"All attempted sources failed. See the fetch report for run_id={run_id}.",
                {"run_id": run_id, "fetch_report": fetch["fetch_report"]},
            )
        response = {
            "run_id": run_id, "fetch": fetch, "score": None, "filter": None,
            "enrich": None, "summaries": [], "meta": fetch["meta"],
        }
        if not items:
            return response

        if requested:
            engine.config.ai.languages = requested
        self._bind_chatgpt_account(engine.config, run_id)
        response["score"], scored = await self._score(run_id, items, engine)
        response["filter"], selected = await self._filter(
            run_id, scored, engine, threshold, topic_dedup,
        )
        stage = "filtered"
        if enrich and selected:
            response["enrich"] = await self._enrich(run_id, selected, engine)
            stage = "enriched"
        for language in engine.config.ai.languages or ["en"]:
            digest = await self._render_summary(
                run_id, stage, selected, language,
                total_fetched=fetch["raw_before_merge"], summarizer=engine.publisher.summarizer,
                storage=engine.storage if save_to_newsradar_data else None,
            )
            response["summaries"].append(digest)
            response["meta"] = digest["meta"]
        return response

    @_workspace_call
    async def send_webhook(
        self, date: str, language: str | None = None, important_items: int = 0,
        all_items: int = 0, result: str = "success", summary: str = "",
        newsradar_path: str | None = None, config_path: str | None = None,
    ) -> dict[str, Any]:
        ctx, _, _ = self._build_context(
            newsradar_path=newsradar_path, config_path=config_path, sources=None,
        )
        webhook = ctx.config.webhook
        if webhook is None:
            return {"sent": False, "status": "disabled", "reason": "Webhook is not configured."}
        variables = {
            "date": date, "language": _summary_language(ctx.config, language),
            "important_items": important_items, "all_items": all_items, "result": result,
            "timestamp": str(int(datetime.now(timezone.utc).timestamp())),
            "message_title": f"NewsRadar {date} webhook", "message_kind": "manual",
        }
        notifier = WebhookNotifier(webhook, console=self.console)
        delivery = await notifier.notify({**variables, "summary": summary})
        return {
            **_redact_config(delivery.to_dict()),
            "variables": {**variables, "summary": f"<{len(summary)} chars>"},
        }
