"""Publish an explicit set of public chart fields for the static reader."""

import asyncio
from datetime import datetime

import httpx

from src.models import TrendConfig
from src.scrapers.excerpts import excerpt
from src.scrapers.china_trends import BEIJING, CHART_NAMES, ChinaTrendsScraper, TrendSnapshots

from .heat import CHART_DEPTH


async def collect_charts(client: httpx.AsyncClient) -> dict:
    snapshots = TrendSnapshots(client)
    since = datetime.now(BEIJING)

    async def collect(source):
        # This collector never reads user settings, credentials, comments or digests.
        config = TrendConfig(enabled=True, fetch_limit=CHART_DEPTH, fetch_comments=0)
        result = await ChinaTrendsScraper(source, config, client, snapshots).fetch(since)
        if not result.items:
            print(f"{source.value}: no chart")
            return None
        first = result.items[0]
        stamp = first.published_at.astimezone(BEIJING).isoformat(timespec="seconds")
        print(f"{source.value}: {len(result.items)} entries at {stamp}")
        return {
            "platform": source.value,
            "time": stamp,
            "snapshot": first.metadata["chart_provider"] == "okdata.online",
            "size": min(CHART_DEPTH, first.metadata["chart_size"]),
            "entries": [
                {"title": item.title, "rank": item.metadata["trend_rank"], "url": str(item.url),
                 **({"detail": text} if (text := excerpt(item.title, (item.content or "").partition("\n")[2])) else {})}
                for item in result.items
            ],
        }

    results = await asyncio.gather(*(collect(source) for source in CHART_NAMES))
    boards = [board for board in results if board]
    if not boards:
        raise RuntimeError("No public charts available. Keeping the last published site.")
    return {"updated": datetime.now(BEIJING).isoformat(timespec="seconds"), "boards": boards}


async def fetch_public_charts() -> dict:
    async with httpx.AsyncClient(follow_redirects=True) as client:
        return await collect_charts(client)
