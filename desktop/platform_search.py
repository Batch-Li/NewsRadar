"""Read enabled platform searches in a separate, app-owned web view."""
# Copyright © 2026 Batch-Li

import json
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
from bs4 import BeautifulSoup

from src.scrapers.china_trends import USER_AGENT

SITES = {
    "weibo": ("微博", "https://s.weibo.com/weibo?q={}", "weibo.com"),
    "zhihu": ("知乎", "https://www.zhihu.com/search?type=content&q={}", "zhihu.com"),
    "bilibili": ("B 站", "https://search.bilibili.com/all?keyword={}", "bilibili.com"),
    "douyin": ("抖音", "https://www.douyin.com/search/{}?type=video", "douyin.com"),
    "baidu": ("百度", "https://www.baidu.com/s?tn=news&word={}", "baidu.com"),
    "toutiao": ("今日头条", "https://so.toutiao.com/search?keyword={}&pd=information&dvpf=pc", "toutiao.com"),
}
SCRIPT = Path(__file__).parent / "ui" / "search-page.js"


def public_videos(html: str) -> list[dict]:
    rows = {}
    doc = BeautifulSoup(html, "html.parser")
    for link in doc.select('a[href*="/video/BV"]'):
        path = urlsplit(link["href"])
        if path.hostname not in ("www.bilibili.com", "bilibili.com") or not re.fullmatch(r"/video/BV\w+/?", path.path):
            continue
        title = link.select_one("h3") or link.find_parent("h3")
        if not title or not title.get_text(strip=True):
            continue
        url = "https://www.bilibili.com" + path.path.rstrip("/")
        rows[url] = {"url": url, "title": title.get_text(strip=True)[:480]}
        if len(rows) == 10:
            break
    return list(rows.values())


class PlatformSearch:
    def __init__(self):
        self.stopped = threading.Event()

    def query(self, site: str, keyword: str, interactive: bool = False) -> dict:
        if site not in SITES or not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 64:
            raise ValueError("Invalid search")
        name, template, domain = SITES[site]
        url = template.format(quote(keyword, safe=""))
        if site == "bilibili" and not interactive:
            try:
                response = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=5)
                if response.status_code == 200 and len(response.content) <= 4_194_304:
                    items = public_videos(response.text)
                    if items:
                        return {"status": "ok", "query": keyword, "items": items}
            except httpx.HTTPError:
                pass
        return self._page(name, site, domain, url, interactive)

    def _page(self, name, site, domain, url, interactive):
        import webview

        if self.stopped.is_set():
            raise RuntimeError("Reader closed")
        # No js_api here. The untrusted document never gets a reference to Desktop.
        title = name + (" · 登录或验证后关闭窗口，返回关注" if interactive else " · 搜索")
        view = webview.create_window(title, url=url, width=1100, height=780, hidden=not interactive,
                                     focus=interactive, text_select=True)
        try:
            deadline = time.monotonic() + (300 if interactive else 14)
            script = "JSON.stringify(" + SCRIPT.read_text("utf-8") + "(" + json.dumps(site) + "))"
            while time.monotonic() < deadline and not self.stopped.is_set():
                if view.events.closed.wait(0.4):
                    return {"status": "retry" if interactive else "failed"}
                if not view.events.loaded.is_set():
                    continue
                current = urlsplit(view.get_current_url() or "")
                if not current.scheme or current.scheme == "about":
                    continue
                host = current.hostname or ""
                weibo_auth = site == "weibo" and host in {"login.sina.com.cn", "passport.weibo.cn"}
                if (current.scheme != "https" or current.netloc.lower() != host
                        or not (host == domain or host.endswith("." + domain) or weibo_auth)):
                    return {"status": "restricted"}
                if interactive:
                    continue
                raw = view.run_js(script)
                if not isinstance(raw, str) or len(raw) > 64000:
                    continue
                result = json.loads(raw)
                if result.get("status") != "wait":
                    return result
            return {"status": "timeout"}
        finally:
            if not view.events.closed.is_set():
                view.destroy()
