import json

import pytest

from src.models import SpecStreamExtractorConfig


CONFIG = SpecStreamExtractorConfig(api_key_env="NEWSRADAR_OFFLINE_KEY")


def test_specstream_reads_single_page(article_exchange):
    page = {"status": "ok", "text": "# 北极星", "markdown": "ignore"}
    item, call = article_exchange(CONFIG, {"data": {"results": [page]}})
    assert item.content == "# 北极星"
    assert str(call.url) == "https://api.specstream.ai/v1/extract"
    assert json.loads(call.content) == {"urls": [str(item.url)], "format": "markdown"}
    assert call.extensions["timeout"]["read"] == 35


@pytest.mark.parametrize("results", [
    None, [], [None], [{"text": "unverified"}],
    [{"status": "blocked", "text": "blocked"}],
    [{"status": "error", "text": "retry later"}],
    [{"status": "ok", "text": "\n "}], [{"status": "ok", "text": 8}],
    [{"status": "ok", "markdown": "missing text"}],
])
def test_specstream_skips_unusable_results(article_exchange, results):
    item, _ = article_exchange(CONFIG, {"data": {"results": results}})
    assert item.content == "Preview"
