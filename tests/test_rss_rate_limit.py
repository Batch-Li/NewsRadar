import httpx
import pytest

from src.scrapers import rss


@pytest.mark.parametrize(("throttle", "expected_waits", "expected_status"), [
    ([None, None, None], [15, 30, 45], "success"),
    (["bogus", "1.25", "60"], [15, 1.25, 60], "success"),
    (["0"], [0], "success"),
    (["61"], [], "failure"),
    (["1", "75"], [1], "failure"),
    ([None] * 4, [15, 30, 45], "failure"),
])
def test_server_backoff_and_request_budget(
    read_rss, rss_document, monkeypatch, throttle, expected_waits, expected_status,
):
    events = []

    async def wait(delay):
        events.append(delay)

    remaining = iter(throttle)

    def server(request):
        events.append("request")
        try:
            value = next(remaining)
        except StopIteration:
            return httpx.Response(200, content=rss_document("<title>Ready</title>"))
        headers = {} if value is None else {"Retry-After": value}
        return httpx.Response(429, headers=headers)

    monkeypatch.setattr(rss.asyncio, "sleep", wait)
    result = read_rss(server)
    assert events == ["request"] + [e for wait in expected_waits for e in (wait, "request")]
    assert result.status == expected_status
    if result.failures:
        assert "429" in result.failures["Sky"]
    else:
        assert result.items[0].title == "Ready"


@pytest.mark.parametrize("status", [400, 404, 410, 500, 503])
def test_other_status_codes_do_not_trigger_rate_limit_retry(read_rss, status):
    calls = []

    def reject(request):
        calls.append(request)
        return httpx.Response(status, headers={"Retry-After": "0"})

    report = read_rss(reject)
    assert len(calls) == 1
    assert report.status == "failure"
    assert str(status) in report.failures["Sky"]
