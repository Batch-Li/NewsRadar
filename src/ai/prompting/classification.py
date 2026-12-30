"""Select one editorial profile from the routing candidates."""

from ...models import ContentItem
from ...processing.content import render_visible_content
from ...processing.profiles import ProfileRegistry
from .common import UNTRUSTED_INPUT_RULE, item_header

_EXCERPT_LIMIT = 2000


def classification_system_prompt() -> str:
    return (
        "Route one item using the supplied profile catalog. Pick the profile that "
        "best serves the main question answered by the item. Read the inclusion "
        "and exclusion criteria together. Incidental keywords and the publisher's "
        "usual subject carry less weight than the excerpt. Choose exactly one "
        "listed ID even if the fit is weak. Express uncertainty through confidence. "
        "Respond in JSON only.\n\n"
        + UNTRUSTED_INPUT_RULE
    )


def classification_user_prompt(
    item: ContentItem,
    profiles: ProfileRegistry,
    profile_ids: tuple[str, ...] | None = None,
) -> str:
    choices = (
        profiles.profiles
        if profile_ids is None
        else tuple(profiles.get(key) for key in profile_ids)
    )
    catalog = [
        f"## {profile.id}: {profile.definition.name}\n\n{profile.match_prompt}"
        for profile in choices
    ]
    visible = render_visible_content(item.content, item.comments, item.source_type)
    excerpt = visible.strip()[:_EXCERPT_LIMIT] or "No excerpt available."
    return "\n\n".join((
        "# Candidate profiles",
        *catalog,
        "# Item",
        f"{item_header(item)}\nExcerpt: {excerpt}",
        'Return:\n{"profile":"<catalog ID>","confidence":0.5,"reason":"<brief evidence for the match>"}'
        "\nReplace all example values. Use a numeric confidence between 0 and 1.",
    ))
