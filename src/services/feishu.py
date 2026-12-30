"""Feishu and Lark interactive messages, using the Card 2.0 schema."""

from typing import Any

from ..ai.localization import get_labels
from ..ai.markdown_utils import clean_app_summary_markdown
from ..ai.summarizer import DailySummarizer
from ..models import ContentItem


def _text(value: str) -> dict[str, str]:
    return dict(tag="plain_text", content=value)


def _markdown(content: str) -> dict[str, str]:
    return dict(tag="markdown", content=content)


def _card(title: str, elements: list[dict[str, Any]], **options: bool) -> dict[str, Any]:
    return {
        "msg_type": "interactive",
        "card": {
            "schema": "2.0",
            "config": {"wide_screen_mode": True, **options},
            "header": {"title": _text(title), "template": "blue"},
            "body": {"elements": elements},
        },
    }


TEXT_CARD_TEMPLATE = _card("#{message_title}", [_markdown("#{summary}")])


def _collapsible_panel(title: str, content: str) -> dict[str, Any]:
    chevron = dict(tag="standard_icon", token="down-small-ccm_outlined", size="16px 16px")
    return {
        "tag": "collapsible_panel",
        "expanded": False,
        "border": dict(color="grey", corner_radius="5px"),
        "header": {
            "title": _text(title),
            "icon": chevron,
            "icon_expanded_angle": -180,
            "icon_position": "right",
        },
        "elements": [_markdown(content)],
    }


def _overview(labels: dict[str, str], date: str, item_count: int, all_items_count: int) -> str:
    label = "overview_selected" if item_count else "collapsible_empty"
    description = labels[label].format(total=all_items_count, selected=item_count)
    paragraphs = [f"# {labels['header']} - {date}", f"> {description}"]
    if item_count:
        paragraphs.append(labels["collapsible_details"])
    return "\n\n".join(paragraphs)


def build_collapsible_message(
    important_items: list[ContentItem],
    all_items_count: int,
    date: str,
    lang: str,
    summarizer: DailySummarizer,
) -> dict[str, Any]:
    labels = get_labels(lang)
    title = labels["title_collapsible"].format(date=date)
    view = summarizer.build_view(important_items, lang)
    intro = _overview(labels, date, view.item_count, all_items_count)
    blocks: list[dict[str, Any]] = [_markdown(intro)]
    for section in view.groups:
        blocks.append(_markdown(f"## {section.name}"))
        for article in section.items:
            caption = f"{article.index}. {article.title}"
            if isinstance(article.score, (float, int)):
                caption += f" ⭐️ {article.score}/10"
            detail = summarizer.generate_webhook_item(
                article.item, lang, article.index, article.group_count,
                title=article.title, score=article.score,
            )
            blocks.append(_collapsible_panel(caption, clean_app_summary_markdown(detail)))

    return {
        "message_kind": "collapsible",
        "message_title": title,
        "summary": intro,
        "_request_body_override": _card(title, blocks, update_multi=True),
    }
