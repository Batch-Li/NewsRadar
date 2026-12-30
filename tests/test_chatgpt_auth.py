"""Offline OAuth round trips. Both sides of the callback run entirely in memory."""

import asyncio
import base64
import hashlib
import io
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key

from src.ai import chatgpt_auth as oauth
from src.ai.errors import AIProviderUnavailableError
from src.mcp.service import NewsRadarPipelineService, PipelineContext
from src.models import Config
from src.setup import chatgpt as account_cli


def fields(encoded):
    return {name: items[0] for name, items in parse_qs(encoded).items()}


@pytest.fixture(scope="module")
def signer():
    return generate_private_key(public_exponent=65537, key_size=2048)


class LocalIssuer:
    """Issue short-lived fixture identities and record token exchanges."""

    def __init__(self, key):
        self.key = key
        self.account = "reader-west"
        self.changes = {}
        self.authorization = []
        self.exchanges = []
        self.revocations = []
        self.failure = None
        self.scope = oauth.SCOPES
        self.decline = False
        self.ttl = 3600

    def listen(self, address, handler, *args, **kwargs):
        assert address[0] == "127.0.0.1"
        self.handler = handler
        server = Mock(server_address=("127.0.0.1", 31001), server_port=31001)
        server.__enter__ = Mock(return_value=server)
        server.__exit__ = Mock(return_value=False)
        return server

    def browser(self, destination):
        request = fields(urlsplit(destination).query)
        self.authorization.append(request)
        callback = urlsplit(request["redirect_uri"])
        assert callback.hostname == "127.0.0.1"
        result = {"state": request["state"], "client_id": self.account}
        if self.decline:
            result["error"] = "access_denied"
        else:
            result["code"] = "fixture-approval"
        line = f"GET {callback.path}?{urlencode(result)} HTTP/1.1"
        socket = Mock()
        socket.makefile.return_value = io.BytesIO(
            f"{line}\r\nHost: {callback.netloc}\r\nConnection: close\r\n\r\n".encode()
        )
        self.handler(socket, ("127.0.0.1", 10101), self)
        return True

    def identity(self):
        now = int(time.time())
        claims = {
            "aud": self.account, "sub": f"subject-{self.account}", "iss": oauth.ISSUER,
            "email": "news@example.invalid", "iat": now, "exp": now + 300,
            "nonce": self.authorization[-1]["nonce"],
        }
        return jwt.encode({**claims, **self.changes}, self.key, algorithm="RS256", headers={"kid": "demo"})

    def respond(self, request):
        if str(request.url) == oauth.DISCOVERY_URL:
            return httpx.Response(200, json={
                "issuer": oauth.ISSUER, "jwks_uri": oauth.ISSUER + "/keys",
                "revocation_endpoint": oauth.ISSUER + "/revocations",
            })
        if request.url.path == "/keys":
            key = jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
            return httpx.Response(200, json={"keys": [{**key, "kid": "demo", "alg": "RS256", "use": "sig"}]})
        if request.url.path == "/revocations":
            self.revocations.append(fields(request.content.decode()))
            return httpx.Response(200, json={})
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"models": [
                {"slug": "west", "display_name": "West", "visibility": "list"},
                {"slug": "draft", "display_name": "Draft", "visibility": "hide"},
                {"slug": "east", "display_name": "East", "visibility": "list"},
            ]})
        assert request.method == "POST" and str(request.url) == oauth.TOKEN_URL
        form = fields(request.content.decode())
        self.exchanges.append(form)
        if self.failure:
            status, error = self.failure
            return httpx.Response(status, json={"error": error, "error_description": "private-fixture-data"})
        ordinal = len(self.exchanges)
        data = {
            "access_token": f"unit-access-{ordinal}", "refresh_token": f"unit-refresh-{ordinal}",
            "token_type": "Bearer", "expires_in": self.ttl, "scope": self.scope,
        }
        if form["grant_type"] == "authorization_code":
            data["id_token"] = self.identity()
        return httpx.Response(200, json=data)


@pytest.fixture
def issuer(monkeypatch, tmp_path, signer):
    provider = LocalIssuer(signer)
    monkeypatch.setenv("NEWSRADAR_CHATGPT_AUTH_DIR", str(tmp_path / "session"))
    monkeypatch.setattr(oauth, "ThreadingHTTPServer", provider.listen)
    return provider


@pytest.fixture
def session(issuer):
    with httpx.Client(transport=httpx.MockTransport(issuer.respond)) as http:
        issuer.http = http
        yield oauth.ChatGPTAuth(http_client=http)


def connect(session, issuer, **kwargs):
    return session.sign_in(
        open_browser=issuer.browser, show_url=lambda _: None, timeout=1, **kwargs
    )


def saved():
    return json.loads((oauth.auth_directory() / "credentials.json").read_text(encoding="utf-8"))


def test_reconnect_preserves_host_but_uses_fresh_proof_and_nonce(session, issuer):
    first = connect(session, issuer)
    second = connect(session, issuer, account=issuer.account)
    assert first["connected"] and second["plan_usage"]
    initial, renewed = issuer.authorization
    assert renewed["client_id"] == issuer.account
    assert renewed["ext_agent_host_id"] == initial["ext_agent_host_id"]
    for name in ("state", "nonce", "code_challenge"):
        assert initial[name] and initial[name] != renewed[name]
    for authorization, exchange in zip(issuer.authorization, issuer.exchanges, strict=True):
        assert authorization["code_challenge_method"] == "S256"
        assert oauth.PLAN_SCOPE in authorization["scope"].split()
        assert authorization["resource"] == exchange["resource"] == oauth.RESOURCE
        assert exchange["redirect_uri"] == authorization["redirect_uri"]
        digest = hashlib.sha256(exchange["code_verifier"].encode("ascii")).digest()
        assert authorization["code_challenge"] == base64.urlsafe_b64encode(digest).decode().rstrip("=")
    if os.name == "posix":
        for name in ("host.json", "credentials.json"):
            assert (oauth.auth_directory() / name).stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("change", [
    {"iss": "https://unexpected.invalid"}, {"exp": 1}, {"aud": "another-client"}, {"nonce": "stale"},
])
def test_untrusted_identity_never_grants_a_session(session, issuer, change):
    issuer.changes.update(change)
    with pytest.raises(RuntimeError):
        connect(session, issuer)
    assert not session.status()["connected"]
    assert not saved()["active"]


def test_unrelated_signing_key_cannot_supply_identity(session, issuer, monkeypatch):
    other = generate_private_key(public_exponent=65537, key_size=2048)
    original = issuer.identity

    def wrong_signature():
        with monkeypatch.context() as scoped:
            scoped.setattr(issuer, "key", other)
            return original()

    monkeypatch.setattr(issuer, "identity", wrong_signature)
    with pytest.raises(RuntimeError):
        connect(session, issuer)
    assert not session.status()["connected"]


@pytest.mark.parametrize("reason", ["different_subject", "declined", "changed_client_id"])
def test_failed_reauthorization_cannot_replace_saved_account(session, issuer, reason):
    connect(session, issuer)
    previous = saved()
    account = issuer.account
    if reason == "different_subject":
        issuer.changes["sub"] = "someone-else"
    elif reason == "declined":
        issuer.decline = True
    else:
        issuer.account = "reader-east"
    with pytest.raises(RuntimeError):
        connect(session, issuer, account=account)
    assert saved() == previous
    if reason != "different_subject":
        assert len(issuer.exchanges) == 1


def test_failed_exchange_leaves_a_reusable_registration(session, issuer):
    issuer.failure = 503, "temporarily_unavailable"
    with pytest.raises(RuntimeError) as error:
        connect(session, issuer)
    assert "private-fixture-data" not in str(error.value)
    assert not session.status(issuer.account)["connected"]
    issuer.failure = None
    assert connect(session, issuer, account=issuer.account)["connected"]
    assert issuer.authorization[-1]["client_id"] == issuer.account


def test_identity_only_scope_does_not_enable_plan_requests(session, issuer):
    issuer.scope = "openid profile email"
    details = connect(session, issuer)
    assert details["connected"] and not details["plan_usage"]
    with pytest.raises(AIProviderUnavailableError):
        session.access_token()
    assert len(issuer.exchanges) == 1


def test_parallel_readers_rotate_expiring_credential_once(session, issuer):
    issuer.ttl = 1
    connect(session, issuer)
    issuer.ttl = 3600

    def get_token(_):
        return oauth.ChatGPTAuth(http_client=issuer.http).access_token()

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(get_token, range(3))) == ["unit-access-2"] * 3
    assert len(issuer.exchanges) == 2
    assert issuer.exchanges[1]["grant_type"] == "refresh_token"
    assert issuer.exchanges[1]["refresh_token"] == "unit-refresh-1"
    assert saved()["accounts"][issuer.account]["refresh_token"] == "unit-refresh-2"


@pytest.mark.parametrize("failure", [(503, "temporarily_unavailable"), (400, "invalid_grant")])
def test_refresh_only_disposes_of_revoked_credentials(session, issuer, failure):
    issuer.ttl = 1
    connect(session, issuer)
    previous = saved()
    issuer.failure = failure
    with pytest.raises(RuntimeError) as error:
        session.access_token()
    assert "private-fixture-data" not in str(error.value)
    if failure[0] == 503:
        assert saved() == previous
    else:
        record = saved()["accounts"][issuer.account]
        assert record["client_id"] == issuer.account
        assert record["subject"] == previous["accounts"][issuer.account]["subject"]
        assert {"access_token", "refresh_token", "id_token"}.isdisjoint(record)
        assert not session.status(issuer.account)["connected"]


def test_select_logout_and_models_are_scoped_to_registration(session, issuer):
    west = connect(session, issuer)["client_id"]
    issuer.account = "reader-east"
    east = connect(session, issuer, new_account=True)["client_id"]
    assert session.status()["client_id"] == east
    session.select(west)
    assert session.access_token() == "unit-access-1"
    assert session.access_token(east) == "unit-access-2"
    assert [item["slug"] for item in session.models()] == ["west", "east"]
    assert session.sign_out(west)
    assert issuer.revocations[0]["token"] == "unit-refresh-1"
    assert not session.status(west)["connected"]
    assert session.status(east)["connected"]
    assert {account["client_id"] for account in session.accounts()} == {west, east}


def test_migrated_registration_does_not_clone_the_host(session, issuer, tmp_path):
    connect(session, issuer)
    local = session.initialize()
    target_dir = tmp_path / "other-host"
    migrated = oauth.ChatGPTAuth(target_dir, http_client=issuer.http)
    destination = migrated.initialize()
    assert destination["ext_agent_host_id"] != local["ext_agent_host_id"]
    oauth._atomic_json(target_dir / "credentials.json", saved())
    assert migrated.initialize() == destination
    assert migrated.status()["client_id"] == issuer.account


@pytest.mark.parametrize("command", ["status", "accounts"])
def test_cli_displays_only_public_connection_details(session, issuer, monkeypatch, capsys, command):
    connect(session, issuer)
    monkeypatch.setattr(sys, "argv", ["newsradar-chatgpt", command])
    account_cli.main()
    output = capsys.readouterr()
    text = output.out + output.err
    assert issuer.account in text
    record = saved()["accounts"][issuer.account]
    assert all(record[key] not in text for key in ("access_token", "refresh_token", "id_token"))


def test_mcp_preflight_and_run_pin_the_same_public_registration(session, issuer, tmp_path, monkeypatch):
    first_id = connect(session, issuer)["client_id"]
    service = NewsRadarPipelineService(runs_root=tmp_path / "runs")
    config = Config(ai={"provider": "openai-chatgpt", "model": "west"}, sources={})
    context = PipelineContext(Path.cwd(), tmp_path / "config.json", config)
    monkeypatch.setattr(service, "_build_context", Mock(return_value=(context, ["hackernews"], [])))
    result = asyncio.run(service.validate_config())
    assert result["ai"]["auth"]["plan_usage"] is True
    assert not result["missing_env"]
    assert "unit-access" not in json.dumps(result)
    run = service.run_store.create_run()
    next_stage = config.model_copy(deep=True)
    service._bind_chatgpt_account(config, run)
    issuer.account = "reader-east"
    connect(session, issuer, new_account=True)
    service._bind_chatgpt_account(next_stage, run)
    assert next_stage.ai.chatgpt_account == first_id
    assert service.run_store.load_meta(run)["chatgpt_account"] == first_id
