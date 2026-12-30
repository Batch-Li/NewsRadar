# Processing Profiles

A profile tells NewsRadar which stories belong together, how to assess one story and what a reader should learn from it. Choose a profile for each subscription or let the classifier choose per item. Set the acceptance threshold and length of the briefing separately in your [configuration](configuration.md#filtering).

## Built-in Profiles

| ID | Reading question | Typical sections |
| --- | --- | --- |
| [social-trends](../profiles/social-trends/profile.json) | Why is this topic attracting attention? | Summary and discussion |
| [tech-news](../profiles/tech-news/profile.json) | What changed for users or developers? | Summary, background, impact and discussion |
| [tech-blog](../profiles/tech-blog/profile.json) | How did the author solve a problem? | Background, solution and takeaway |
| [finance-news](../profiles/finance-news/profile.json) | Which development affects the business or market? | Summary, background and impact |
| [science-news](../profiles/science-news/profile.json) | How strong is the evidence for the finding? | Summary, evidence, background and discussion |
| [ai-creator](../profiles/ai-creator/profile.json) | What makes the story worth covering now? | Summary, timing, angle and discussion |
| [flightsim-news](../profiles/flightsim-news/profile.json) | What changes for flight simulator users? | Summary, background, practical implications and discussion |

## Directory Layout

Use one subdirectory per profile beneath `processing.profiles_dir` (normally `profiles`). A workspace with no local default directory can use the packaged profiles. A custom directory must contain every profile referenced in that configuration.

```text
profiles/
  release-notes/
    profile.json
    match.md
    analysis.md
    enrichment.md
```

Keep each prompt file inside the profile's directory. The JSON manifest links them by relative path. Give the folder and its manifest the same stable ID.

## Try a Different Reading Style

In an existing `sources.rss` entry, change `"profile": "tech-news"` to `"profile": "tech-blog"`. A new analysis will focus on the author's method and conclusions. To compare the two, hold the article and model constant and compare the reasons and sections. A change in score can simply reflect the different questions each profile asks.

## Contributing a Profile

Start with two representative articles and one near miss. Write the routing rule first, then specify what evidence earns a high or low score. Finally, define sections that can be supported by the available material. For the example below, the prompt files could contain these instructions.

| File | Example instruction |
| --- | --- |
| `match.md` | Choose this profile for a shipped software version with documented changes. Exclude roadmap discussions. |
| `analysis.md` | Give high scores to releases that require user action. Give low scores to routine maintenance. Explain the consequence that determined the score. |
| `enrichment.md` | In `change`, identify the version and the observable change. Include `migration` only when a specific migration step is documented. |

Check the manifest and prompts with `uv run pytest tests/test_profiles.py tests/test_prompting.py -q` in a development installation. Validate your configuration after adding the profile and check one resulting briefing for unsupported claims, repeated sections and broken links.

## Profile Schema

A minimal two-section `profiles/release-notes/profile.json` follows.

```json
{
  "id": "release-notes",
  "name": "Software Releases",
  "display_names": {"zh": "版本更新"},
  "match": "match.md",
  "analysis": "analysis.md",
  "content": {
    "analysis_max_chars": 2500,
    "enrichment_max_chars": 9000,
    "sampling": "head-middle-tail"
  },
  "enrichment": {
    "prompt": "enrichment.md",
    "blocks": [
      {"id": "change", "type": "section", "primary": true, "tools": []},
      {"id": "migration", "type": "section", "optional": true, "tools": ["history_search"]}
    ]
  }
}
```

Profile and block IDs begin with a lowercase ASCII letter and may contain lowercase letters, digits, hyphens and underscores. Use at least one block, with each block ID appearing once. The runtime rejects unknown profile references and misplaced filter settings.

## Source Routing

Set `profile` on the source or subscription target.

| Value | Result |
| --- | --- |
| `"science-news"` | Direct assignment, recorded as `source_override`. |
| `["science-news", "tech-news"]` | The model sees only these profiles. Order matters for fallback. |
| `"auto"`, `null` or omitted | Automatic matching across the available profiles, with `processing.default_profile` as the general fallback. |

A candidate list must contain distinct, nonempty, known IDs. Keep `auto` outside lists. If the classifier cannot make a valid restricted choice, fallback stays within that list. The selected ID is in `processing.classification.profile` on the item. A source's `category` is a separate label used for quotas.

## Analysis

The analysis prompt defines the rubric. NewsRadar supplies the input and structured response format. Write criteria that distinguish a substantial claim from a headline or an unsupported assertion. Keep rendering and tool instructions in the enrichment prompt. Read [scoring](scoring.md) for how analysis affects eligibility.

## Filtering

Merge these settings into the runtime configuration after installing the example profile.

```json
{
  "processing": {
    "default_profile": "tech-news",
    "profile_settings": {
      "release-notes": {"threshold": 6, "topic_dedup": false}
    }
  },
  "digest": {"profile_order": ["release-notes", "tech-news"], "max_items": 12}
}
```

Omitting a profile's threshold or setting it to `null` skips its numeric cutoff. The default for `topic_dedup` is true. The selection process applies category or profile quotas before the overall cap. Listing a profile in `profile_order` changes presentation order. Other profiles can still appear.

## Enrichment Blocks And Tools

Each `section` gets a localized heading and body. Mark a lead block `primary` and evidence-dependent sections `optional`. Keep required sections answerable from the article itself. The model may request tools only for authorized blocks. An empty `tools` list keeps that section independent of search. The planner can request up to three searches for an item. References should correspond to returned sources.

### Web search timeouts

`web_search` sends a nonempty `query` to the search backend. Avoid including confidential terms. The default 60-second budget covers retries for one query. Set `NEWSRADAR_WEB_SEARCH_TIMEOUT` to a positive number of seconds to change it. A timeout or a lack of usable HTTP links can leave a block without additional sources. Omit unsupported details. The scheduler's `NEWSRADAR_RUN_TIMEOUT_SEC` controls the whole scheduled run separately.

### Historical news search

`history_search` looks for earlier coverage in the local Markdown archive. For example, `{"query":"Atlas release","days":90}` asks for up to three relevant prior articles. The optional `days` field accepts integers from 1 through 365. Search uses article titles, summaries and tags. It excludes the current article and digests dated on or after the cutoff, and collapses equivalent URLs across languages.

Keep dated files such as `newsradar-2026-04-01-zh.md` in the active data directory's `summaries/` folder. A fresh installation may return no matches. For MCP, enable `save_to_newsradar_data` when a generated briefing should join this archive. A run-local preview stays outside it.

## Content Selection

The two budgets count characters of source material. Defaults are 1,000 for analysis and 8,000 for enrichment. Each accepts 500 through 100,000. The default `prefix` samples the beginning. Choose `head-middle-tail` for long documents whose tests or conclusions appear late. Increasing a budget cannot recover text missing from the feed. Consider [full-text extraction](extractors.md) first.

## Topic Deduplication

The topic model compares candidates within each resolved profile. Equivalent URLs may already have been combined during collection. Use `topic_dedup: false` when separately reported developments should remain distinct. Inspect the scored and filtered stages before changing a threshold to compensate for merges.

## Localized Output

Set `ai.languages` to an ordered list such as `["zh", "en"]`. The profile's `name` supplies its default heading and `display_names` supplies translations. Use the same block IDs across languages. Item output is stored under `processing.artifacts` by language, with titles, sections and linked sources.
