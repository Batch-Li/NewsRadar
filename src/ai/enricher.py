"""Produce language-specific artifacts from one shared set of verified tool results."""

import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError, field_validator
from rich.console import Console

from ..models import ArtifactSource, ContentArtifact, ContentBlock, ContentItem
from ..processing.profiles import LoadedProfile, ProfileRegistry
from ..processing.tools import ToolRegistry, ToolResult
from .client import AIClient
from .localization import normalize_language
from .prompting.enrichment import (
    MAX_TOOL_REQUESTS,
    artifact_language_suffix,
    artifact_prompt,
    item_context,
    tool_planning_prompt,
    tool_results_text,
)
from .utils import parse_json_response, retry_ai_call, run_ai_batch


logger = logging.getLogger(__name__)
ModelT = TypeVar("ModelT", bound=BaseModel)


class ToolRequest(BaseModel):
    block_id: str
    tool: str
    arguments: dict[str, Any]
    purpose: str


class ToolPlan(BaseModel):
    tool_requests: list[ToolRequest]


class GeneratedArtifact(BaseModel):
    title: str
    blocks: list[ContentBlock]

    @field_validator("title")
    @classmethod
    def validate_non_empty_title(cls, value: str) -> str:
        clean = value.strip()
        if clean:
            return clean
        raise ValueError("must not be empty")


@dataclass
class EnrichmentBatchResult:
    succeeded_ids: list[str] = field(default_factory=list)
    failures: dict[str, str] = field(default_factory=dict)

    @property
    def succeeded_count(self) -> int:
        return len(self.succeeded_ids)

    @property
    def failed_count(self) -> int:
        return len(self.failures)

    @property
    def failed_ids(self) -> list[str]:
        return list(self.failures)

    @property
    def status(self) -> str:
        if not self.failures:
            return "success"
        return "partial_failure" if self.succeeded_ids else "failure"


def _references(results: list[ToolResult]) -> Iterator[tuple[str, str, dict[str, str]]]:
    """Number search hits exactly once, in the order presented to the model."""
    for result in results:
        for number, hit in enumerate(result.results, 1):
            yield result.block_id, f"{result.request_id}-{number}", hit


def _explain(error: ValueError) -> str:
    if not isinstance(error, ValidationError):
        return str(error)
    issues = []
    for detail in error.errors(include_url=False, include_input=False):
        field_name = ".".join(map(str, detail["loc"])) or error.title
        issues.append(f"{field_name}: {detail['msg']}")
    return "\n".join(issues)


class ContentEnricher:
    def __init__(
        self,
        ai_client: AIClient,
        profiles: ProfileRegistry,
        languages: list[str],
        console: Console | None = None,
        tools: ToolRegistry | None = None,
        *,
        concurrency: int = 1,
    ):
        self.client = ai_client
        self.profiles = profiles
        self.languages = languages
        self.console = console or Console()
        self.tools = ToolRegistry() if tools is None else tools
        self.concurrency = max(1, concurrency)
        self._validate_profile_tools()

    def _validate_profile_tools(self) -> None:
        supported = self.tools.names
        for profile in self.profiles.profiles:
            for block in profile.definition.enrichment.blocks:
                unknown = set(block.tools).difference(supported)
                if unknown:
                    raise ValueError(
                        f"Profile {profile.id} block {block.id} uses unknown tools: "
                        + ", ".join(sorted(unknown))
                    )

    @retry_ai_call
    async def _complete(self, **kwargs: Any) -> str:
        return await self.client.complete(**kwargs)

    async def _complete_model(
        self,
        model: type[ModelT],
        *,
        system: str,
        user: str,
        error_message: str,
        validator: Callable[[ModelT], None] | None = None,
    ) -> ModelT:
        # An invalid answer gets one correction. Network retries belong to _complete.
        def decode(raw: str) -> ModelT:
            payload = parse_json_response(raw)
            if payload is None:
                raise ValueError("Expected a JSON object containing " + ", ".join(model.model_fields))
            answer = model.model_validate(payload)
            if validator is not None:
                validator(answer)
            return answer

        raw = await self._complete(system=system, user=user, temperature=0)
        try:
            return decode(raw)
        except ValueError as error:
            correction = _explain(error)
        prompt = (
            f"{user}\n\nCorrect these validation errors and return only a corrected JSON object.\n"
            f"{correction}"
        )
        revised = await self._complete(system=system, user=prompt, temperature=0)
        try:
            return decode(revised)
        except ValueError as error:
            raise ValueError(error_message) from error

    async def enrich_batch(self, items: list[ContentItem]) -> EnrichmentBatchResult:
        errors = await run_ai_batch(
            items, self._enrich_item,
            concurrency=self.concurrency,
            console=self.console,
            label="Enriching items",
        )
        batch = EnrichmentBatchResult()
        for item, error in zip(items, errors):
            if error is None:
                batch.succeeded_ids.append(item.id)
            else:
                detail = f"{type(error).__name__}: {error}"
                logger.error("Could not enrich %s (%s)", item.id, detail)
                batch.failures[item.id] = detail
        return batch

    async def _enrich_item(self, item: ContentItem) -> None:
        state = item.processing
        if state is None or state.analysis is None:
            raise ValueError("Item must be analyzed before enrichment")
        profile = self.profiles.get(state.classification.profile)
        for language in self.languages:
            state.artifacts.pop(language, None)

        context = item_context(item, profile, include_content=True)
        evidence = await self._plan_and_execute_tools(item, profile, context)
        sources = self._sources_from_tool_results(evidence)
        system = artifact_prompt(profile)
        shared = f"{context}\n\n# Tool results\n\n{tool_results_text(evidence)}"

        def check(artifact: GeneratedArtifact) -> None:
            self._expand_request_source_refs(artifact.blocks, evidence)
            self._validate_blocks(artifact.blocks, profile, evidence)

        # Publish the requested languages together, without affecting other languages.
        completed = {}
        for language in self.languages:
            generated = await self._complete_model(
                GeneratedArtifact,
                system=system,
                user=shared + artifact_language_suffix(language),
                error_message="Invalid enrichment artifact",
                validator=check,
            )
            completed[language] = self._localized_artifact(generated, profile, language, sources)
        state.artifacts.update(completed)

    @staticmethod
    def _localized_artifact(
        generated: GeneratedArtifact,
        profile: LoadedProfile,
        language: str,
        sources: dict[str, ArtifactSource],
    ) -> ContentArtifact:
        by_id = {block.id: block for block in generated.blocks}
        ordered = []
        cited = set()
        for spec in profile.definition.enrichment.blocks:
            block = by_id.get(spec.id)
            if block is None:
                continue
            cited.update(block.source_refs)
            ordered.append(block.model_copy(update={
                "title": normalize_language(block.title, language),
                "content": normalize_language(block.content, language),
                "primary": spec.primary,
            }))
        return ContentArtifact(
            language=language,
            title=normalize_language(generated.title, language),
            blocks=ordered,
            sources=[source for key, source in sources.items() if key in cited],
        )

    @staticmethod
    def _expand_request_source_refs(
        blocks: list[ContentBlock], tool_results: list[ToolResult]
    ) -> None:
        aliases = {
            hit.request_id: f"{hit.request_id}-1"
            for hit in tool_results if len(hit.results) == 1
        }
        for block in blocks:
            refs = (aliases.get(key, key) for key in block.source_refs)
            block.source_refs = list(dict.fromkeys(refs))

    async def _plan_and_execute_tools(
        self, item: ContentItem, profile: LoadedProfile, context: str
    ) -> list[ToolResult]:
        blocks = profile.definition.enrichment.blocks
        allowed = {block.id: block.tools for block in blocks}
        if not any(allowed.values()):
            return []

        def check(plan: ToolPlan) -> None:
            # Check permissions even for a duplicate request in the planning window.
            for request in plan.tool_requests[:MAX_TOOL_REQUESTS]:
                target = request.block_id
                if target not in allowed:
                    raise ValueError(f"Tool request targets unknown block: {target}")
                if request.tool not in allowed[target]:
                    raise ValueError(f"Tool {request.tool} is not allowed for block {target}")
            for request in self._requests_to_run(plan):
                self.tools.validate_arguments(request.tool, request.arguments)

        plan = await self._complete_model(
            ToolPlan,
            system=tool_planning_prompt(blocks),
            user=context,
            error_message="Invalid enrichment tool plan",
            validator=check,
        )
        results = []
        for number, request in enumerate(self._requests_to_run(plan), 1):
            result = await self.tools.execute(
                request_id=f"tool-{number}",
                block_id=request.block_id,
                tool=request.tool,
                arguments=request.arguments,
                current_item=item,
            )
            results.append(result)
        return results

    @staticmethod
    def _requests_to_run(plan: ToolPlan) -> list[ToolRequest]:
        selected = []
        history_requested = False
        for request in plan.tool_requests[:MAX_TOOL_REQUESTS]:
            if request.tool == "history_search":
                if history_requested:
                    continue
                history_requested = True
            selected.append(request)
        return selected

    @staticmethod
    def _sources_from_tool_results(results: list[ToolResult]) -> dict[str, ArtifactSource]:
        return {
            key: ArtifactSource(id=key, title=hit["title"], url=hit["url"])
            for _, key, hit in _references(results)
        }

    @staticmethod
    def _validate_blocks(
        blocks: list[ContentBlock], profile: LoadedProfile, tool_results: list[ToolResult]
    ) -> None:
        expected = profile.definition.enrichment.blocks
        available = {spec.id: set() for spec in expected}
        for owner, key, _ in _references(tool_results):
            if owner in available:
                available[owner].add(key)
        seen = set()
        for block in blocks:
            key = block.id
            if key not in available:
                raise ValueError(f"unknown blocks: {key}")
            if key in seen:
                raise ValueError(f"Artifact contains duplicate block: {key}")
            seen.add(key)
            if not block.title.strip() or not block.content.strip():
                raise ValueError(f"Artifact block {key} cannot be empty")
            invalid = set(block.source_refs) - available[key]
            if invalid:
                raise ValueError(
                    f"Block {key} contains unknown source refs: " + ", ".join(sorted(invalid))
                )
        missing = {spec.id for spec in expected if not spec.optional} - seen
        if missing:
            raise ValueError("Artifact is missing required blocks: " + ", ".join(sorted(missing)))
