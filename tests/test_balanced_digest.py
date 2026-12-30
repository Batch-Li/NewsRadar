"""Selection by resolved profile, score, topic and publication budget."""

import asyncio
from datetime import datetime, timezone
from io import StringIO
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import ValidationError
from rich.console import Console

from src.ai.analyzer import ContentAnalyzer
from src.ai.enricher import EnrichmentBatchResult
from src.cli.icons import get_icons
from src.models import Config, ContentItem, DigestConfig, ProfileSettingsConfig
from src.orchestrator import NewsRadarOrchestrator
from src.processing import ProfileRegistry, selection
from src.processing.filtering import apply_balanced_digest
from src.scrapers.collector import FetchReport, SourceFetchOutcome
from src.services.publisher import DigestPublisher


@pytest.fixture
def config():
    return Config(ai={"provider": "openai", "model": "test", "api_key_env": "UNUSED"}, sources={})


def story(name, score, category=None, profile="tech-news", source="rss"):
    return ContentItem(
        id=name, title=name, url=f"https://field.test/{name}", source_type=source,
        published_at=datetime(2024, 4, 1, tzinfo=timezone.utc),
        metadata={"category": category} if category else {},
        profile=["tech-news", "tech-blog", "science-news", "finance-news"],
        processing={
            "classification": {"profile": profile, "method": "ai_match"},
            "analysis": {"score": score, "reason": "Survey", "summary": f"Report {name}"},
        },
    )


@pytest.fixture
def candidates():
    return [
        story("lake", 5, "water"),
        story("basalt", 10, "rock", "tech-blog"),
        story("cloud", 7, "sky", "science-news"),
        story("sand", 9, "rock"),
        story("rain", 6, "water", "finance-news"),
        story("orbit", None, None, "science-news"),
    ]


def ids(rows):
    return [row.id for row in rows]


@pytest.mark.parametrize("policy", [
    {"max_items": 0}, {"max_items": -1}, {"default_group_limit": 0},
    {"default_group_limit": -1}, {"group_by": "feed"},
    {"category_groups": {"x": {"limit": 0, "categories": ["sample"]}}},
    {"category_groups": {"x": {"limit": 1, "categories": []}}},
    {"profile_order": ["tech-blog", "tech-blog"]}, {"profile_order": ["  "]},
])
def test_reject_invalid_quotas_and_section_priorities(policy):
    with pytest.raises(ValidationError):
        DigestConfig(**policy)


@pytest.mark.parametrize("priority", [[], ["science-news"]])
def test_section_priority_alone_does_not_resort_or_truncate(candidates, priority):
    report = apply_balanced_digest(candidates, DigestConfig(profile_order=priority))
    assert report.items == candidates and not report.enabled
    assert report.group_counts == report.group_limits == {}


@pytest.mark.parametrize("options,expected", [
    ({"max_items": 3}, ["basalt", "sand", "cloud"]),
    ({"default_group_limit": 2}, ["basalt", "sand"]),
    ({"max_items": 8, "default_group_limit": 4}, ["basalt", "sand", "cloud", "rain"]),
])
def test_single_budget_without_named_groups(candidates, options, expected):
    report = apply_balanced_digest(candidates, DigestConfig(**options))
    assert report.enabled and ids(report.items) == expected
    assert report.group_counts == {"other": len(expected)}
    assert report.group_limits == {"other": options.get("default_group_limit")}


@pytest.mark.parametrize("limit,expected", [
    (None, ["basalt", "cloud", "rain", "lake"]),
    (3, ["basalt", "cloud", "rain"]),
    (2, ["basalt", "cloud"]),
])
def test_skipped_items_do_not_consume_global_budget(candidates, limit, expected):
    rules = DigestConfig(
        category_groups={
            "earth": {"categories": ["rock"], "limit": 1},
            "river": {"categories": ["water"], "limit": 2},
        },
        default_group_limit=1, max_items=limit,
    )
    result = apply_balanced_digest(candidates, rules)
    assert ids(result.items) == expected
    assert result.group_limits == {"earth": 1, "river": 2, "other": 1}
    assert sum(result.group_counts.values()) == len(expected)
    assert result.group_counts["earth"] == result.group_counts["other"] == 1


def test_first_declared_group_owns_an_ambiguous_category(candidates):
    warnings = []
    rules = DigestConfig(category_groups={
        "earth": {"categories": ["rock"], "limit": 1},
        "mine": {"categories": ["rock"], "limit": 5},
    })
    result = apply_balanced_digest(candidates, rules, warn=warnings.append)
    assert result.duplicate_categories == ["rock"]
    assert len(warnings) == 1 and "rock" in warnings[0] and "earth" in warnings[0]
    assert result.group_counts == {"earth": 1, "other": 4}
    assert "sand" not in ids(result.items)


@pytest.mark.parametrize("cap,expected", [
    (None, ["basalt", "cloud", "rain", "orbit"]),
    (1, ["basalt", "cloud"]),
])
def test_profile_quota_pools_resolved_profiles_only(candidates, cap, config, expected):
    config.digest = DigestConfig(
        group_by="profile", default_group_limit=cap,
        category_groups={"tech": {"categories": ["tech-news", "tech-blog"], "limit": 1}},
    )
    result = NewsRadarOrchestrator(config, Mock()).apply_balanced_digest(candidates, log=False)
    assert ids(result.items) == expected
    assert result.group_counts == {"tech": 1, "other": len(expected) - 1}


def test_shared_default_group_has_one_effective_limit_in_logs(config, candidates):
    config.digest = DigestConfig(
        default_group="pool", default_group_limit=9,
        category_groups={"pool": {"categories": ["rock"], "limit": 3}},
    )
    log = StringIO()
    engine = NewsRadarOrchestrator(config, Mock(), console=Console(file=log))
    report = engine.apply_balanced_digest(candidates)
    assert ids(report.items) == ["basalt", "sand", "cloud"]
    assert report.group_limits == report.group_counts == {"pool": 3}
    assert log.getvalue().count("pool") == 1
    assert "3/3" in log.getvalue() and "/9" not in log.getvalue()


@pytest.mark.parametrize("preload", [False, True])
@pytest.mark.parametrize("field", ["profile_order", "profile_settings", "profile_quota"])
def test_profile_references_checked_even_with_preloaded_registry(config, preload, field):
    registry = ProfileRegistry.from_config(config) if preload else None
    if field == "profile_settings":
        config.processing.profile_settings["fossils"] = ProfileSettingsConfig(threshold=6)
    elif field == "profile_order":
        config.digest = DigestConfig(profile_order=["fossils"])
    else:
        config.digest = DigestConfig(
            group_by="profile", category_groups={"lab": {"limit": 2, "categories": ["fossils"]}},
        )
    with pytest.raises(ValueError, match="fossils"):
        NewsRadarOrchestrator(config, Mock(), profiles=registry)


def test_categories_are_independent_of_profile_directory(config):
    config.digest = DigestConfig(category_groups={"lab": {"limit": 1, "categories": ["fossils"]}})
    engine = NewsRadarOrchestrator(config, Mock())
    result = engine.apply_balanced_digest([story("a", 5, "fossils"), story("b", 6, "fossils")], log=False)
    assert ids(result.items) == ["b"]


@pytest.mark.parametrize("priority", [[], ["tech-news", "science-news"]])
def test_publisher_expands_explicit_priority_in_discovery_order(config, priority):
    config.digest = DigestConfig(profile_order=priority)
    registry = ProfileRegistry.from_config(config)
    publisher = DigestPublisher(config, Mock(), registry, Console(), get_icons("ascii"))
    remaining = [profile.id for profile in registry.profiles if profile.id not in priority]
    assert publisher.summarizer.profile_order == (priority + remaining if priority else [])
    assert config.digest.profile_order == priority


@pytest.mark.parametrize("profile,score,override,passes", [
    ("tech-news", None, None, False), ("tech-news", 7, None, True),
    ("tech-news", 6, None, False), ("tech-news", 6, 4, True),
    ("tech-blog", 0, None, True), ("tech-blog", None, None, True),
    ("tech-blog", 6, 8, False), ("tech-news", 0, 0, True),
])
def test_runtime_override_and_optional_thresholds(config, profile, score, override, passes):
    config.processing.profile_settings["tech-news"] = ProfileSettingsConfig(threshold=7)
    engine = NewsRadarOrchestrator(config, Mock())
    assert engine.passes_profile_filter(story("lime", score, profile=profile), override) is passes


@pytest.mark.parametrize("enabled,expected_calls", [(False, 1), (True, 2)])
def test_topic_calls_respect_resolved_profiles_and_disabled_policy(config, enabled, expected_calls):
    config.processing.profile_settings["tech-blog"] = ProfileSettingsConfig(topic_dedup=enabled)
    engine = NewsRadarOrchestrator(config, Mock())
    complete = AsyncMock(return_value='{"duplicates":[[0,1]]}')
    engine.analyzer = Mock(client=Mock(complete=complete))
    rows = [
        story("twin", 9), story("book", 9, profile="tech-blog"),
        story("twin", 7, profile="tech-blog"), story("echo", 8),
    ]
    result = asyncio.run(engine.filter_items(rows, log=False))
    assert complete.await_count == expected_calls
    assert result.threshold_count == 4 and result.topic_dedup_removed == expected_calls
    assert ids(result.items) == (["twin", "book"] if enabled else ["twin", "book", "twin"])
    assert result.items[1].processing.classification.profile == "tech-blog"


def test_ties_keep_interleaving_before_final_cap(config):
    config.digest = DigestConfig(max_items=2)
    engine = NewsRadarOrchestrator(config, Mock())
    engine.analyzer = Mock(client=Mock(complete=AsyncMock(return_value='{"duplicates":[]}')))
    rows = [story("a", 7), story("b", 7, profile="tech-blog"), story("c", 7)]
    report = asyncio.run(engine.filter_items(rows, log=False))
    assert ids(report.items) == ["a", "b"]
    assert report.balanced_digest_removed == 1


@pytest.mark.parametrize("reply", ["unreadable", "{}", '{"score":12,"summary":"Bad","reason":"Invalid"}'])
def test_invalid_reanalysis_retains_initial_rating(config, monkeypatch, reply):
    tweet = story("dune", 8, source="twitter")
    original = tweet.processing.analysis.model_dump()
    console = Console(file=StringIO())
    engine = NewsRadarOrchestrator(config, Mock(), console=console)
    client = Mock(complete=AsyncMock(return_value=reply))
    engine.analyzer = ContentAnalyzer(client, ProfileRegistry.from_config(config), console=console)
    monkeypatch.setattr(selection, "expand_twitter_discussions", AsyncMock(return_value=[tweet]))
    result = asyncio.run(engine.select_digest_items([tweet], topic_dedup=False, log=False))
    assert client.complete.await_count > 0
    assert result.items[0].processing.analysis.model_dump() == original
    assert result.reanalysis_removed == 0


@pytest.mark.parametrize("expand,expected", [(False, "dune"), (True, "sediment")])
def test_run_rechecks_reply_context_before_spending_enrichment_budget(config, monkeypatch, expand, expected):
    config.digest = DigestConfig(max_items=1)
    config.processing.profile_settings["tech-news"] = ProfileSettingsConfig(threshold=5, topic_dedup=False)
    rows = [story("dune", 9, source="twitter"), story("sediment", 7)]
    report = FetchReport([SourceFetchOutcome("twitter", "success", rows[:1]), SourceFetchOutcome("rss", "success", rows[1:])])
    engine = NewsRadarOrchestrator(config, Mock(), console=Console(file=StringIO()))
    engine.collect_for_digest = AsyncMock(return_value=(report, rows))
    engine.analyze_items = AsyncMock(return_value=rows)

    async def rerate(items):
        assert ids(items) == ["dune"]
        items[0].processing.analysis.score = 4
        return items

    engine.analyzer = Mock(analyze_batch=AsyncMock(side_effect=rerate))
    monkeypatch.setattr(selection, "expand_twitter_discussions", AsyncMock(return_value=rows[:1] if expand else []))
    engine.enrich_items = AsyncMock(return_value=EnrichmentBatchResult(succeeded_ids=[expected]))
    publish = AsyncMock(return_value=[])
    monkeypatch.setattr(DigestPublisher, "publish", publish)
    asyncio.run(engine.run())
    assert engine.analyzer.analyze_batch.await_count == int(expand)
    engine.enrich_items.assert_awaited_once()
    publish.assert_awaited_once()
    assert ids(engine.enrich_items.await_args.args[0]) == [expected]
    assert ids(publish.await_args.args[0]) == [expected]
