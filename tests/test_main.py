"""Exercise the real parser with a recording pipeline and no external I/O."""

import sys
import tomllib
from io import StringIO
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from rich.console import Console

from src import main
from src.models import Config
from src.storage.manager import ConfigError


@pytest.fixture
def launch(monkeypatch, tmp_path):
    output = StringIO()
    monkeypatch.setattr(main, "console", Console(file=output, width=200, color_system=None))
    monkeypatch.setattr(main, "load_dotenv", Mock())
    monkeypatch.setattr(main, "configure_logging", Mock())
    monkeypatch.setattr(main, "NewsRadarOrchestrator", Mock())
    monkeypatch.setattr(main, "StorageManager", Mock())
    main.NewsRadarOrchestrator.return_value.run = AsyncMock()
    storage = main.StorageManager.return_value
    storage.config_path = tmp_path / "config.json"
    storage.load_config.return_value = Config(
        ai={"provider": "ollama", "api_key_env": "", "model": "local-test"}, sources={}
    )

    def invoke(*args, exit_code=None):
        monkeypatch.setattr(sys, "argv", ["newsradar", *args])
        if exit_code is None:
            main.main()
        else:
            with pytest.raises(SystemExit) as exit_info:
                main.main()
            assert exit_info.value.code == exit_code
        return output.getvalue()

    return invoke


def test_version_is_the_packaged_version_even_without_setup(launch, capsys):
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    version = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
    output = launch("--version", exit_code=0)
    assert (output + capsys.readouterr().out).strip() == f"NewsRadar {version}"
    main.StorageManager.assert_not_called()


def test_run_options_reach_the_correct_components(launch):
    launch("-d", "local data", "-c", "night.json", "-l", "info", "--hours", "9", "--export-pages")
    main.StorageManager.assert_called_once_with(data_dir="local data", config_path="night.json")
    main.configure_logging.assert_called_once_with(main.console, level="INFO")
    main.NewsRadarOrchestrator.return_value.run.assert_awaited_once_with(force_hours=9, export_pages=True)


@pytest.mark.parametrize("stage", ["load", "run"])
def test_errors_preserve_literal_rich_markup(launch, stage):
    detail = "[red]profile[/red] [topic] is invalid"
    if stage == "load":
        main.StorageManager.return_value.load_config.side_effect = ConfigError(detail)
    else:
        main.NewsRadarOrchestrator.return_value.run.side_effect = RuntimeError(detail)
    assert detail in launch(exit_code=1)
    if stage == "load":
        main.NewsRadarOrchestrator.assert_not_called()


def test_missing_explicit_file_names_the_destination_without_launching_setup(launch):
    store = main.StorageManager.return_value
    store.config_path = Path("archive [blue]/late [issue].json")
    store.load_config.side_effect = FileNotFoundError()
    output = launch("--config", str(store.config_path), exit_code=1)
    assert str(store.config_path) in output
    assert "newsradar-wizard" not in output
    main.NewsRadarOrchestrator.assert_not_called()


def test_invalid_hour_argument_stops_before_config(launch):
    launch("--hours", "morning", exit_code=2)
    main.StorageManager.assert_not_called()
