"""Offline checks for the combined and per-platform Pages downloads."""

import json

from desktop import build, charts


def test_public_chart_files(tmp_path, monkeypatch):
    updated = "2026-12-29T18:00:00+08:00"
    boards = [
        {"platform": platform, "time": updated, "snapshot": False, "size": 1,
         "entries": [{"rank": 1, "title": "标题", "url": url}]}
        for platform, url in (("weibo", "https://s.weibo.com/weibo?q=news"),
                              ("zhihu", "https://www.zhihu.com/question/1"))
    ]
    data = {"updated": updated, "boards": boards}

    async def collect():
        return data

    monkeypatch.setattr(charts, "fetch_public_charts", collect)
    monkeypatch.setattr(build, "OUT", tmp_path)
    site = tmp_path / "preview"
    (site / "charts").mkdir(parents=True)
    (site / "charts/baidu.json").write_text("obsolete", encoding="utf-8")
    build.site()
    assert json.loads((site / "charts.json").read_text(encoding="utf-8")) == data
    for board in boards:
        path = site / "charts" / f"{board['platform']}.json"
        assert json.loads(path.read_text(encoding="utf-8")) == {"updated": updated, "boards": [board]}
    assert json.loads((site / "charts/baidu.json").read_text(encoding="utf-8"))["boards"] == []
