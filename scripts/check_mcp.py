"""Report local MCP configuration and metric availability in one JSON object."""

import asyncio
import json
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.mcp.newsradar_adapter import resolve_newsradar_path
from src.mcp.server import hz_get_metrics
from src.mcp.service import NewsRadarPipelineService


async def _main() -> None:
    root = str(resolve_newsradar_path())
    config = await NewsRadarPipelineService().validate_config(check_env=False, newsradar_path=root)
    probe = hz_get_metrics()
    report = dict(
        ok=True,
        newsradar_path=root,
        config_path=config["config_path"],
        enabled_sources=config["enabled_sources"],
        languages=config["ai"]["languages"],
        metrics_ok=probe["ok"],
        metrics_tool=probe["tool"],
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
