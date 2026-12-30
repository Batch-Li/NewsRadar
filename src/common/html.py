"""Read human-facing text from syndicated HTML and typed Atom fields."""

from collections.abc import Iterator

from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import CData, PageElement


_BLOCKS = ("p", "div", "li", "pre", "blockquote", "tr", "h1", "h2", "h3", "h4", "h5", "h6")
_HTML_TYPES = {"html", "xhtml", "text/html", "application/xhtml+xml"}


def _between_blocks(node: PageElement) -> bool:
    return (
        type(node) is NavigableString
        and node.isspace()
        and getattr(node.previous_sibling, "name", None) in _BLOCKS
        and getattr(node.next_sibling, "name", None) in _BLOCKS
    )


def _segments(root: Tag) -> Iterator[str]:
    # A stack of child iterators keeps deeply nested markup off the Python call stack.
    stack = [(iter(root.children), "")]
    while stack:
        children, suffix = stack[-1]
        node = next(children, None)
        if node is None:
            stack.pop()
            if suffix:
                yield suffix
        elif isinstance(node, Tag):
            if node.name == "br":
                yield "\n"
                continue
            if node.name in _BLOCKS:
                previous = node.previous_sibling
                if previous is not None and previous.name not in _BLOCKS and not _between_blocks(previous):
                    yield "\n\n"
                closing = "\n\n"
            else:
                closing = " " if node.name in {"td", "th"} else ""
            stack.append((iter(node.children), closing))
        elif type(node) in {NavigableString, CData} and not _between_blocks(node):
            # Comments, scripts and styles have distinct BeautifulSoup string types.
            yield str(node)


def html_to_text(value: str) -> str:
    """Keep literal spacing and code indentation while separating readable blocks."""
    if "<" not in value and "&" not in value:
        return value
    tree = BeautifulSoup(value, "lxml")
    return "".join(_segments(tree)).replace("\xa0", " ").strip("\n")


def feed_text(value: object, media_type: object) -> str:
    if not isinstance(value, str):
        return ""
    kind = str(media_type).partition(";")[0].strip().lower()
    return html_to_text(value) if kind in _HTML_TYPES else value


def feed_field(entry: dict, field: str) -> str:
    """Use the content type of a copied feed field when no detail record exists."""
    value = entry.get(field)
    detail = entry.get(f"{field}_detail")
    if isinstance(detail, dict):
        return feed_text(value, detail.get("type"))

    content = entry.get("content")
    if isinstance(content, (list, tuple)):
        for part in content:
            if isinstance(part, dict) and part.get("value") == value:
                return feed_text(value, part.get("type"))
    return feed_text(value, None)
