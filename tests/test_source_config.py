import pytest
from pydantic import ValidationError

from src.models import SourcesConfig


@pytest.mark.parametrize(
    "source, settings",
    [
        ("weibo", {"fetch_limit": 0}),
        ("douyin", {"fetch_limit": True}),
        ("bilibili", {"fetch_comments": -1}),
        ("bilibili", {"fetch_comments": 21}),
        ("zhihu", {"comment_item_limit": 11}),
        ("baidu", {"comment_provider": "cached"}),
        ("hackernews", {"fetch_top_stories": -1}),
        ("telegram", {"channels": [{"channel": "updates", "fetch_limit": 0}]}),
        ("rss", [{"name": "sample", "url": "missing-scheme"}]),
        ("twitter", {"mode": "private"}),
        ("mastodon", {"accounts": [{"acct": "sky", "fetch_limit": 41}]}),
        ("bluesky", {"keywords": [{"query": "water", "sort": "random"}]}),
    ],
)
def test_invalid_settings_identify_source(source, settings):
    with pytest.raises(ValidationError) as failure:
        SourcesConfig.model_validate({source: settings})
    assert failure.value.errors()[0]["loc"][0] == source


def test_chart_limits_accept_inclusive_boundaries():
    charts = SourcesConfig(
        weibo={"fetch_limit": 1, "comment_item_limit": 1, "fetch_comments": 0},
        zhihu={"fetch_limit": 100, "comment_item_limit": 10, "fetch_comments": 20},
        hackernews={"fetch_top_stories": 0},
    )
    assert charts.zhihu.fetch_comments == 20
    assert charts.hackernews.fetch_top_stories == 0


def test_counts_skip_disabled_parents_empty_groups_and_inactive_children():
    channels = SourcesConfig(
        hackernews={"enabled": False},
        telegram={"enabled": False, "channels": [{"channel": "hidden"}]},
        github=[{"type": "user_events", "username": "watch", "enabled": False}],
        reddit={"enabled": True, "users": [{"username": "one"}, {"username": "two", "enabled": False}]},
        bilibili={"enabled": True},
        rss=[{"name": "one", "url": "https://example.org/1"}, {"name": "two", "url": "https://example.org/2"}],
    )
    assert channels.enabled_target_counts() == {"rss": 2, "bilibili": 1, "reddit": 1}
