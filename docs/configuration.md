# Configuration Guide

This guide covers the Python CLI and its JSON configuration. For desktop or Android settings, see the [Chinese guide](i18n/README.zh.md). Choose a starting point based on what you want to read.

| Starting point | What it does |
| --- | --- |
| `uv run newsradar-trends -c data/config.cn.json` | Fetches Chinese rankings and prints Markdown without model analysis. |
| [Chinese charts](../data/config.cn.json) | Selects stories from six charts and prepares a Chinese briefing with DeepSeek. |
| [Multiple sources](../data/config.example.json) | Shows feed subscriptions, model settings, score thresholds and disabled delivery examples. |
| [GitHub configuration](../data/config.github.json) | Illustrates account activity, releases and Trending alongside other subscriptions. |
| `uv run newsradar-wizard` | Builds a personal configuration interactively. |

From the checkout, run `uv sync` with Python 3.11.5 or later. A normal `uv run newsradar` contacts sources and configured models, saves output and uses enabled delivery channels. Leave delivery off while testing.

## Configuration Paths

The CLI reads `data/config.json` unless told otherwise. The examples below show how to separate settings from output.

```sh
uv run newsradar-wizard --data-dir ./work
uv run newsradar --config ./work/config.json --data-dir ./preview --hours 6
```

| Option | Meaning |
| --- | --- |
| `-d PATH`, `--data-dir PATH` | Base directory for the default configuration, summaries, subscribers and WeChat session. |
| `-c PATH`, `--config PATH` | Explicit configuration file. Overrides the file lookup independently of the data directory. |
| `--hours N` | Overrides `collection.time_window_hours` for one main CLI run. Use a positive integer. |
| `-l LEVEL`, `--log-level LEVEL` | Controls log verbosity. The main CLI defaults to `WARNING`. |
| `--export-pages` | Also writes a local site post. |

Here is a complete configuration for a local Ollama server with a model named `llama3.1`. This example reads only Hacker News and saves up to five English articles.

```json
{
  "ai": {
    "provider": "ollama",
    "model": "llama3.1",
    "api_key_env": "",
    "base_url": "http://localhost:11434/v1",
    "languages": ["en"]
  },
  "sources": {
    "hackernews": {
      "enabled": true,
      "fetch_top_stories": 20,
      "min_score": 50,
      "profile": "tech-news"
    }
  },
  "collection": {"time_window_hours": 24},
  "digest": {"max_items": 5}
}
```

The remaining examples are fragments. Merge them at the level specified in each section. JSON requires quoted property names and excludes comments and trailing commas.

## Interactive Wizard

Run `uv run newsradar-wizard` to select a provider, describe interests and review proposed subscriptions. The wizard can use [source presets](newsradar-hub-design.md) and model suggestions. Review prompts before submitting confidential interests to a remote provider. Merge mode retains existing settings and adds distinct targets. Use a separate `-c` path to explore a new setup.

## Terminal Icons

Set `display.icon_style` to `emoji` (default), `nerd` for a compatible patched font, or `ascii` for plain logs. This choice affects terminal output.

## Run Summary

Read collection results first. Check failed targets separately from successful requests that found nothing. Then compare the count after URL merging, analysis results and selected stories. The summary reports output and delivery separately. A saved briefing can coexist with a failed send. Token totals depend on usage information returned by the provider.

## Processing Profiles

A source's `profile` chooses how NewsRadar interprets its content. A string like `"tech-blog"` fixes the route. A list such as `["tech-news", "finance-news"]` lets the classifier choose within that set. Omitting the field or using `"auto"` allows general matching.

Use `processing.profiles_dir` to select a directory and `processing.default_profile` for the fallback, normally `tech-news`. Put numeric cutoffs under `processing.profile_settings`. Use [profile routing](profiles.md#source-routing) for editorial choices and [filtering](#filtering) for briefing length.

## AI Providers

A single model uses `ai.provider`, `ai.model` and `ai.api_key_env`. Enter the name of an environment variable for the key. Choose a model enabled for your account. Provider presets in the wizard are starting values and can differ from the model pinned in an example file.

| Provider ID | Conventional credential or setup | Connection details |
| --- | --- | --- |
| `openai` | `OPENAI_API_KEY` | Use an OpenAI-compatible base URL for a custom endpoint. |
| `openai-chatgpt` | [Sign in and select a model](chatgpt.md) | Uses account permission and optional `chatgpt_account`. |
| `anthropic` | `ANTHROPIC_API_KEY` | Use the service root for the Messages client. |
| `azure` | `AZURE_OPENAI_API_KEY` | Use the deployment name as `model`, `azure_endpoint_env` for the endpoint variable and `api_version` for the deployment's API. |
| `gemini` | `GOOGLE_API_KEY` | Uses the Google client and supports a custom `base_url`. |
| `ali` | `DASHSCOPE_API_KEY` | DashScope compatible endpoint, e.g. `https://dashscope.aliyuncs.com/compatible-mode/v1`. |
| `doubao` | `DOUBAO_API_KEY` | Supply the model or endpoint ID for the configured Ark deployment. |
| `deepseek` | `DEEPSEEK_API_KEY` | The Chinese chart example uses `deepseek-flash` at `https://api.deepseek.com`. |
| `minimax` | `MINIMAX_API_KEY` | Match the regional endpoint and protocol, e.g. `https://api.minimax.io/v1` or `https://api.minimax.io/anthropic`. |
| `atlascloud` | `ATLASCLOUD_API_KEY` | Use a catalog model ID and `https://api.atlascloud.ai/v1`. |
| `ollama` | `api_key_env: ""` for local access | Point `base_url` to the server's compatible API, commonly `http://localhost:11434/v1`. |
| `litellm` | `LITELLM_API_KEY` or a configured variable | Install with `uv sync --extra litellm` and supply a provider-qualified model such as `openai/gpt-4.1-mini`. |

For a custom gateway, set `base_url` to its API base, for example `https://example.org/v1`. Use the appropriate credential variable for that gateway. Article text, comments and prompts may reach every provider used for a request, including fallbacks.

For ordered fallback, use a nonempty `ai.models` array. Supply connection details for each entry. Keep language preferences and processing limits on the enclosing `ai` object.

```json
{
  "ai": {
    "models": [
      {"provider": "deepseek", "model": "deepseek-flash", "api_key_env": "DEEPSEEK_API_KEY", "base_url": "https://api.deepseek.com"},
      {"provider": "ollama", "model": "llama3.1", "api_key_env": "", "base_url": "http://localhost:11434/v1"}
    ],
    "languages": ["zh", "en"],
    "temperature": 0.3,
    "max_tokens": 4096,
    "throttle_sec": 0,
    "analysis_concurrency": 1,
    "enrichment_concurrency": 1
  }
}
```

Choose either `models` or single-model fields. The single-model format also accepts a comma-separated `provider_chain`, such as `"openai,ollama"`, with defaults for secondary providers. Eligible service outages can trigger fallback. Invalid requests and ChatGPT plan restrictions can stop processing.

The default output is `["en"]`. Set `languages` to distinct codes in the desired order. For example, `["zh", "fr"]` requests two editions. Case and hyphen/underscore variants of the same language count as duplicates. An empty list disables language output. Localized labels include English, Chinese, Russian, Arabic and French.

### AI throttling

`throttle_sec` defaults to zero. Set a delay such as `1.5` to space out analysis of consecutive items. A single item can require multiple calls for classification, analysis or enrichment. The delay alone does not guarantee a fixed request rate.

### AI Concurrency

`analysis_concurrency` and `enrichment_concurrency` both default to one. Start there for a local model or a limited account. Increase one at a time and check response times and rate-limit errors. More source subscriptions, longer inputs and additional languages can increase total model usage.

### Extra request fields

For a provider with compatible request extensions, supply `extra_body` as a JSON object on the relevant model, for example `{"extra_body":{"top_p":0.9}}`. Check which keys the model accepts. Gemini and ChatGPT plan mode reject this option. A legacy provider chain applies the additional fields to its primary provider.

The normal defaults are `temperature: 0.3` and `max_tokens: 4096`. Some compatible endpoints require a fixed temperature or a different token-limit field. The chat client can retry recognized parameter rejections. If a response ends before the required JSON is complete, check the output allowance and the requested number of sections.

## Information Sources

Add these entries under `sources`. The default time window is 24 hours. Lists can hold several targets with distinct routes. Check both the parent `enabled` switch and each target's switch. **Hacker News is enabled by default.** To isolate a feed or chart, set `"hackernews":{"enabled":false}` explicitly.

Use `profile` to select a rubric and `category` on supported targets to assign a quota group. The [scraper reference](scrapers.md) explains date filtering, deduplication and partial failures.

### Chinese social charts

Use `weibo`, `zhihu`, `bilibili`, `douyin`, `baidu` or `toutiao`. All six are off by default and enabled in the [China preset](../data/config.cn.json). A single-platform example follows.

```json
{
  "hackernews": {"enabled": false},
  "bilibili": {
    "enabled": true,
    "fetch_limit": 30,
    "profile": "social-trends",
    "comment_provider": "public",
    "comment_item_limit": 3,
    "fetch_comments": 3
  }
}
```

| Field | Range and behavior |
| --- | --- |
| `fetch_limit` | 1–100 entries per chart. The model default is 10. The Chinese example requests 30. |
| `comment_item_limit` | 1–10 leading entries eligible for comments, default 3. |
| `fetch_comments` | 0–20 comments per entry, default 0. |
| `comment_provider` | `public` for public Bilibili comments or `opencli` for supported browser discussions. |

The example requests up to nine comments across the top three videos. [OpenCLI](https://github.com/jackwener/opencli) requires a configured, authorized browser. [China Trends](https://github.com/okdataapi/china-trends) supplies backup rankings for Weibo, Zhihu, Bilibili and Douyin. Check the snapshot time when a chart appears old.

### GitHub

Use an array of targets. For authenticated public API requests, provide `GITHUB_TOKEN` privately.

```json
{
  "github": [
    {"type": "user_events", "username": "torvalds", "profile": "tech-news"},
    {"type": "repo_releases", "owner": "astral-sh", "repo": "uv", "category": "releases"},
    {"type": "trending", "since": "weekly", "language": "python", "spoken_language": "zh"}
  ]
}
```

Trending accepts `daily`, `weekly` or `monthly`. The default is daily. `language` filters programming languages and `spoken_language` narrows the chart by spoken language. Omit either to broaden the result.

### Hacker News

`{"hackernews":{"fetch_top_stories":30,"min_score":100}}` uses the regular feed defaults. The first field limits the number examined before filtering. The second refers to points on Hacker News. To use the public front-page ranking, set `front_page` to true.

### RSS Feeds

Each entry needs a name and an HTTP or HTTPS feed URL. For article text beyond the feed excerpt, choose a registered [extractor](extractors.md).

```json
{
  "rss": [
    {
      "name": "Engineering",
      "url": "https://example.org/feed.xml",
      "profile": "tech-blog",
      "category": "engineering",
      "content_extractor": "trafilatura"
    }
  ]
}
```

### Reddit

Set `public_hot: true` for public rankings. For named subscriptions, use bare names without `r/` or `u/` and choose separate sorting rules for each target.

```json
{
  "reddit": {
    "enabled": true,
    "subreddits": [
      {"subreddit": "programming", "sort": "top", "time_filter": "week", "fetch_limit": 15, "min_score": 40}
    ],
    "users": [{"username": "example_user", "sort": "new", "fetch_limit": 5}],
    "fetch_comments": 3
  }
}
```

Common subreddit sorts include `hot`, `new`, `top`, `rising` and `controversial`. A ranking period such as `week` affects the listing. The collection cutoff still applies. Set `fetch_comments` to 0 to skip discussion requests.

### Telegram

For a public channel at `https://t.me/example_channel`, use `{"telegram":{"enabled":true,"channels":[{"channel":"example_channel","fetch_limit":15}]}}`. Each limit must be positive. A channel can have its own profile or list of candidates. Private conversations and invite links are outside this collector.

### Twitter

`sources.twitter` accepts three modes. For public worldwide trends, use `{"twitter":{"enabled":true,"mode":"trends","profile":"social-trends"}}`. For a browser session, follow the [Playwright guide](twitter-cookies.md). For account and keyword searches through Apify, use the following structure.

```json
{
  "twitter": {
    "enabled": true,
    "mode": "apify",
    "users": ["example_user"],
    "keywords": ["open source databases"],
    "fetch_limit": 10,
    "apify_token_env": "APIFY_TOKEN",
    "actor_id": "altimis~scweet",
    "fetch_reply_text": false,
    "max_tweets_to_expand": 10,
    "max_replies_per_tweet": 3,
    "reply_min_likes": 5
  }
}
```

Apify is the default mode when a Twitter configuration is supplied. Enabling `fetch_reply_text` requests replies for shortlisted conversations and may incur additional charges. The two limits bound attempted posts and retained replies per post. The likes threshold filters replies.

### Bluesky

Enable the source and specify author feeds, keyword searches or both. The default author-feed base is `https://public.api.bsky.app`. A target may specify its own profile.

```json
{
  "bluesky": {
    "enabled": true,
    "users": [
      {"handle": "bsky.app", "fetch_limit": 15, "exclude_replies": true, "exclude_reposts": true}
    ],
    "keywords": [
      {"query": "open hardware", "lang": "en", "sort": "latest", "min_likes": 3}
    ]
  }
}
```

Both target types support `fetch_limit` and `min_likes`. Search accepts `latest` or `top`.

### Mastodon

Set `default_instance` to a host such as `mastodon.social`. A target's `instance` can override it. Use an account name or a full federated address. A tag can be written without the leading hash.

```json
{
  "mastodon": {
    "enabled": true,
    "default_instance": "mastodon.social",
    "accounts": [{"acct": "alice@example.org", "exclude_reblogs": true}],
    "hashtags": [{"tag": "opensource", "local": false, "language": "en", "fetch_limit": 20}]
  }
}
```

Each target supports 1–40 posts, a nonnegative `min_favourites` and `exclude_replies`. Tag scope depends on the selected instance. A language filter can exclude posts with no matching language metadata.

### OpenBB Financial News

Install the optional packages with `uv sync --extra openbb`. Use `uv run --extra openbb newsradar` when running that configuration. Some data providers require their own account setup.

```json
{
  "openbb": {
    "enabled": true,
    "watchlists": [
      {
        "name": "Semiconductors",
        "symbols": ["AMD", "NVDA"],
        "provider": "yfinance",
        "fetch_limit": 12,
        "profile": "finance-news",
        "category": "equities"
      }
    ],
    "fetch_filings": false,
    "filings_provider": "sec"
  }
}
```

Include at least one symbol in each active watchlist. Set `fetch_filings` to true to request filings in addition to company news. The filing provider is independent of each watchlist's news provider.

### GDELT and Google News

These search sources are opt-in. Use GDELT's `language` and `country` filters when needed. Omit `timespan` to use the run's computed start time. For Google News, `language` and `country` select a feed edition. Set `ceid` for an explicit edition code.

```json
{
  "gdelt": {"enabled": true, "query": "space telescope", "mode": "ArtList", "max_records": 50},
  "google_news": {"enabled": true, "query": "space telescope", "language": "en", "country": "US", "max_results": 25}
}
```

### OSS Insight (Removed)

The legacy `ossinsight` field remains recognizable for migration. Use GitHub Trending for new repository charts. See the [migration guide](upgrading.md) for other retired fields.

## Filtering

Use this top-level fragment for separate source quotas and a shared briefing limit.

```json
{
  "processing": {
    "profile_settings": {
      "tech-news": {"threshold": 7, "topic_dedup": true},
      "tech-blog": {"threshold": 4.5, "topic_dedup": false}
    }
  },
  "digest": {
    "group_by": "category",
    "category_groups": {
      "software": {"name": "Software", "categories": ["engineering", "releases"], "limit": 4},
      "markets": {"categories": ["equities"], "limit": 2}
    },
    "default_group": "other",
    "default_group_limit": 3,
    "max_items": 8,
    "profile_order": ["tech-news", "tech-blog"]
  }
}
```

1. A profile's `threshold` is inclusive and ranges from 0 to 10. Omission or `null` skips the numeric cutoff. Topic merging defaults to enabled within each profile.
2. The example groups `engineering` and `releases` under a shared four-story limit. Repeated category assignments use the first match. Unlisted categories share the default group.
3. For quotas by resolved profile, set `group_by` to `profile` and put profile IDs in the same `categories` arrays. Every referenced profile must exist.
4. Group limits and the optional global `max_items` must be positive. Omit `default_group_limit` and `max_items` for no corresponding cap. The overall limit applies last.
5. `profile_order` controls the reading order. Additional profiles can still appear. See [scoring](scoring.md) for the selection sequence.

## Environment Variable Substitution

NewsRadar expands `${NAME}` inside configuration strings. This works in a URL such as `https://example.org/feed?key=${FEED_KEY}` and in `ai.base_url`. An unset variable can remain as a literal placeholder. Check the environment of the process that actually runs the job.

Fields ending in `_env` normally hold a variable **name**, such as `"password_env":"EMAIL_PASSWORD"`. Store the value in the process environment or a private local `.env` file. Keep credentials, session files and expanded URLs out of shared logs and version control. An external service may see a token embedded in a URL sent to it.

## Email Subscription

Email is off by default. Add this top-level object and replace the example hosts and sender. Keep delivery disabled until the recipient list is ready.

```json
{
  "email": {
    "enabled": false,
    "email_address": "briefing@example.org",
    "sender_name": "Morning briefing",
    "smtp_server": "smtp.example.org",
    "smtp_port": 465,
    "imap_server": "imap.example.org",
    "imap_port": 993,
    "imap_enabled": true,
    "password_env": "EMAIL_PASSWORD",
    "subscribe_keyword": "SUBSCRIBE",
    "unsubscribe_keyword": "UNSUBSCRIBE"
  }
}
```

SMTP uses implicit TLS on port 465 and STARTTLS on other ports. Set `smtp_username` if the login differs from the sender address. The named environment variable should contain the credential accepted by the mail server.

With IMAP enabled, the subscription check examines unread messages for the subject keywords and updates `<data-dir>/subscribers.json`. Use a dedicated mailbox. To manage recipients yourself, set `imap_enabled` to false, keep the required `imap_server` field, and store an array of approved addresses such as `["reader@example.org"]` in the subscriber file. Resolve malformed JSON before restarting. Review the count of accepted recipients after sending.

## Webhook Notification

Choose a receiver and assign its full URL to a private environment variable. This top-level example sends one JSON message for each English edition when enabled.

```json
{
  "webhook": {
    "enabled": false,
    "url_env": "NEWSRADAR_WEBHOOK_URL",
    "platform": "generic",
    "languages": ["en"],
    "delivery": "summary",
    "layout": "markdown",
    "request_body": {"title": "#{message_title}", "text": "#{summary}"}
  }
}
```

Supported platform IDs are `generic`, `slack`, `discord`, `dingtalk`, `feishu`, `lark` and `wecom`. Match the payload to the receiver. For a simple text message, Slack commonly uses `{"text":"#{summary}"}` and Discord uses `{"content":"#{summary}"}`. Check receiver length limits before enabling delivery.

### Delivery Modes And Layouts

| Setting | Effect |
| --- | --- |
| `delivery: "summary"` | One digest per allowed language. |
| `delivery: "summary_and_items"` | One overview plus a message per selected story. |
| `overview_position: "first"` | Send the overview before the articles. |
| `overview_position: "last"` | Send items in reverse order and the overview last so it is the newest message. |
| `layout: "markdown"` | Use regular formatted messages. |
| `layout: "collapsible"` | Request a Feishu or Lark card with expandable sections. Keep `fallback_layout` at `markdown` for simpler receivers. |
| `languages: null` | Include all generated languages. Supply an array such as `["zh"]` to restrict delivery. |

### WeCom Group Robot

Use `"platform":"wecom"` and the group robot URL variable. Omit `request_body` to use the built-in Markdown format. The 4,096-byte limit applies to the rendered UTF-8 message. For a long digest, NewsRadar prepares a card with up to three headlines. Without a hosted copy, the sender can upload the Markdown document and link it from the card. This sends the full document to WeCom.

If a readable copy already exists, set `published_url` to a template such as `https://example.org/briefings/#{date}/#{language}.html`. This setting supplies a link and avoids the attachment upload. Hosting the document is a separate step.

### Webhook Templates

The sender substitutes `#{field}` in text or nested JSON. An object or array in `request_body` is useful for JSON APIs. A string can carry a form body. For a generic webhook without a body the sender uses GET, so avoid putting private content in the URL. Add custom headers as newline-separated `Name: Value` lines in the `headers` string.

| Context | Fields |
| --- | --- |
| Result and time | `#{result}`, `#{date}`, `#{year}`, `#{month}`, `#{day}`, `#{timestamp}` |
| Edition | `#{language}`, `#{important_items}`, `#{all_items}`, `#{summary}` |
| Current message | `#{message_kind}`, `#{message_title}` |
| One story | `#{item_title}`, `#{item_url}`, `#{item_score}`, `#{item_profile}`, `#{item_profile_name}` |
| Position | `#{item_index}`, `#{item_count}`, `#{profile_item_index}`, `#{profile_item_count}` |

Use item fields in item messages. The `profile_item_*` positions restart within each profile. To shorten a summary on a section boundary, use `#{summary?limit=3000&split=---}`. A character cap may still exceed a receiver's byte limit. Preview multilingual messages separately.

### DingTalk

Set `platform` to `dingtalk` and place the following object under `webhook.request_body`. Include any keyword required by the receiving robot in the rendered title or text.

```json
{
  "msgtype": "markdown",
  "markdown": {"title": "#{message_title}", "text": "## NewsRadar\n\n#{summary}"}
}
```

### Feishu / Lark

For a single grouped card, use the following top-level section. Change `feishu` to `lark` for a Lark robot. To design a custom card, choose the Markdown layout and adapt the nested `request_body` in the [multiple-source example](../data/config.example.json).

```json
{
  "webhook": {
    "enabled": false,
    "url_env": "NEWSRADAR_WEBHOOK_URL",
    "platform": "feishu",
    "delivery": "summary",
    "layout": "collapsible",
    "fallback_layout": "markdown"
  }
}
```

### Testing

Use a separate test configuration with `webhook.enabled` set to true and its URL variable set. Preview the rendered result without sending.

```sh
uv run newsradar-webhook -c data/preview.json --dry-run --lang en
uv run newsradar-webhook -c data/preview.json --dry-run --delivery summary_and_items
```

Removing `--dry-run` sends real test messages. Verify the destination and language first. A language filter may intentionally skip delivery. A platform can reject a message even with HTTP 200. Inspect the platform result and per-message count before retrying a partial send.

## WeChat Notification

Use `wechat` for a direct WeChat connection. Company group robots use [WeCom](#wecom-group-robot).

```json
{
  "wechat": {"enabled": false, "languages": ["zh"], "chunk_size": 4000}
}
```

Preview without a connected session using `uv run newsradar-wechat test --lang zh --dry-run`. To connect, run the following commands in order, scanning the QR code and sending the bot a message from the intended account after login.

```sh
uv run newsradar-wechat login
uv run newsradar-wechat status --refresh
```

Use the same data directory for login and delivery, for example `uv run newsradar-wechat -d ./work status`. Protect `<data-dir>/wechat_session.json`. The `login --force` option starts a fresh connection. Enable `wechat.enabled` when ready. Running `test` without `--dry-run` sends a message.

Each chunk holds 1–4,000 characters. Long editions use several messages and share an estimated reply allowance across languages. The service determines the actual limit. If delivery stops because the conversation needs refreshing, send a new message from the linked account and refresh status. Check how many chunks arrived before resending.

## Archives and delivery

The main CLI writes `<data-dir>/summaries/newsradar-YYYY-MM-DD-<language>.md` for each output language. Repeating a run for the same date and language can replace the earlier edition. Use a separate `-d` directory for comparisons. Keep the archive available to [historical search](profiles.md#historical-news-search).

Inspect the terminal's delivery counts after publication. A successful local write confirms that the archive exists. Check each remote channel independently, especially when a receiver accepts only certain languages.

## Static Site

Pass `--export-pages` to also create a Jekyll post in `docs/_posts/`. For example, `uv run newsradar -c data/config.cn.json --export-pages` performs a normal briefing run and creates the local post. Review private feed links, excerpts and comments before any deployment. Site publication is separate from this CLI flag.

## MCP Server

Use [the MCP server](../src/mcp/README.md) for staged processing. Configure the [client launcher](../src/mcp/integration.md), call `hz_validate_config`, then choose `hz_run_pipeline` or step through `hz_fetch_items`, `hz_score_items`, `hz_filter_items`, `hz_enrich_items` and `hz_generate_summary`. Keep the same `run_id`. MCP previews are run-local by default. Set `save_to_newsradar_data` when you want the result in the regular archive.
