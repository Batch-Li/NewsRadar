"""Compare chart positions or peer engagement, without mixing raw units."""

from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import sqlite3

DAYS = 30
MIN_POSTS = 10
CHART_DEPTH = 50
BUCKETS = [(1, "1 小时内"), (3, "1–3 小时"), (6, "3–6 小时"),
           (12, "6–12 小时"), (24, "12–24 小时")]
# A community or an account supplies the reference population for a post.
METRICS = {
    "twitter": ("screen_name", "favorite_count", "赞"),
    "reddit": ("subreddit", "score", "分"),
    "bluesky": ("handle", "likes", "赞"),
    "mastodon": ("acct", "favourites", "收藏"),
}


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).digest()


def _cohort(post, now):
    source = post.source_type.value
    if source not in METRICS:
        return None
    scope_key, metric, unit = METRICS[source]
    value = post.metadata.get(metric)
    scope = str(post.metadata.get(scope_key) or "").strip().casefold()
    if not scope or type(value) is not int or not -(2**63) <= value < 2**63:
        return None
    age = (now - post.published_at).total_seconds() / 3600
    if age < 0:
        return None
    for end, label in BUCKETS:
        if age < end:
            return (_digest(f"{source}/{scope}/{end}"), _digest(post.id), value, label, unit)
    return None


def _chart(post):
    meta = post.metadata
    rank = meta.get("trend_rank", meta.get("chart_rank"))
    size = min(meta.get("chart_size", 0), CHART_DEPTH)
    if type(rank) is int and 0 < rank <= size:
        return {"place": rank, "total": size, "basis": f"原榜第 {rank} 名 · 参照前 {size} 条"}
    return None


def relative_positions(posts, path, *, now=None):
    """Mid-refresh duplicates replace one observation per post and age bucket.

    place / total is the upper-tail share, including all ties. No user text,
    handles, profile URLs or API credentials are written to the sample table.
    """
    now = now or datetime.now(timezone.utc)
    positions = {}
    groups = defaultdict(list)
    for post in posts:
        chart = _chart(post)
        if chart:
            positions[post.id] = chart
            continue
        sample = _cohort(post, now)
        if sample:
            cohort, identity, value, label, unit = sample
            groups[cohort].append((post.id, identity, value, label, unit))
    if not groups and not path.exists():
        return positions
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS samples (
            cohort BLOB, identity BLOB, value INTEGER, observed INTEGER,
            PRIMARY KEY (cohort, identity)) WITHOUT ROWID""")
        stamp = int(now.timestamp())
        db.execute("DELETE FROM samples WHERE observed < ?", (stamp - DAYS * 86400,))
        for cohort, entries in groups.items():
            db.executemany(
                "INSERT OR REPLACE INTO samples VALUES (?,?,?,?)",
                [(cohort, identity, value, stamp) for _, identity, value, _, _ in entries],
            )
            values = [r[0] for r in db.execute("SELECT value FROM samples WHERE cohort=?", (cohort,))]
            if len(values) < MIN_POSTS or min(values) == max(values):
                continue
            for post_id, _, value, label, unit in entries:
                place = sum(v >= value for v in values)
                positions[post_id] = {
                    "place": place, "total": len(values),
                    "basis": f"近 {DAYS} 天 · 发布后 {label} · {len(values)} 条中有 {place} 条达到 {value} {unit}或以上",
                }
    return positions
