"""Model selection, retry boundaries and propagation of shared pipeline settings."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import aiohttp
import anthropic
import httpx
import openai
import pytest
from pydantic import ValidationError

from src import orchestrator
from src.ai import client
from src.ai.enricher import EnrichmentBatchResult
from src.models import AI_PROVIDER_DEFAULTS, AIConfig, AIModelList, AIProvider, Config


PRIMARY = {"provider": "openai", "model": "north", "api_key_env": "UNIT_NORTH"}
SECONDARY = {"provider": "openai", "model": "south", "api_key_env": "UNIT_SOUTH"}
SHARED = dict(
    languages=["zh", "en"], temperature=0.17, max_tokens=720,
    analysis_concurrency=3, enrichment_concurrency=5, throttle_sec=0.25,
)


def test_explicit_repeated_provider_keeps_independent_connections():
    first = dict(PRIMARY, base_url="https://north.invalid", extra_body={"region": "north"})
    models = AIModelList(models=[first, SECONDARY], **SHARED)
    chain = client.create_ai_client(models)
    assert isinstance(chain, client.ChainedAIClient)
    north, south = chain.configs
    assert [north.model, south.model] == ["north", "south"]
    assert north.base_url == first["base_url"] and north.extra_body == first["extra_body"]
    assert south.base_url is None and south.extra_body is None
    assert [north.api_key_env, south.api_key_env] == ["UNIT_NORTH", "UNIT_SOUTH"]
    for config in chain.configs:
        assert config.model_dump(include=set(SHARED)) == SHARED


@pytest.mark.parametrize("override", [
    {"models": []}, {"provider": "openai"}, {"model": "ambiguous"},
    {"provider_chain": "deepseek"}, {"api_key_env": "AMBIGUOUS"},
    {"models": [dict(PRIMARY, analysis_concurrency=3)]},
])
def test_reject_mixed_or_incomplete_model_lists(override):
    with pytest.raises(ValidationError):
        Config(ai={"models": [PRIMARY], **override}, sources={})


def test_csv_chain_uses_connection_defaults_without_inheriting_primary_url():
    cfg = AIConfig(**PRIMARY, provider_chain=" openai, azure , deepseek", base_url="https://north.invalid")
    first, azure, last = client.create_ai_client(cfg).configs
    assert [first.provider, azure.provider, last.provider] == ["openai", "azure", "deepseek"]
    assert first.base_url == cfg.base_url
    assert azure.azure_endpoint_env == "AZURE_OPENAI_ENDPOINT"
    assert azure.api_version == "2024-10-21"
    for fallback in (azure, last):
        defaults = AI_PROVIDER_DEFAULTS[fallback.provider]
        assert (fallback.base_url, fallback.model) == (defaults["base_url"], defaults["model"])
        assert fallback.api_key_env == defaults["api_key_env"]
        assert fallback.provider_chain is None


def test_azure_custom_connection_is_scoped_to_azure():
    cfg = AIConfig(
        provider="azure", model="east", api_key_env="UNIT_AZURE", azure_endpoint_env="UNIT_ENDPOINT",
        api_version="2025-01-01", provider_chain="azure,gemini", **SHARED,
    )
    azure, gemini = client.create_ai_client(cfg).configs
    assert azure.azure_endpoint_env == "UNIT_ENDPOINT" and azure.api_version == cfg.api_version
    assert gemini.azure_endpoint_env is None and gemini.api_version is None
    assert azure.model_dump(include=set(SHARED)) == gemini.model_dump(include=set(SHARED)) == SHARED


def test_unknown_chain_entry_reports_the_bad_name():
    with pytest.raises(ValueError, match="unknown-provider"):
        client.create_ai_client(AIConfig(**PRIMARY, provider_chain="openai,unknown-provider"))


def provider(*outcomes):
    return SimpleNamespace(complete=AsyncMock(side_effect=outcomes))


def build_chain(*clients):
    configs = [AIConfig(**PRIMARY), AIConfig(**SECONDARY)]
    return client.ChainedAIClient(configs, clients=list(clients))


def complete(chain):
    return asyncio.run(chain.complete("system", "story", temperature=0, max_tokens=123))


def test_lazy_initialization_reuses_clients_but_restarts_at_first_provider():
    first, second = provider("one", " \n", "three"), provider("two")
    factory = Mock(side_effect=[first, second])
    configs = [AIConfig(**PRIMARY), AIConfig(**SECONDARY)]
    chain = client.ChainedAIClient(configs, client_factory=factory)
    factory.assert_not_called()
    assert complete(chain) == "one" and factory.call_count == 1
    assert complete(chain) == "two"
    assert complete(chain) == "three"
    assert [entry.args[0] for entry in factory.call_args_list] == configs
    assert first.complete.await_count == 3
    second.complete.assert_awaited_once_with("system", "story", 0, 123)


def test_empty_sdk_choices_advance_to_the_second_model(monkeypatch):
    monkeypatch.setenv("UNIT_NORTH", "synthetic")
    monkeypatch.setenv("UNIT_SOUTH", "synthetic")
    with patch.object(client, "AsyncOpenAI") as sdk:
        choice = SimpleNamespace(message=SimpleNamespace(content="recovered"), finish_reason="stop")
        request = AsyncMock(side_effect=[
            SimpleNamespace(choices=[], usage=None), SimpleNamespace(choices=[choice], usage=None),
        ])
        sdk.return_value.chat.completions.create = request
        assert complete(client.create_ai_client(AIModelList(models=[PRIMARY, SECONDARY]))) == "recovered"
        assert [entry.kwargs["model"] for entry in request.await_args_list] == ["north", "south"]


def sdk_error(library, code):
    req = httpx.Request("POST", "https://test.invalid")
    return library.APIStatusError("provider failure", response=httpx.Response(code, request=req), body=None)


@pytest.mark.parametrize("library", [openai, anthropic])
@pytest.mark.parametrize("code", [401, 402, 403, 429, 500, 503])
def test_provider_billing_auth_limits_or_server_failures_allow_fallback(library, code):
    first = provider(sdk_error(library, code))
    assert complete(build_chain(first, provider("fallback"))) == "fallback"


@pytest.mark.parametrize("error", [
    httpx.ReadTimeout("slow host"),
    httpx.ConnectError("no connection"),
    aiohttp.ClientConnectionError("broken pipe"),
    openai.APIConnectionError(request=httpx.Request("POST", "https://offline.invalid")),
    anthropic.APIConnectionError(request=httpx.Request("POST", "https://offline.invalid")),
    RuntimeError("Service Unavailable"),
    RuntimeError("rate limit exceeded"),
])
def test_connection_and_availability_errors_retry_the_same_request(error):
    primary, backup = provider(error), provider("ok")
    assert complete(build_chain(primary, backup)) == "ok"
    assert primary.complete.await_args == backup.complete.await_args


@pytest.mark.parametrize("error", [
    sdk_error(openai, 400), sdk_error(openai, 404), sdk_error(anthropic, 422),
    TypeError("bad conversion"), RuntimeError("invalid input"),
])
def test_bad_requests_and_programming_errors_stop_immediately(error):
    backup = provider("unused")
    with pytest.raises(type(error)) as caught:
        complete(build_chain(provider(error), backup))
    assert caught.value is error
    backup.complete.assert_not_awaited()


def test_exhaustion_preserves_the_last_failure():
    first = provider(" ")
    second = provider(RuntimeError("503 maintenance window"))
    with pytest.raises(RuntimeError, match="maintenance window"):
        complete(build_chain(first, second))
    assert first.complete.await_count == second.complete.await_count == 1


@pytest.mark.parametrize("answer", [None, "news"])
def test_gemini_honors_the_proxy_and_has_a_finite_deadline(monkeypatch, answer):
    monkeypatch.setenv("UNIT_GEMINI", "offline")
    cfg = AIConfig(
        provider=AIProvider.GEMINI, model="flash", api_key_env="UNIT_GEMINI",
        base_url="https://relay.invalid",
    )
    generate = AsyncMock(return_value=SimpleNamespace(text=answer, usage_metadata=None, candidates=[]))
    with patch.object(client.genai, "Client") as constructor:
        constructor.return_value.aio.models.generate_content = generate
        assert complete(client.create_ai_client(cfg)) == (answer or "")
        assert constructor.call_args.kwargs["http_options"].base_url == cfg.base_url
        assert generate.await_args.kwargs["contents"] == "story"
        assert generate.await_args.kwargs["config"].max_output_tokens == 123
        assert 0 < client._GEMINI_TIMEOUT_SECONDS <= 600
        monkeypatch.setattr(client, "_GEMINI_TIMEOUT_SECONDS", 0.01)

        async def slow_reply(**kwargs):
            await asyncio.sleep(0.5)

        generate.side_effect = slow_reply
        with pytest.raises(httpx.ReadTimeout):
            complete(client.create_ai_client(cfg))


def test_orchestrator_forwards_concurrency_and_throttle_to_the_correct_stage():
    ai = AIConfig(**PRIMARY, **SHARED, provider_chain="openai,gemini")
    pipeline = orchestrator.NewsRadarOrchestrator(
        Config(ai=ai, sources={}), MagicMock(), console=MagicMock(), profiles=MagicMock(),
    )
    with (
        patch.object(orchestrator, "ContentAnalyzer") as analyze,
        patch.object(orchestrator, "ContentEnricher") as enrich,
    ):
        enrich.return_value.enrich_batch = AsyncMock(
            return_value=EnrichmentBatchResult(succeeded_ids=["A"], failures={})
        )
        assert pipeline.analyzer is analyze.return_value
        asyncio.run(pipeline.enrich_items([MagicMock()]))
    assert isinstance(pipeline.ai_client, client.ChainedAIClient)
    assert analyze.call_args.args[0] is enrich.call_args.args[0] is pipeline.ai_client
    assert analyze.call_args.kwargs["concurrency"] == 3
    assert analyze.call_args.kwargs["throttle_sec"] == 0.25
    assert enrich.call_args.kwargs["concurrency"] == 5
