"""Construct readers once per registry and select them by source configuration."""

from ..models import (
    ExtractorConfig,
    FirecrawlExtractorConfig,
    OutcrawlExtractorConfig,
    SpecStreamExtractorConfig,
    TrafilaturaExtractorConfig,
)
from .base import BaseExtractor
from .firecrawl import FirecrawlExtractor
from .outcrawl import OutcrawlExtractor
from .specstream import SpecStreamExtractor
from .trafilatura import TrafilaturaExtractor


_READERS = {
    FirecrawlExtractorConfig: FirecrawlExtractor,
    OutcrawlExtractorConfig: OutcrawlExtractor,
    SpecStreamExtractorConfig: SpecStreamExtractor,
    TrafilaturaExtractorConfig: TrafilaturaExtractor,
}
_DEFAULTS: dict[str, ExtractorConfig] = {
    settings.type.value: settings for settings in (model() for model in _READERS)
}


def _build(cfg: ExtractorConfig) -> BaseExtractor:
    for model, reader in _READERS.items():
        if isinstance(cfg, model):
            return reader(cfg)
    raise NotImplementedError(f"Unsupported extractor type {cfg.type!r}")


class ExtractorRegistry:
    def __init__(self, config: dict[str, ExtractorConfig]):
        settings = _DEFAULTS | config
        self._extractors = {name: _build(cfg) for name, cfg in settings.items()}

    def get(self, name: str) -> BaseExtractor | None:
        return self._extractors.get(name)
