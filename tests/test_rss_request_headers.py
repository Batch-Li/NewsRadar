from datetime import UTC, datetime

import httpx

from src.models import RSSSourceConfig
from src.scrapers.rss import RSSScraper


def test_reader_identifies_itself_only_on_feed_requests(run_offline, rss_document):
    seen = []

    def serve(request):
        seen.append(request)
        if request.url.path == "/feed" and not request.headers["user-agent"].startswith("NewsRadar/"):
            return httpx.Response(403)
        return httpx.Response(200, content=rss_document("<title>Report</title><link>/a</link>"))

    async def gather(client):
        source = RSSSourceConfig(name="Sky", url="https://sky.test/feed")
        result = await RSSScraper([source], client).fetch(datetime(2020, 1, 1, tzinfo=UTC))
        assert result.status == "success"
        await client.get(str(result.items[0].url))

    run_offline(serve, gather, headers={"User-Agent": "other-client", "X-Request": "72"})
    feed, page = seen
    assert feed.headers["user-agent"].startswith("NewsRadar/")
    assert page.headers["user-agent"] == "other-client"
    assert feed.headers["x-request"] == page.headers["x-request"] == "72"


def test_forbidden_feed_is_not_an_empty_feed(read_rss):
    result = read_rss(lambda request: httpx.Response(403, content="<rss/>"))
    assert result.status == "failure" and result.successful == 0
    assert "403" in result.failures["Sky"]
