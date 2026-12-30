import pytest

from src.extractors import (
    ExtractorRegistry,
    FirecrawlExtractor,
    OutcrawlExtractor,
    SpecStreamExtractor,
    TrafilaturaExtractor,
)
from src.models import (
    FirecrawlExtractorConfig,
    OutcrawlExtractorConfig,
    SpecStreamExtractorConfig,
    TrafilaturaExtractorConfig,
)


@pytest.mark.parametrize(("name", "config", "implementation"), [
    ("trafilatura", TrafilaturaExtractorConfig(favor_recall=True), TrafilaturaExtractor),
    ("specstream", SpecStreamExtractorConfig(api_key_env="READER_TEST"), SpecStreamExtractor),
    ("outcrawl", OutcrawlExtractorConfig(only_main_content=False), OutcrawlExtractor),
    ("firecrawl", FirecrawlExtractorConfig(only_main_content=False), FirecrawlExtractor),
])
def test_alias_preserves_builtin_reader(name, config, implementation):
    registry = ExtractorRegistry({"observatory": config})
    assert isinstance(registry.get(name), implementation)
    assert isinstance(registry.get("observatory"), implementation)
    assert registry.get("unknown") is None


def test_rebinding_a_builtin_is_local_to_one_registry():
    local = ExtractorRegistry({"outcrawl": TrafilaturaExtractorConfig(favor_precision=True)})
    assert isinstance(local.get("outcrawl"), TrafilaturaExtractor)
    assert isinstance(ExtractorRegistry({}).get("outcrawl"), OutcrawlExtractor)
