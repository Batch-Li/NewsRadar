"""Opt-in keyword searches against the public CCTV news index."""
# Copyright © 2026 Batch-Li

import re

import httpx
from bs4 import BeautifulSoup

from src.scrapers.china_trends import USER_AGENT
from src.scrapers.excerpts import excerpt

ENDPOINT = "https://search.cctv.com/search.php"


def parse_results(html):
    doc = BeautifulSoup(html, "html.parser")
    rows = []
    for card in doc.select(".tright"):
        link = card.select_one('[lanmu3="web_normal"][lanmu1]')
        if not link:
            continue
        url = link["lanmu1"]
        if not re.fullmatch(r"https://[a-zA-Z0-9.-]+\.cctv\.com/[\w/-]+\.shtml", url):
            continue
        title = " ".join(link.get_text().split())
        if not title or len(title) > 500:
            continue
        body, time = card.select_one("p.bre"), card.select_one(".tim")
        rows.append({"title": title, "url": url, "detail": excerpt(title, body.get_text() if body else ""),
                     "published": time.get_text(strip=True)[-19:] if time else ""})
        if len(rows) == 10:
            break
    if not rows and "没有找到" not in doc.get_text():
        raise ValueError("Unexpected search response")
    return rows


def search_news(keyword):
    if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 64:
        raise ValueError("Invalid keyword")
    params = {"qtext": keyword, "type": "web", "sort": "date"}
    with httpx.stream("GET", ENDPOINT, params=params, headers={"User-Agent": USER_AGENT}, timeout=6) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes():
            body.extend(chunk)
            if len(body) > 4_194_304:
                raise ValueError("Search response too large")
    return parse_results(body.decode("utf-8"))
