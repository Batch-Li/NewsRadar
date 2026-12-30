"""Resolve collection windows at the CLI and MCP entry points."""

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest
from pydantic import ValidationError
from rich.console import Console

from src import main
from src.mcp.errors import NewsRadarMcpError
from src.mcp.service import NewsRadarPipelineService, PipelineContext
from src.models import CollectionConfig, Config
from src.orchestrator import NewsRadarOrchestrator
from src.processing.collection_window import collection_hours


def configuration(hours):
    return Config(
        ai={"provider": "openai", "model": "offline", "api_key_env": "UNUSED"},
        sources={},
        collection={"time_window_hours": hours},
    )


@pytest.mark.parametrize("setting,forced,expected", [(1, None, 1), (8, 36, 36), (-1, 2, 2)])
def test_explicit_window_takes_precedence(setting, forced, expected):
    assert collection_hours(setting, forced) == expected


@pytest.mark.parametrize("hours", [0, -12])
def test_numeric_validation_is_deferred_to_resolution(hours):
    assert CollectionConfig(time_window_hours=hours).time_window_hours == hours
    with pytest.raises(ValueError, match="hours"):
        collection_hours(hours)
    with pytest.raises(ValueError, match="hours"):
        collection_hours(5, hours)


@pytest.mark.parametrize("flag", [True, False])
def test_booleans_are_never_coerced_to_hours(flag):
    with pytest.raises(ValidationError, match="time_window_hours"):
        CollectionConfig(time_window_hours=flag)


@pytest.mark.parametrize("hours,args", [(0, []), (-2, []), (4, ["--hours", "-9"]), (8, ["--hours", "0"])])
def test_invalid_cli_window_stops_before_pipeline(monkeypatch, capsys, hours, args):
    storage = Mock()
    storage.return_value.load_config.return_value = configuration(hours)
    engine = Mock()
    monkeypatch.setattr(main, "load_dotenv", Mock())
    monkeypatch.setattr(main, "StorageManager", storage)
    monkeypatch.setattr(main, "NewsRadarOrchestrator", engine)
    monkeypatch.setattr(main, "console", Console())
    monkeypatch.setattr(sys, "argv", ["newsradar", *args])
    with pytest.raises(SystemExit) as exit_info:
        main.main()
    assert exit_info.value.code == 2
    captured = capsys.readouterr()
    assert "hours" in captured.out + captured.err
    engine.assert_not_called()


@pytest.mark.parametrize("configured,forced", [(-9, None), (20, 0), (20, -9)])
def test_mcp_maps_window_errors_before_creating_a_run(tmp_path, monkeypatch, configured, forced):
    service = NewsRadarPipelineService(tmp_path)
    context = PipelineContext(Path.cwd(), tmp_path / "config.json", configuration(configured))
    monkeypatch.setattr(service, "_build_context", Mock(return_value=(context, [], [])))
    engine = Mock()
    monkeypatch.setattr(service, "_orchestrator", engine)
    with pytest.raises(NewsRadarMcpError) as failure:
        asyncio.run(service.fetch_items(hours=forced))
    assert failure.value.code == "HZ_INVALID_INPUT"
    assert "hours" in failure.value.message
    engine.assert_not_called()


@pytest.mark.parametrize("forced,expected", [(None, -1), (3, 3)])
def test_orchestrator_calculates_cutoff_without_a_second_policy_check(forced, expected):
    engine = NewsRadarOrchestrator(configuration(-1), storage=Mock())
    offset = timedelta(hours=expected)
    earliest = datetime.now(timezone.utc) - offset
    since = engine._determine_time_window(forced)
    assert earliest <= since <= datetime.now(timezone.utc) - offset
