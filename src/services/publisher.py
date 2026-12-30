"""Publish each language independently, archiving before delivery."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone

from rich.console import Console

from ..ai.summarizer import DailySummarizer
from ..models import Config, ContentItem
from ..processing import ProfileRegistry
from ..storage.manager import StorageManager
from .email import EmailManager
from .pages import save_pages_post
from .webhook import WebhookNotifier
from .wechat import WeChatNotifier


@dataclass(frozen=True)
class DeliveryCount:
    sent: int
    expected: int


@dataclass
class PublishedDigest:
    language: str
    pages_saved: bool | None
    deliveries: dict[str, DeliveryCount] = field(default_factory=dict)


def localized_items(items: list[ContentItem], language: str) -> list[ContentItem]:
    """Select complete language variants without changing item identity or order."""
    return [
        story for story in items
        if story.processing is not None and language in story.processing.artifacts
    ]


class DigestPublisher:
    def __init__(
        self,
        config: Config,
        storage: StorageManager,
        profiles: ProfileRegistry,
        console: Console,
        icons: dict[str, str],
    ):
        self.storage = storage
        self.console = console
        self.icons = icons
        self.languages = config.ai.languages
        self.summarizer = DailySummarizer(
            profile_names=profiles.names, profile_order=profiles.digest_order(config.digest)
        )
        self.email = None
        self.webhook = None
        self.wechat = None
        if config.email and config.email.enabled:
            self.email = EmailManager(config.email, console=console)
        if config.webhook and config.webhook.enabled:
            self.webhook = WebhookNotifier(config.webhook, console=console, icons=icons)
        if config.wechat and config.wechat.enabled:
            self.wechat = WeChatNotifier(config.wechat, storage, console=console, icons=icons)

    def _log(self, icon: str, message: str) -> None:
        self.console.print(self.icons.get(icon, ""), message, markup=False)

    def check_subscriptions(self) -> None:
        if self.email and self.email.config.imap_enabled:
            self._log("email", "Checking for new email subscriptions...")
            self.email.check_subscriptions(self.storage)

    async def publish(
        self,
        items: list[ContentItem],
        *,
        total_fetched: int,
        date: str,
        copy_for_pages: bool = False,
    ) -> list[PublishedDigest]:
        published = []
        for lang in self.languages:
            selected = localized_items(items, lang)
            summary = await self.summarizer.generate_summary(
                selected, date, total_fetched, language=lang
            )
            path = self.storage.save_daily_summary(date, summary, language=lang)
            self._log("save", f"Saved {lang.upper()} summary to: {path}")
            copied = self._publish_pages(summary, date, lang) if copy_for_pages else None
            digest = PublishedDigest(lang, copied)
            await self._deliver(digest, summary, selected, total_fetched, date)
            published.append(digest)
        return published

    def _publish_pages(self, summary: str, date: str, lang: str) -> bool:
        try:
            post = save_pages_post(summary, date, lang)
        except Exception as error:
            self._log("warning", f"Failed to copy {lang.upper()} summary to Pages ({type(error).__name__})")
            return False
        self._log("document", f"Copied {lang.upper()} summary to local Jekyll post: {post}")
        return True

    @contextmanager
    def _attempt(self, channel: str, digest: PublishedDigest | None = None) -> Iterator[None]:
        """Keep transport errors local to a channel. Never log request details."""
        try:
            yield
        except Exception as error:
            if digest is not None:
                digest.deliveries.setdefault(channel, DeliveryCount(0, 1))
            self._log("warning", f"{channel} delivery failed ({type(error).__name__})")

    async def _deliver(
        self,
        digest: PublishedDigest,
        summary: str,
        selected: list[ContentItem],
        total: int,
        date: str,
    ) -> None:
        lang = digest.language
        counts = digest.deliveries
        if self.email:
            with self._attempt("Email", digest):
                recipients = self.storage.load_subscribers()
                counts["Email"] = DeliveryCount(0, len(recipients))
                subject = f"NewsRadar Summary ({lang.upper()}) - {date}"
                self._log("email", f"Sending {lang.upper()} email summary...")
                sent = self.email.send_daily_summary(summary, subject, recipients, language=lang)
                counts["Email"] = DeliveryCount(sent or 0, len(recipients))

        if self.webhook:
            with self._attempt("Webhook", digest):
                responses = await self.webhook.send_daily_summary(
                    summary=summary,
                    important_items=selected,
                    all_items_count=total,
                    date=date,
                    lang=lang,
                    summarizer=self.summarizer,
                )
                counts["Webhook"] = DeliveryCount(sum(r.sent for r in responses), len(responses))

        if self.wechat:
            with self._attempt("WeChat", digest):
                result = await self.wechat.send_daily_summary(summary, lang)
                counts["WeChat"] = DeliveryCount(int(result.sent), int(not result.language_filtered))

    async def notify_failure(self, error: Exception) -> None:
        today = datetime.now(timezone.utc).date().isoformat()
        for channel, transport in (("Webhook", self.webhook), ("WeChat", self.wechat)):
            if transport:
                with self._attempt(channel):
                    await transport.send_failure(date=today, error_message=str(error))
