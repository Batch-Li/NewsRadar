"""Plain excerpts from descriptions already supplied by the publisher."""
# Copyright © 2026 Batch-Li

import re
from html import unescape

from bs4 import BeautifulSoup


def excerpt(title: str, raw: str, limit: int = 120) -> str:
    if not isinstance(raw, str) or not raw:
        return ""
    text = unescape(raw[:8000])
    if re.search(r"</?[a-zA-Z][^>]*>", text):
        soup = BeautifulSoup(text, "html.parser")
        for node in soup.select("script,style,noscript,iframe,form"):
            node.decompose()
        text = soup.get_text(" ")
    text = " ".join(re.sub(r"https?://\S+", "", text, flags=re.I).split())
    if text.startswith(title):
        text = text[len(title):].lstrip(" ：:，,。.!！?？·—-")
    if len(text) < 8 or text.lower() in {"comments", "[comments]"} or text in title:
        return ""
    if len(text) <= limit:
        return text
    cut = max(text.rfind(end, limit // 2, limit) for end in "。！？")
    return text[:cut + 1] if cut > 0 else text[:limit - 1].rstrip() + "…"


def story_text(item, limit: int = 120) -> tuple[str, str]:
    body = getattr(item, "content", "") or ""
    title = " ".join(item.title.split())
    if item.metadata.get("trending_period"):
        # Retain the combined GitHub headline used for translations and reading history.
        desc = next((line[13:] for line in body.splitlines() if line.startswith("Description: ")), "")
        return title + (" · " + desc[:400] if desc else ""), ""
    if "trend_rank" in item.metadata:
        body = body.partition("\n")[2]
    return title, excerpt(title, body, limit)
