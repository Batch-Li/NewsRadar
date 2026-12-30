# Content Extractors

Use an extractor when an RSS or Atom feed contains only a teaser. If a feed already carries the full article, omit `content_extractor` to avoid an extra request per story.

## How it works

NewsRadar resolves the entry link against the feed URL and applicable base information. It looks up the feed's extractor by name and requests the linked article. A successful result replaces the feed body for analysis. A missing key, unreadable page or empty response leaves the feed text available. The [profile's character budgets](profiles.md#content-selection) still apply.

Remote extractors receive the article URL. Review subscription parameters and access restrictions before using them. Local extraction still contacts the article host.

## Configuration

Set `content_extractor` on an individual `sources.rss` entry. All four built-in names work without a top-level declaration. To change options for one feed, create a separate name under `extractors`. Reusing a built-in name changes that name for every feed using it.

```json
{
  "extractors": {
    "clean-articles": {"type": "trafilatura", "favor_precision": true},
    "hosted": {"type": "firecrawl", "api_key_env": "ARTICLE_SERVICE_KEY"}
  },
  "sources": {
    "rss": [
      {
        "name": "Engineering notes",
        "url": "https://example.org/engineering.atom",
        "profile": "tech-blog",
        "content_extractor": "clean-articles"
      }
    ]
  }
}
```

Merge this fragment with existing settings and supply a real feed URL. The optional hosted configuration is used only when a feed references `hosted`. Put the credential in the named environment variable.

## Extractor types

### `trafilatura`

The local parser ships with the standard installation. It downloads the article, decodes its character set and extracts text off the event loop. Downloads are capped at 5 MiB. Both options default to false. Try `favor_precision` if menus appear in the result or `favor_recall` if paragraphs disappear. Compare one option at a time.

### `firecrawl`

The client requests Markdown from `POST https://api.firecrawl.dev/v2/scrape`. It uses `FIRECRAWL_API_KEY` by default. Set `only_main_content` to false if the surrounding page carries relevant material.

### `outcrawl`

This client requests Markdown from `POST https://api.outcrawl.ai/v1/scrape`. Its default variable is `OUTCRAWL_API_KEY`. As with Firecrawl, `only_main_content` defaults to true.

### `specstream`

This client sends a single article URL to `POST https://api.specstream.ai/v1/extract`. It expects readable text from a successful page result. Use `SPECSTREAM_API_KEY` or choose another variable with `api_key_env`.

## Adding a new extractor type

1. Extend `ExtractorType` and the discriminated `ExtractorConfig` union in `src/models.py`. Use a distinct literal `type` and define defaults for optional settings.
2. Implement `BaseExtractor.extract(self, url: str, client: httpx.AsyncClient) -> str | None` as an async method under `src/extractors/`. Reuse the supplied client, bound requests and respect the existing URL and size checks when fetching articles directly.
3. Return useful text on success and `None` for an unavailable article. Keep tokens, response bodies and signed URLs out of diagnostics.
4. Wire the configuration to the implementation in `src/extractors/registry.py`. Register a default name when appropriate and expose the intended package imports.
5. Test name resolution, option overrides, success, timeout, missing credentials and malformed responses with offline HTTP fixtures. Verify that failure preserves the RSS body.
