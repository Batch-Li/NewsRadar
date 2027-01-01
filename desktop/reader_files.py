"""NewsRadar reading data shared with Android. No provider or account settings."""

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from desktop.platform_search import SITES
from desktop.preferences import Notice, Preferences
from desktop.sources import PLATFORMS
from src.common.files import atomic_write_text

LIMIT = 32 * 1024 * 1024
FIELDS = {"take": (1, 50), "limit": (1, 20), "threshold": (0, 10)}
READING_PLATFORMS = (*PLATFORMS, "cctv")
SEARCH_SITES = (*SITES, "cctv")
SEARCH_ARTICLES = {
    "baidu": re.compile(r"https://baijiahao\.baidu\.com/s\?id=[0-9]{1,20}"),
    "toutiao": re.compile(r"https://www\.toutiao\.com/article/[0-9]{1,20}"),
}


def encode(value, limit=LIMIT):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if len(data.encode()) > limit:
        raise Notice("阅读数据超出备份容量。")
    return data


def valid_link(url):
    if not isinstance(url, str) or re.search(r"[\x00-\x20\\]", url):
        return False
    try:
        parts = urlsplit(url)
        _ = parts.port
        return parts.scheme in ("http", "https") and bool(parts.hostname) and parts.username is None
    except ValueError:
        return False


def library(data):
    if (not isinstance(data, dict) or data.get("version") != 1 or
            any(not isinstance(data.get(k), list) for k in ("items", "follows", "rules"))):
        raise Notice("阅读记录格式无效。")
    result = {k: data.get(k) for k in ("version", "seq", "rules")}
    result["items"] = []
    for item in data["items"]:
        if not isinstance(item, dict) or not isinstance(item.get("platform"), str):
            continue
        if item["platform"] not in READING_PLATFORMS:
            if item.get("saved") is not True or not valid_link(item.get("url")) or len(item["url"]) > 2048:
                continue
            item = {**item, "platform": "archive", "public": False}
        # Public board entries may link to a topic or related search. Only bookmark direct search hits.
        if item["platform"] in SEARCH_ARTICLES and item.get("public") is not True:
            if (item.get("saved") is not True or not isinstance(item.get("url"), str)
                    or not SEARCH_ARTICLES[item["platform"]].fullmatch(item["url"])):
                continue
        result["items"].append(item)
    result["follows"] = []
    for term in data["follows"]:
        if isinstance(term, dict) and isinstance(term.get("sites"), list):
            sites = [site for site in term["sites"] if site in SEARCH_SITES]
            term = {**term, "sites": sites}
        result["follows"].append(term)
    return encode(result, 2_000_000)


def load(storage):
    path = storage.data_dir / "reader.json"
    if path.exists() and not path.is_symlink() and path.stat().st_size <= 2_000_000:
        try:
            return json.loads(library(json.loads(path.read_text(encoding="utf-8"))))
        except (ValueError, Notice):
            pass
    return {"version": 1, "seq": 0, "follows": [], "rules": [], "items": []}


def backup(path, storage, prefs):
    history = []
    size = 0
    for entry in storage.history():
        file = storage.summaries_dir / entry["id"]
        size += file.stat().st_size
        if size > LIMIT or len(history) >= 5000:
            raise Notice("简报超出备份容量。")
        text = file.read_text(encoding="utf-8")
        if len(text) > 1_000_000:
            raise Notice("单篇简报超出备份容量。")
        history.append(dict(time=int(file.stat().st_mtime * 1000), kind=entry["kind"], markdown=text))
    atomic_write_text(path, encode(dict(format="NewsRadar-1", library=load(storage),
                                        preferences={k: getattr(prefs, k) for k in FIELDS}, history=history)))


def _fingerprint(text):
    # Compare the same Markdown on Windows, Android and macOS.
    return hashlib.sha256(text.replace("\r\n", "\n").strip().encode("utf-8")).hexdigest()


def restore(path, storage, settings):
    if path.stat().st_size > LIMIT:
        raise Notice("备份文件过大。")
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj, dict) or obj.get("format") != "NewsRadar-1":
            raise ValueError
        # Imported keywords require fresh, per-device permission for remote search.
        for term in obj["library"].get("follows", []):
            if isinstance(term, dict):
                term.pop("active", None)
                term.pop("sites", None)
        data = library(obj["library"])
        fields = obj["preferences"]
        for key, (lo, hi) in FIELDS.items():
            if type(fields[key]) is not int or not lo <= fields[key] <= hi:
                raise ValueError
        prefs = Preferences.model_validate({**settings.prefs.model_dump(), **{k: fields[k] for k in FIELDS}})
        entries = obj["history"]
        if not isinstance(entries, list) or len(entries) > 5000:
            raise ValueError
        prepared = []
        for entry in entries:
            ms, kind, text = entry["time"], entry["kind"], entry["markdown"]
            if (type(ms) is not int or not 1_000_000_000_000 <= ms < 10_000_000_000_000
                    or kind not in ("quick", "digest") or not isinstance(text, str) or not 0 < len(text) <= 1_000_000):
                raise ValueError
            when = datetime.fromtimestamp(ms / 1000)
            text = text.replace("\r\n", "\n")
            suffix = "quick-zh" if kind == "quick" else "zh"
            if kind == "digest" and text.startswith(("# 晨报\n", "# 晚报\n")):
                suffix = "morning-zh" if text.startswith("# 晨报") else "evening-zh"
            digest = _fingerprint(text)
            filename = f"newsradar-{when:%Y-%m-%d_%H%M%S%f}-{digest[:12]}-{suffix}.md"
            prepared.append((digest, storage.summaries_dir / filename, text, ms / 1000))
    except (ValueError, KeyError, TypeError, OverflowError, AttributeError):
        raise Notice("请选择有效的追闻备份。") from None
    existing = {_fingerprint((storage.summaries_dir / item["id"]).read_text(encoding="utf-8"))
                for item in storage.history()}
    for digest, file, text, timestamp in prepared:
        if digest in existing:
            continue
        if file.exists() or file.is_symlink():
            raise Notice("本地存在同名文件。")
        atomic_write_text(file, text)
        os.utime(file, (timestamp, timestamp))
        existing.add(digest)
    atomic_write_text(storage.data_dir / "reader.json", data)
    atomic_write_text(settings.path, prefs.model_dump_json(indent=2))
    settings.prefs = prefs


def dialog(export, storage, settings):
    import webview
    args = {"save_filename": f"NewsRadar-{datetime.now():%Y-%m-%d}.json"} if export else {}
    result = webview.windows[0].create_file_dialog(
        webview.FileDialog.SAVE if export else webview.FileDialog.OPEN,
        file_types=("NewsRadar (*.json)",), **args,
    )
    if not result:
        return False
    path = Path(result if isinstance(result, str) else result[0])
    if path.suffix.lower() != ".json" or path.resolve().is_relative_to(storage.data_dir.resolve()):
        raise Notice("请选择应用数据目录以外的 JSON 文件。")
    if export:
        backup(path, storage, settings.prefs)
    else:
        restore(path, storage, settings)
    return True
