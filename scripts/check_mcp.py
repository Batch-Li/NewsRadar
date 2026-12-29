#!/usr/bin/env python3
"""Local smoke check for NewsRadar MCP integration."""

from __future__ import annotations

import asyncio
import json

from src.mcp.newsradar_adapter import resolve_newsradar_path
from src.mcp.server import hz_get_metrics
from src.mcp.service import NewsRadarPipelineService


async def _main() -> None:
    newsradar_path = resolve_newsradar_path()
    service = NewsRadarPipelineService()
    validation = await service.validate_config(
        newsradar_path=str(newsradar_path),
        check_env=False,
    )
    metrics = hz_get_metrics()

    payload = {
        "ok": True,
        "newsradar_path": str(newsradar_path),
        "config_path": validation["config_path"],
        "enabled_sources": validation["enabled_sources"],
        "languages": validation["ai"]["languages"],
        "metrics_ok": metrics["ok"],
        "metrics_tool": metrics["tool"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
