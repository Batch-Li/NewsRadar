"""Validate links for display and quote them for use in Markdown."""

from urllib.parse import quote, urlsplit


def http_link(value: object) -> str | None:
    """Keep the author's spelling and escaped query string for a valid HTTP link."""
    text = str(value).strip()
    if any(ord(c) < 32 or ord(c) == 127 for c in text):
        return None
    try:
        link = urlsplit(text)
        if link.scheme not in {"http", "https"} or not link.hostname:
            return None
        # urllib parses and range-checks the port lazily.
        _ = link.port
    except ValueError:
        return None
    return text


def encode_digest_url(url: str) -> str:
    """Protect Markdown delimiters while preserving IPv6 brackets and existing escapes."""
    safe = ":/?#@!$&'*+,;=%"
    try:
        authority = urlsplit(url).netloc
    except ValueError:
        authority = ""
    prefix, _, tail = url.partition("//")
    if not authority or not tail.startswith(authority):
        return quote(url, safe=safe + "[]")
    head = prefix + "//" + authority
    return quote(head, safe=safe + "[]") + quote(tail[len(authority):], safe=safe)
