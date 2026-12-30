"""Probe command dispatch without starting a transport."""

import sys
from unittest.mock import Mock

import pytest

from src.mcp import server


@pytest.fixture
def start(monkeypatch):
    configure = Mock()
    run = Mock()
    monkeypatch.setattr(server, "configure_logging", configure)
    monkeypatch.setattr(server.mcp, "run", run)

    def invoke(*args):
        monkeypatch.setattr(sys, "argv", ["newsradar-mcp", *args])
        server.main()
        return configure, run

    return invoke


@pytest.mark.parametrize("name", ["debug", "WARNING"])
def test_log_level_flag_is_forwarded_to_configure_logging(start, name):
    configure, _ = start("--log-level", name)
    configure.assert_called_once_with(server.console, level=name.upper())


def test_log_level_defaults_to_info(start):
    configure, _ = start()
    configure.assert_called_once_with(server.console, level="INFO")


def test_main_starts_the_mcp_server(start):
    _, launch = start()
    launch.assert_called_once()
