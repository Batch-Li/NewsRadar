"""Offline contract tests using the real run store, filtering, and renderer."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from src.ai.enricher import EnrichmentBatchResult
from src.ai.errors import AIProviderUnavailableError
from src.mcp import service
from src.mcp.errors import NewsRadarMcpError
from src.mcp.newsradar_adapter import items_to_dicts
from src.models import Config, ContentArtifact, ContentItem
from src.orchestrator import NewsRadarOrchestrator
from src.processing.filtering import BalancedDigestResult
from src.processing.selection import FilteringPipelineResult
from src.scrapers.collector import FetchReport, SourceCollector, SourceFetchOutcome
from src.services.webhook import WebhookDeliveryResult, WebhookDeliveryStatus, WebhookNotifier
from src.storage.manager import StorageManager


PROFILES = str(Path(__file__).resolve().parents[1] / "profiles")


def story(key, score=8.0, *, profile="tech-news", source="rss"):
    return ContentItem(
        id=key, title=f"Story {key}", source_type=source, published_at="2025-05-12T20:30:00Z",
        url=f"https://column.example.org/articles/{key}", content="Background material",
        processing={
            "classification": {"profile": profile, "method": "source_override"},
            "analysis": {"score": score, "reason": "Novel result", "summary": f"Abstract {key}"},
        },
    )


def localized(key):
    article = story(key)
    article.processing.artifacts["en"] = ContentArtifact(
        language="en", title=f"Translated {key}",
        blocks=[{"id": "why", "title": "Context", "content": "This matters.", "primary": True}],
        sources=[{"id": "src", "title": "Reference", "url": "https://reference.example.org/source"}],
    )
    return article


def run(awaitable):
    return asyncio.run(awaitable)


@dataclass
class Workspace:
    root: Path
    api: service.NewsRadarPipelineService
    config: dict
    collect: AsyncMock
    analyze: AsyncMock
    enrich: AsyncMock

    @property
    def store(self):
        return self.api.run_store

    @property
    def paths(self):
        return {"newsradar_path": str(self.root), "config_path": str(self.root / "personal.json")}

    def write(self, **changes):
        self.config.update(changes)
        Path(self.paths["config_path"]).write_text(json.dumps(self.config), encoding="utf-8")

    def save(self, stage, *items, **metadata):
        key = self.store.create_run()
        self.store.update_meta(key, {**self.paths, **metadata})
        self.store.save_items(key, stage, items_to_dicts(list(items)))
        return key

    def supply(self, *outcomes):
        self.collect.return_value = FetchReport(list(outcomes))

    def pipeline(self, **params):
        return run(self.api.run_pipeline(**self.paths, topic_dedup=False, **params))


@pytest.fixture
def ws(tmp_path, monkeypatch):
    # Collection, model calls and credential discovery stop at the boundary of the test.
    monkeypatch.setattr(service, "load_environment", Mock())
    monkeypatch.delenv("NR_TEST_ENGINE", raising=False)
    collect = AsyncMock()
    analyze = AsyncMock(side_effect=lambda items: items)
    enrich = AsyncMock(return_value=EnrichmentBatchResult(["solo"]))
    monkeypatch.setattr(SourceCollector, "fetch", collect)
    monkeypatch.setattr(NewsRadarOrchestrator, "analyze_items", analyze)
    monkeypatch.setattr(NewsRadarOrchestrator, "enrich_items", enrich)
    root = tmp_path.resolve()
    scenario = Workspace(
        root, service.NewsRadarPipelineService(root / "runs"), {}, collect, analyze, enrich,
    )
    scenario.write(
        ai={"provider": "openai", "api_key_env": "NR_TEST_ENGINE", "model": "unit",
            "languages": ["zh", "en"]},
        sources={"rss": [{"name": "Daily", "url": "https://column.example.org/news"}]},
        processing={"profiles_dir": PROFILES},
        collection={"time_window_hours": 17},
    )
    scenario.supply(SourceFetchOutcome("rss", "success", [story("solo")]))
    return scenario


def test_validate_config_smoke(ws):
    checked = run(ws.api.validate_config(**ws.paths))
    assert checked["missing_env"] == ["NR_TEST_ENGINE"]
    assert checked["ai"]["languages"] == ["zh", "en"]
    assert set(checked["enabled_sources"]) == {"rss", "hackernews"}
    assert checked["collection"] == {"time_window_hours": 17}
    ignored = run(ws.api.validate_config(**ws.paths, check_env=False, sources=["RSS", "unavailable"]))
    assert ignored["missing_env"] == []
    assert ignored["unknown_sources"] == ["unavailable"]
    assert ignored["enabled_sources"] == ["rss"]


def test_validate_config_checks_model_list_keys(ws, monkeypatch):
    monkeypatch.setenv("NR_BASE_MODEL", "offline")
    ws.write(ai={"models": [
        {"provider": "openai", "model": "base", "api_key_env": "NR_BASE_MODEL"},
        {"provider": "gemini", "model": "alternate", "api_key_env": "NR_TEST_ENGINE"},
    ]})
    checked = run(ws.api.validate_config(**ws.paths))
    assert checked["missing_env"] == ["NR_TEST_ENGINE"]
    monkeypatch.setenv("NR_TEST_ENGINE", "offline")
    assert not run(ws.api.validate_config(**ws.paths))["missing_env"]


@pytest.mark.parametrize("overrides", [
    {"sources": {"hackernews": {"profile": "undefined-profile"}}},
    {"processing": {"profiles_dir": PROFILES, "default_profile": "undefined-profile"}},
    {"processing": {"profiles_dir": PROFILES, "profile_settings": {"undefined-profile": {}}}},
    {"digest": {"profile_order": ["tech-news", "undefined-profile"]}},
])
def test_validate_config_rejects_unknown_profile_references(ws, overrides):
    ws.write(**overrides)
    with pytest.raises(NewsRadarMcpError) as error:
        run(ws.api.validate_config(**ws.paths))
    assert error.value.code == "HZ_CONFIG_INVALID"
    assert "undefined-profile" in str(error.value.details)


def test_get_effective_config_can_filter_sources(ws):
    result = ws.api.get_effective_config(**ws.paths, sources=["rss", "invalid"])
    assert result["unknown_sources"] == ["invalid"]
    assert result["selected_sources"] == ["rss"]
    sources = result["config"]["sources"]
    assert sources["rss"][0]["enabled"]
    assert not sources["hackernews"]["enabled"]
    assert ws.api.get_effective_config(**ws.paths)["config"]["sources"]["hackernews"]["enabled"]


def test_get_effective_config_redacts_expanded_query_and_header_secrets(ws, monkeypatch):
    monkeypatch.setenv("NR_TEST_QUERY", "sensitive-value-a")
    monkeypatch.setenv("NR_TEST_HEADER", "sensitive-value-b")
    ws.write(
        sources={"rss": [{"name": "Updates",
                          "url": "https://news.example.org/r?section=world&token=${NR_TEST_QUERY}"}]},
        webhook={"headers": "Authorization: Bearer ${NR_TEST_HEADER}"},
    )
    config = ws.api.get_effective_config(**ws.paths)["config"]
    assert "sensitive-value" not in json.dumps(config)
    assert "section=world" in config["sources"]["rss"][0]["url"]
    assert "redacted" in config["webhook"]["headers"].lower()
    assert "sensitive-value" not in Path(ws.paths["config_path"]).read_text()


def test_metrics_tool_smoke(ws, monkeypatch):
    from src.mcp import server

    monkeypatch.setattr(server, "service", ws.api)
    before = server.hz_get_metrics()
    assert before["ok"] and before["tool"] == "hz_get_metrics"
    assert server.hz_list_runs()["ok"]
    assert not server.hz_get_run_stage("absent", "raw")["ok"]
    updated = server.hz_get_metrics()["data"]
    assert updated["tool_calls_total"] >= before["data"]["tool_calls_total"] + 2
    assert updated["tool_calls_failed"] > before["data"]["tool_calls_failed"]
    assert updated["tool_calls_success"] > before["data"]["tool_calls_success"]
    assert updated["uptime_seconds"] >= 0


@pytest.mark.parametrize(("hours", "expected"), [(None, 17), (4, 4), (0, None), (-3, None), (True, None)])
def test_mcp_collection_window(ws, hours, expected):
    if expected is None:
        with pytest.raises(NewsRadarMcpError, match="HZ_INVALID_INPUT"):
            run(ws.api.fetch_items(**ws.paths, hours=hours))
        ws.collect.assert_not_awaited()
        return
    fetched = run(ws.api.fetch_items(**ws.paths, hours=hours))
    meta = ws.store.load_meta(fetched["run_id"])
    assert meta["hours"] == expected
    since = datetime.fromisoformat(meta["since"])
    assert since == ws.collect.await_args.args[0]
    assert abs(datetime.fromisoformat(meta["created_at"]) - since - timedelta(hours=expected)) < timedelta(seconds=5)


def test_disabled_github_sources_do_not_trigger_token_warning(ws, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    for enabled in (False, True):
        ws.write(sources={"github": [{"type": "trending", "enabled": enabled}]})
        report = run(ws.api.validate_config(**ws.paths))
        assert any("GITHUB_TOKEN" in line for line in report["warnings"]) == enabled


@pytest.mark.parametrize(("stage", "code"), [("future", "HZ_INVALID_STAGE"), ("raw", "HZ_STAGE_NOT_FOUND")])
def test_stage_errors_match_across_read_and_pipeline_tools(ws, stage, code):
    key = ws.save("scored", story("first"))
    actions = [lambda: ws.api.get_run_stage(key, stage)]
    for method in [ws.api.score_items, ws.api.filter_items, ws.api.enrich_items, ws.api.generate_summary]:
        actions.append(lambda method=method: run(method(key, source_stage=stage)))
    for invoke in actions:
        with pytest.raises(NewsRadarMcpError) as err:
            invoke()
        assert err.value.code == code
        assert err.value.details["stage"] == stage


def test_pipeline_counts_before_merging_but_scores_only_unique_items(ws):
    ws.supply(
        SourceFetchOutcome("rss", "success", [story("same"), story("different", 3)]),
        SourceFetchOutcome("hackernews", "success", [story("same", source="hackernews")]),
    )
    report = ws.pipeline(enrich=False, languages=["en"], threshold=5)
    assert report["fetch"]["raw_before_merge"] == 3
    assert report["fetch"]["fetched"] == report["score"]["scored"] == 2
    assert len(ws.analyze.await_args.args[0]) == 2
    assert report["score"]["score_distribution"]["3-4"] == 1
    summary, = report["summaries"]
    assert (summary["total_fetched"], summary["items_used"]) == (3, 1)
    page = ws.api.get_run_stage(report["run_id"], "raw", max_items=1)
    assert page["truncated"] and page["count"] == 2 and len(page["items"]) == 1


def test_summary_defaults_to_config_then_reads_last_generated_language(ws):
    key = ws.save("filtered", story("one"))
    first = run(ws.api.generate_summary(key))
    assert first["language"] == "zh"
    second = run(ws.api.generate_summary(key, language="en"))
    assert ws.api.get_run_summary(key)["language"] == "en"
    assert ws.api.get_run_summary(key)["summary"] == Path(second["summary_path"]).read_text()
    assert ws.api.get_run_summary(key, "zh")["summary"] == Path(first["summary_path"]).read_text()


def test_preview_clears_the_published_path_of_the_previous_summary(ws):
    run_id = ws.save("filtered")
    prior = run(ws.api.generate_summary(run_id, save_to_newsradar_data=True))
    saved = Path(prior["published_path"])
    assert saved.parent == ws.root / "summaries"
    assert ws.store.load_meta(run_id)["summary_published_path"] == str(saved)
    preview = run(ws.api.generate_summary(run_id, language="en"))
    assert preview["published_path"] is None
    assert ws.store.load_meta(run_id).get("summary_published_path") is None
    assert saved.exists()


def test_stages_reuse_fetch_paths_unless_overridden(ws):
    key = run(ws.api.fetch_items(**ws.paths))["run_id"]
    run(ws.api.score_items(key))
    run(ws.api.filter_items(key, topic_dedup=False))
    assert run(ws.api.generate_summary(key))["language"] == "zh"
    alternate = ws.root / "second.json"
    alternate.write_text(json.dumps({**ws.config, "ai": {**ws.config["ai"], "languages": ["fr"]}}))
    updated = run(ws.api.generate_summary(key, config_path=str(alternate)))
    assert updated["language"] == "fr"


def test_pipeline_reuses_setup_only_within_one_run(ws, monkeypatch):
    read = Mock(wraps=service.load_config)
    create = Mock(wraps=service.NewsRadarOrchestrator)
    monkeypatch.setattr(service, "load_config", read)
    monkeypatch.setattr(service, "NewsRadarOrchestrator", create)
    first = ws.pipeline(enrich=False, languages=["en", "zh"])
    assert read.call_count == create.call_count == 1
    ws.write(collection={"time_window_hours": 33})
    next_run = ws.pipeline(enrich=False)
    assert first["run_id"] != next_run["run_id"]
    assert read.call_count == create.call_count == 2
    assert next_run["fetch"]["meta"]["hours"] == 33


@pytest.mark.parametrize("partial", [False, True])
def test_pipeline_stops_normally_without_new_content(ws, partial):
    events = [SourceFetchOutcome("rss", "empty")]
    if partial:
        events.append(SourceFetchOutcome("hackernews", "failure", error="timeout"))
    ws.supply(*events)
    report = ws.pipeline()
    assert report["fetch"]["fetched"] == 0
    assert report["fetch"]["fetch_status"] == ("partial_failure" if partial else "success")
    assert report["score"] is report["filter"] is report["enrich"] is None
    assert report["summaries"] == []
    assert ws.store.latest_stage(report["run_id"]) == "raw"
    ws.analyze.assert_not_awaited()
    ws.enrich.assert_not_awaited()


def test_pipeline_distinguishes_failed_sources_from_an_empty_fetch(ws):
    ws.supply(SourceFetchOutcome("rss", "failure", error="offline"))
    with pytest.raises(NewsRadarMcpError) as failure:
        ws.pipeline()
    assert failure.value.code == "HZ_FETCH_FAILED"
    key = failure.value.details["run_id"]
    assert key in str(failure.value)
    assert ws.store.load_meta(key)["fetch_report"]["failed"] == 1
    ws.analyze.assert_not_awaited()


def test_fetch_items_reports_run_id_collision_without_replacing_existing_run(ws):
    existing = ws.save("raw", story("retained"))
    original = ws.store.load_meta(existing)
    with pytest.raises(NewsRadarMcpError, match="HZ_RUN_ID_EXISTS"):
        run(ws.api.fetch_items(run_id=existing, **ws.paths))
    assert ws.store.load_meta(existing) == original
    assert ws.store.load_items(existing, "raw")[0]["id"] == "retained"
    ws.collect.assert_not_awaited()


def test_fetch_items_includes_fetch_report_in_response_and_metadata(ws):
    ws.supply(
        SourceFetchOutcome("rss", "partial_failure", [story("kept")], failures={"second": "404"}),
        SourceFetchOutcome("hackernews", "empty"),
    )
    result = run(ws.api.fetch_items(**ws.paths))
    report = result["fetch_report"]
    assert report == ws.store.load_meta(result["run_id"])["fetch_report"]
    assert report["status"] == "partial_failure"
    assert report["attempted"] == 2 and report["item_count"] == 1
    assert report["sources"][0]["failures"] == {"second": "404"}


def test_filter_items_uses_public_filtering_pipeline_api(ws, monkeypatch):
    winner, alternate = story("chosen"), story("other")
    selection = FilteringPipelineResult(2, 1, BalancedDigestResult([winner]))
    select = AsyncMock(return_value=selection)
    monkeypatch.setattr(NewsRadarOrchestrator, "select_digest_items", select)
    key = ws.save("scored", winner, alternate)
    result = run(ws.api.filter_items(key, threshold=6.5, topic_dedup=True))
    select.assert_awaited_once()
    assert select.await_args.kwargs["threshold"] == 6.5
    assert select.await_args.kwargs["topic_dedup"] is True
    assert result["removed_by_topic_dedup"] == 1
    assert ws.store.load_items(key, "filtered") == items_to_dicts([winner])


def test_filter_items_applies_balanced_digest(ws):
    ws.write(digest={"max_items": 1})
    key = ws.save("scored", story("less", 5), story("best", 9), story("mid", 7))
    report = run(ws.api.filter_items(key, topic_dedup=False))
    assert report["balanced_digest_enabled"]
    assert report["kept"] == 1 and report["removed_by_balanced_digest"] == 2
    assert report["group_counts"] == {"other": 1}
    assert ws.store.load_items(key, "filtered")[0]["id"] == "best"


def test_filter_items_matches_native_filtering_pipeline(ws):
    ws.write(
        digest={"max_items": 2},
        processing={"profiles_dir": PROFILES, "profile_settings": {"tech-news": {"threshold": 6}}},
    )
    items = [story("edge", 6), story("low", 3), story("top", 10), story("paper", 5, profile="science-news")]
    key = ws.save("scored", *items)
    report = run(ws.api.filter_items(key, topic_dedup=False))
    native = NewsRadarOrchestrator(Config(**ws.config), StorageManager(str(ws.root)), base_dir=ws.root)
    expected = run(native.select_digest_items(items, topic_dedup=False, log=False))
    assert ws.store.load_items(key, "filtered") == items_to_dicts(expected.items)
    assert report["removed_by_balanced_digest"] == expected.balanced_digest_removed
    assert report["kept"] == len(expected.items) == 2


def test_filter_items_counts_reanalysis_before_quotas(ws, monkeypatch):
    candidates = [story(f"story-{i}") for i in range(9)]
    key = ws.save("scored", *candidates)
    result = FilteringPipelineResult(
        threshold_count=8, topic_dedup_count=6, eligible_count=3,
        balanced_digest=BalancedDigestResult(candidates[:2], enabled=True),
    )
    monkeypatch.setattr(NewsRadarOrchestrator, "select_digest_items", AsyncMock(return_value=result))
    counts = run(ws.api.filter_items(key))
    assert counts["removed_by_topic_dedup"] == 2
    assert counts["removed_after_reanalysis"] == 3
    assert counts["removed_by_balanced_digest"] == 1
    assert ws.store.load_meta(key)["reanalysis_filtered_count"] == 3


def test_generate_summary_persists_informative_empty_summary(ws):
    key = ws.save("filtered", raw_count_before_merge=41)
    report = run(ws.api.generate_summary(key, language="en"))
    assert (report["total_fetched"], report["items_used"]) == (41, 0)
    saved = ws.store.load_summary(key, "en")
    assert "41" in saved and "threshold" in saved.lower()
    assert saved == ws.api.get_run_summary(key)["summary"]


@pytest.mark.parametrize(("created_at", "expected"), [
    ("2024-02-29T23:59:00-05:00", "2024-02-29"),
    ("2025-01-01T00:05:00+09:00", "2025-01-01"),
    ("2024-07-15T11:32:00Z", "2024-07-15"),
])
def test_summary_is_dated_by_its_run(ws, created_at, expected):
    key = ws.save("filtered", created_at=created_at)
    result = run(ws.api.generate_summary(key, save_to_newsradar_data=True))
    assert expected in result["preview"].splitlines()[0]
    assert expected in Path(result["published_path"]).name


def test_generate_summary_requires_a_saved_stage(ws):
    key = ws.store.create_run()
    with pytest.raises(NewsRadarMcpError, match="HZ_STAGE_NOT_FOUND"):
        run(ws.api.generate_summary(key, **ws.paths))
    assert not list(ws.store.run_dir(key).glob("*.md"))


@pytest.mark.parametrize(("order", "expected"), [
    ([], ("device", "paper")),
    (["science-news", "tech-news"], ("paper", "device")),
    (["tech-news", "science-news"], ("device", "paper")),
])
def test_summary_profile_order_matches_publisher(ws, order, expected):
    ws.write(digest={"profile_order": order})
    key = ws.save("filtered", story("device", 6), story("paper", 9, profile="science-news"))
    run(ws.api.generate_summary(key, language="en"))
    text = ws.store.load_summary(key, "en")
    first, second = expected
    assert text.index(f"Story {first}") < text.index(f"Story {second}")


def test_run_pipeline_skips_enrichment_when_filter_is_empty(ws):
    result = ws.pipeline(threshold=10, languages=["en"])
    ws.enrich.assert_not_awaited()
    assert result["enrich"] is None
    summary, = result["summaries"]
    assert summary["source_stage"] == "filtered" and summary["items_used"] == 0
    assert ws.store.load_items(result["run_id"], "filtered") == []


def test_pipeline_honors_requested_language_for_enrichment_and_publication(ws, monkeypatch):
    async def enrich_in_requested_language(engine, items):
        assert engine.config.ai.languages == ["fr"]
        items[0].processing.artifacts["fr"] = localized("solo").processing.artifacts["en"].model_copy(
            update={"language": "fr", "title": "Revue de presse"}
        )
        return EnrichmentBatchResult(["solo"])

    monkeypatch.setattr(NewsRadarOrchestrator, "enrich_items", enrich_in_requested_language)
    result = ws.pipeline(languages=["fr"], save_to_newsradar_data=True)
    summary, = result["summaries"]
    assert summary["language"] == "fr" and summary["items_used"] == 1
    assert "Revue de presse" in Path(summary["published_path"]).read_text()
    with pytest.raises(NewsRadarMcpError, match="HZ_EMPTY_INPUT"):
        run(ws.api.generate_summary(result["run_id"], language="zh", save_to_newsradar_data=True))


def test_failed_enrichment_blocks_pipeline_and_staged_publication_until_retry(ws):
    ws.supply(SourceFetchOutcome("rss", "success", [localized("solo")]))
    ws.enrich.return_value = EnrichmentBatchResult(failures={"solo": "timeout"})
    with pytest.raises(NewsRadarMcpError, match="HZ_ENRICHMENT_FAILED") as failed:
        ws.pipeline(save_to_newsradar_data=True, languages=["en"])
    key = failed.value.details["run_id"]
    for stage in [None, "filtered"]:
        with pytest.raises(NewsRadarMcpError, match="HZ_ENRICHMENT_FAILED"):
            run(ws.api.generate_summary(key, source_stage=stage, save_to_newsradar_data=True))
    assert not list(ws.root.rglob("*.md"))
    ws.enrich.return_value = EnrichmentBatchResult(["solo"])
    assert run(ws.api.enrich_items(key))["status"] == "success"
    summary = run(ws.api.generate_summary(key, language="en", save_to_newsradar_data=True))
    assert summary["source_stage"] == "enriched" and summary["items_used"] == 1
    assert Path(summary["published_path"]).is_file()


@pytest.mark.parametrize("failure", [RuntimeError, AIProviderUnavailableError])
def test_enrich_items_propagates_batch_failure(ws, failure):
    key = ws.save("filtered", story("one"))
    ws.enrich.side_effect = failure("batch interrupted")
    with pytest.raises(failure, match="batch interrupted"):
        run(ws.api.enrich_items(key))
    assert ws.store.latest_stage(key) == "filtered"


def test_enrich_items_reports_partial_failure_truthfully(ws):
    key = ws.save("filtered", localized("written"), story("missed"))
    ws.enrich.return_value = EnrichmentBatchResult(["written"], {"missed": "no result"})
    report = run(ws.api.enrich_items(key))
    assert report["status"] == "partial_failure"
    assert report["failed_ids"] == ["missed"]
    assert report["failed"] == report["enriched"] == 1
    assert ws.store.load_meta(key)["enrichment_failed_ids"] == ["missed"]
    assert len(ws.store.load_items(key, "enriched")) == 2
    rendered = run(ws.api.generate_summary(key, language="en"))
    assert rendered["items_used"] == 1
    assert "missed" not in ws.store.load_summary(key, "en")
    assert run(ws.api.generate_summary(key, language="zh"))["items_used"] == 0


def test_enrich_items_does_not_create_stage_when_all_items_fail(ws):
    key = ws.save("filtered", story("a"), story("b"))
    ws.enrich.return_value = EnrichmentBatchResult(failures={"a": "invalid", "b": "empty"})
    with pytest.raises(NewsRadarMcpError, match="HZ_ENRICHMENT_FAILED") as failure:
        run(ws.api.enrich_items(key))
    assert set(failure.value.details["failed_ids"]) == {"a", "b"}
    assert ws.store.load_meta(key)["enrichment_status"] == "failure"
    assert not ws.store.has_stage(key, "enriched")


def test_send_webhook_reports_delivery_failure_truthfully(ws, monkeypatch):
    ws.write(webhook={"url_env": "NR_NOTIFY_TEST", "enabled": True})
    monkeypatch.setenv("NR_NOTIFY_TEST", "https://notify.example.org/incoming")
    failure = WebhookDeliveryResult(WebhookDeliveryStatus.HTTP_FAILURE, status_code=503, detail="busy")
    send = AsyncMock(return_value=failure)
    monkeypatch.setattr(WebhookNotifier, "notify", send)
    report = run(ws.api.send_webhook("2025-08-02", summary="private body", **ws.paths))
    assert send.await_args.args[0]["summary"] == "private body"
    assert report["sent"] is False
    assert (report["status"], report["status_code"]) == ("http_failure", 503)
    assert "private body" not in json.dumps(report)
