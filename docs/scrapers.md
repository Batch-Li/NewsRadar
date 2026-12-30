# Source Scrapers

A scraper turns source records into `ContentItem` objects. For the available subscription fields, see [Information Sources](configuration.md#information-sources). To diagnose a missing story, inspect collection before changing any AI settings.

`SourceCollector.fetch(since)` gathers source outcomes into a `FetchReport`. Each scraper's `fetch(since)` returns a `FetchResult` with usable `items`, a count of successful requests and failures keyed by target. These states carry different meanings.

| Source status | Interpretation |
| --- | --- |
| `success` | The source returned usable items. |
| `empty` | The request succeeded but nothing qualified. Check dates and source filters. |
| `partial_failure` | Some requests failed. Inspect the target labels before deciding whether to retry. |
| `failure` | The source could not complete the collection. Check permissions, connectivity and parser errors. |

The aggregate report can also show `not_attempted` when no source was selected. An enabled container with no active targets may have nothing to fetch. Use the report to distinguish collection volume from the count after merging.

Articles carry a source type, ID, title, HTTP link, publication and fetch times, optional author, body, route and metadata. Comments are separate records with text and, when available, author, score, reply count and source. Avoid treating a comment as part of the author's argument. If you add a scraper, define its settings and mapping in `SOURCE_REGISTRY`, connect it to the collector and test both empty and partially failed requests with offline fixtures.

## Chinese social charts

The collector requests public rankings from Weibo, Zhihu, Bilibili, Douyin, Baidu and Toutiao. For the first four, it can share a backup snapshot across requests and discards missing or stale boards. A snapshot time indicates when the ranking was observed. It cannot establish the first publication time of every story.

The [chart settings](configuration.md#chinese-social-charts) bound how many leading entries receive comments and how many comments each can contribute. Bilibili supports public video comments. OpenCLI can load discussions through a browser. A missing or unrelated discussion can leave a valid item without comments.

## Hacker News

The regular collector takes IDs from `/v0/topstories.json` and looks up stories and comments through `/v0/item/{id}.json` on the Firebase API. It skips dead and deleted items, applies the collection window and minimum score, and can include up to five top comments. Text-only posts can use the discussion page as their link.

Use `front_page: true` to select the public chart path. The displayed rank and the number of points have different meanings.

## GitHub

| Subscription type | Input | Collection behavior |
| --- | --- | --- |
| `user_events` | `username` | Reads public activity across pages within the window. Previously fetched pages can survive a later failure. |
| `repo_releases` | `owner`, `repo` | Reads published releases. A draft without a publication time does not suppress published siblings. |
| `trending` | `since`, `language`, `spoken_language` | Reads the selected Trending chart. The period's star increase and total stars are separate values. |

Public API requests may use `GITHUB_TOKEN`. A token cannot supply missing fields in the event itself. For example, the absence of a commit list on a push event leaves the count unknown. Trending uses a ranking period such as `weekly`, independently of the CLI collection window.

## RSS

The collector processes up to three feeds concurrently. It handles RSS and Atom, resolves relative links and preserves feed order when collecting results. It decodes entries using feed and HTTP information and keeps the article body separate from its summary metadata. A 429 response can trigger bounded waits using `Retry-After`.

When a feed yields headlines without enough context, inspect an entry first. If the article link leads to readable HTML, try a [content extractor](extractors.md). If both feed and article require a subscription, review where their URLs would be sent before enabling external extraction.

## Reddit

Subreddit collection tries the old HTML listing first, then JSON and RSS when collection fails. A listing filtered out by `min_score` is a valid empty result. User subscriptions read submitted posts. With `public_hot` enabled, the source can also serve as a public ranking.

Subreddits are processed sequentially. Comment requests are bounded separately. A restricted comment page can leave a readable post with no comments. For a short window, use `sort: "new"` to check whether a `hot` or `top` listing mostly contains older posts.

## Telegram

Only public channel previews are needed. Supply the channel name without a full URL. The scraper distinguishes an actual preview from a landing page and can try another Telegram web host when access fails. It skips quoted reply previews when extracting a message and keeps a link to the original post.

## OpenBB

Install the `openbb` extra before enabling this source. Each active watchlist with symbols queries company news through its selected provider. Optional filings use a separate provider. The collector normalizes timestamps, skips entries without usable links, removes old rows and combines duplicate URLs across watchlists. Check the provider's coverage and permissions if a symbol yields no news.

## Twitter

Choose a mode according to the input.

- `trends` reads public topics without a signed-in user timeline.
- `apify` uses the configured actor and token to collect account feeds and search queries. Each job starts a run, polls it within a time budget and reads a successful run's dataset. A failed keyword request can leave usable account posts. Duplicate post IDs are combined.
- `playwright` reads user timelines using [locally authorized sessions](twitter-cookies.md). It requires users and does not perform keyword searches. A valid empty timeline differs from a page that never loaded.

Apify can expand replies on shortlisted posts. Each attempted conversation uses part of the expansion allowance. Only items with new discussion need another analysis. These calls may carry additional provider charges.

## Bluesky

Author feeds use `app.bsky.feed.getAuthorFeed` on the selected `api_base`. Keyword subscriptions use `app.bsky.feed.searchPosts`. Set the keyword language and ordering separately from author-feed filters. When reposts are included, the repost time can bring an older article into the window. Original timestamps and linked material remain useful context.

Accounts and searches can overlap. Equivalent posts with the same route are combined in configuration order. Different requested profiles can keep a post available for separate analyses.

## Mastodon

An account lookup resolves the address on the selected instance before fetching statuses. A tag target queries that instance's hashtag timeline. Instance scope matters because two servers can see different sets of federated posts. Use `local: true` for local hashtag results only.

Account targets can exclude boosts and replies. Language, favourites and the collection cutoff can further reduce the returned set. Status content may include a warning, poll, link preview or boosted post. When the same status appears under several targets, the requested profile helps determine whether to combine it.

## GDELT and Google News

Both accept a query. GDELT also accepts a mode, a record cap and optional language and source-country filters. An explicit `timespan` takes precedence over the computed start time for its request. Google News builds a localized feed query, checks the exact cutoff, then applies `max_results`. The source label alone may be the only context a feed provides.
