import httpx
import pytest

from src.extractors import ExtractorRegistry
from src.models import FirecrawlExtractorConfig, OutcrawlExtractorConfig, SpecStreamExtractorConfig


@pytest.fixture(params=[FirecrawlExtractorConfig, SpecStreamExtractorConfig, OutcrawlExtractorConfig])
def remote_reader(request):
    cfg = request.param(api_key_env="NEWSRADAR_OFFLINE_KEY")
    return ExtractorRegistry({"test": cfg}).get("test")


def test_unconfigured_reader_does_not_contact_service(monkeypatch, run_offline, remote_reader):
    monkeypatch.delenv("NEWSRADAR_OFFLINE_KEY", raising=False)

    def unexpected(request):
        pytest.fail("Extractor attempted an anonymous API request")

    assert run_offline(unexpected, lambda c: remote_reader.extract("https://paper.test/a", c)) is None


@pytest.mark.parametrize("outcome", ["timeout", "http_error", "invalid_json", "invalid_schema"])
def test_remote_failure_is_local_and_does_not_change_client(
    outcome, monkeypatch, run_offline, remote_reader,
):
    monkeypatch.setenv("NEWSRADAR_OFFLINE_KEY", "offline")
    received = []

    def fail(request):
        received.append(request)
        if outcome == "timeout":
            raise httpx.ReadTimeout("busy", request=request)
        if outcome == "http_error":
            return httpx.Response(503, text="maintenance")
        if outcome == "invalid_schema":
            return httpx.Response(200, json=["unexpected"])
        return httpx.Response(200, text="not json")

    async def attempt(client):
        assert await remote_reader.extract("https://paper.test/a", client) is None
        assert client.timeout.read == 0.8
        assert "authorization" not in client.headers

    run_offline(fail, attempt, timeout=0.8)
    assert len(received) == 1
