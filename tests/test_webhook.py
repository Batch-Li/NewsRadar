"""Offline webhook contracts, from digest variables through the HTTP boundary."""

import asyncio
import json
import time
from io import StringIO
from unittest.mock import AsyncMock, call
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from pydantic import ValidationError
from rich.console import Console

from src.ai.summarizer import DailySummarizer
from src.models import ContentItem, WebhookConfig
from src.services import webhook
from src.services.webhook import WebhookDeliveryStatus as Status

ENV = "TEST_NEWSRADAR_DESTINATION"
TARGET = "https://notify.example.org/daily?key=fixture"
DAY = "2026-05-06"
REFERENCES = (
    '<details>\n<summary>Sources</summary>\n\n<ul><li>'
    '<a href="{}">Report</a></li></ul>\n</details>'
)
SOURCE = "https://example.org/archive/(May)"


@pytest.fixture(autouse=True)
def transport(monkeypatch):
    monkeypatch.setenv(ENV, TARGET)
    request = AsyncMock(return_value=httpx.Response(200, text="ok"))
    monkeypatch.setattr(webhook, "safe_request", request)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    return request


@pytest.fixture
def output():
    return StringIO()


@pytest.fixture
def channel(output):
    def create(**options):
        settings = {"enabled": True, "url_env": ENV, **options}
        return webhook.WebhookNotifier(
            WebhookConfig(**settings), console=Console(file=output, width=220)
        )

    return create


@pytest.fixture
def digest():
    entries = []
    for number, profile in enumerate(("bio", "geo", "bio"), start=1):
        entries.append(ContentItem(
            id=str(number), title=f"Topic {number}", source_type="rss",
            url=f"https://example.org/n/{number}", published_at=f"{DAY}T03:04:05Z",
            profile=profile,
            processing={
                "classification": {"profile": profile, "method": "source_override"},
                "analysis": {
                    "score": 8, "reason": "Research", "tags": ["study"],
                    "summary": f"Findings {number}",
                },
            },
        ))
    formatter = DailySummarizer(
        profile_names={"bio": {"en": "Nature"}, "geo": {"en": "Earth"}},
        profile_order=["bio", "geo"],
    )

    def arguments(language="en", summary="Field notes"):
        return summary, entries, 25, DAY, language, formatter

    return arguments


def body(request):
    return json.loads(request.kwargs["content"])


def test_config_is_opt_in():
    default = WebhookConfig()
    assert not default.enabled
    assert default.url_env is default.request_body is default.headers is None
    assert default.languages is default.published_url is None
    assert (default.delivery, default.overview_position) == ("summary", "first")
    assert default.layout == default.fallback_layout == "markdown"
    assert default.platform == "generic"


@pytest.mark.parametrize("platform", "generic feishu lark dingtalk slack discord wecom".split())
def test_recognized_platforms(platform):
    assert WebhookConfig(platform=platform).platform == platform


@pytest.mark.parametrize("key", ["platform", "delivery", "overview_position", "layout", "fallback_layout"])
def test_reject_unknown_config_values(key):
    with pytest.raises(ValidationError):
        WebhookConfig(**{key: "unsupported"})


@pytest.mark.parametrize("template, variables, expected", [
    ("", {"n": 1}, ""),
    ("#{field}", {}, "#{field}"),
    ("#{n}/#{n} #{p}", {"n": 2, "p": 0.5}, "2/2 0.5"),
    ("#{other?limit=4&split=--}", {"n": 1}, "#{other?limit=4&split=--}"),
    ("#{s?limit=4&split=--}|#{s}", {"s": "cat--dog"}, "cat|cat--dog"),
    ("#{s?limit=10&split=--}", {"s": "猫--犬"}, "猫--犬"),
    ("#{s}", {"s": "One\n\n> Two"}, "One\n\n> Two"),
])
def test_scalar_substitutions(template, variables, expected):
    assert webhook._render(template, variables) == expected


def test_nested_payload_retains_non_text_values_and_unknown_placeholders():
    template = [{"report": ["#{s}", {"short": "#{s?limit=6&split=--}"}]},
                7, True, None, "#{other}"]
    raw = 'A "B"--C\nD'
    rendered = webhook._render(template, {"s": raw})
    assert rendered == [{"report": [raw, {"short": 'A "B"'}]}, 7, True, None, "#{other}"]
    assert template[0]["report"][0] == "#{s}"


@pytest.mark.parametrize("limit, expected", [
    (2, "red"), (8, "red--sky"), (10, "red--sky"), (16, "red--sky--blue"),
])
def test_segment_boundary(limit, expected):
    assert webhook._truncate("red--sky--blue", limit, "--") == expected


@pytest.mark.parametrize("href, suffix", [
    (SOURCE, f"[Report]({SOURCE})"), ("javascript:foo()", "Report"),
    ("https:///missing", "Report"), ("http://bad host", "Report"),
    ("https://example.org/)", "Report"),
])
def test_disclosure_uses_only_valid_markdown_targets(href, suffix):
    fragment = REFERENCES.format(href)
    flattened = f"**Sources**\n\n- {suffix}"
    assert webhook._format_markdown_for_webhook(fragment).strip() == flattened
    values = {"summary": fragment, "date": DAY}
    for post in ("#{summary}", {"text": "#{summary}"}, ["#{summary}"]):
        assert webhook._prepare_variables_for_body(post, values) == {
            "summary": flattened, "date": DAY,
        }
    assert webhook._prepare_variables_for_body(None, values)["summary"] == fragment


@pytest.mark.parametrize("value, expected", [
    ("  [1]", True), ("\n {", True), ("", False), ("ok", False), ("null", False),
])
def test_json_prefix(value, expected):
    assert webhook._isjson(value) is expected


@pytest.mark.parametrize("raw", [None, "", "\n \n", "malformed"])
def test_absent_and_malformed_headers(raw):
    assert webhook._extract_headers(raw) == {}


def test_headers_keep_embedded_colons_and_ignore_empty_rows():
    assert webhook._extract_headers("  A: one:two \n\nbroken\n B : 3 ") == {"A": "one:two", "B": "3"}


@pytest.mark.parametrize("url, public", [
    ("https://x.org/news?p=private#account", "https://x.org/news"),
    ("https://a:b@x.org:8443/login", "https://<redacted>@x.org:8443/login"),
    ("https://discord.com/api/webhooks/99/private", "https://discord.com/api/webhooks/99/<redacted>"),
    ("https://discordapp.com/api/v10/webhooks/42/private", "https://discordapp.com/api/v10/webhooks/42/<redacted>"),
    ("https://hooks.slack.com/services/T/B/private", "https://hooks.slack.com/services/<redacted>"),
    ("https://x.org/services/T/B/news", "https://x.org/services/T/B/news"),
])
def test_loggable_url(url, public):
    assert webhook.redact_url(url) == public


@pytest.mark.parametrize("domain", ["open.feishu.cn", "open.larksuite.com"])
def test_preview_redacts_hook_and_sensitive_headers(domain, channel, monkeypatch):
    prefix = f"https://{domain}/open-apis/bot/v2/hook/"
    monkeypatch.setenv(ENV, prefix + "sample-id?auth=private")
    private = ["authorization", "Api-Key", "X-Token", "X-Secret", "X-Signature", "X-Password"]
    headers = "\n".join(f"{name}: sample-value" for name in private)
    view = channel(headers=headers + "\nX-Region: north").build_preview({})
    assert view["url"] == prefix + "<redacted>"
    assert all(view["headers"][key] == "<redacted>" for key in private)
    assert view["headers"]["X-Region"] == "north"


@pytest.mark.parametrize("url", [
    "path-only", "https://", "http://localhost:8080",
    "https://user:private@x.org/path", "ftp://example.org/data?key=private",
])
def test_invalid_endpoints_do_not_disclose_credentials(channel, monkeypatch, url, transport):
    monkeypatch.setenv(ENV, url)
    with pytest.raises(ValueError) as failure:
        channel()
    assert "private" not in str(failure.value)
    transport.assert_not_awaited()


def test_get_encodes_values_individually(channel, transport, monkeypatch):
    monkeypatch.setenv(ENV, " https://notify.example.org/#{name}?q=#{summary} ")
    result = asyncio.run(channel().notify({"name": "A/B", "summary": "X &Y?#"}))
    assert result.sent
    request = transport.await_args
    assert request.args[1:] == ("GET", "https://notify.example.org/A%2FB?q=X%20%26Y%3F%23")
    assert "content" not in request.kwargs


@pytest.mark.parametrize("settings, status, hint", [
    ({"enabled": False}, Status.DISABLED, "disabled"),
    ({"url_env": None}, Status.SKIPPED, "url_env"),
    ({}, Status.SKIPPED, ENV),
])
def test_no_endpoint_or_disabled(channel, transport, output, monkeypatch, settings, status, hint):
    monkeypatch.delenv(ENV)
    result = asyncio.run(channel(**settings).notify({}))
    assert result.status == status and not result.sent
    assert hint in output.getvalue()
    transport.assert_not_awaited()


@pytest.mark.parametrize("template, override", [
    ({"card": {"blocks": ["#{summary}"]}}, None),
    (None, {"card": {"blocks": ["#{summary}"]}}),
    ("x=ignored", {"card": {"blocks": ["#{summary}"]}}),
])
def test_preview_and_post_share_rendering(channel, transport, template, override):
    sender = channel(request_body=template, headers="Authorization: sample\nX-Region: south")
    data = {"summary": '"Quoted"\n\n' + REFERENCES.format(SOURCE)}
    if override:
        data["_request_body_override"] = override
    view = sender.build_preview(data)
    transport.assert_not_awaited()
    assert asyncio.run(sender.notify(data)).sent
    request = transport.await_args
    assert request.args[1:] == ("POST", TARGET)
    assert body(request) == json.loads(view["body"]) == {
        "card": {"blocks": [f'"Quoted"\n\n**Sources**\n\n- [Report]({SOURCE})']}
    }
    assert view["headers"]["Content-Type"] == request.kwargs["headers"]["Content-Type"] == "application/json"
    assert view["headers"]["Authorization"] == "<redacted>"
    assert request.kwargs["headers"]["Authorization"] == "sample"
    assert request.kwargs["headers"]["X-Region"] == "south"


def test_form_request(channel, transport):
    sender = channel(request_body="message=#{summary}")
    asyncio.run(sender.notify({"summary": "Daily"}))
    request = transport.await_args
    assert request.args[1] == "POST"
    assert request.kwargs["headers"]["Content-Type"] == "application/x-www-form-urlencoded"
    assert request.kwargs["content"] == b"message=Daily"


@pytest.mark.parametrize("code, payload, status", [
    (204, "", Status.SUCCESS), (201, "ok", Status.SUCCESS),
    (200, '{"code":200}', Status.SUCCESS), (200, '{"errcode":0}', Status.SUCCESS),
    (200, '{"code":7,"msg":"invalid"}', Status.PLATFORM_FAILURE),
    (200, '{"ok":false,"error":"channel"}', Status.PLATFORM_FAILURE),
    (200, '{"errcode":11,"errmsg":"rejected"}', Status.PLATFORM_FAILURE),
    (400, "invalid", Status.HTTP_FAILURE), (503, "later", Status.HTTP_FAILURE),
])
def test_delivery_state(channel, transport, code, payload, status):
    transport.return_value = httpx.Response(code, text=payload)
    result = asyncio.run(channel().notify({}))
    assert (result.status, result.status_code) == (status, code)
    assert result.to_dict()["status"] == status.value
    assert result.to_dict()["sent"] == result.sent == (status == Status.SUCCESS)
    assert transport.await_count == 1


def test_parse_complete_response_before_limiting_error_detail(channel, transport, output):
    transport.return_value = httpx.Response(200, json={
        "padding": "p" * 2000, "code": 401, "msg": "[bold]denied[/bold]",
    })
    result = asyncio.run(channel().notify({}))
    assert result.status == Status.PLATFORM_FAILURE
    assert "[bold]denied[/bold]" in result.detail
    assert "[bold]denied[/bold]" in output.getvalue()


@pytest.mark.parametrize("problem, status, origin", [
    (httpx.ReadTimeout("slow"), Status.NETWORK_FAILURE, "timeout"),
    (httpx.ConnectError("gone"), Status.NETWORK_FAILURE, "connect"),
    (webhook.UnsafeURLError("blocked"), Status.NETWORK_FAILURE, "invalid_url"),
    (RuntimeError("bug"), Status.INTERNAL_FAILURE, "RuntimeError"),
])
def test_transport_failures_are_not_retried(channel, transport, problem, status, origin):
    transport.side_effect = problem
    result = asyncio.run(channel().notify({}))
    assert (result.status, result.error_type) == (status, origin)
    assert not result.sent and str(problem) in result.detail
    assert transport.await_count == 1


def test_shared_retry_allowance_accounts_for_unsent_items(channel, digest, transport):
    sender = channel(delivery="summary_and_items")
    transport.side_effect = [
        httpx.Response(429, headers={"Retry-After": "41"}), httpx.Response(200),
        httpx.Response(429, headers={"Retry-After": "20"}),
    ]
    results = asyncio.run(sender.send_daily_summary(*digest()))
    assert [r.status for r in results] == [
        Status.SUCCESS, Status.HTTP_FAILURE, Status.SKIPPED, Status.SKIPPED,
    ]
    assert results[1].status_code == 429
    assert transport.await_count == 3
    asyncio.sleep.assert_awaited_once_with(41)


@pytest.mark.parametrize("headers, delay", [({"Retry-After": "0"}, 0), ({}, 5)])
def test_retry_attempt_limit(channel, transport, headers, delay):
    transport.return_value = httpx.Response(429, headers=headers)
    result = asyncio.run(channel().notify({}))
    assert result.status == Status.HTTP_FAILURE and result.status_code == 429
    assert transport.await_count == 4
    assert asyncio.sleep.await_args_list == [call(delay)] * 3


@pytest.mark.parametrize("language, title, overview", [
    ("en", "Daily", "Overview"), ("zh", "日报", "总览"),
    ("ru", "ежедневный дайджест", "обзор"),
])
def test_digest_variables_and_local_titles(channel, digest, transport, language, title, overview):
    sender = channel(request_body={"kind": "#{message_kind}", "value": "#{summary}"})
    start = int(time.time())
    (message,) = sender.build_daily_summary_messages(*digest(language))
    assert start <= int(message["timestamp"]) <= int(time.time())
    assert message["message_title"].endswith(title)
    assert message["date"] == DAY and message["language"] == language
    assert (message["important_items"], message["all_items"]) == (3, 25)
    assert message["result"] == "success"
    (result,) = asyncio.run(sender.send_daily_summary(*digest(language)))
    assert result.sent and transport.await_count == 1
    assert body(transport.await_args) == {"kind": "summary", "value": "Field notes"}
    parts = channel(delivery="summary_and_items").build_daily_summary_messages(*digest(language))
    assert parts[0]["message_title"].endswith(overview)


@pytest.mark.parametrize("platform", ["generic", "wecom"])
@pytest.mark.parametrize("position", ["first", "last"])
def test_multipart_order_and_local_numbering(channel, digest, transport, platform, position):
    sender = channel(
        delivery="summary_and_items", overview_position=position, platform=platform,
        request_body={"title": "#{message_title}", "kind": "#{message_kind}"},
    )
    messages = sender.build_daily_summary_messages(*digest())
    overview, *items = messages if position == "first" else reversed(messages)
    assert overview["message_kind"] == "overview"
    assert all(f"Topic {n}" in overview["summary"] for n in (1, 2, 3))
    expected = [("bio", "Nature", 1, 1, 2), ("bio", "Nature", 3, 2, 2), ("geo", "Earth", 2, 1, 1)]
    for index, (message, group) in enumerate(zip(items, expected, strict=True), 1):
        profile, name, number, local, size = group
        assert message["message_kind"] == "item"
        assert (message["item_index"], message["item_count"]) == (index, 3)
        assert (message["profile_item_index"], message["profile_item_count"]) == (local, size)
        assert (message["item_profile"], message["item_profile_name"]) == (profile, name)
        assert message["item_title"] == f"Topic {number}" and message["item_score"] == 8
        assert message["item_url"] == f"https://example.org/n/{number}"
        assert f"Findings {number}" in message["summary"]
    results = asyncio.run(sender.send_daily_summary(*digest()))
    assert len(results) == 4 and all(r.sent for r in results)
    assert [body(r)["title"] for r in transport.await_args_list] == [m["message_title"] for m in messages]


@pytest.mark.parametrize("platform", ["generic", "wecom"])
def test_non_matching_language_is_skipped_before_dispatch(channel, digest, transport, platform):
    sender = channel(platform=platform, languages=["zh"])
    assert not sender.build_daily_summary_messages(*digest())
    assert asyncio.run(sender.send_daily_summary(*digest())) == []
    transport.assert_not_awaited()
    (result,) = asyncio.run(sender.send_daily_summary(*digest("zh")))
    assert result.sent and transport.await_count == 1


@pytest.mark.parametrize("platform", ["feishu", "lark"])
def test_collapsible_profiles_share_a_single_card(channel, digest, transport, platform):
    sender = channel(platform=platform, layout="collapsible",
                     request_body="ignored", delivery="summary_and_items")
    (result,) = asyncio.run(sender.send_daily_summary(*digest()))
    assert result.sent and transport.await_count == 1
    payload = body(transport.await_args)
    assert payload["msg_type"] == "interactive"
    card = payload["card"]
    assert card["schema"] == "2.0"
    intro, bio, first, second, geo, third = card["body"]["elements"]
    assert DAY in intro["content"]
    assert "Nature" in bio["content"] and "Earth" in geo["content"]
    for panel, label, item in [(first, 1, 1), (second, 2, 3), (third, 1, 2)]:
        assert panel["tag"] == "collapsible_panel" and panel["expanded"] is False
        assert panel["header"]["title"]["content"].startswith(f"{label}. Topic {item}")
        assert f"Findings {item}" in panel["elements"][0]["content"]
    (russian,) = sender.build_daily_summary_messages(*digest("ru"))
    assert "дайджест с панелями" in russian["message_title"]
    assert "Feishu/Lark" in russian["summary"]


@pytest.mark.parametrize("template", [None, {"reason": "#{summary}", "state": "#{result}"}])
def test_failure_fallback_card_and_explicit_template(channel, transport, template):
    sender = channel(platform="feishu", layout="collapsible", request_body=template)
    asyncio.run(sender.send_failure(DAY, "input unavailable"))
    assert transport.await_count == 1 and transport.await_args.args[1] == "POST"
    posted = body(transport.await_args)
    if template:
        assert posted["state"] == "failed" and "input unavailable" in posted["reason"]
    else:
        assert posted["msg_type"] == "interactive"
        assert "input unavailable" in posted["card"]["body"]["elements"][0]["content"]


def test_failed_generation_metadata(channel):
    sender = channel()
    sender.notify = AsyncMock()
    before = int(time.time())
    asyncio.run(sender.send_failure(DAY, "source unavailable"))
    sender.notify.assert_awaited_once()
    (message,) = sender.notify.await_args.args
    assert before <= int(message["timestamp"]) <= int(time.time())
    assert (message["date"], message["result"], message["message_kind"]) == (DAY, "failed", "failure")
    assert message["all_items"] == message["important_items"] == 0
    assert "source unavailable" in message["summary"]


@pytest.fixture
def robot(channel, monkeypatch):
    monkeypatch.setenv(ENV, "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=fixture")

    def build(**options):
        return channel(platform="wecom", headers="X-Region: east", **options)

    return build


def test_wecom_switches_at_rendered_utf8_limit(robot, digest, transport):
    sender = robot()
    prefix = f"NewsRadar {DAY} 日报\n\n"
    available = 4096 - len(prefix.encode())
    exact = "海" * (available // 3) + "." * (available % 3)
    (result,) = asyncio.run(sender.send_daily_summary(*digest("zh", exact)))
    assert result.sent and transport.await_count == 1
    assert body(transport.await_args) == {"msgtype": "markdown", "markdown": {"content": prefix + exact}}
    (message,) = sender.build_daily_summary_messages(*digest("zh", exact + "!"))
    preview = sender.build_preview(message)
    assert json.loads(preview["body"])["msgtype"] == "template_card"
    assert preview["wecom_attachment_upload"]["filename"] == f"NewsRadar-{DAY}-zh.md"
    assert "key=" not in preview["wecom_attachment_upload"]["url"]
    assert transport.await_count == 1


def test_wecom_upload_attached_before_one_card(robot, digest, transport):
    markdown = "天气" * 900
    transport.side_effect = [
        httpx.Response(200, json={"errcode": 0, "media_id": "fixture-doc"}),
        httpx.Response(200, json={"errcode": 0}),
    ]
    (result,) = asyncio.run(robot().send_daily_summary(*digest(summary=markdown)))
    assert result.sent
    upload, posted = transport.await_args_list
    url = urlsplit(upload.args[2])
    assert url.path == "/cgi-bin/webhook/upload_media"
    assert parse_qs(url.query) == {"key": ["fixture"], "type": ["file"]}
    assert upload.kwargs["files"]["media"][:2] == (f"NewsRadar-{DAY}-en.md", markdown.encode())
    assert upload.kwargs["headers"]["X-Region"] == posted.kwargs["headers"]["X-Region"] == "east"
    assert "Content-Type" not in upload.kwargs["headers"]
    assert posted.kwargs["headers"]["Content-Type"] == "application/json"
    assert posted.args[2].endswith("/webhook/send?key=fixture")
    card = body(posted)["template_card"]
    assert card["card_type"] == "text_notice"
    assert card["card_action"]["url"] == "https://example.org/n/1"
    attachment = card["horizontal_content_list"][-1]
    assert attachment["type"] == 2 and attachment["media_id"] == "fixture-doc"


@pytest.mark.parametrize("reply", [{"errcode": 0}, {"errcode": 9, "errmsg": "rejected"}])
def test_bad_upload_does_not_post_empty_card(robot, transport, digest, reply):
    transport.return_value = httpx.Response(200, json=reply)
    (result,) = asyncio.run(robot().send_daily_summary(*digest(summary="x" * 5000)))
    assert result.status == Status.PLATFORM_FAILURE
    assert transport.await_count == 1 and "files" in transport.await_args.kwargs


def test_hosted_digest_links_card_and_row_without_upload(robot, digest, transport):
    sender = robot(published_url="https://archive.example.org/#{year}/#{month}/#{day}/#{language}")
    (result,) = asyncio.run(sender.send_daily_summary(*digest("zh", "文" * 2000)))
    assert result.sent and transport.await_count == 1
    card = body(transport.await_args)["template_card"]
    link = card["horizontal_content_list"][-1]
    assert link["type"] == 1 and "media_id" not in link
    assert link["url"] == card["card_action"]["url"] == "https://archive.example.org/2026/05/06/zh"


def test_wecom_rejection_on_http_success(robot, digest, transport):
    transport.return_value = httpx.Response(200, json={"errcode": 100, "errmsg": "blocked"})
    (result,) = asyncio.run(robot().send_daily_summary(*digest()))
    assert result.status == Status.PLATFORM_FAILURE and "blocked" in result.detail
