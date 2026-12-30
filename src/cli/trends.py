"""Preview public charts locally without AI requests or notification delivery."""

import argparse
import asyncio
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console

from ..ai.summarizer import DailySummarizer
from ..mcp.newsradar_adapter import apply_source_filter
from ..scrapers.china_trends import CHART_NAMES
from ..scrapers.collector import SourceCollector
from ..storage.manager import ConfigError, StorageManager
from .icons import get_icons


def main() -> None:
    parser = argparse.ArgumentParser(description="Print Chinese social charts as Markdown")
    parser.add_argument("-c", "--config", type=Path)
    args = parser.parse_args()
    selected = args.config or Path("data/config.cn.json")
    if args.config is None and not selected.exists():
        selected = Path(__file__).resolve().parents[1] / "_defaults" / selected.name
    try:
        config = StorageManager(config_path=str(selected)).load_config()
    except ConfigError:
        # Validation messages may contain expanded environment variables.
        parser.error("Invalid configuration. Check the JSON and source settings.")
    except OSError as exc:
        parser.error(str(exc))
    config, _, _ = apply_source_filter(config, [source.value for source in CHART_NAMES])
    if not config.sources.enabled_target_counts():
        parser.error("No social charts enabled in the selected configuration")

    collector = SourceCollector(config, Console(stderr=True), get_icons(config.display.icon_style))
    report = asyncio.run(collector.fetch(datetime.now(timezone.utc)))
    if not report.items:
        raise SystemExit("No social charts available")
    print(DailySummarizer.generate_trend_preview(report.items))
