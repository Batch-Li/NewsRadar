"""Mail transport, MIME rendering and subscription processing in memory."""

import imaplib
import smtplib
import ssl
from email import message_from_bytes, policy
from email.message import EmailMessage
from io import StringIO
from types import SimpleNamespace
from unittest.mock import ANY, MagicMock, Mock, call

import pytest
from rich.console import Console

from src.models import EmailConfig
from src.services.email import EmailManager

FROM = "news@example.org"
READER = "reader@example.org"
PASSWORD_ENV = "NEWSRADAR_TEST_SMTP_PASSWORD"


@pytest.fixture(autouse=True)
def servers(monkeypatch):
    monkeypatch.setenv(PASSWORD_ENV, "example-value")
    relay = MagicMock()
    relay.__enter__.return_value = relay
    relay.send_message.return_value = {}
    mailbox = MagicMock()
    mailbox.select.return_value = ("OK", [b"0"])
    mailbox.search.return_value = ("OK", [b""])
    mailbox.literal = None
    for owner, name, server in [
        (smtplib, "SMTP", relay), (smtplib, "SMTP_SSL", relay),
        (imaplib, "IMAP4_SSL", mailbox),
    ]:
        monkeypatch.setattr(owner, name, Mock(return_value=server))
    return SimpleNamespace(smtp=relay, imap=mailbox)


def manager(**changes):
    settings = {
        "enabled": True,
        "smtp_server": "relay.example.org",
        "imap_server": "inbox.example.org",
        "email_address": FROM,
        "password_env": PASSWORD_ENV,
        **changes,
    }
    return EmailManager(EmailConfig(**settings), console=Console(file=StringIO()))


def parse_message(sent):
    return message_from_bytes(sent.args[0].as_bytes(), policy=policy.default)


@pytest.fixture
def deliver(servers):
    def send(text, language="en", **changes):
        count = manager(**changes).send_daily_summary(text, "News of the day", [READER], language)
        assert count == 1
        parsed = parse_message(servers.smtp.send_message.call_args)
        return parsed.get_body(preferencelist=("html",)).get_content()

    return send


@pytest.mark.parametrize("username", ["relay-user", None])
def test_implicit_tls_identity_and_envelope(servers, username):
    sender = manager(smtp_username=username, sender_name="阅读室, Morning")
    assert sender.send_daily_summary("头条", "本期摘要", [READER]) == 1
    smtplib.SMTP.assert_not_called()
    smtplib.SMTP_SSL.assert_called_once_with("relay.example.org", 465, context=ANY)
    assert isinstance(smtplib.SMTP_SSL.call_args.kwargs["context"], ssl.SSLContext)
    servers.smtp.login.assert_called_once_with(username or FROM, "example-value")
    servers.smtp.starttls.assert_not_called()
    parsed = parse_message(servers.smtp.send_message.call_args)
    assert parsed["To"] == READER and parsed["Subject"] == "本期摘要"
    (author,) = parsed["From"].addresses
    assert (author.display_name, author.addr_spec) == ("阅读室, Morning", FROM)
    assert parsed.get_content_type() == "multipart/alternative"
    for media in ("plain", "html"):
        assert "头条" in parsed.get_body(preferencelist=(media,)).get_content()


def test_one_recipient_refusal_does_not_stop_remaining_deliveries(servers):
    addresses = ["one@example.org", "two@example.org", "three@example.org"]
    refusal = smtplib.SMTPRecipientsRefused({addresses[1]: (550, b"rejected")})
    servers.smtp.send_message.side_effect = [{}, refusal, {}]
    count = manager().send_daily_summary("body", "report", addresses)
    assert count == 2
    messages = [parse_message(c) for c in servers.smtp.send_message.call_args_list]
    assert [mail["To"] for mail in messages] == addresses
    assert all("Cc" not in mail and "Bcc" not in mail for mail in messages)


def test_empty_list_avoids_connection_and_connection_failure_sends_nothing(servers):
    sender = manager()
    assert sender.send_daily_summary("Today", "Report", []) == 0
    smtplib.SMTP_SSL.assert_not_called()
    smtplib.SMTP_SSL.side_effect = OSError("offline")
    assert sender.send_daily_summary("Today", "Report", [READER]) == 0
    servers.smtp.send_message.assert_not_called()


@pytest.mark.parametrize("port", [25, 587])
def test_explicit_tls_is_negotiated_before_credentials(servers, port):
    manager(smtp_port=port).send_daily_summary("Today", "Report", [READER])
    smtplib.SMTP.assert_called_once_with("relay.example.org", port)
    smtplib.SMTP_SSL.assert_not_called()
    methods = [event[0] for event in servers.smtp.method_calls]
    assert methods.index("starttls") < methods.index("login") < methods.index("send_message")
    assert isinstance(servers.smtp.starttls.call_args.kwargs["context"], ssl.SSLContext)


def test_unusable_tls_connection_is_closed_without_login(servers):
    servers.smtp.starttls.side_effect = ssl.SSLError("handshake failed")
    with pytest.raises(ssl.SSLError):
        manager(smtp_port=587)._open_smtp()
    servers.smtp.close.assert_called_once()
    servers.smtp.login.assert_not_called()


@pytest.mark.parametrize("language", ["ar", "fa-IR", "he", "ur"])
def test_direction_only_wraps_the_digest(deliver, language):
    html = deliver("> النص", language)
    assert 'dir="rtl"' in html and f'lang="{language}"' in html
    assert html.index('dir="rtl"') < html.index("النص") < html.index('class="footer"')
    assert "border-right" in html


@pytest.mark.parametrize("imap", [True, False])
def test_footer_reflects_subscription_support(deliver, imap):
    html = deliver("Welcome", imap_enabled=imap, unsubscribe_keyword="LEAVE-LIST")
    assert 'dir="rtl"' not in html
    assert ("LEAVE-LIST" in html) is imap
    if imap:
        assert FROM in html


def test_markdown_emphasis_and_literal_html_are_distinct(deliver):
    html = deliver("**Title**\n\n<script>alert(1)</script>\n\n<img src=x onerror=bad>")
    assert "<strong>Title</strong>" in html
    assert "<script" not in html and "<img" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=bad&gt;" in html


def test_code_and_entities_survive_one_escape_pass(deliver):
    html = deliver("AT&amp;T &amp; B &lt; C\n\n`<i>sample</i>`\n\n\\*plain\\*")
    assert "AT&amp;T &amp; B &lt; C" in html and "&amp;amp;" not in html
    assert "<code>&lt;i&gt;sample&lt;/i&gt;</code>" in html
    assert "*plain*" in html and "<i>sample</i>" not in html


@pytest.mark.parametrize("target, link", [
    ("https://example.org/entry", True), ("javascript:alert(1)", False),
    ("https:///missing", False), ("data:text/html,t", False),
])
def test_summary_disclosure_becomes_a_safe_reference_list(deliver, target, link):
    text = (
        '<a id="item-1"></a>\n## Article\n\n'
        '<details>\n<summary>Bibliography</summary>\n<ul><li>'
        f'<a href="{target}">Archive</a></li></ul>\n</details>'
    )
    html = deliver(text)
    assert "item-1" not in html and "<details>" not in html
    assert "Bibliography" in html and "Archive" in html
    assert (f'href="{target}"' in html) is link
    if not link:
        assert target not in html


def test_smtp_only_mode_never_opens_inbox():
    manager(imap_enabled=False).check_subscriptions(Mock())
    imaplib.IMAP4_SSL.assert_not_called()


def incoming(subject, sender=READER):
    message = EmailMessage()
    message["From"] = f"Reader <{sender}>"
    message["Subject"] = subject
    message.set_content("Text in the body is irrelevant.")
    return message.as_bytes()


@pytest.fixture
def mailbox(servers):
    """Simulate overlapping searches and the seen flag set by an RFC822 fetch."""
    records = {}
    read = set()
    queries = []
    subscribers = []
    storage = Mock()
    storage.load_subscribers.side_effect = subscribers.copy
    storage.add_subscriber.side_effect = subscribers.append
    storage.remove_subscriber.side_effect = subscribers.remove
    inbox = servers.imap

    def search(charset, *criteria):
        queries.append((charset, criteria, inbox.literal))
        return "OK", [b" ".join(index for index in records if index not in read)]

    def fetch(index, fields):
        read.add(index)
        return "OK", [(index + b" (RFC822)", records[index]), b")"]

    inbox.search.side_effect = search
    inbox.fetch.side_effect = fetch
    inbox.select.return_value = "OK", [b"20"]
    return SimpleNamespace(records=records, subscribers=subscribers, storage=storage,
                           queries=queries, client=inbox)


def test_overlapping_subject_searches_finish_before_fetch_and_use_numeric_order(mailbox, servers):
    mailbox.records.update({
        b"10": incoming("Unsubscribe"),
        b"2": incoming("SUBSCRIBE"),
        b"11": incoming("SUBSCRIBE", "other@example.org"),
    })
    manager().check_subscriptions(mailbox.storage)
    client = mailbox.client
    methods = [c[0] for c in client.method_calls if c[0] in ("search", "fetch")]
    assert methods == ["search", "search", "fetch", "fetch", "fetch"]
    assert [c.args[0] for c in client.fetch.call_args_list] == [b"2", b"10", b"11"]
    assert mailbox.subscribers == ["other@example.org"]
    assert servers.smtp.send_message.call_count == 3
    client.logout.assert_called_once()


@pytest.mark.parametrize("subject", ["Re: SUBSCRIBE", "subscription", "please unsubscribe", "Join"])
def test_search_match_alone_cannot_change_subscriptions(mailbox, servers, subject):
    mailbox.records[b"7"] = incoming(subject)
    manager().check_subscriptions(mailbox.storage)
    mailbox.storage.add_subscriber.assert_not_called()
    mailbox.storage.remove_subscriber.assert_not_called()
    servers.smtp.send_message.assert_not_called()


def test_encoded_subject_and_non_ascii_search_literals(mailbox):
    mailbox.records[b"3"] = incoming("订阅")
    assert b"=?utf-8?" in mailbox.records[b"3"].lower()
    manager(subscribe_keyword="订阅", unsubscribe_keyword="退订").check_subscriptions(mailbox.storage)
    assert mailbox.queries == [
        ("UTF-8", ("UNSEEN", "SUBJECT"), word.encode()) for word in ("订阅", "退订")
    ]
    assert mailbox.subscribers == [READER]


def test_sender_matching_deduplicates_and_removes_original_case(mailbox):
    original = "Reader@Example.ORG"
    mailbox.subscribers.append(original)
    mailbox.records.update({b"1": incoming("subscribe"), b"2": incoming("UNSUBSCRIBE")})
    manager().check_subscriptions(mailbox.storage)
    mailbox.storage.add_subscriber.assert_not_called()
    assert mailbox.storage.remove_subscriber.call_args_list == [call(original)]
    assert not mailbox.subscribers


def test_search_failure_still_ends_the_mailbox_session(mailbox):
    mailbox.client.search.side_effect = imaplib.IMAP4.error("search failed")
    manager().check_subscriptions(mailbox.storage)
    mailbox.client.fetch.assert_not_called()
    mailbox.client.logout.assert_called_once()
