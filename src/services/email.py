"""Deliver NewsRadar digests and apply subscription requests from a mailbox."""

import email
import html
import imaplib
import logging
import os
import re
import smtplib
import ssl
from contextlib import ExitStack, contextmanager, suppress
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.policy import default
from email.utils import formataddr, parseaddr
from typing import List
from urllib.parse import urlsplit

from markdown import Markdown
from markdown.treeprocessors import Treeprocessor
from rich.console import Console

from ..ai.localization import is_rtl
from ..ai.markdown_utils import MARKDOWN_BACKSLASH_RE, clean_app_summary_markdown
from ..models import EmailConfig

logger = logging.getLogger(__name__)

_LIST_ITEM = r"[ \t]*(?:[-*+]|\d+[.)])[ \t]+"
_LIST_AFTER_TEXT_RE = re.compile(
    rf"^(?!{_LIST_ITEM})([ \t]*\S[^\n]*)\n(?={_LIST_ITEM})", re.MULTILINE
)


def _escape_email_text(value: str) -> str:
    # Leave existing entities and Markdown's blockquote markers intact.
    return value.replace("<", "&lt;")


def _prepare_email_markdown(value: str) -> str:
    return _LIST_AFTER_TEXT_RE.sub(r"\1\n\n", _escape_email_text(value))


class _EmailElements(Treeprocessor):
    """Normalize the parsed document before Markdown serializes it."""

    def run(self, root):
        for node in root.iter("code"):
            # Code bypasses normal Markdown escapes. Undo its own encoding first,
            # then decode the text supplied by the summary writer exactly once.
            source = html.unescape(node.text or "")
            text = MARKDOWN_BACKSLASH_RE.sub(r"\1", html.unescape(source))
            node.text = html.escape(text, quote=False)

        for element, attribute in (("a", "href"), ("img", "src")):
            for node in root.iter(element):
                target = html.unescape(node.get(attribute, "")).strip()
                try:
                    scheme = urlsplit(target).scheme
                except ValueError:
                    scheme = None
                if scheme not in ("http", "https", "") and not (
                    element == "a" and scheme == "mailto"
                ):
                    node.attrib.pop(attribute, None)


def _render_email_markdown(value: str) -> str:
    renderer = Markdown()
    renderer.treeprocessors.register(_EmailElements(renderer), "email_elements", -1)
    return renderer.convert(value)


def _digest_parts(summary: str, config: EmailConfig, language: str):
    plain = clean_app_summary_markdown(summary)
    content = _render_email_markdown(_prepare_email_markdown(plain))
    if is_rtl(language):
        lang = html.escape(language, quote=True)
        content = f'<div class="rtl" dir="rtl" lang="{lang}">{content}</div>'

    footer = f"<p>Sent by {html.escape(config.sender_name)}</p>"
    if config.imap_enabled:
        address = html.escape(config.email_address)
        command = html.escape(config.unsubscribe_keyword)
        footer += (
            f'<p>To unsubscribe, send a new email to {address} '
            f'with the subject "{command}"</p>'
        )
    body = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body {{ max-width: 680px; margin: auto; padding: 20px; color: #243042;
       font: 16px/1.65 Arial, sans-serif; overflow-wrap: anywhere; }}
h1, h2, h3 {{ line-height: 1.3; color: #142035; }}
a {{ color: #1357a4; }}
blockquote {{ margin: 1em 0; border-inline-start: 3px solid #b2c8dd; padding-inline-start: 1em; }}
code {{ background: #eef3f7; padding: 2px 4px; }}
img {{ max-width: 100%; height: auto; }}
.rtl {{ direction: rtl; text-align: right; }}
.rtl blockquote {{ border-left: 0; border-right: 3px solid #b2c8dd; padding-right: 1em; }}
.footer {{ margin-top: 2em; border-top: 1px solid #d9e2eb; font-size: 13px; color: #53657b; }}
</style>
</head>
<body>
{content}
<div class="footer">{footer}</div>
</body>
</html>"""
    return MIMEText(plain, "plain", "utf-8"), MIMEText(body, "html", "utf-8")


def _find_subscriber(subscribers: List[str], address: str) -> str | None:
    key = address.casefold()
    return next((entry for entry in subscribers if entry.casefold() == key), None)


def _search_unseen_subject(mail: imaplib.IMAP4, keyword: str):
    if keyword.isascii() and keyword.isprintable():
        quoted = keyword.replace("\\", "\\\\").replace('"', '\\"')
        return mail.search(None, f'(UNSEEN SUBJECT "{quoted}")')

    # imaplib sends its literal separately from the ASCII command.
    mail.literal = keyword.encode("utf-8")
    try:
        return mail.search("UTF-8", "UNSEEN", "SUBJECT")
    finally:
        mail.literal = None


def _fetch_messages(mail: imaplib.IMAP4, message_ids: set[bytes]):
    for number in sorted(message_ids, key=int):
        status, parts = mail.fetch(number, "(RFC822)")
        if status != "OK":
            continue
        for part in parts:
            if isinstance(part, tuple) and len(part) == 2 and isinstance(part[1], bytes):
                yield email.message_from_bytes(part[1], policy=default)
                break


class EmailManager:
    def __init__(self, config: EmailConfig, console=None):
        self.config = config
        self.console = console if console is not None else Console()
        self.pwd = os.getenv(config.password_env)
        if config.enabled and not self.pwd:
            logger.warning("Email delivery credentials are unavailable")

    def check_subscriptions(self, storage_manager):
        cfg = self.config
        if not (cfg.enabled and cfg.imap_enabled and self.pwd):
            return

        keywords = (cfg.subscribe_keyword, cfg.unsubscribe_keyword)
        try:
            with ExitStack() as session:
                mail = imaplib.IMAP4_SSL(cfg.imap_server, cfg.imap_port)
                session.callback(mail.logout)
                mail.login(cfg.email_address, self.pwd)
                status, _ = mail.select("INBOX")
                if status != "OK":
                    logger.warning("Unable to select the subscription inbox")
                    return
                session.callback(mail.close)

                # SEARCH matches substrings and FETCH marks mail as read. Take
                # the union of both searches before reading the first message.
                pending = set()
                for keyword in keywords:
                    if not keyword.strip():
                        continue
                    status, rows = _search_unseen_subject(mail, keyword)
                    if status == "OK":
                        for row in rows:
                            if isinstance(row, bytes):
                                pending.update(n for n in row.split() if n.isdigit())

                for message in _fetch_messages(mail, pending):
                    self._apply_request(message, storage_manager)
        except Exception as error:
            logger.warning("Subscription check failed (%s)", type(error).__name__)

    def _apply_request(self, message, storage):
        subject = str(message.get("Subject", "")).strip().casefold()
        if not subject:
            return
        joining = subject == self.config.subscribe_keyword.strip().casefold()
        if not joining and subject != self.config.unsubscribe_keyword.strip().casefold():
            return

        _, sender = parseaddr(str(message.get("From", "")))
        if "@" not in sender:
            return
        current = _find_subscriber(storage.load_subscribers(), sender)
        if joining and current is None:
            storage.add_subscriber(sender)
            title = "Subscribed to NewsRadar"
            body = "You have been successfully subscribed to NewsRadar daily summaries."
        elif not joining and current is not None:
            storage.remove_subscriber(current)
            title = "Unsubscribed from NewsRadar"
            body = "You have been successfully unsubscribed from NewsRadar daily summaries."
        else:
            return
        self._send_reply(sender, title, body)

    def _open_smtp(self) -> smtplib.SMTP:
        host, port = self.config.smtp_server, self.config.smtp_port
        tls = ssl.create_default_context()
        if port == 465:
            return smtplib.SMTP_SSL(host, port, context=tls)
        server = smtplib.SMTP(host, port)
        try:
            server.ehlo()
            server.starttls(context=tls)
            server.ehlo()
            return server
        except Exception:
            with suppress(OSError):
                server.close()
            raise

    @contextmanager
    def _outbox(self):
        with self._open_smtp() as server:
            server.login(self.config.smtp_username or self.config.email_address, self.pwd)
            yield server

    def _deliver(self, server, message, recipient: str, subject: str) -> bool:
        sender = formataddr((self.config.sender_name, self.config.email_address))
        if any("\r" in field or "\n" in field for field in (subject, recipient, sender)):
            raise ValueError("Invalid email header")
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        refused = server.send_message(message)
        return not (isinstance(refused, dict) and refused)

    def send_daily_summary(
        self, summary_md: str, subject: str, subscribers: List[str], language: str = "en"
    ) -> int:
        if not subscribers or not self.config.enabled or not self.pwd:
            return 0
        accepted = 0
        try:
            parts = _digest_parts(summary_md, self.config, language)
            with self._outbox() as server:
                for recipient in subscribers:
                    try:
                        envelope = MIMEMultipart("alternative", _subparts=parts)
                        if self._deliver(server, envelope, recipient, subject):
                            accepted += 1
                    except Exception as error:
                        logger.warning("Digest delivery failed (%s)", type(error).__name__)
        except Exception as error:
            logger.warning("Email batch failed (%s)", type(error).__name__)
        return accepted

    def _send_reply(self, to_email: str, subject: str, body: str):
        if not self.config.enabled or not self.pwd:
            return
        try:
            with self._outbox() as server:
                self._deliver(server, MIMEText(body), to_email, subject)
        except Exception as error:
            logger.warning("Subscription reply failed (%s)", type(error).__name__)
