"""Exercise QR login, connection status and preview without terminal input or HTTP."""

import asyncio
import json
import sys
from io import StringIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import httpx
import pytest
from rich.console import Console

from src.models import WeChatConfig
from src.services import wechat, wechat_cli as cli
from src.storage.manager import StorageManager

CONFIRMED = {
    "status": "confirmed",
    "ilink_user_id": "reader",
    "ilink_bot_id": "unit",
    "bot_token": "new-session-fixture",
    "baseurl": "https://next.example.org",
}


@pytest.fixture
def command(monkeypatch, tmp_path):
    stream = StringIO()
    console = Console(file=stream, width=220)
    monkeypatch.setattr(console, "print_exception", Mock())
    monkeypatch.setattr(cli, "console", console)
    monkeypatch.setattr(cli, "load_dotenv", Mock())
    monkeypatch.setattr(cli, "configure_logging", Mock())
    monkeypatch.setattr(cli, "_render_qr", Mock())
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    request = AsyncMock(return_value=httpx.Response(200, json={"msgs": []}))
    monkeypatch.setattr(wechat, "safe_request", request)
    config = SimpleNamespace(
        ai=SimpleNamespace(languages=["zh"]),
        display=SimpleNamespace(icon_style="ascii"),
        wechat=WeChatConfig(enabled=True),
    )
    storage = StorageManager(str(tmp_path))
    monkeypatch.setattr(storage, "load_config", Mock(return_value=config))
    factory = Mock(return_value=storage)
    monkeypatch.setattr(cli, "StorageManager", factory)

    def execute(*args):
        monkeypatch.setattr(sys, "argv", ["newsradar-wechat", *args])
        try:
            cli.main()
        except SystemExit as end:
            return end.code
        return 0

    return SimpleNamespace(run=execute, output=stream.getvalue, config=config.wechat,
                           storage=factory, path=tmp_path / cli.SESSION_FILE, request=request)


@pytest.fixture
def connected(command):
    session = wechat.WeChatSession(
        bot_token="original-session-fixture", user_id="reader", context_token="prior-context",
        get_updates_buf="previous-cursor", context_sends=3,
    )
    session.save(command.path)
    return session


def test_status_propagates_paths_without_disclosing_session(command, connected):
    assert command.run("-d", "state", "-c", "alt.json", "status") == 0
    command.storage.assert_called_once_with(data_dir="state", config_path="alt.json")
    command.request.assert_not_awaited()
    shown = command.output()
    assert "7/10" in shown and connected.user_id in shown
    for private in (connected.context_token, connected.bot_token, connected.get_updates_buf):
        assert private not in shown


def test_status_can_refresh_inbox_without_answering(command, connected):
    command.request.return_value = first_message()
    assert command.run("status", "--refresh") == 0
    command.request.assert_awaited_once()
    assert json.loads(command.request.await_args.kwargs["content"])["get_updates_buf"] == "previous-cursor"
    assert wechat.WeChatSession.load(command.path).remaining_budget == 10


def test_no_session_prompts_login(command):
    assert command.run("status") == 1
    assert "newsradar-wechat login" in command.output()
    command.request.assert_not_awaited()


def test_preview_can_run_before_enabling_or_pairing(command):
    command.config.enabled = False
    assert command.run("test", "--lang", "ru", "--dry-run") == 0
    assert "Тест" in command.output()
    assert not command.path.exists()
    command.request.assert_not_awaited()


def test_send_requires_opt_in_even_if_session_exists(command, connected):
    command.config.enabled = False
    assert command.run("test", "--lang", "zh") == 1
    assert "wechat.enabled" in command.output()
    command.request.assert_not_awaited()


def qr(index):
    return {"qrcode": f"id-{index}", "qrcode_img_content": f"image-{index}"}


def test_expired_qr_redirect_and_phone_verification(command):
    client = AsyncMock()
    client.get_bot_qrcode.side_effect = [qr(1), qr(2)]
    client.get_qrcode_status.side_effect = [
        {"status": "expired"},
        {"status": "scaned_but_redirect", "redirect_host": "scan.example.org"},
        {"status": "need_verifycode"},
        CONFIRMED,
    ]
    display = Mock()
    code = AsyncMock(return_value=" 1234 ")
    result = asyncio.run(cli._wait_for_login(
        client, ["test-local"], render_qr=display, request_code=code,
    ))
    assert result == CONFIRMED
    assert display.call_args_list == [call("image-1"), call("image-2")]
    assert client.get_bot_qrcode.await_count == 2
    code.assert_awaited_once()
    polls = client.get_qrcode_status.await_args_list
    assert [p.args[0] for p in polls] == ["id-1", "id-2", "id-2", "id-2"]
    assert polls[-1].kwargs["verify_code"] == "1234"
    assert polls[-1].kwargs["base_url"] == "https://scan.example.org"


def test_repeated_expiry_stops_refreshes(command):
    client = AsyncMock()
    client.get_bot_qrcode.return_value = qr(1)
    client.get_qrcode_status.side_effect = [{"status": "expired"}] * (cli.MAX_QR_REFRESHES + 2)
    assert asyncio.run(cli._wait_for_login(client, [], render_qr=Mock())) is None
    assert client.get_bot_qrcode.await_count == cli.MAX_QR_REFRESHES + 1
    assert "login" in command.output()


def test_rejected_verification_never_creates_a_session(command):
    client = AsyncMock()
    client.get_bot_qrcode.return_value = qr(1)
    client.get_qrcode_status.side_effect = [
        {"status": "need_verifycode"}, wechat.ILinkError("rejected", ret=-7),
    ]
    with pytest.raises(wechat.ILinkError, match="rejected"):
        asyncio.run(cli._wait_for_login(
            client, [], render_qr=Mock(), request_code=AsyncMock(return_value="2345"),
        ))
    assert not command.path.exists()
    assert "2345" not in command.output()


def first_message():
    return httpx.Response(200, json={
        "get_updates_buf": "next-position",
        "msgs": [{"message_type": 1, "from_user_id": "reader", "context_token": "latest-thread"}],
    })


@pytest.mark.parametrize("force", [False, True])
def test_first_context_is_stored_without_sending_a_reply(force, command, monkeypatch):
    if force:
        wechat.WeChatSession(bot_token="previous", user_id="reader").save(command.path)
    approved = AsyncMock(return_value=CONFIRMED)
    monkeypatch.setattr(cli, "_wait_for_login", approved)
    monkeypatch.setattr(cli, "FIRST_MESSAGE_WAIT", 2)
    command.request.return_value = first_message()
    args = ["login", "--force"] if force else ["login"]
    assert command.run(*args) == 0
    assert approved.await_args.args[1] == []
    command.request.assert_awaited_once()
    assert command.request.await_args.args[2] == "https://next.example.org/ilink/bot/getupdates"
    session = wechat.WeChatSession.load(command.path)
    assert session.ready and session.bot_id == "unit"
    assert session.bot_token == CONFIRMED["bot_token"] and session.user_id == "reader"
    assert session.get_updates_buf == "next-position" and session.context_token == "latest-thread"
    assert session.context_sends == 0
    assert session.bot_token not in command.output() and session.context_token not in command.output()


def test_already_paired_skips_qr_without_force(command, connected):
    assert command.run("login") == 0
    assert "--force" in command.output()
    command.request.assert_not_awaited()
    assert wechat.WeChatSession.load(command.path) == connected
