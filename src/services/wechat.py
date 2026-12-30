"""iLink bot transport and context-bound delivery of NewsRadar briefings."""

import asyncio
import base64
import json
import logging
import re
import secrets
import time
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from rich.console import Console

from .. import __version__
from ..ai.localization import get_labels
from ..ai.markdown_utils import clean_app_summary_markdown
from ..cli.icons import get_icons
from ..common.files import atomic_write_text
from ..common.url_security import UnsafeURLError, safe_request
from ..models import WeChatConfig
from ..storage.manager import StorageManager

logger = logging.getLogger(__name__)
ILINK_BASE_URL = "https://ilinkai.weixin.qq.com"
ILINK_CHANNEL_VERSION = "2.4.9"
ILINK_BOT_AGENT = f"NewsRadar/{__version__}"
API_TIMEOUT = 15.0
LONG_POLL_TIMEOUT = 35.0
CONTEXT_REFRESH_TIMEOUT = 8.0
CONTEXT_MESSAGE_BUDGET = 10
SESSION_FILE = "wechat_session.json"
_BOT_PATH = "ilink/bot/"


def _client_version_number(value: str) -> int:
    parts = (value.split(".") + ["0", "0"])[:3]
    return int.from_bytes(bytes(int(p) % 256 if p.isdecimal() else 0 for p in parts), "big")


def _random_wechat_uin() -> str:
    return base64.b64encode(str(secrets.randbits(32)).encode("ascii")).decode("ascii")


class ILinkError(Exception):
    def __init__(self, message: str, *, ret: int | None = None, errcode: int | None = None):
        super().__init__(message)
        self.ret = ret
        self.errcode = errcode

    @property
    def session_timeout(self) -> bool:
        return -14 in (self.ret, self.errcode)

    @property
    def budget_exhausted(self) -> bool:
        return self.ret == -2

    def hint(self) -> str:
        if self.session_timeout:
            return ("The WeChat inbox timed out (-14). Sending may still work. "
                    "If this repeats, run 'newsradar-wechat login --force'.")
        if self.budget_exhausted:
            return ("WeChat declined a reply (-2). The reply budget may be exhausted. "
                    "Send the bot a message and try again.")
        return f"WeChat API error: {self}"


@dataclass
class WeChatSession:
    bot_token: str = field(repr=False)
    base_url: str = ILINK_BASE_URL
    bot_id: str = ""
    user_id: str = ""
    context_token: str = field(default="", repr=False)
    get_updates_buf: str = field(default="", repr=False)
    logged_in_at: str = ""
    context_updated_at: str = ""
    context_sends: int = 0

    @classmethod
    def load(cls, path: Path) -> "WeChatSession | None":
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        if not isinstance(record, dict) or not record.get("bot_token"):
            raise ValueError(f"Missing bot_token in WeChat session file {path}")
        values = {f.name: record[f.name] for f in fields(cls) if f.name in record}
        for name, value in values.items():
            if name == "context_sends":
                if type(value) is not int or value < 0:
                    raise ValueError("Invalid WeChat reply count")
            elif not isinstance(value, str):
                raise ValueError(f"Invalid WeChat session field {name}")
        return cls(**values)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n")
        path.chmod(0o600)

    @property
    def ready(self) -> bool:
        return all((self.bot_token, self.user_id, self.context_token))

    @property
    def remaining_budget(self) -> int:
        return max(CONTEXT_MESSAGE_BUDGET - self.context_sends, 0)

    def update_from_message(self, message: dict[str, Any]) -> bool:
        if message.get("message_type", 1) != 1:
            return False
        sender = message.get("from_user_id")
        token = message.get("context_token")
        if not all(isinstance(value, str) and value.strip() for value in (sender, token)):
            return False
        if self.user_id and self.user_id != sender:
            return False

        self.user_id = sender
        if token != self.context_token:
            self.context_sends = 0
            self.context_token = token
        self.context_updated_at = datetime.now(timezone.utc).isoformat()
        return True


def _decode_reply(response: httpx.Response) -> dict[str, Any]:
    if not response.is_success:
        raise ILinkError(f"WeChat HTTP {response.status_code}")
    try:
        data = response.json()
    except ValueError:
        raise ILinkError("WeChat returned a non-JSON response") from None
    if not isinstance(data, dict):
        raise ILinkError("WeChat returned an unexpected response")
    ret, code = data.get("ret"), data.get("errcode")
    if ret or code:
        reason = str(data.get("errmsg") or "")[:300]
        raise ILinkError(f"ret={ret}, errcode={code}: {reason}", ret=ret, errcode=code)
    return data


class ILinkClient:
    def __init__(self, base_url: str = ILINK_BASE_URL, bot_token: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.bot_token = bot_token

    async def _request(
        self, method: str, endpoint: str, payload: dict | None = None, *,
        timeout: float = API_TIMEOUT, base_url: str | None = None,
    ) -> dict[str, Any]:
        origin = (base_url or self.base_url).rstrip("/")
        url = f"{origin}/{endpoint.lstrip('/')}"
        headers = {
            "iLink-App-ClientVersion": str(_client_version_number(ILINK_CHANNEL_VERSION)),
            "iLink-App-Id": "bot",
        }
        if self.bot_token and origin == self.base_url:
            headers["Authorization"] = f"Bearer {self.bot_token}"
        options = {}
        if payload is not None:
            headers.update({
                "AuthorizationType": "ilink_bot_token",
                "X-WECHAT-UIN": _random_wechat_uin(),
                "Content-Type": "application/json",
            })
            options["content"] = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        # Login region changes are negotiated via QR status, never HTTP redirects.
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await safe_request(
                client, method, url, headers=headers, max_redirects=0, **options
            )
        return _decode_reply(response)

    async def _post(self, endpoint: str, payload: dict, timeout: float = API_TIMEOUT) -> dict:
        info = {"channel_version": ILINK_CHANNEL_VERSION, "bot_agent": ILINK_BOT_AGENT}
        return await self._request("POST", endpoint, {**payload, "base_info": info}, timeout=timeout)

    async def get_bot_qrcode(self, local_tokens: list[str] | None = None) -> dict:
        return await self._request(
            "POST", _BOT_PATH + "get_bot_qrcode?bot_type=3", {"local_token_list": local_tokens or []}
        )

    async def get_qrcode_status(
        self, qrcode: str, *, verify_code: str | None = None, base_url: str | None = None,
    ) -> dict:
        params = {"qrcode": qrcode}
        if verify_code:
            params["verify_code"] = verify_code
        endpoint = _BOT_PATH + "get_qrcode_status?" + urlencode(params)
        # HTTPX includes the entire query string in its INFO request line.
        transport_log = logging.getLogger("httpx")

        def hide_challenge(record: logging.LogRecord) -> bool:
            return "get_qrcode_status?" not in record.getMessage()

        transport_log.addFilter(hide_challenge)
        try:
            return await self._request("GET", endpoint, timeout=LONG_POLL_TIMEOUT, base_url=base_url)
        except httpx.TimeoutException:
            return {"status": "wait"}
        finally:
            transport_log.removeFilter(hide_challenge)

    async def get_updates(
        self, get_updates_buf: str = "", *, timeout: float = LONG_POLL_TIMEOUT,
    ) -> dict:
        query = {"get_updates_buf": get_updates_buf}
        try:
            return await self._post(_BOT_PATH + "getupdates", query, timeout)
        except httpx.TimeoutException:
            return {**query, "msgs": []}

    async def send_text(self, to_user_id: str, text: str, *, context_token: str) -> dict:
        message = {
            "message_type": 2,
            "message_state": 2,
            "client_id": f"newsradar:{time.time_ns() // 1_000_000}-{secrets.token_hex(4)}",
            "from_user_id": "",
            "to_user_id": to_user_id,
            "context_token": context_token,
            "item_list": [{"type": 1, "text_item": {"text": text}}],
        }
        return await self._post(_BOT_PATH + "sendmessage", {"msg": message})


_IMAGE_RE = re.compile(r"!\[[^\]\n]*\]\((?:[^()\n]|\([^()\n]*\))*\)")
_TOC_LINK_RE = re.compile(r"\[([^\]\n]+)\]\(#[^()\n]*\)")
_H5_H6_RE = re.compile(r"^#{5,6}[ \t]+", re.MULTILINE)
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]")
_STAR_ITALIC_RE = re.compile(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])")
_UNDERSCORE_ITALIC_RE = re.compile(r"(?<!\w)_([^_\n]+)_(?!\w)")


def format_markdown_for_wechat(value: str) -> str:
    def emphasis(match: re.Match) -> str:
        return match[1] if _CJK_RE.search(match[1]) else match[0]

    text = clean_app_summary_markdown(value)
    text = _TOC_LINK_RE.sub(r"\1", _IMAGE_RE.sub("", text))
    text = _H5_H6_RE.sub("", text)
    for marker in (_STAR_ITALIC_RE, _UNDERSCORE_ITALIC_RE):
        text = marker.sub(emphasis, text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _pack(units: list[str], sep: str, limit: int) -> list[str]:
    batches = []
    current = ""
    for unit in units:
        if current and len(current) + len(sep) + len(unit) > limit:
            batches.append(current)
            current = ""
        current = current + sep + unit if current else unit
    if current:
        batches.append(current)
    return batches


def split_text_chunks(text: str, limit: int) -> list[str]:
    if limit < 1:
        raise ValueError("Message size must be positive")
    pieces = [text.strip()]
    for boundary in ("\n\n", "\n"):
        divided = []
        for piece in pieces:
            if len(piece) > limit:
                divided.extend(_pack(piece.split(boundary), boundary, limit))
            else:
                divided.append(piece)
        pieces = divided
    return [
        part
        for piece in pieces
        for start in range(0, len(piece), limit)
        if (part := piece[start:start + limit].strip())
    ]


def plan_chunks(
    text: str, limit: int, lang: str, remaining: int = CONTEXT_MESSAGE_BUDGET,
) -> list[str]:
    content = format_markdown_for_wechat(text)
    chunks = split_text_chunks(content, limit)
    if not chunks or remaining > len(chunks) + 2:
        return chunks
    footer = "\n\n> " + get_labels(lang)["wechat_budget_footer"]
    if len(footer) >= limit:
        return chunks
    chunks = split_text_chunks(content, limit - len(footer))
    # Keep the reminder visible even if the service declines a later chunk.
    position = min(len(chunks), max(remaining, 1)) - 1
    chunks[position] += footer
    return chunks


class WeChatDeliveryStatus(str, Enum):
    DISABLED = "disabled"
    SKIPPED = "skipped"
    SUCCESS = "success"
    PLATFORM_FAILURE = "platform_failure"
    NETWORK_FAILURE = "network_failure"
    INTERNAL_FAILURE = "internal_failure"


@dataclass(frozen=True)
class WeChatDeliveryResult:
    status: WeChatDeliveryStatus
    detail: str | None = None
    chunks_sent: int = 0
    language_filtered: bool = False

    @property
    def sent(self) -> bool:
        return self.status == WeChatDeliveryStatus.SUCCESS


class WeChatNotifier:
    def __init__(self, config: WeChatConfig, storage: StorageManager, console=None, icons=None):
        self.config = config
        self.console = console or Console(stderr=True)
        self.icons = icons or get_icons()
        self.session_path = storage.data_dir / SESSION_FILE
        self.session: WeChatSession | None = None
        self._polled_for: str | None = None
        self._sending = asyncio.Lock()
        self.reload_session()

    def reload_session(self) -> None:
        try:
            self.session = WeChatSession.load(self.session_path)
        except (OSError, ValueError) as exc:
            logger.warning("Cannot read the WeChat session (%s)", type(exc).__name__)
            self.session = None

    def client(self) -> ILinkClient:
        session = self.session
        if session is not None:
            return ILinkClient(session.base_url, session.bot_token)
        raise RuntimeError("WeChat session is not loaded")

    async def refresh_context(self, timeout: float = CONTEXT_REFRESH_TIMEOUT) -> bool:
        session = self.session
        if not session:
            return False
        inbox = await self.client().get_updates(session.get_updates_buf, timeout=timeout)
        cursor = inbox.get("get_updates_buf")
        dirty = False
        if isinstance(cursor, str) and cursor and cursor != session.get_updates_buf:
            session.get_updates_buf = cursor
            dirty = True
        for message in inbox.get("msgs") or ():
            if isinstance(message, dict) and session.update_from_message(message):
                dirty = True
        if dirty:
            session.save(self.session_path)
        return dirty

    async def _refresh_before_send(self) -> None:
        self.reload_session()
        if not self.session or self.session.bot_token == self._polled_for:
            return
        self._polled_for = self.session.bot_token
        try:
            await self.refresh_context()
        except (ILinkError, httpx.HTTPError, UnsafeURLError) as exc:
            logger.warning("WeChat inbox unavailable (%s), using saved context", type(exc).__name__)

    def _skip(self, reason: str) -> WeChatDeliveryResult:
        self.console.print(reason, style="yellow", markup=False)
        return WeChatDeliveryResult(WeChatDeliveryStatus.SKIPPED, reason)

    def _failed(self, error: Exception, sent: int) -> WeChatDeliveryResult:
        if isinstance(error, ILinkError):
            status = WeChatDeliveryStatus.PLATFORM_FAILURE
            detail = error.hint()
            if error.budget_exhausted and self.session:
                self.session.context_sends = max(self.session.context_sends, CONTEXT_MESSAGE_BUDGET)
                try:
                    self.session.save(self.session_path)
                except OSError:
                    logger.warning("Cannot store WeChat reply count")
        elif isinstance(error, (httpx.HTTPError, UnsafeURLError)):
            status = WeChatDeliveryStatus.NETWORK_FAILURE
            detail = str(error)
        else:
            status = WeChatDeliveryStatus.INTERNAL_FAILURE
            detail = str(error)
        if self.session:
            for secret in (self.session.bot_token, self.session.context_token, self.session.get_updates_buf):
                if secret:
                    detail = detail.replace(secret, "[redacted]")
        self.console.print(f"WeChat delivery stopped after {sent} messages. {detail}", style="red", markup=False)
        return WeChatDeliveryResult(status, detail, sent)

    async def send_text(self, markdown_text: str, lang: str = "zh") -> WeChatDeliveryResult:
        if not self.config.enabled:
            return WeChatDeliveryResult(WeChatDeliveryStatus.DISABLED)
        # All languages share a single reply count and inbox cursor.
        async with self._sending:
            return await self._deliver(markdown_text, lang)

    async def _deliver(self, markdown_text: str, lang: str) -> WeChatDeliveryResult:
        sent = 0
        try:
            await self._refresh_before_send()
            session = self.session
            if not session:
                return self._skip("Run 'newsradar-wechat login' to connect.")
            if not session.ready:
                return self._skip("Send the bot a message to establish a reply context.")
            parts = plan_chunks(markdown_text, self.config.chunk_size, lang, session.remaining_budget)
            if not parts:
                return WeChatDeliveryResult(WeChatDeliveryStatus.SKIPPED, "empty message")
            api = self.client()
            for part in parts:
                await api.send_text(session.user_id, part, context_token=session.context_token)
                sent += 1
                session.context_sends += 1
                session.save(self.session_path)
        except Exception as exc:
            return self._failed(exc, sent)
        return WeChatDeliveryResult(WeChatDeliveryStatus.SUCCESS, chunks_sent=sent)

    async def send_daily_summary(self, summary: str, lang: str) -> WeChatDeliveryResult:
        if self.config.languages and lang not in self.config.languages:
            return WeChatDeliveryResult(
                WeChatDeliveryStatus.SKIPPED, "language filtered", language_filtered=True
            )
        self.console.print(f"{self.icons['wechat']} Sending WeChat briefing ({lang.upper()})", markup=False)
        result = await self.send_text(summary, lang)
        if result.sent:
            self.console.print(f"WeChat messages sent: {result.chunks_sent}", style="green")
        return result

    async def send_failure(self, date: str, error_message: str) -> WeChatDeliveryResult:
        return await self.send_text(f"**NewsRadar generation failed** ({date})\n\n{error_message}", "en")
