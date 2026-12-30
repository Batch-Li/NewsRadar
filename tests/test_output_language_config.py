import pytest
from pydantic import ValidationError

from src.models import AIConfig, AIModelList, Config


@pytest.fixture(params=["single", "catalog"])
def configure(request):
    model = {"provider": "ollama", "model": "test", "api_key_env": ""}
    options = model if request.param == "single" else {"models": [model]}
    return lambda codes: Config(ai={**options, "languages": codes}, sources={}).ai


@pytest.mark.parametrize("codes", [["fr", "FR"], ["pt-BR", "en", "pt-br"], ["zh", "zh"]])
def test_duplicate_destinations_are_case_insensitive(configure, codes):
    with pytest.raises(ValidationError, match="unique"):
        configure(codes)


@pytest.mark.parametrize("codes", [[], ["zh-Hant", "pt-BR", "en"]])
def test_language_preference_reaches_each_client_in_order(configure, codes):
    ai = configure(codes)
    clients = ai.client_configs() if isinstance(ai, AIModelList) else [ai]
    assert ai.languages == codes
    assert clients and all(isinstance(c, AIConfig) and c.languages == codes for c in clients)


@pytest.mark.parametrize("invalid", ["../fr", "", " en ", "fr/de", "2026"])
def test_non_language_identifiers_are_rejected(configure, invalid):
    with pytest.raises(ValidationError):
        configure([invalid])
