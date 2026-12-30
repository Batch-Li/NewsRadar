"""Render, preview and deliver NewsRadar notifications through HTTP webhooks."""

import asyncio
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from rich.console import Console

from ..ai.localization import get_labels
from ..ai.markdown_utils import clean_app_summary_markdown
from ..ai.summarizer import DailySummarizer
from ..cli.icons import get_icons
from ..common.retry import retry_delay_within_budget
from ..common.url_security import UnsafeURLError, safe_request, validate_http_url
from ..models import ContentItem, WebhookConfig
from . import feishu, wecom

logger = logging.getLogger(__name__)
_MAX_RESPONSE_DETAIL_CHARS = 500
RATE_LIMIT_RETRIES = 3


@dataclass
class _RetryBudget:
    remaining: float = 60.0


class WebhookDeliveryStatus(str, Enum):
    DISABLED = "disabled"
    SKIPPED = "skipped"
    SUCCESS = "success"
    HTTP_FAILURE = "http_failure"
    PLATFORM_FAILURE = "platform_failure"
    NETWORK_FAILURE = "network_failure"
    INTERNAL_FAILURE = "internal_failure"


@dataclass(frozen=True)
class WebhookDeliveryResult:
    status: WebhookDeliveryStatus
    status_code: int | None = None
    detail: str | None = None
    error_type: str | None = None

    @property
    def sent(self) -> bool:
        return self.status == WebhookDeliveryStatus.SUCCESS

    def to_dict(self) -> dict[str, Any]:
        return dict(
            status=self.status.value,
            status_code=self.status_code,
            detail=self.detail,
            error_type=self.error_type,
            sent=self.sent,
        )


_PLACEHOLDER_RE = re.compile(r"#\{(\w+)(?:\?(\w+=[^}]+))?\}")
_SENSITIVE_HEADER_RE = re.compile(
    r"authorization|token|secret|key|password|signature|cookie|(?:^|-)auth$|credential",
    re.IGNORECASE,
)


def _truncate(value: str, limit: int, split: str) -> str:
    """Keep complete segments. The first is included even if oversized."""
    if not split:
        raise ValueError("empty separator")
    end = value.find(split)
    while 0 <= end <= limit:
        boundary = value.find(split, end + len(split))
        if boundary < 0:
            return value if len(value) <= limit else value[:end]
        if boundary > limit:
            break
        end = boundary
    return value if end < 0 else value[:end]


def _expand(text: str, variables: dict, *, url: bool = False) -> str:
    def replace(match: re.Match[str]) -> str:
        value = variables.get(match[1])
        if value is None:
            return match[0]
        output = str(value)
        if match[2]:
            options = {}
            for entry in match[2].split("&"):
                name, sep, arg = entry.partition("=")
                if sep:
                    options[name] = arg
            cutoff = int(options.get("limit", "0"))
            delimiter = options.get("split", "---")
            if cutoff and delimiter:
                output = _truncate(output, cutoff, delimiter)
        return quote(output, safe="") if url else output

    return _PLACEHOLDER_RE.sub(replace, text)


def _render(template: str | dict | list, variables: dict) -> str | dict | list:
    """Expand values once, preserving container structure and literal fields."""
    if isinstance(template, dict):
        return {key: _render(value, variables) for key, value in template.items()}
    if isinstance(template, list):
        return [_render(element, variables) for element in template]
    if isinstance(template, str):
        return _expand(template, variables)
    return template


def _format_markdown_for_webhook(value: str) -> str:
    return clean_app_summary_markdown(value)


def _prepare_variables_for_body(raw_body: str | dict | list | None, variables: dict) -> dict:
    if raw_body is None or "summary" not in variables:
        return variables
    return {**variables, "summary": _format_markdown_for_webhook(str(variables["summary"]))}


def _isjson(s: str) -> bool:
    return s.lstrip().startswith(("{", "["))


def _extract_headers(headers_str: str | None) -> dict:
    headers = {}
    for line in (headers_str or "").splitlines():
        name, colon, value = line.partition(":")
        if colon:
            headers[name.strip()] = value.strip()
    return headers


def _host_matches_domains(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def redact_url(url: str) -> str:
    """Remove user information, query, fragment and platform-specific tokens."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return "<redacted-url>"
    if not host or not parts.scheme:
        return "<redacted-url>"

    authority = parts.netloc
    if "@" in authority:
        authority = "<redacted>@" + authority.rsplit("@", 1)[-1]
    path = parts.path
    if host in {"hooks.slack.com", "hooks.slack-gov.com"}:
        path = re.sub(r"^/services/.+", "/services/<redacted>", path)
    elif _host_matches_domains(host, ("discord.com", "discordapp.com")):
        path = re.sub(r"^(/api/(?:v\d+/)?webhooks/\d+/)[^/]+", r"\1<redacted>", path)
    elif _host_matches_domains(host, ("feishu.cn", "larkoffice.com", "larksuite.com")):
        path = re.sub(r"^(/open-apis/bot/v\d+/hook/)[^/]+", r"\1<redacted>", path)
    return parts._replace(netloc=authority, path=path, query="", fragment="").geturl()


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    return {
        name: "<redacted>" if _SENSITIVE_HEADER_RE.search(name) else value
        for name, value in headers.items()
    }


def _detail(value: str) -> str:
    # Remote diagnostics may echo a URL, credentials or a request header.
    clean = re.sub(r"""(?i)https?://[^\s'"<>]+""", lambda m: redact_url(m[0]), value)
    clean = re.sub(r"(?i)\b(Bearer|Basic)\s+\S+", r"\1 <redacted>", clean)
    clean = re.sub(
        r"""(?i)\b((?:access[_-]?)?token|(?:api[_-]?)?key|secret|password|signature)=([^\s&'"]+)""",
        r"\1=<redacted>",
        clean,
    )
    return clean[:_MAX_RESPONSE_DETAIL_CHARS]


def _timestamp() -> str:
    return str(int(datetime.now(timezone.utc).timestamp()))


def _post_body(template: str | dict | list, variables: dict) -> tuple[str, bool]:
    rendered = _render(template, _prepare_variables_for_body(template, variables))
    if not isinstance(rendered, str):
        return json.dumps(rendered, ensure_ascii=False), True
    if _isjson(rendered):
        try:
            json.loads(rendered)
        except (ValueError, RecursionError):
            pass
        else:
            return rendered, True
    return rendered, False


class WebhookNotifier:
    def __init__(self, config: WebhookConfig, console=None, icons=None):
        self.config = config
        self.console = console if console is not None else Console()
        self.icons = icons if icons is not None else get_icons()
        self.url: str | None = None
        self._validate_config()

    def _validate_url(self, url: str) -> str:
        address = re.sub(r"\\([?&%=])", r"\1", url.strip())
        reason = "structurally invalid"
        try:
            parts = urlsplit(address)
            if parts.scheme not in ("http", "https"):
                reason = "required to use http or https"
            elif not parts.hostname:
                reason = "missing a host (no hostname)"
            else:
                return validate_http_url(address)
        except ValueError:
            # Parsing errors can contain untrusted input, including credentials.
            pass
        raise ValueError(f"Webhook URL is {reason} ({self.config.url_env})")

    def _validate_config(self) -> None:
        name = self.config.url_env
        raw = os.getenv(name, "") if name else ""
        self.url = self._validate_url(raw) if raw.strip() else None
        if self.config.enabled and not self.url:
            self._missing_url()

    def _missing_url(self) -> WebhookDeliveryResult:
        name = self.config.url_env
        reason = (f"Webhook URL environment variable '{name}' is not set or empty."
                  if name else "Set webhook.url_env to the name of the webhook URL variable.")
        logger.warning("%s", reason)
        self.console.print(reason, style="yellow", markup=False)
        return WebhookDeliveryResult(WebhookDeliveryStatus.SKIPPED, detail=reason)

    def _can_use_feishu_collapsible(self) -> bool:
        return self.config.layout == "collapsible" and self.config.platform in ("feishu", "lark")

    def _is_wecom(self) -> bool:
        return self.config.platform == "wecom"

    def _render_request_components(self, variables: dict) -> tuple[str, str | None, dict[str, str]]:
        url = _expand(self.url or "", variables, url=True)
        headers = {
            name: value
            for name, value in _extract_headers(self.config.headers).items()
            if name.lower() != "content-type"
        }
        card = variables.get("_wecom_card")
        if isinstance(card, wecom.DigestCard):
            body, as_json = card.render(), True
        else:
            default = self.config.request_body
            if not default and self._can_use_feishu_collapsible():
                default = feishu.TEXT_CARD_TEMPLATE
            if not default and self._is_wecom():
                default = wecom.DEFAULT_MARKDOWN_BODY
            template = variables.get("_request_body_override", default)
            body, as_json = _post_body(template, variables) if template else (None, False)
        headers["Content-Type"] = "application/json" if as_json else "application/x-www-form-urlencoded"
        return url, body, headers

    def build_preview(self, variables: dict) -> dict[str, Any]:
        url, body, headers = self._render_request_components(variables)
        preview = dict(url=redact_url(url), body=body, headers=redact_headers(headers))
        card = variables.get("_wecom_card")
        if body and isinstance(card, wecom.DigestCard) and card.filename:
            upload = wecom.upload_media_url(url)
            preview["wecom_attachment_upload"] = {
                "url": redact_url(upload) if upload else None,
                "filename": card.filename,
            }
        return preview

    def build_daily_summary_messages(
        self,
        summary: str,
        important_items: list[ContentItem],
        all_items_count: int,
        date: str,
        lang: str,
        summarizer: DailySummarizer,
    ) -> list[dict[str, Any]]:
        if self.config.languages and lang not in self.config.languages:
            return []
        common = dict(
            date=date, language=lang, important_items=len(important_items),
            all_items=all_items_count, result="success", timestamp=_timestamp(),
        )
        if self._can_use_feishu_collapsible():
            card = feishu.build_collapsible_message(
                important_items, all_items_count, date, lang, summarizer
            )
            return [{**common, **card}]

        labels = get_labels(lang)
        if self.config.delivery == "summary_and_items":
            overview = summarizer.generate_webhook_overview(
                important_items, date, all_items_count, lang
            )
            messages = [dict(
                common, message_kind="overview", summary=overview,
                message_title=labels["title_overview"].format(date=date),
            )]
            view = summarizer.build_view(important_items, lang)
            for group in view.groups:
                for article in group.items:
                    position = f"{article.index}/{article.group_count}"
                    content = summarizer.generate_webhook_item(
                        article.item, lang, article.index, article.group_count,
                        title=article.title, score=article.score,
                    )
                    messages.append(dict(
                        common, message_kind="item", summary=content,
                        message_title=f"{group.name} {position} {article.title}",
                        item_index=article.global_index, item_count=view.item_count,
                        profile_item_index=article.index, profile_item_count=article.group_count,
                        item_profile=group.profile_id, item_profile_name=group.name,
                        item_title=article.title, item_url=str(article.item.url or ""),
                        item_score="" if article.score == "?" else article.score,
                    ))
            if self.config.overview_position == "last":
                messages.reverse()
            return messages

        message = dict(
            common, message_kind="summary", summary=summary,
            message_title=labels["title_daily"].format(date=date),
        )
        if self._is_wecom():
            _, rendered, _ = self._render_request_components(message)
            if wecom.needs_card(rendered):
                message["message_kind"] = "wecom_card"
                message["_wecom_card"] = wecom.build_digest_card(
                    message, important_items, summarizer, self.config.published_url
                )
        return [message]

    def _check_body_error_code(self, body: str) -> str | None:
        """Some robots report rejected messages in a successful HTTP response."""
        try:
            fields = json.loads(body)
        except (ValueError, RecursionError):
            return None
        if not isinstance(fields, dict):
            return None
        platform = self.config.platform
        if platform in ("generic", "feishu", "lark"):
            code = fields.get("code") or fields.get("StatusCode")
            if code not in (None, 0, 200):
                reason = fields.get("msg") or fields.get("StatusMessage", "")
                return f"Feishu/Lark error (code={code}): {reason}"
        if platform in ("generic", "dingtalk", "wecom"):
            code = fields.get("errcode")
            if code not in (None, 0):
                name = "WeCom" if self._is_wecom() else "DingTalk"
                return f"{name} error (errcode={code}): {fields.get('errmsg', '')}"
        if platform in ("generic", "slack", "discord") and fields.get("ok") is False:
            return f"Slack/Discord error: {fields.get('error', '')}"
        return None

    def _platform_error(self, status: int, reason: str) -> WebhookDeliveryResult:
        detail = _detail(reason)
        warning = f"Webhook response failed (status={status}): {detail}"
        logger.warning("%s", warning)
        self.console.print(warning, style="yellow", markup=False)
        return WebhookDeliveryResult(WebhookDeliveryStatus.PLATFORM_FAILURE, status, detail)

    def _handle_response_status(
        self, response: httpx.Response, safe_url: str
    ) -> WebhookDeliveryResult:
        status = response.status_code
        if 200 <= status < 300:
            failure = self._check_body_error_code(response.text)
            if failure:
                return self._platform_error(status, failure)
            self.console.print(f"[green]Webhook sent successfully (status={status})[/green]")
            return WebhookDeliveryResult(WebhookDeliveryStatus.SUCCESS, status)

        detail = _detail(response.text)
        name = {3: "redirect", 4: "client error", 5: "server error"}.get(status // 100)
        warning = f"Webhook {name or 'unexpected response'} (status={status})"
        logger.warning("%s at %s", warning, safe_url)
        if name is None:
            warning += f": {detail}"
        self.console.print(warning, style="yellow" if name == "redirect" else "red", markup=False)
        return WebhookDeliveryResult(WebhookDeliveryStatus.HTTP_FAILURE, status, detail)

    def _request_error(self, exc: Exception) -> WebhookDeliveryResult:
        status = WebhookDeliveryStatus.NETWORK_FAILURE
        if isinstance(exc, (UnsafeURLError, httpx.InvalidURL)):
            kind, reason = "invalid_url", "URL is invalid"
        elif isinstance(exc, httpx.TimeoutException):
            kind, reason = "timeout", "request timed out"
        elif isinstance(exc, httpx.ConnectError):
            kind, reason = "connect", "connection failed"
        else:
            status = WebhookDeliveryStatus.INTERNAL_FAILURE
            kind = type(exc).__name__
            reason = f"call failed unexpectedly: {kind}"
        detail = _detail(str(exc))
        warning = f"Webhook {reason}: {detail}"
        logger.error("%s", warning)
        self.console.print(warning, style="red", markup=False)
        return WebhookDeliveryResult(status, detail=detail, error_type=kind)

    async def _upload(
        self, client: httpx.AsyncClient, url: str,
        card: wecom.DigestCard, summary: str, headers: dict[str, str],
    ) -> str | WebhookDeliveryResult:
        upload = wecom.upload_media_url(url)
        if not upload:
            return WebhookDeliveryResult(
                WebhookDeliveryStatus.SKIPPED, detail="Cannot derive WeCom upload URL."
            )
        response = await safe_request(
            client, "POST", upload, **card.upload_options(summary, headers)
        )
        if not 200 <= response.status_code < 300:
            return self._handle_response_status(response, redact_url(upload))
        media_id = wecom.uploaded_media_id(response.text)
        if media_id:
            return media_id
        reason = self._check_body_error_code(response.text) or "WeCom upload returned no media_id."
        return self._platform_error(response.status_code, reason)

    async def notify(
        self, variables: dict, *, budget: _RetryBudget | None = None
    ) -> WebhookDeliveryResult:
        if not self.config.enabled:
            self.console.print("[yellow]Webhook delivery is disabled.[/yellow]")
            return WebhookDeliveryResult(WebhookDeliveryStatus.DISABLED)
        if not self.url:
            return self._missing_url()

        wait = budget if budget is not None else _RetryBudget()
        try:
            url, body, headers = self._render_request_components(variables)
            card = variables.get("_wecom_card")
            if isinstance(card, wecom.DigestCard) and not body:
                return WebhookDeliveryResult(
                    WebhookDeliveryStatus.SKIPPED, detail="WeCom card requires a link to open."
                )

            async with httpx.AsyncClient(timeout=30.0) as client:
                # Reuse the media ID on retries. The attachment is uploaded only once.
                if isinstance(card, wecom.DigestCard) and card.filename:
                    media = await self._upload(client, url, card, variables["summary"], headers)
                    if isinstance(media, WebhookDeliveryResult):
                        return media
                    body = card.render(media)

                method = "POST" if body is not None else "GET"
                options = {"content": body.encode("utf-8")} if body is not None else {}
                for attempt in range(RATE_LIMIT_RETRIES + 1):
                    response = await safe_request(client, method, url, headers=headers, **options)
                    if response.status_code != 429 or attempt == RATE_LIMIT_RETRIES:
                        break
                    seconds = retry_delay_within_budget(
                        response.headers.get("Retry-After"), budget=wait.remaining
                    )
                    if seconds is None:
                        break
                    wait.remaining -= seconds
                    logger.warning("Webhook rate limited, retrying in %s seconds", seconds)
                    await asyncio.sleep(seconds)

            return self._handle_response_status(response, redact_url(url))
        except Exception as exc:
            return self._request_error(exc)

    async def send_daily_summary(
        self,
        summary: str,
        important_items: list[ContentItem],
        all_items_count: int,
        date: str,
        lang: str,
        summarizer: DailySummarizer,
    ) -> list[WebhookDeliveryResult]:
        messages = self.build_daily_summary_messages(
            summary, important_items, all_items_count, date, lang, summarizer
        )
        budget = _RetryBudget()
        results = []
        for message in messages:
            result = await self.notify(message, budget=budget)
            results.append(result)
            if result.status_code == 429:
                skipped = WebhookDeliveryResult(
                    WebhookDeliveryStatus.SKIPPED,
                    detail="Not sent because the webhook is still rate limited.",
                )
                results.extend([skipped] * (len(messages) - len(results)))
                break
        return results

    async def send_failure(self, date: str, error_message: str) -> None:
        await self.notify(dict(
            date=date, language="", important_items=0, all_items=0,
            result="failed", timestamp=_timestamp(), message_kind="failure",
            message_title="NewsRadar generation failed",
            summary=f"generation failed: {error_message}",
        ))
