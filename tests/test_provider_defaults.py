"""Recommendations must be usable as complete connection settings."""

import pytest

from src.models import AI_PROVIDER_DEFAULTS, AIConfig, AIProvider


@pytest.mark.parametrize(
    ("provider", "model", "key"),
    [
        ("openai", "gpt-5.6-sol", "OPENAI_API_KEY"),
        ("gemini", "gemini-3.6-flash", "GOOGLE_API_KEY"),
        ("minimax", "MiniMax-M3.1-Flash", "MINIMAX_API_KEY"),
        ("atlascloud", "deepseek-ai/deepseek-v4-flash", "ATLASCLOUD_API_KEY"),
        ("litellm", "openai/gpt-4.1-mini", "LITELLM_API_KEY"),
        ("deepseek", "deepseek-chat", "DEEPSEEK_API_KEY"),
    ],
)
def test_model_and_key_recommendations(provider, model, key):
    choice = AIProvider(provider)
    config = AIConfig(provider=choice, **AI_PROVIDER_DEFAULTS[choice])
    assert config.model == model
    assert config.api_key_env == key


def test_all_provider_choices_have_defaults():
    assert set(AIProvider) == set(AI_PROVIDER_DEFAULTS)
