"""Errors that can be represented in an MCP response."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class NewsRadarMcpError(Exception):
    """Keep structured diagnostics separate from the printable error."""

    code: str
    message: str
    details: Any = None

    def __str__(self) -> str:
        return ": ".join((self.code, self.message))
