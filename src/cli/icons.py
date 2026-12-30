"""Map terminal events to glyphs, one row per event across all styles."""

from typing import Literal

IconStyle = Literal["emoji", "nerd", "ascii"]

_GLYPHS = {
    "start": ("🌅", "\uf04b", ">"),
    "date": ("📅", "\uf073", "#"),
    "fetch": ("🔍", "\uf002", ">"),
    "fetched": ("📥", "\uf019", "v"),
    "ai": ("🤖", "\uf544", "*"),
    "discussion": ("💬", "\uf086", ":"),
    "merge": ("🔗", "\uf0c1", ">"),
    "filter": ("⭐️", "\uf005", "*"),
    "balance": ("⚖️", "\uf24e", "="),
    "enrich": ("📚", "\uf518", "+"),
    "summary": ("📝", "\uf044", "="),
    "save": ("💾", "\uf0c7", ">"),
    "document": ("📄", "\uf15c", "#"),
    "email": ("📧", "\uf0e0", "@"),
    "webhook": ("🔔", "\uf0f3", "@"),
    "webhook_skip": ("🔕", "\uf1f6", "-"),
    "wechat": ("💚", "\uf1d7", "W"),
    "cleanup": ("🧹", "\uf51a", "-"),
    "tokens": ("🧮", "\uf1ec", "#"),
    "detail": ("•", "\uf444", "-"),
    "success": ("✅", "\uf058", "+"),
    "warning": ("⚠️", "\uf071", "!"),
    "error": ("❌", "\uf057", "x"),
}

_STYLES: tuple[IconStyle, ...] = ("emoji", "nerd", "ascii")
ICON_SETS: dict[IconStyle, dict[str, str]] = {
    style: {event: row[index] for event, row in _GLYPHS.items()}
    for index, style in enumerate(_STYLES)
}


def get_icons(style: IconStyle = "emoji") -> dict[str, str]:
    return ICON_SETS[style]
