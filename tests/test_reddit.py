"""Reddit anonymous listings and optional comment expansion, entirely offline."""

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.models import RedditConfig, SourceType
from src.scrapers.reddit import RedditScraper


START = datetime(2025, 1, 1, tzinfo=timezone.utc)
STAMP = int(START.timestamp()) + 3600
DISCUSSION = "/r/Harbor/comments/ab33/tides/"
CROSSPOST = "/r/Boats/comments/xy55/ship/"
SUB = {"subreddit": "Harbor", "sort": "top", "time_filter": "week",
       "profile": "sea", "category": "coast"}


def post(**overrides):
    return {
        "id": "ab33", "created_utc": STAMP, "title": "High tide", "score": 42,
        "url": CROSSPOST, "author": "pilot", "permalink": DISCUSSION, "num_comments": 3,
        "subreddit": "Harbor", "selftext": "Tide table", **overrides,
    }


def listing(*stories):
    return httpx.Response(200, json={
        "kind": "Listing",
        "data": {"children": [{"kind": "t3", "data": row} for row in stories]},
    })


def html_page(score=42):
    return httpx.Response(200, text=f"""
        <div class="sitetable linklisting" id="siteTable">
          <div class="thing link" data-fullname="t3_ab33" data-subreddit="Harbor"
               data-author="pilot" data-score="{score}" data-timestamp="{STAMP * 1000}"
               data-comments-count="3" data-permalink="{DISCUSSION}" data-url="{CROSSPOST}">
            <p class="title"><a class="title" href="{CROSSPOST}">High tide</a>
              <span class="linkflairlabel">Forecast</span></p>
            <p class="tagline"><time datetime="2025-01-01T01:00:00Z">now</time></p>
            <a class="comments">3 comments</a>
          </div>
        </div>""")


def comment(author, role=""):
    return f"""
        <div class="thing comment" data-fullname="t1_{author}" data-author="{author}"
             data-type="comment" data-score="10">
          <div class="entry unvoted">
            <p class="tagline"><a class="author {role}">{author}</a>
              <span class="score unvoted" title="10">10 points</span></p>
            <div class="usertext-body may-blank-within md-container">
              <div class="md"><p>From {author}</p></div>
            </div>
          </div>
        </div>"""


def run(serve, **options):
    cfg = RedditConfig(**{"subreddits": [SUB], "fetch_comments": 2, **options})

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            return await RedditScraper(cfg, client).fetch(START)

    return asyncio.run(collect())


def test_old_site_handles_crossposts_headers_and_moderator_badges():
    calls = []

    def serve(request):
        calls.append(request)
        if "/comments/" in request.url.path:
            thread = comment("eel") + comment("staff", "moderator") + comment("crab")
            return httpx.Response(200, text=f'<div class="commentarea"><div class="sitetable">{thread}</div></div>')
        return html_page()

    result = run(serve)
    item, = result.items
    assert [q.url.path for q in calls] == ["/r/Harbor/top/", "/r/Harbor/comments/ab33/"]
    assert all(q.url.host == "old.reddit.com" for q in calls)
    assert "Mozilla" in calls[0].headers["user-agent"]
    assert calls[0].headers["referer"] == "https://www.reddit.com/"
    assert calls[0].url.params["t"] == "week" and calls[1].url.params["sort"] == "top"
    assert str(item.url) == "https://www.reddit.com" + CROSSPOST
    assert item.metadata["discussion_url"] == "https://www.reddit.com" + DISCUSSION
    assert item.metadata["flair"] == "Forecast" and item.metadata["num_comments"] == 3
    assert item.profile == "sea" and item.metadata["category"] == "coast"
    assert [(c.author, c.text, c.score) for c in item.comments] == [
        ("eel", "From eel", 10), ("crab", "From crab", 10),
    ]


@pytest.mark.parametrize("score", [9, 10])
def test_listing_filtered_locally_never_triggers_fallback(score):
    calls = []

    def serve(request):
        calls.append(request.url)
        return html_page(score)

    result = run(serve, fetch_comments=0)
    assert len(calls) == 1 and result.successful == 1
    assert result.status == ("success" if score == 10 else "empty")


@pytest.mark.parametrize("self_post", [True, False])
def test_json_fallback_keeps_post_even_when_both_comment_sources_are_blocked(self_post):
    calls = []

    def serve(request):
        calls.append(request.url)
        if request.url.path.endswith("top.json"):
            return listing(post(is_self=self_post), post(id="expired", created_utc=1))
        return httpx.Response(403)

    result = run(serve)
    item, = result.items
    assert result.status == "success" and item.comments == []
    assert str(item.url) == "https://www.reddit.com" + (DISCUSSION if self_post else CROSSPOST)
    assert calls[1].params["t"] == "week"
    assert [url.path for url in calls[2:]] == ["/r/Harbor/comments/ab33/", "/r/Harbor/comments/ab33.json"]


@pytest.mark.parametrize("blocked", [False, True])
def test_user_profile_survives_json_to_html_switch(blocked):
    urls = []

    def serve(request):
        urls.append(request.url)
        if request.url.host == "old.reddit.com":
            return html_page()
        return httpx.Response(403) if blocked else listing(post())

    result = run(serve, subreddits=[], users=[{"username": "pilot", "profile": "log"}], fetch_comments=0)
    item, = result.items
    assert (item.profile, item.author) == ("log", "pilot")
    assert urls[0].path == "/user/pilot/submitted.json"
    assert len(urls) == 1 + int(blocked)
    if blocked:
        assert urls[1].path == "/user/pilot/submitted/"


def test_login_redirect_and_unsuccessful_fallback_report_access_problem():
    def serve(request):
        if request.url.host == "old.reddit.com":
            return httpx.Response(302, headers={"Location": "https://www.reddit.com/login/"})
        if request.url.path == "/login/":
            return httpx.Response(200, text="<p>Login</p>")
        return httpx.Response(404 if request.url.path.endswith(".rss") else 403)

    result = run(serve)
    assert result.status == "failure"
    reason = result.failures["r/Harbor"]
    assert "login" in reason.lower() and "403" in reason and "404" in reason


@pytest.mark.parametrize(("body", "comments", "length"), [
    (None, [], 0), ("A" * 1900, [{"author": "otter", "body": "B" * 700, "score": 6}], 1500),
], ids=["empty", "overlong"])
def test_post_body_and_comments_have_separate_limits(body, comments, length):
    scraper = RedditScraper(RedditConfig(), None)
    item = scraper._parse_post(post(selftext=body), comments, "subreddit")
    if length:
        assert item.content == "A" * (length - 3) + "..."
        comment_item, = item.comments
        assert comment_item.text == "B" * 497 + "..." and comment_item.source_type == SourceType.REDDIT
    else:
        assert item.content is None and item.comments == []


def atom(number, when="2025-01-01T01:00:00Z", kind="html"):
    return f"""<entry><title>News {number}</title><id>t3_{number}</id>
        <link href="https://www.reddit.com/r/Harbor/comments/{number}/tide"/>
        <updated>{when}</updated><author><name>/u/pilot</name></author>
        <content type="{kind}">&lt;p&gt;Tide &amp;amp; rain&lt;/p&gt;</content></entry>"""


@pytest.mark.parametrize("comments_ok", [True, False])
def test_atom_retry_and_comments_only_for_recent_identifiable_entries(comments_ok):
    unknown = atom("other").replace("t3_other", "urn:harbor:other").replace("/comments/other/", "/news/")
    entries = atom("c11") + atom("d12", kind="text") + atom("old", when="2023-02-01T00:00:00Z") + unknown
    feed = f'<feed xmlns="http://www.w3.org/2005/Atom"><title>Harbor</title>{entries}</feed>'
    urls = []

    def serve(request):
        urls.append(request.url)
        if request.url.path.endswith(".rss"):
            if urls.count(request.url) == 1:
                return httpx.Response(429, headers={"Retry-After": "4"})
            return httpx.Response(200, text=feed)
        return httpx.Response(403)

    async def read_comments(subreddit, post_id):
        if not comments_ok:
            raise httpx.ReadTimeout("offline")
        return [{"author": "pilot", "body": "Check", "score": 2}]

    with patch.object(RedditScraper, "_fetch_comments", side_effect=read_comments) as get, \
            patch("asyncio.sleep", new_callable=AsyncMock) as sleep:
        result = run(serve)
    assert [u.path for u in urls] == ["/r/Harbor/top/", "/r/Harbor/top.json"] + ["/r/Harbor/top/.rss"] * 2
    assert urls[-1].params["t"] == "week"
    sleep.assert_awaited_once_with(4)
    assert {c.args for c in get.await_args_list} == {("Harbor", "c11"), ("Harbor", "d12")}
    first, plain, no_key = result.items
    assert first.content == "Tide & rain" and plain.content == "<p>Tide &amp; rain</p>"
    assert first.metadata["fallback"] == "rss" and first.profile == "sea"
    assert bool(first.comments) is comments_ok and not no_key.comments


@pytest.mark.parametrize("seconds", [30, 180])
def test_http_date_delay_beyond_budget_skips_retry(seconds):
    deadline = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    calls = []

    def serve(request):
        calls.append(request.url)
        return httpx.Response(429, headers={"Retry-After": format_datetime(deadline, usegmt=True)})

    async def request():
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            scraper = RedditScraper(RedditConfig(), client)
            return await scraper._get_with_retry("https://www.reddit.com/r/Harbor/hot.json", {}, {})

    with patch("asyncio.sleep", new_callable=AsyncMock) as sleep:
        assert asyncio.run(request()).status_code == 429
    if seconds < 60:
        assert len(calls) == 2 and 25 <= sleep.await_args.args[0] <= 30
    else:
        assert len(calls) == 1
        sleep.assert_not_awaited()


def test_subreddit_requests_are_serial_and_discussion_fanout_is_bounded():
    active = set()
    requests = []
    peaks = []

    async def serve(request):
        url = request.url
        community = url.path.split("/")[2]
        if "/comments/" in url.path:
            active.add(url.path)
            peaks.append(len(active))
            await asyncio.sleep(0)
            active.remove(url.path)
            return httpx.Response(200, json=[{}, {"data": {"children": [
                {"kind": "t1", "data": {"author": "pilot", "score": 1, "body": "Clear"}},
            ]}}]) if url.path.endswith(".json") else httpx.Response(403)
        if url.host == "old.reddit.com":
            requests.append((community, len(active)))
            active.add(community)
            await asyncio.sleep(0)
            active.remove(community)
            return httpx.Response(403)
        return listing(*(post(id=f"{community}{i}", subreddit=community) for i in range(4)))

    result = run(serve, subreddits=[{"subreddit": name} for name in ("Port", "Bay")])
    assert requests == [("Port", 0), ("Bay", 0)]
    assert result.successful == 2 and len(result.items) == 8
    assert all(item.comments[0].text == "Clear" for item in result.items)
    assert max(peaks) == 2
