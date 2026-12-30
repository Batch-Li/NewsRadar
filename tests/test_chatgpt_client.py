"""Check the provider through actual SDK parsing with a purely in-memory HTTP stream."""

import asyncio
import json
from collections import deque
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from pydantic import ValidationError

from src.ai import chatgpt, tokens
from src.ai.analyzer import ContentAnalyzer
from src.ai.chatgpt_auth import ChatGPTAuth
from src.ai.client import ChainedAIClient, create_ai_client
from src.ai.enricher import ContentEnricher
from src.ai.errors import AIProviderUnavailableError
from src.ai.summarizer import DailySummarizer
from src.models import AIConfig, ContentItem
from src.processing.profiles import LoadedProfile, ProfileDefinition, ProfileRegistry


PARTIAL = {"type": "response.output_text.delta", "delta": '{"score": 9}'}
EXHAUSTED = {"code": "subscription_sharing_usage_limit_exceeded", "message": "private server details"}


def completed(text):
    message = {
        "type": "message",
        "role": "assistant",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }
    return {
        "type": "response.completed",
        "response": {
            "status": "completed",
            "output": [message],
            "usage": {"input_tokens": 25, "output_tokens": 7, "total_tokens": 32},
        },
    }


class ServerEvents(httpx.AsyncByteStream):
    def __init__(self, *events):
        self.events = events
        self.closed = False

    async def __aiter__(self):
        for event in self.events:
            if isinstance(event, Exception):
                raise event
            yield f"data: {json.dumps(event)}\n\n".encode()

    async def aclose(self):
        self.closed = True


@pytest.fixture
def config():
    return AIConfig(provider="openai-chatgpt", model="coastal", chatgpt_account="account-a")


@pytest.fixture
def transport(monkeypatch, tmp_path):
    monkeypatch.setenv("NEWSRADAR_CHATGPT_AUTH_DIR", str(tmp_path / "offline"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    requests = []
    replies = deque()

    async def send(client, request, **kwargs):
        requests.append(request)
        if not replies:
            pytest.fail("unexpected inference attempt")
        payload = replies.popleft()
        if isinstance(payload, int):
            error = {"code": "fixture_error", "message": "private server details"}
            return httpx.Response(payload, request=request, json={"error": error})
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, request=request, stream=payload,
        )

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    tokens.reset_usage()
    yield requests, replies
    tokens.reset_usage()


@pytest.fixture
def auth():
    connection = Mock(spec=ChatGPTAuth)
    connection.status.return_value = {"client_id": "account-a", "connected": True, "plan_usage": True}
    connection.access_token.return_value = "unit-session"
    return connection


@pytest.fixture
def client(config, auth, transport):
    return chatgpt.ChatGPTClient(config, auth=auth)


def test_wire_format_terminal_text_and_metering(client, auth, transport):
    requests, replies = transport
    stream = ServerEvents(PARTIAL, completed("final answer"))
    replies.append(stream)
    result = asyncio.run(client.complete("read closely", "story", temperature=0.1, max_tokens=80))
    assert result == "final answer"
    assert stream.closed
    auth.access_token.assert_called_once_with("account-a")
    request, = requests
    assert request.method == "POST" and str(request.url) == "https://api.openai.com/v1/responses"
    assert request.headers["authorization"] == "Bearer unit-session"
    assert json.loads(request.content) == {
        "stream": True, "store": False, "model": "coastal", "instructions": "read closely",
        "input": [{"role": "user", "content": "story"}],
    }
    usage = tokens.get_usage_snapshot()
    assert (usage.total_input_tokens, usage.total_output_tokens) == (25, 7)


@pytest.mark.parametrize("tail", [
    [],
    [{"type": "response.failed", "response": {"error": {"code": "server_error"}}}],
    [{"type": "response.incomplete", "response": {"status": "incomplete"}}],
    [{"type": "response.completed", "response": {"status": "completed", "output": []}}],
    [completed("")],
    [httpx.ReadError("socket interrupted")],
])
def test_valid_json_from_a_delta_cannot_mask_a_bad_ending(client, transport, tail):
    requests, replies = transport
    stream = ServerEvents(PARTIAL, *tail)
    replies.append(stream)
    with pytest.raises(RuntimeError):
        asyncio.run(client.complete("score", "story"))
    assert len(requests) == 1 and stream.closed


@pytest.mark.parametrize("failure", [
    400, 401, 403,
    ServerEvents(PARTIAL, {"type": "error", **EXHAUSTED}),
    ServerEvents(PARTIAL, {"type": "response.failed", "response": {"error": EXHAUSTED}}),
])
def test_account_or_quota_failure_is_terminal_and_sanitized(client, transport, failure):
    requests, replies = transport
    replies.append(failure)
    for _ in range(2):
        with pytest.raises(AIProviderUnavailableError) as stopped:
            asyncio.run(client.complete("read", "story"))
        assert "private server details" not in str(stopped.value)
        assert "unit-session" not in str(stopped.value)
    assert len(requests) == 1


def test_transient_service_error_does_not_disable_next_attempt(client, transport):
    requests, replies = transport
    replies.extend([503, ServerEvents(completed("recovered"))])
    with pytest.raises(RuntimeError) as failure:
        asyncio.run(client.complete("read", "story"))
    assert not isinstance(failure.value, AIProviderUnavailableError)
    assert asyncio.run(client.complete("read", "story")) == "recovered"
    assert len(requests) == 2


def test_chain_transfers_selected_catalog_entry_and_account(config, transport, monkeypatch):
    factory = Mock(return_value=Mock(complete=AsyncMock(return_value="ok")))
    monkeypatch.setattr(chatgpt, "ChatGPTClient", factory)
    config.provider_chain = "openai-chatgpt,ollama"
    chain = create_ai_client(config)
    assert asyncio.run(chain.complete("read", "story")) == "ok"
    selected = factory.call_args.args[0]
    assert (selected.model, selected.chatgpt_account, selected.api_key_env) == ("coastal", "account-a", "")
    assert not selected.provider_chain


def test_plan_failure_never_redirects_a_request_to_a_key_billed_model(config, client, transport):
    _, replies = transport
    replies.append(ServerEvents({"type": "error", **EXHAUSTED}))
    alternative = AIConfig(provider="openai", api_key_env="TEST_ONLY", model="fallback")
    fallback = Mock(complete=AsyncMock(return_value="unexpected"))
    chain = ChainedAIClient([config, alternative], clients=[client, fallback])
    with pytest.raises(AIProviderUnavailableError):
        asyncio.run(chain.complete("read", "story"))
    fallback.complete.assert_not_awaited()


@pytest.mark.parametrize("settings", [
    {"api_key_env": "UNUSED_KEY"},
    {"base_url": "https://mirror.example/v1"},
    {"extra_body": {"store": True}},
    {"provider": "openai", "api_key_env": "TEST_ONLY", "provider_chain": "openai-chatgpt,ollama"},
])
def test_incompatible_settings_fail_before_building_client(settings):
    with pytest.raises(ValidationError):
        AIConfig.model_validate({"provider": "openai-chatgpt", "model": "coastal", **settings})


@pytest.fixture
def profiles():
    definition = ProfileDefinition(
        id="coast", name="Coast", match="match.md", analysis="score.md",
        enrichment={"prompt": "news.md", "blocks": [{"id": "brief", "primary": True}]},
    )
    profile = LoadedProfile(
        definition=definition, match_prompt="Ocean reports",
        analysis_prompt="Assess coastal relevance.", enrichment_prompt="Explain the event.",
    )
    return ProfileRegistry({"coast": profile}, default_profile="coast")


def report(index):
    return ContentItem(
        id=f"item-{index}", source_type="rss", title="New tide gauge",
        url=f"https://coast.example/{index}", published_at="2026-04-12T00:00:00Z",
    )


def test_plan_exhaustion_stops_batch_before_more_inference(client, profiles, transport):
    requests, replies = transport
    replies.append(ServerEvents({"type": "error", **EXHAUSTED}))
    analyzer = ContentAnalyzer(client, profiles, concurrency=1)
    with pytest.raises(AIProviderUnavailableError):
        asyncio.run(analyzer.analyze_batch([report(1), report(2), report(3)]))
    assert len(requests) == 1


def test_completed_responses_reach_classification_scoring_and_publication(client, profiles, transport):
    requests, replies = transport
    decisions = [
        {"profile": "coast", "confidence": 0.93, "reason": "Tide measurements"},
        {"score": 8.0, "reason": "Reliable data", "summary": "A new instrument", "tags": ["weather"]},
        {"title": "New gauge", "blocks": [
            {"type": "section", "id": "brief", "title": "Installation", "content": "Measurements have begun."},
        ]},
    ]
    replies.extend(ServerEvents(completed(json.dumps(answer))) for answer in decisions)

    async def pipeline():
        items = await ContentAnalyzer(client, profiles).analyze_batch([report(1)])
        result = await ContentEnricher(client, profiles, ["en"]).enrich_batch(items)
        assert result.succeeded_ids == ["item-1"]
        assert items[0].processing.classification.profile == "coast"
        assert items[0].processing.analysis.score == 8.0
        return await DailySummarizer().generate_summary(items, "2026-04-12", 1)

    summary = asyncio.run(pipeline())
    assert "Measurements have begun" in summary
    assert len(requests) == 3
