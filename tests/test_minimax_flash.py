"""Trace the model selected in setup through serialization and SDK routing."""

import asyncio
import json
from unittest.mock import patch

import httpx
import pytest

from src.ai.client import create_ai_client
from src.models import AIConfig
from src.setup import wizard


FLASH = "MiniMax-M3.1-Flash"


@pytest.fixture
def outbound(monkeypatch):
    requests = []

    async def observe(_client, request, **kwargs):
        requests.append((request.url.host, json.loads(request.content)))
        choices = [] if request.url.host == "primary.invalid" else [
            {"finish_reason": "stop", "message": {"content": "done"}},
        ]
        return httpx.Response(200, request=request, json={"choices": choices})

    monkeypatch.setattr(httpx.AsyncClient, "send", observe)
    monkeypatch.setenv("MINIMAX_API_KEY", "synthetic")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    return requests


@pytest.mark.parametrize("selection", [None, "MiniMax-M3", "private-preview"])
def test_model_from_setup_survives_config_round_trip(outbound, selection):
    def choose(prompt, *, default, **kwargs):
        if "minimax" in kwargs.get("choices", ()):
            return "minimax"
        if "model" in prompt.lower() and selection:
            return selection
        return default

    with (
        patch.object(wizard.Prompt, "ask", side_effect=choose),
        patch.object(wizard.Confirm, "ask", return_value=False),
        patch.object(wizard, "console"),
    ):
        selected = wizard.configure_ai()
    saved = AIConfig.model_validate_json(selected.model_dump_json())
    assert saved.model == (selection or FLASH)
    assert asyncio.run(create_ai_client(saved).complete("digest", "events")) == "done"
    (host, data), = outbound
    assert host == "api.minimax.io" and data["model"] == saved.model
    assert {"thinking", "reasoning_effort", "tools"}.isdisjoint(data)


def test_multimodal_user_input_reaches_the_model_intact(outbound):
    parts = [
        {"type": "text", "text": "Describe this graph"},
        {"type": "image_url", "image_url": {"url": "https://assets.invalid/chart.png"}},
    ]
    cfg = AIConfig(provider="minimax", model=FLASH, api_key_env="MINIMAX_API_KEY")
    assert asyncio.run(create_ai_client(cfg).complete("analysis", parts)) == "done"
    assert outbound[0][1]["messages"][-1] == {"role": "user", "content": parts}


def test_flash_default_is_only_used_for_fallback(outbound):
    primary = AIConfig(
        provider="openai", model="custom-primary", api_key_env="OPENAI_API_KEY",
        base_url="https://primary.invalid/v1", provider_chain="openai,minimax",
    )
    before = primary.model_dump()
    assert asyncio.run(create_ai_client(primary).complete("rules", "question")) == "done"
    assert [host for host, _ in outbound] == ["primary.invalid", "api.minimax.io"]
    assert outbound[-1][1]["model"] == FLASH
    assert outbound[0][1]["messages"] == outbound[-1][1]["messages"]
    assert primary.model_dump() == before


def test_existing_minimax_primary_keeps_its_model(outbound):
    cfg = AIConfig(
        provider="minimax", model="saved-deployment", api_key_env="MINIMAX_API_KEY",
        provider_chain="minimax,openai",
    )
    assert asyncio.run(create_ai_client(cfg).complete("rules", "question")) == "done"
    assert [body["model"] for _, body in outbound] == ["saved-deployment"]
