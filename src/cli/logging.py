"""Route diagnostics through the console that owns the active progress display."""

import logging

from rich.console import Console
from rich.logging import RichHandler


def configure_logging(console: Console, level: int | str = logging.WARNING) -> None:
    # HTTP request logs can contain private webhook paths and query parameters.
    for channel in ("httpx", "httpcore"):
        logging.getLogger(channel).setLevel(logging.WARNING)
    handler = RichHandler(console=console, markup=False, rich_tracebacks=True)
    logging.basicConfig(
        handlers=[handler],
        level=level,
        force=True,
        format="%(message)s",
        datefmt="%H:%M:%S",
    )
