"""Read and rank NewsRadar subscriptions from a local or hosted catalog."""

import json
import os
import re
from dataclasses import dataclass
from operator import itemgetter
from pathlib import Path

import httpx

from .tag_aliases import get_tag_aliases, resolve_tag_alias

API_BASE_URL = os.getenv("NEWSRADAR_API_URL", "").strip().rstrip("/")
PRESETS_ENDPOINT = f"{API_BASE_URL}/api/presets" if API_BASE_URL else ""
REQUEST_TIMEOUT = 10


def _catalog_entry(record: dict) -> dict:
    kind = record.get("type", "rss")
    params = dict(record.get("config", {}))
    if kind == "rss" and record.get("name"):
        params.setdefault("name", record["name"])
    description = record.get("description", "")
    return {
        "type": kind,
        "description": description,
        "description_zh": record.get("description_zh", description),
        "tags": record.get("tags", []),
        "config": params,
    }


def _transform_api_response(api_data: dict) -> dict:
    domains = []
    for category in api_data.get("categories", []):
        name = category.get("name", "")
        domains.append({
            "id": category.get("id", "").lower().replace("_", "-"),
            "name": name,
            "name_zh": category.get("name_zh", name),
            "keywords": category.get("keywords", []),
            "sources": [_catalog_entry(item) for item in category.get("sources", [])],
        })
    return {"domains": domains}


def fetch_presets() -> dict | None:
    # The CLI may load environment variables after importing this module.
    endpoint = PRESETS_ENDPOINT
    if not endpoint:
        host = os.getenv("NEWSRADAR_API_URL", "").strip().rstrip("/")
        if not host:
            return None
        endpoint = f"{host}/api/presets"
    try:
        response = httpx.get(
            endpoint,
            headers={"Accept": "application/json"},
            follow_redirects=True,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, dict) and isinstance(payload.get("categories"), list):
            return _transform_api_response(payload)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        # The remote catalog is optional. Keep local presets available even
        # when the response is incomplete or the service is down.
        return None
    return None


def load_presets(presets_path: str = "data/presets.json", prefer_api: bool = True) -> dict:
    offline = os.getenv("NEWSRADAR_OFFLINE", "").strip().lower() in {"1", "true", "yes"}
    if prefer_api and not offline:
        remote = fetch_presets()
        if remote is not None:
            return remote
    path = Path(presets_path)
    if not path.is_file():
        raise FileNotFoundError(f"Presets file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _matches_input_term(term: str, tokens: set, input_lower: str) -> bool:
    """Require word boundaries for short Latin terms, including next to CJK."""
    word = term.lower()
    if word in tokens:
        return True
    if re.fullmatch("[a-z]{1,2}", word):
        return re.search(rf"(?<![a-z0-9]){word}(?![a-z0-9])", input_lower) is not None
    return bool(word) and word in input_lower


def _tag_matches_input(tag: str, tokens: set, input_lower: str) -> bool:
    key = resolve_tag_alias(tag)
    return any(
        _matches_input_term(name, tokens, input_lower)
        for name in {key, *get_tag_aliases(key)}
    )


# Source identity is independent of route, order, and presentation metadata.
# Unknown source kinds retain the entire configuration in the identity.
_ID_FIELDS = {
    "rss": ("url",),
    "github_repo": ("owner", "repo"),
    "github_user": ("username",),
    "reddit_user": ("username",),
    "reddit_subreddit": ("subreddit",),
    "telegram": ("channel",),
}


def _source_unique_key(source: dict) -> str:
    kind = source.get("type", "")
    params = source.get("config", {})
    if kind in _ID_FIELDS:
        value = "/".join(str(params.get(field, "")) for field in _ID_FIELDS[kind])
    else:
        value = json.dumps(params, sort_keys=True)
    namespace = "reddit" if kind == "reddit_subreddit" else kind
    return f"{namespace}:{value}"


def _catalog_sources(domains):
    """Preserve catalog order and attribute a repeated target to its first domain."""
    seen = set()
    for domain in domains:
        for source in domain.get("sources", []):
            key = _source_unique_key(source)
            if key in seen:
                continue
            seen.add(key)
            yield domain, dict(source, origin="preset")


def collect_sources_from_domains(matched_domains: list[tuple[dict, float]]) -> list[dict]:
    domains = (domain for domain, _ in matched_domains)
    return [source for _, source in _catalog_sources(domains)]


@dataclass(frozen=True)
class _Query:
    text: str
    words: set[str]

    @classmethod
    def parse(cls, user_input: str) -> "_Query":
        normalized = user_input.lower()
        return cls(normalized, set(normalized.split()))

    def hits(self, terms) -> int:
        return sum(
            _matches_input_term(term, self.words, self.text)
            for term in terms if isinstance(term, str)
        )

    def domain_score(self, domain: dict) -> float:
        # Measure the fraction of domain vocabulary covered by the query.
        keywords = domain.get("keywords", [])
        tags = (
            tag for entry in domain.get("sources", []) for tag in entry.get("tags", [])
        )
        weight = self.hits(keywords) + 0.3 * self.hits(tags)
        return min(1.0, weight / max(1, len(keywords)))

    def source_score(self, keywords: int, source: dict) -> float:
        # Measure the fraction of the reader's interests covered by the entry.
        tags = sum(
            _tag_matches_input(tag, self.words, self.text)
            for tag in source.get("tags", []) if isinstance(tag, str)
        )
        description = (source.get("description") or "").lower()
        common = self.words.intersection(description.split())
        mentions = sum(len(word) >= 3 for word in common)
        weight = keywords + 0.5 * tags + 0.3 * mentions
        return min(1.0, weight / max(1, len(self.words)))


def match_domains(
    user_input: str, presets: dict, threshold: float = 0.1
) -> list[tuple[dict, float]]:
    query = _Query.parse(user_input)
    results = [
        (domain, score)
        for domain in presets.get("domains", [])
        if (score := query.domain_score(domain)) >= threshold
    ]
    return sorted(results, key=itemgetter(1), reverse=True)


def match_sources(
    user_input: str, presets: dict, threshold: float = 0.1
) -> list[tuple[dict, float]]:
    query = _Query.parse(user_input)
    ranked = []
    current = None
    for domain, candidate in _catalog_sources(presets.get("domains", [])):
        if domain is not current:
            current = domain
            keywords = query.hits(domain.get("keywords", []))
        score = query.source_score(keywords, candidate)
        if score >= threshold:
            ranked.append((candidate, score))
    return sorted(ranked, key=itemgetter(1), reverse=True)
