"""Determine whether feedparser found a feed, even when it has no articles."""

import feedparser


def validate_feed(feed: feedparser.FeedParserDict, *, allow_mislabeled: bool = False) -> bool:
    if feed.get("entries"):
        # Feedparser can recover articles from a partially malformed document.
        return True
    if not feed.get("version"):
        return False
    if feed.get("bozo"):
        issue = feed.get("bozo_exception")
        return allow_mislabeled and isinstance(issue, feedparser.NonXMLContentType)
    return True
