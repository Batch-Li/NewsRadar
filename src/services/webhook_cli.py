"""Exercise webhook delivery using a small local briefing."""

import argparse
import asyncio
import json
import re
from datetime import datetime, timezone

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from ..ai.summarizer import DailySummarizer
from ..cli.arguments import add_data_dir_arguments, add_log_level_argument
from ..cli.icons import IconStyle, get_icons
from ..cli.logging import configure_logging
from ..models import (
    ClassificationResult,
    ContentAnalysis,
    ContentArtifact,
    ContentBlock,
    ContentItem,
    ProcessingResult,
    SourceType,
    WebhookConfig,
)
from ..storage.manager import ConfigError, StorageManager
from .webhook import WebhookNotifier

console = Console(stderr=True)
_PROFILE = "tech-news"


def _sample_processing(
    score: float, summary: str, tags: list[str], title_zh: str, summary_zh: str,
) -> ProcessingResult:
    translated = ContentArtifact(
        language="zh",
        title=title_zh,
        blocks=[ContentBlock(id="brief", title="摘要", content=summary_zh, primary=True)],
    )
    return ProcessingResult(
        classification=ClassificationResult(profile=_PROFILE, method="source_override"),
        analysis=ContentAnalysis(score=score, reason="Webhook preview", summary=summary, tags=tags),
        artifacts={"zh": translated},
    )


def _make_test_items() -> list[ContentItem]:
    published = datetime.now(timezone.utc)
    return [
        ContentItem(
            id="example-archive",
            source_type=SourceType.GITHUB,
            title="Sample project adds offline reading",
            url="https://example.com/releases/archive",
            profile=_PROFILE,
            published_at=published,
            processing=_sample_processing(
                9.0,
                "Readers can now save articles and open them later without a network connection.",
                ["offline", "releases"],
                "示例项目新增离线阅读",
                "读者可以保存文章，在没有网络连接时继续阅读。",
            ),
        ),
        ContentItem(
            id="example-search",
            source_type=SourceType.HACKERNEWS,
            title="How do you search a personal archive?",
            url="https://example.com/discussions/search",
            profile=_PROFILE,
            published_at=published,
            processing=_sample_processing(
                7.5,
                "Readers compare tags and full-text search for finding saved articles.",
                ["search", "discussion"],
                "如何检索个人收藏？",
                "读者分享了用标签和全文搜索查找收藏文章的经验。",
            ),
        ),
    ]


def _preview_field(label: str, value: object) -> None:
    if isinstance(value, (list, dict)):
        rendered = json.dumps(value, ensure_ascii=False, indent=2)
    else:
        rendered = str(value)
    line = Text(label + ": ", style="bold")
    line.append(rendered, style="not bold")
    console.print(line)


def _preview_message(
    notifier: WebhookNotifier, title: str, body: str, variables: dict, border_style: str,
) -> None:
    console.print(Panel(Text(body), title=Text(title), border_style=border_style))
    # The notifier owns URL and credential redaction for every supported platform.
    request = notifier.build_preview(variables)
    captions = {
        "url": "URL",
        "headers": "Headers",
        "body": "Request body",
        "wecom_attachment_upload": "WeCom attachment",
    }
    for field, label in captions.items():
        if request.get(field) is not None:
            _preview_field(label, request[field])


async def _run_test(
    webhook_config: WebhookConfig, lang: str, dry_run: bool,
    delivery_override: str | None = None, icon_style: IconStyle = "emoji",
) -> None:
    config = webhook_config
    if delivery_override is not None:
        config = config.model_copy(update={"delivery": delivery_override})
    notifier = WebhookNotifier(config, console=console, icons=get_icons(icon_style))
    summarizer = DailySummarizer()
    items = _make_test_items()
    date = datetime.now(timezone.utc).date().isoformat()
    summary = await summarizer.generate_summary(items, date, len(items), lang)
    inputs = (summary, items, len(items), date, lang, summarizer)
    if dry_run:
        console.print(Text(f"Webhook preview ({lang})", style="bold"))
        _preview_field("URL environment variable", config.url_env)
        _preview_field("Delivery", config.delivery)
        _preview_field("Platform", config.platform)
        _preview_field("Layout", config.layout)
        for variables in notifier.build_daily_summary_messages(*inputs):
            _preview_message(
                notifier=notifier,
                title=variables.get("message_title") or "NewsRadar",
                body=variables.get("summary") or "",
                variables=variables,
                border_style="green" if variables.get("message_kind") == "item" else "blue",
            )
        console.print("Preview complete. No notification was sent.")
        return

    results = await notifier.send_daily_summary(*inputs)
    if any(not result.sent for result in results):
        raise SystemExit(1)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="newsradar-webhook", description=__doc__)
    add_data_dir_arguments(parser)
    add_log_level_argument(parser)
    parser.add_argument("--lang", help="Language code, defaulting to the first AI language")
    parser.add_argument("--dry-run", action="store_true", help="Show the rendered request without sending")
    parser.add_argument("--delivery", choices=("summary", "summary_and_items"), help="Override delivery for this test")
    return parser.parse_args()


def main() -> None:
    options = _arguments()
    try:
        configure_logging(console, level=options.log_level)
        load_dotenv()
        storage = StorageManager(data_dir=options.data_dir, config_path=options.config)
        settings = storage.load_config()
        if not settings.webhook or not settings.webhook.enabled:
            console.print("Enable webhook.enabled before testing this channel.", style="yellow")
            raise SystemExit(1)
        language = options.lang or next(iter(settings.ai.languages), "en")
        asyncio.run(_run_test(
            settings.webhook, language, options.dry_run, options.delivery, settings.display.icon_style
        ))
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except Exception as exc:
        label = "Error loading configuration" if isinstance(exc, ConfigError) else "Error"
        detail = re.sub(r"https?://\S+", "<redacted-url>", str(exc), flags=re.IGNORECASE)
        console.print(Text(f"{label}: {detail}", style="red"))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
