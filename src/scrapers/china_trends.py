"""Public Chinese social charts with timestamped fallbacks."""

import asyncio
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx

from .. import __version__
from ..models import ContentItem, SourceType, TrendConfig
from .base import BaseScraper, FetchResult
from .trend_comments import collect_trend_comments


BEIJING = timezone(timedelta(hours=8))
USER_AGENT = f"Mozilla/5.0 (compatible; NewsRadar/{__version__})"
OKDATA_URL = "https://okdata.online/data/trends/latest.json"
CHART_NAMES = {
    SourceType.WEIBO: "微博热搜",
    SourceType.ZHIHU: "知乎热榜",
    SourceType.BILIBILI: "B 站全站视频榜",
    SourceType.DOUYIN: "抖音热榜",
    SourceType.BAIDU: "百度热搜",
    SourceType.TOUTIAO: "今日头条热榜",
}
_SNAPSHOT_SOURCES = CHART_NAMES.keys() - {SourceType.BAIDU, SourceType.TOUTIAO}
# X and Reddit share the snapshot download through PublicFeedScraper.
_SNAPSHOT_BOARDS = {source.value for source in _SNAPSHOT_SOURCES} | {"x", "reddit-popular"}

# Each public JSON endpoint supplies a single chart, without a user session.
_ENDPOINTS = {
    SourceType.BAIDU: (
        "https://top.baidu.com/api/board?platform=pc&tab=realtime", "https://top.baidu.com/",
    ),
    SourceType.TOUTIAO: (
        "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc", "https://www.toutiao.com/",
    ),
    SourceType.WEIBO: (
        "https://weibo.com/ajax/side/hotSearch", "https://weibo.com/",
    ),
    SourceType.ZHIHU: (
        "https://api.zhihu.com/topstory/hot-list?limit=50&reverse_order=0", "https://www.zhihu.com/",
    ),
    SourceType.BILIBILI: (
        "https://api.bilibili.com/x/web-interface/ranking/v2?rid=0&type=all", "https://www.bilibili.com/",
    ),
    SourceType.DOUYIN: (
        "https://www.douyin.com/aweme/v1/web/hot/search/list/?device_platform=webapp&aid=6383",
        "https://www.douyin.com/",
    ),
}
_SEARCH_URLS = {
    SourceType.BAIDU: "https://www.baidu.com/s?wd=",
    SourceType.WEIBO: "https://s.weibo.com/weibo?q=",
    SourceType.ZHIHU: "https://www.zhihu.com/search?type=content&q=",
    SourceType.BILIBILI: "https://search.bilibili.com/all?keyword=",
    SourceType.DOUYIN: "https://www.douyin.com/search/",
}


def _text(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _metric(value: object, label: str = "热度") -> str:
    return f"{label} {int(value):,}" if re.fullmatch(r"[0-9]{1,20}", str(value)) else ""


@dataclass
class _Entry:
    title: str
    rank: int
    metric: str = ""
    url: str = ""
    description: str = ""
    author: str = ""


def _native_rows(source: SourceType, payload: dict) -> list:
    data = payload.get("data")
    if source == SourceType.BAIDU and payload.get("success") is True:
        cards = data.get("cards") if isinstance(data, dict) else None
        if not isinstance(cards, list):
            raise ValueError("Missing Baidu ranking cards")
        rows = next((card["content"] for card in cards
                     if isinstance(card, dict) and card.get("component", "rankList") == "rankList"
                     and isinstance(card.get("content"), list) and card["content"]), None)
    elif source == SourceType.TOUTIAO and payload.get("status") == "success":
        rows = data
    elif source == SourceType.ZHIHU:
        rows = data
    elif source == SourceType.WEIBO and payload.get("ok") == 1:
        rows = data.get("realtime") if isinstance(data, dict) else None
    elif source == SourceType.BILIBILI and payload.get("code") == 0:
        rows = data.get("list") if isinstance(data, dict) else None
    elif source == SourceType.DOUYIN and payload.get("status_code") == 0:
        rows = data.get("word_list") if isinstance(data, dict) else None
    else:
        rows = None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing or empty public ranking")
    return rows


def _parse_entry(source: SourceType, row: dict, position: int, snapshot: bool) -> _Entry | None:
    description = _text(row.get("desc")) or _text(row.get("summary")) or _text(row.get("description"))
    if snapshot:
        return _Entry(_text(row.get("zh")), row.get("rank"), _metric(row.get("heat")), description=description)
    if source == SourceType.BAIDU:
        index = row.get("index", position - 1)
        if type(index) is not int or index < 0:
            return None
        return _Entry(_text(row.get("word")), index + 1, _metric(row.get("hotScore")),
                      description=description)
    if source == SourceType.TOUTIAO:
        # Retain the stable topic/article URL, excluding tracking parameters.
        match = re.fullmatch(r"https://www\.toutiao\.com/(trending|article)/([0-9]{1,24})/?(?:[?#].*)?",
                             _text(row.get("Url")))
        if match:
            resource, identifier = match.groups()
        else:
            resource, identifier = "trending", _text(row.get("ClusterIdStr"))
            if not re.fullmatch(r"[0-9]{1,24}", identifier):
                return None
        return _Entry(_text(row.get("Title")), position, _metric(row.get("HotValue")),
                      f"https://www.toutiao.com/{resource}/{identifier}/")
    if source == SourceType.WEIBO:
        if row.get("is_ad") in (1, "1"):
            return None
        title = _text(row.get("note")) or _text(row.get("word"))
        return _Entry(title, row.get("realpos", position), _metric(row.get("num")), description=description)
    if source == SourceType.ZHIHU:
        target = row.get("target")
        if not isinstance(target, dict) or target.get("type", "question") != "question":
            return None
        question = str(target.get("id", ""))
        if not re.fullmatch(r"[0-9]+", question):
            return None
        return _Entry(
            _text(target.get("title")), position, _text(row.get("detail_text")),
            f"https://www.zhihu.com/question/{question}", _text(target.get("excerpt")) or description,
        )
    if source == SourceType.BILIBILI:
        bvid = _text(row.get("bvid"))
        if not re.fullmatch(r"BV[0-9A-Za-z]+", bvid):
            return None
        owner, stat = row.get("owner"), row.get("stat")
        return _Entry(
            _text(row.get("title")), position,
            _metric(stat.get("view"), "播放") if isinstance(stat, dict) else "",
            f"https://www.bilibili.com/video/{bvid}", description or _text(row.get("dynamic")),
            _text(owner.get("name")) if isinstance(owner, dict) else "",
        )
    if source == SourceType.DOUYIN:
        topic = str(row.get("sentence_id", ""))
        return _Entry(
            _text(row.get("word")), row.get("position", position), _metric(row.get("hot_value")),
            f"https://www.douyin.com/hot/{topic}" if re.fullmatch(r"[0-9]+", topic) else "",
            description,
        )
    return None


def _board_time(board: dict, max_age: timedelta) -> datetime:
    stamp = datetime.fromisoformat(_text(board.get("fetched_at")))
    if stamp.tzinfo is None:
        raise ValueError("Snapshot timestamp has no time zone")
    age = datetime.now(timezone.utc) - stamp
    if age < -timedelta(minutes=5) or age > max_age:
        raise ValueError(f"Outdated or future snapshot ({stamp.isoformat()})")
    return stamp.astimezone(BEIJING)


class TrendSnapshots:
    """Share a single on-demand download across the sources of one collection."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._task: asyncio.Task | None = None

    async def _download(self) -> dict:
        response = await self.client.get(OKDATA_URL, headers={"User-Agent": USER_AGENT}, timeout=12)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("boards"), list):
            raise ValueError("Invalid okdata.online snapshot")
        return {
            board["id"]: board for board in payload["boards"]
            if isinstance(board, dict) and isinstance(board.get("id"), str)
            and board["id"] in _SNAPSHOT_BOARDS
        }

    async def get(self, source: SourceType) -> tuple[list, datetime]:
        return await self.get_board(source.value, 12)

    async def get_board(self, name: str, hours: int) -> tuple[list, datetime]:
        if self._task is None:
            self._task = asyncio.create_task(self._download())
        board = (await self._task).get(name)
        if not board or not isinstance(board.get("items"), list):
            raise ValueError(f"Missing {name} board on okdata.online")
        return board["items"], _board_time(board, timedelta(hours=hours))


class ChinaTrendsScraper(BaseScraper):
    def __init__(
        self, source: SourceType, config: TrendConfig, client: httpx.AsyncClient,
        snapshots: TrendSnapshots,
    ):
        super().__init__({source.value: config}, client)
        self.source = source
        self.settings = config
        self.snapshots = snapshots

    async def fetch(self, since: datetime) -> FetchResult:
        """Like GitHub Trending, charts describe a snapshot, independent of post age."""
        result = FetchResult()
        if not self.settings.enabled or self.source not in _ENDPOINTS:
            return result
        await result.collect("public chart", self._live())
        if not result.items and self.source in _SNAPSHOT_SOURCES:
            await result.collect("okdata.online", self._snapshot())
        if result.items and self.settings.fetch_comments:
            await collect_trend_comments(result, self.settings, self.client, USER_AGENT)
        return result

    async def _live(self) -> list[ContentItem]:
        url, referer = _ENDPOINTS[self.source]
        headers = {"Referer": referer, "User-Agent": USER_AGENT, "Accept": "application/json"}
        response = await self.client.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid public ranking")
        rows = _native_rows(self.source, data)
        if self.source in {SourceType.BAIDU, SourceType.TOUTIAO}:
            rows = rows[:50]
        return self._items(rows, datetime.now(BEIJING), snapshot=False)

    async def _snapshot(self) -> list[ContentItem]:
        rows, stamp = await self.snapshots.get(self.source)
        return self._items(rows, stamp, snapshot=True)

    def _items(self, rows: list, stamp: datetime, *, snapshot: bool) -> list[ContentItem]:
        label = CHART_NAMES[self.source]
        provider = self.source.value
        if snapshot:
            provider = "okdata.online"
            if self.source == SourceType.BILIBILI:
                label = "B 站热搜"
            label += "（okdata.online）"
        items = []
        seen = set()
        for pos, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                continue
            entry = _parse_entry(self.source, row, pos, snapshot)
            if not entry or not entry.title or type(entry.rank) is not int or entry.rank < 1:
                continue
            if self.source == SourceType.BAIDU and entry.rank > len(rows):
                continue
            url = entry.url or _SEARCH_URLS[self.source] + quote(entry.title, safe="")
            if url in seen or len(url) > 2083:
                continue
            seen.add(url)
            key = hashlib.sha256(url.encode()).hexdigest()[:20]
            context = f"{label} 第 {entry.rank} 名 · 榜单时间 {stamp:%Y-%m-%d %H:%M} UTC+8"
            if entry.metric:
                context += f" · {entry.metric}"
            item = ContentItem(
                id=self._generate_id(self.source.value, "trending", f"{stamp.date()}:{key}"),
                source_type=self.source,
                title=entry.title,
                url=url,
                author=entry.author or None,
                content=f"{context}\n{entry.description}".strip(),
                published_at=stamp,
                profile=self.settings.profile,
                metadata={
                    "category": self.settings.category or self.source.value,
                    "source_name": label,
                    "trend_rank": entry.rank,
                    "chart_size": len(rows),
                    "trend_metric": entry.metric,
                    "chart_provider": provider,
                },
            )
            if self.source == SourceType.BILIBILI and not snapshot:
                item.metadata["aid"] = str(row.get("aid") or "")
            items.append(item)
            if len(items) >= self.settings.fetch_limit:
                break
        if not items:
            raise ValueError("No usable entries in ranking")
        return items
