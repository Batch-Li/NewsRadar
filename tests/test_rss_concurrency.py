import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from src.models import RSSSourceConfig
from src.scrapers import rss


SINCE = datetime(2024, 1, 1, tzinfo=UTC)


def group(client, *names):
    return rss.RSSScraper([
        RSSSourceConfig(name=path, url=f"https://{path}") for path in names
    ], client)


def test_busy_host_keeps_its_queue_but_allows_another_host_to_finish(
    monkeypatch, run_offline, rss_document,
):
    events = []

    backoff = asyncio.Event()
    peer_done = asyncio.Event()

    async def exercise(client):
        async def wait(delay):
            events.append(("wait", delay))
            backoff.set()
            await peer_done.wait()

        monkeypatch.setattr(rss.asyncio, "sleep", wait)
        scan = group(client, "a.test/1", "a.test/2", "a.test/3", "b.test/4")
        return await asyncio.wait_for(scan.fetch(SINCE), timeout=3)

    async def serve(request):
        path = request.url.path
        if path == "/4":
            await backoff.wait()
            peer_done.set()
        events.append(path)
        if path == "/1" and events.count("/1") == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, content=rss_document(f"<title>{path}</title>"))

    result = run_offline(serve, exercise)
    assert events == ["/1", ("wait", 7), "/4", "/1", "/2", "/3"]
    assert [story.title for story in result.items] == ["/1", "/2", "/3", "/4"]


def test_parallel_limit_and_failed_host_do_not_change_output_order(run_offline, rss_document):
    live = set()
    peak = 0
    saturated = asyncio.Event()
    names = [f"host{i}.test/{i}" for i in range(7)]

    async def serve(request):
        nonlocal peak
        path = request.url.path
        live.add(path)
        peak = max(peak, len(live))
        if len(live) == 3:
            saturated.set()
        try:
            await saturated.wait()
            if path == "/2":
                return httpx.Response(410)
            return httpx.Response(200, content=rss_document(f"<title>{path}</title>"))
        finally:
            live.remove(path)

    async def exercise(client):
        return await asyncio.wait_for(group(client, *names).fetch(SINCE), timeout=3)

    result = run_offline(serve, exercise)
    assert peak == 3 and not live
    assert result.successful == 6 and result.status == "partial_failure"
    assert list(result.failures) == [names[2]]
    assert [story.title for story in result.items] == ["/0", "/1", "/3", "/4", "/5", "/6"]


def test_parent_cancellation_drains_requests_before_return(run_offline):
    running = set()
    started = asyncio.Event()
    blocked = asyncio.Event()

    async def serve(request):
        running.add(request.url.host)
        if len(running) == 2:
            started.set()
        try:
            await blocked.wait()
            pytest.fail("pending feed unexpectedly completed")
        finally:
            running.remove(request.url.host)

    async def exercise(client):
        scan = group(client, "a.test/1", "a.test/2", "b.test/3")
        task = asyncio.create_task(scan.fetch(SINCE))
        await asyncio.wait_for(started.wait(), timeout=3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=3)
        assert not running

    run_offline(serve, exercise)
