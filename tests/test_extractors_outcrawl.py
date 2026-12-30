import json

import pytest

from src.models import OutcrawlExtractorConfig


@pytest.mark.parametrize("main_only", [False, True])
def test_outcrawl_reads_top_level_markdown(article_exchange, main_only):
    config = OutcrawlExtractorConfig(api_key_env="NEWSRADAR_OFFLINE_KEY",
                                     only_main_content=main_only)
    reply = {"markdown": "*Sky report*", "data": {"markdown": "unrelated"}}
    item, call = article_exchange(config, reply)
    assert item.content == "*Sky report*"
    assert str(call.url) == "https://api.outcrawl.ai/v1/scrape"
    assert json.loads(call.content) == {
        "url": str(item.url), "formats": ["markdown"], "onlyMainContent": main_only,
    }
    assert call.extensions["timeout"]["read"] == 65


@pytest.mark.parametrize("payload", [
    {"markdown": None}, {"markdown": 15}, {"markdown": " \n "},
    {"markdown": {"body": "ignored"}}, {"data": {"markdown": "nested"}}, [],
])
def test_outcrawl_falls_back_to_feed_preview(article_exchange, payload):
    config = OutcrawlExtractorConfig(api_key_env="NEWSRADAR_OFFLINE_KEY")
    item, _ = article_exchange(config, payload)
    assert item.content == "Preview"
