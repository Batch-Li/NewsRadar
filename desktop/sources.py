"""Build desktop subscriptions from the same source models as the CLI."""

from collections import Counter
import re
from urllib.parse import urlsplit

from src.models import CategoryGroupConfig, Config, ProfileSettingsConfig, SourcesConfig
from src.scrapers.china_trends import CHART_NAMES

CHARTS = [source.value for source in CHART_NAMES]
FEEDS = ["twitter", "reddit", "github", "hackernews", "rss", "telegram", "bluesky",
         "mastodon", "google_news", "gdelt"]
PLATFORMS = CHARTS + FEEDS
PUBLIC_FEEDS = ["twitter", "reddit", "github", "hackernews"]
APIFY_ENV = "NEWSRADAR_DESKTOP_APIFY"


def split(text: str):
    return list(dict.fromkeys(value.strip() for value in re.split(r"[,，\n]+", text) if value.strip()))


def add_feeds(config: Config, prefs):
    enabled = set(prefs.sources)
    take = prefs.take
    routes = {"profile": "tech-news"}
    sources = config.sources.model_dump()
    if "twitter" in enabled:
        public = prefs.public_feed("twitter")
        sources["twitter"] = dict(
            mode="trends" if public else "apify",
            users=[] if public else [u.lstrip("@") for u in split(prefs.xUsers)],
            keywords=[] if public else split(prefs.xKeywords),
            apify_token_env=APIFY_ENV, fetch_limit=take, category="twitter", **routes,
            fetch_reply_text=not public and prefs.xReplies, max_tweets_to_expand=3,
        )
    if "reddit" in enabled:
        public = prefs.public_feed("reddit")
        sources["reddit"] = dict(
            public_hot=public,
            subreddits=[dict(subreddit=s.removeprefix("r/"), fetch_limit=take, min_score=0,
                             category="reddit", **routes) for s in (["popular"] if public else split(prefs.reddit))],
            users=[] if public else [dict(username=s.removeprefix("u/"), fetch_limit=take, category="reddit", **routes)
                   for s in split(prefs.redditUsers)], fetch_comments=3 if prefs.comments else 0,
        )
    if "github" in enabled:
        repos = [] if prefs.public_feed("github") else split(prefs.github)
        if any(not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) for repo in repos):
            raise ValueError("github")
        sources["github"] = [
            dict(type="repo_releases", owner=repo.split("/")[0], repo=repo.split("/")[1],
                 category="github", **routes) for repo in repos
        ] or [dict(type="trending", category="github", **routes)]
    if "hackernews" in enabled:
        sources["hackernews"] = dict(enabled=True, front_page=prefs.public_feed("hackernews"),
                                     fetch_top_stories=take, min_score=0,
                                     category="hackernews", **routes)
    if "rss" in enabled:
        urls = [line.strip() for line in prefs.rss.splitlines() if line.strip()] or ["https://feeds.bbci.co.uk/news/world/rss.xml"]
        if any(urlsplit(url).username is not None for url in urls):
            raise ValueError("rss")
        sources["rss"] = [dict(name=urlsplit(url).hostname, url=url, category="rss",
                               profile="tech-blog") for url in urls]
    if "telegram" in enabled:
        sources["telegram"] = dict(channels=[
            dict(channel=c.lstrip("@"), fetch_limit=take, category="telegram", **routes)
            for c in split(prefs.telegram) or ["telegram"]
        ])
    if "bluesky" in enabled:
        sources["bluesky"] = dict(enabled=True, users=[
            dict(handle=s.lstrip("@"), fetch_limit=take, **routes) for s in split(prefs.bluesky) or ["bsky.app"]
        ])
    if "mastodon" in enabled:
        sources["mastodon"] = dict(enabled=True, accounts=[
            dict(acct=s, fetch_limit=min(take, 40), category="mastodon", **routes)
            for s in split(prefs.mastodon) or ["mastodon@mastodon.social"]
        ])
    if "google_news" in enabled:
        sources["google_news"] = dict(enabled=True, query=prefs.google or "AI", max_results=take,
                                      category="google_news", **routes)
    if "gdelt" in enabled:
        sources["gdelt"] = dict(enabled=True, query=prefs.gdelt or "artificial intelligence", max_records=take, category="gdelt", **routes)
    config.sources = SourcesConfig.model_validate(sources)
    for profile in ["tech-news", "tech-blog"]:
        config.processing.profile_settings[profile] = ProfileSettingsConfig(threshold=prefs.threshold)
    for name in enabled.intersection(FEEDS):
        config.digest.category_groups[name] = CategoryGroupConfig(categories=[name], limit=prefs.limit)


def bounded_items(items, take):
    counts = Counter()
    for item in items:
        name = item.source_type.value
        if counts[name] < take:
            counts[name] += 1
            if name in FEEDS:
                item.metadata["category"] = name
            yield item
