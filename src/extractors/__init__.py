"""Public entry points for optional RSS article extraction."""

from .base import BaseExtractor
from .registry import ExtractorRegistry
from .firecrawl import FirecrawlExtractor
from .outcrawl import OutcrawlExtractor
from .specstream import SpecStreamExtractor
from .trafilatura import TrafilaturaExtractor

__all__ = (
    "BaseExtractor",
    "ExtractorRegistry",
    "FirecrawlExtractor",
    "OutcrawlExtractor",
    "SpecStreamExtractor",
    "TrafilaturaExtractor",
)
