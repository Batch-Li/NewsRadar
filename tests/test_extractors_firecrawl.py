import json

import pytest

from src.models import FirecrawlExtractorConfig


@pytest.mark.parametrize("main_only", [True, False])
def test_firecrawl_scrape_contract(article_exchange, main_only):
    config = FirecrawlExtractorConfig(api_key_env="NEWSRADAR_OFFLINE_KEY",
                                      only_main_content=main_only)
    text = "## Venus\n\nLook west."
    item, call = article_exchange(config, {"success": True, "data": {"markdown": text}})
    assert item.content == text
    assert str(call.url) == "https://api.firecrawl.dev/v2/scrape"
    assert json.loads(call.content) == {
        "url": str(item.url), "formats": ["markdown"], "onlyMainContent": main_only,
        "timeout": 60_000, "integration": "_newsradar",
    }
    assert call.extensions["timeout"]["read"] == 65


@pytest.mark.parametrize("payload", [
    {"success": False, "data": {"markdown": "error page"}},
    {"data": {"markdown": "unconfirmed"}},
    {"success": True, "data": None},
    {"success": True, "data": {"markdown": " \t"}},
    {"success": True, "data": {"markdown": ["bad"]}},
    {"success": True, "data": {"html": "<p>alternative</p>"}},
])
def test_firecrawl_requires_confirmed_markdown(article_exchange, payload):
    config = FirecrawlExtractorConfig(api_key_env="NEWSRADAR_OFFLINE_KEY")
    item, _ = article_exchange(config, payload)
    assert item.content == "Preview"
