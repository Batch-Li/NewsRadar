"""WeChat iLink protocol and session recovery without a live account."""

import asyncio
import base64
import json
import os
from io import StringIO
from stat import S_IMODE
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from pydantic import ValidationError
from rich.console import Console

from src.models import WeChatConfig
from src.services import wechat
from src.services.wechat import ILinkClient, ILinkError, WeChatNotifier, WeChatSession
from src.services.wechat import WeChatDeliveryStatus as Status
from src.storage.manager import StorageManager


def response(**data):
    return httpx.Response(200, json=data)


@pytest.fixture(autouse=True)
def gateway(monkeypatch):
    request = AsyncMock(return_value=response(ret=0))
    monkeypatch.setattr(wechat, "safe_request", request)
    return request


@pytest.fixture
def session():
    return WeChatSession(bot_token="fixture-bot", user_id="reader", context_token="thread-a")


@pytest.fixture
def path(tmp_path):
    return tmp_path / wechat.SESSION_FILE


@pytest.fixture
def output():
    return StringIO()


@pytest.fixture
def create(tmp_path, output):
    storage = StorageManager(str(tmp_path))

    def make(**overrides):
        config = WeChatConfig(**{"enabled": True, **overrides})
        return WeChatNotifier(config, storage, console=Console(file=output, width=250))

    return make


def outgoing(gateway):
    return [
        json.loads(request.kwargs["content"])["msg"]
        for request in gateway.await_args_list
        if request.args[2].endswith("/sendmessage")
    ]


def message(context="thread-b", sender="reader", kind=1):
    return {"from_user_id": sender, "message_type": kind, "context_token": context}


def test_opt_in_and_message_size_bounds():
    settings = WeChatConfig()
    assert settings.languages is None and not settings.enabled
    assert settings.chunk_size == 4000
    assert WeChatConfig(chunk_size=1).chunk_size == 1
    for invalid in [0, -1, 4001]:
        with pytest.raises(ValidationError):
            WeChatConfig(chunk_size=invalid)


def test_private_session_round_trip_across_schema_versions(session, path):
    assert WeChatSession.load(path) is None
    session.context_sends = 4
    session.save(path)
    if os.name == "posix":
        assert S_IMODE(path.stat().st_mode) == 0o600
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["obsolete_counter"] = 213
    path.write_text(json.dumps(payload), encoding="utf-8")
    restored = WeChatSession.load(path)
    assert restored == session and restored.ready
    assert restored.remaining_budget == 6
    restored.save(path)
    assert "obsolete_counter" not in json.loads(path.read_text(encoding="utf-8"))


def test_only_a_fresh_message_from_the_paired_reader_renews_context(session):
    session.context_sends = 8
    for ignored in [message(sender="other"), message(kind=2), message("")]:
        assert not session.update_from_message(ignored)
        assert session.remaining_budget == 2 and session.context_token == "thread-a"
    session.update_from_message(message("thread-a"))
    assert session.remaining_budget == 2
    assert session.update_from_message(message())
    assert session.context_token == "thread-b" and session.context_updated_at
    assert session.context_sends == 0 and session.remaining_budget == 10


def test_ilink_text_envelope_and_authentication(gateway):
    client = ILinkClient(bot_token="sample")
    asyncio.run(client.send_text("reader", "午报", context_token="thread-b"))
    request = gateway.await_args
    assert request.args[1:] == ("POST", wechat.ILINK_BASE_URL + "/ilink/bot/sendmessage")
    headers = request.kwargs["headers"]
    assert headers["iLink-App-Id"] == "bot" and headers["Content-Type"] == "application/json"
    assert headers["AuthorizationType"] == "ilink_bot_token"
    assert headers["Authorization"] == "Bearer sample"
    assert base64.b64decode(headers["X-WECHAT-UIN"], validate=True).isdigit()
    major, minor, patch = map(int, wechat.ILINK_CHANNEL_VERSION.split("."))
    assert int(headers["iLink-App-ClientVersion"]) == (major << 16 | minor << 8 | patch)
    wire = json.loads(request.kwargs["content"])
    assert wire["base_info"]["channel_version"] == wechat.ILINK_CHANNEL_VERSION
    assert wire["base_info"]["bot_agent"].startswith("NewsRadar/")
    envelope = wire["msg"]
    assert envelope["client_id"].startswith("newsradar:")
    assert (envelope["message_type"], envelope["message_state"]) == (2, 2)
    assert (envelope["to_user_id"], envelope["context_token"]) == ("reader", "thread-b")
    assert envelope["item_list"] == [{"type": 1, "text_item": {"text": "午报"}}]


def test_anonymous_qr_request_then_status_on_redirect_host(gateway):
    client = ILinkClient()
    asyncio.run(client.get_bot_qrcode(["sample"]))
    asyncio.run(client.get_qrcode_status("x?y=2", verify_code="A+B&?", base_url="https://scan.example.org"))
    start, poll = gateway.await_args_list
    assert start.args[1] == "POST" and start.args[2].endswith("/ilink/bot/get_bot_qrcode?bot_type=3")
    assert json.loads(start.kwargs["content"]) == {"local_token_list": ["sample"]}
    assert "Authorization" not in start.kwargs["headers"]
    url = urlsplit(poll.args[2])
    assert poll.args[1] == "GET" and url.hostname == "scan.example.org"
    assert url.path.endswith("/ilink/bot/get_qrcode_status")
    assert parse_qs(url.query) == {"qrcode": ["x?y=2"], "verify_code": ["A+B&?"]}


def test_inbox_long_poll_timeout_preserves_cursor(gateway):
    gateway.side_effect = httpx.ReadTimeout("no activity")
    result = asyncio.run(ILinkClient().get_updates("cursor-9"))
    assert result == {"get_updates_buf": "cursor-9", "msgs": []}
    request = gateway.await_args
    assert request.args[2].endswith("/ilink/bot/getupdates")
    assert json.loads(request.kwargs["content"])["get_updates_buf"] == "cursor-9"


@pytest.mark.parametrize("reply, hint", [
    (httpx.Response(502, text="gateway"), "502"),
    (httpx.Response(200, text="not-json"), "JSON"),
    (response(ret=-14), "-14"), (response(ret=-2), "-2"),
    (response(errcode=55, errmsg="denied"), "denied"),
])
def test_protocol_errors_expose_recovery_flags(gateway, reply, hint):
    gateway.return_value = reply
    with pytest.raises(ILinkError) as caught:
        asyncio.run(ILinkClient().get_updates())
    error = caught.value
    assert hint in str(error)
    assert error.session_timeout == (hint == "-14")
    assert error.budget_exhausted == (hint == "-2")


def test_handset_markdown_keeps_visible_links_and_readable_text():
    raw = (
        '<a id="item-2"></a>\n##### Topic\n![img](https://x.org/img)\n'
        '[Contents](#item-2) **重要** *数据* _分析_ *Notes* [site](https://x.org/)\n'
        '<details>\n<summary>Sources</summary>\n<ul><li>'
        '<a href="https://x.org/doc">File</a></li></ul>\n</details>'
    )
    rendered = wechat.format_markdown_for_wechat(raw)
    assert "Contents **重要** 数据 分析 *Notes* [site](https://x.org/)" in rendered
    assert "Topic" in rendered and "[File](https://x.org/doc)" in rendered
    for unwanted in ["img", "item-2", "<a ", "#####", "<details>"]:
        assert unwanted not in rendered


@pytest.mark.parametrize("raw, limit, pieces", [
    ("alpha\n\nbeta\n\ngamma", 11, ["alpha\n\nbeta", "gamma"]),
    ("a\nb\nc\nde", 3, ["a\nb", "c", "de"]),
    ("字母ABCDEF", 3, ["字母A", "BCD", "EF"]),
    ("", 10, []),
])
def test_chunk_boundaries(raw, limit, pieces):
    assert wechat.split_text_chunks(raw, limit) == pieces


@pytest.mark.parametrize("language, reminder", [("en", "Reply"), ("zh", "回复"), ("ru", "Ответьте")])
def test_localized_reminder_fits_and_does_not_drop_content(language, reminder):
    text = "w" * 198
    pieces = wechat.plan_chunks(text, 120, language, remaining=2)
    assert reminder in pieces[1]
    assert all(0 < len(piece) <= 120 for piece in pieces)
    assert "".join(chunk.split("\n\n>")[0] for chunk in pieces) == text
    assert wechat.plan_chunks("ABC", 1, language, remaining=1) == ["A", "B", "C"]


def test_chunks_count_across_language_and_notifier_restarts(session, path, create, gateway):
    session.save(path)
    for lang, text, chunks in [("zh", "甲乙丙丁", 2), ("en", "abc", 1)]:
        result = asyncio.run(create(chunk_size=3).send_daily_summary(text, lang))
        assert result.sent and result.chunks_sent == chunks
    saved = WeChatSession.load(path)
    assert saved.context_sends == 3 and saved.remaining_budget == 7
    sent = outgoing(gateway)
    assert [msg["item_list"][0]["text_item"]["text"] for msg in sent] == ["甲乙丙", "丁", "abc"]
    assert all(msg["context_token"] == session.context_token for msg in sent)


def test_incoming_message_binds_context_without_automatic_reply(session, path, create, gateway):
    session.context_token = ""
    session.save(path)
    gateway.side_effect = [
        response(msgs=[message(sender="other"), message()], get_updates_buf="next"),
        response(ret=0),
    ]
    result = asyncio.run(create().send_daily_summary("Edition", "en"))
    assert result.sent and result.chunks_sent == 1
    (sent,) = outgoing(gateway)
    assert sent["context_token"] == "thread-b"
    assert sent["item_list"][0]["text_item"]["text"] == "Edition"
    restored = WeChatSession.load(path)
    assert restored.get_updates_buf == "next" and restored.context_sends == 1


def test_server_refusal_stops_early_then_a_new_context_restores_delivery(session, path, create, gateway):
    session.save(path)
    gateway.side_effect = [
        response(msgs=[]), response(ret=0), response(ret=-2),
        response(msgs=[message()]), response(ret=0),
    ]
    first = asyncio.run(create(chunk_size=2).send_daily_summary("ABCDEF", "en"))
    assert first.status == Status.PLATFORM_FAILURE and first.chunks_sent == 1
    assert not first.sent and WeChatSession.load(path).remaining_budget == 0
    assert len(outgoing(gateway)) == 2
    next_run = asyncio.run(create().send_daily_summary("Another report", "en"))
    assert next_run.sent and outgoing(gateway)[-1]["context_token"] == "thread-b"
    assert WeChatSession.load(path).remaining_budget == 9


@pytest.mark.parametrize("inbox", [response(ret=-14), response(msgs=[])])
def test_local_estimate_and_poll_timeout_do_not_veto_server_acceptance(session, path, create, gateway, inbox):
    session.context_sends = 10
    session.save(path)
    gateway.side_effect = [inbox, response(ret=0)]
    result = asyncio.run(create().send_daily_summary("Late edition", "en"))
    assert result.sent and len(outgoing(gateway)) == 1
    assert WeChatSession.load(path).remaining_budget == 0


@pytest.mark.parametrize("failure, status", [
    (response(errcode=100), Status.PLATFORM_FAILURE),
    (httpx.ConnectError("offline"), Status.NETWORK_FAILURE),
    (httpx.ReadTimeout("timeout"), Status.NETWORK_FAILURE),
    (RuntimeError("[bold]unexpected[/bold]"), Status.INTERNAL_FAILURE),
])
def test_send_exceptions_do_not_consume_budget(session, path, create, output, gateway, failure, status):
    session.save(path)
    gateway.side_effect = [response(msgs=[]), failure]
    result = asyncio.run(create().send_failure("2026-11-20", "summary error"))
    assert result.status == status and result.chunks_sent == 0 and not result.sent
    assert WeChatSession.load(path).remaining_budget == 10
    if isinstance(failure, RuntimeError):
        assert str(failure) in output.getvalue()


@pytest.mark.parametrize("options, context, status", [
    ({"enabled": False}, "ready", Status.DISABLED),
    ({"languages": ["ru"]}, "ready", Status.SKIPPED),
    ({}, None, Status.SKIPPED), ({}, "", Status.SKIPPED),
])
def test_no_dispatch_without_eligible_recipient(session, path, create, gateway, options, context, status):
    if context is not None:
        session.context_token = context
        session.save(path)
    result = asyncio.run(create(**options).send_daily_summary("index", "zh"))
    assert result.status == status
    assert result.language_filtered == ("languages" in options)
    assert not outgoing(gateway)
    if context != "":
        gateway.assert_not_awaited()
