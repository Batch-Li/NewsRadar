"""Category and processing route must survive each source's input format."""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from bs4 import BeautifulSoup

from src import models
from src.scrapers.github import GitHubScraper
from src.scrapers.hackernews import HackerNewsScraper
from src.scrapers.reddit import RedditScraper
from src.scrapers.telegram import TelegramScraper
from src.scrapers.twitter import TwitterScraper


SINCE = datetime(2025, 5, 1, tzinfo=timezone.utc)
DATE = "2025-06-01T13:00:00Z"
HEADLINE = "Cartographers publish new maps of the lunar surface"


@pytest.fixture(params=[{}, {"category": "Space", "profile": ["science-news", "tech-blog"]}])
def route(request):
    return request.param


def verify(item, route):
    assert item is not None
    assert item.metadata["category"] == route.get("category")
    assert item.profile == route.get("profile")


def offline_http(**payload):
    request = httpx.Request("GET", "https://archive.example/")
    response = httpx.Response(200, request=request, **payload)
    return Mock(get=AsyncMock(return_value=response))


def test_story_with_no_discussion(route):
    hn = HackerNewsScraper(models.HackerNewsConfig(**route), Mock())
    story = dict(id=31, by="gail", score=115, time=1750000000, title=HEADLINE)
    verify(hn._parse_story(story, []), route)


def test_repository_watch(route):
    feed = models.GitHubSourceConfig(type="user_events", username="sun", **route)
    event = {
        "id": "100", "type": "WatchEvent", "created_at": DATE,
        "actor": {"login": "sun"}, "repo": {"name": "moon/tiles"},
        "payload": {"action": "started"},
    }
    verify(GitHubScraper([feed], Mock())._parse_event(event, feed), route)


def test_repository_release(route):
    feed = models.GitHubSourceConfig(type="repo_releases", owner="moon", repo="tiles", **route)
    release = {
        "id": 101, "tag_name": "v2", "name": "Second edition", "published_at": DATE,
        "html_url": "https://github.com/moon/tiles/releases/tag/v2",
        "body": HEADLINE, "author": {"login": "sun"},
    }
    gh = GitHubScraper([feed], offline_http(json=[release]))
    gh._get_headers = Mock(return_value={})
    [entry] = asyncio.run(gh._fetch_repo_releases(feed, SINCE))
    verify(entry, route)


@pytest.mark.parametrize("by_author", [True, False])
def test_reddit_listing(route, by_author):
    post = {
        "id": "px4", "title": HEADLINE, "author": "sun", "subreddit": "moon",
        "score": 810, "num_comments": 0, "created_utc": 1750000000,
        "permalink": "/r/moon/comments/px4/tiles/", "url": "https://atlas.example/tiles",
    }
    http = offline_http(json={"data": {"children": [{"kind": "t3", "data": post}]}})
    reddit = RedditScraper(models.RedditConfig(fetch_comments=0), http)
    if by_author:
        fetch = reddit._fetch_user(models.RedditUserConfig(username="sun", **route), SINCE)
    else:
        reddit._fetch_subreddit_html = AsyncMock(return_value=None)
        feed = models.RedditSubredditConfig(subreddit="moon", **route)
        fetch = reddit._fetch_subreddit(feed, SINCE)
    [entry] = asyncio.run(fetch)
    verify(entry, route)


def test_reddit_atom_fallback(route):
    xml = f"""<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><id>t3_px4</id><title>{HEADLINE}</title><updated>{DATE}</updated>
        <link href="https://www.reddit.com/r/moon/comments/px4/tiles/" />
        <author><name>/u/sun</name></author><content type="text">Tile set</content>
      </entry>
    </feed>"""
    reddit = RedditScraper(models.RedditConfig(fetch_comments=0), offline_http(text=xml))
    feed = models.RedditSubredditConfig(subreddit="moon", **route)
    [entry] = asyncio.run(reddit._fetch_subreddit_rss(feed, SINCE))
    verify(entry, route)
    assert entry.metadata["fallback"] == "rss"


@pytest.mark.parametrize("whole_channel", [False, True])
def test_telegram_html(route, whole_channel):
    channel = models.TelegramChannelConfig(channel="atlas", **route)
    reader = TelegramScraper(models.TelegramConfig(channels=[channel]), Mock())
    html = f"""<div class="tgme_widget_message_wrap">
      <div class="tgme_widget_message js-widget_message" data-post="atlas/42">
        <div class="tgme_widget_message_text js-message_text">{HEADLINE}</div>
        <a class="tgme_widget_message_date" href="https://t.me/atlas/42">
          <time datetime="{DATE}"></time>
        </a>
      </div>
    </div>"""
    if whole_channel:
        [entry] = reader._parse_channel_html(html, channel, SINCE)
    else:
        node = BeautifulSoup(html, "html.parser").select_one("[data-post]")
        entry = reader._parse_message(node, channel, SINCE)
    verify(entry, route)


def test_tweet(route):
    tweet = {
        "id": "1051", "full_text": HEADLINE, "created_at": DATE,
        "user": {"screen_name": "sun"}, "url": "https://x.com/sun/status/1051",
    }
    reader = TwitterScraper(models.TwitterConfig(**route), Mock())
    verify(reader._parse_item(tweet, SINCE), route)
