import logging
from unittest.mock import patch

import pytest
from rich.console import Console
from rich.logging import RichHandler

from src.cli.logging import configure_logging


@pytest.mark.parametrize("level", [logging.WARNING, "INFO", logging.DEBUG])
def test_cli_replaces_previous_handlers_with_its_own_console(level):
    console = Console()
    with patch.object(logging, "basicConfig") as install:
        configure_logging(console, level)
    install.assert_called_once()
    options = install.call_args.kwargs
    assert options["force"] is True
    assert options["level"] == level
    handler, = options["handlers"]
    assert isinstance(handler, RichHandler)
    assert handler.console is console
