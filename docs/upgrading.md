# Importing a legacy configuration

Use this guide if the CLI rejects a file containing `version`, `filtering` or an old global score threshold. Current settings separate collection, profile rules and briefing size. A fresh [sample configuration](../data/config.example.json) shows the complete structure.

## Back up your current setup

Pause any scheduled sender. Record the installed version, launch command, optional dependencies and paths used by the job. Make a private copy of the configuration, custom profiles, subscriber list, summaries and saved runs. Protect credentials and session files separately. Work on a new file such as `data/upgrade-preview.json`, leaving the original available for rollback.

## Move the old settings

| Legacy setting | Destination or action |
| --- | --- |
| Top-level `version` | Omit it. The application version is available from `newsradar --version`. |
| `filtering.time_window_hours` | Move the positive hour count to `collection.time_window_hours`. |
| `ai_score_threshold` | Apply the value to `processing.profile_settings.<id>.threshold` for each affected profile. |
| Group and total limits under `filtering` | Move the applicable fields to `digest.category_groups`, `digest.default_group_limit` and `digest.max_items`. |
| Remaining `filtering` wrapper | Omit it once the settings have been migrated. |
| `sources.ossinsight` | Retire the entry. For repository discovery, consider [GitHub Trending](configuration.md#github). |
| Legacy model and key settings | Verify the current model name with the chosen provider. Give `api_key_env` the variable name. |

For example, this complete configuration uses one profile, a 12-hour collection window and a six-point cutoff. Replace the sample URL with a feed you use.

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
    "hackernews": {"enabled": false},
    "rss": [{"name": "Updates", "url": "https://example.org/feed.xml", "profile": "tech-news"}]
  },
  "collection": {"time_window_hours": 12},
  "processing": {
    "default_profile": "tech-news",
    "profile_settings": {"tech-news": {"threshold": 6, "topic_dedup": true}}
  },
  "digest": {"max_items": 10}
}
```

If the previous setup used one rubric for every article, set a fixed `profile` on each target. The default profile is a fallback during classification. A missing or `null` threshold leaves that profile without a numeric cutoff. Review all automatically selected profiles if the old threshold applied globally.

## Check your installation

Use Python 3.11.5 or later. Run `uv sync` and `uv run newsradar --version`. Add the `twitter`, `openbb` or `litellm` extras if required, and install Chromium for Playwright. Local `trafilatura` extraction is included. Check the arguments in any scheduler or workflow, including the paths behind `--data-dir` and `--config`.

## Validate before sending a briefing

1. Disable `email`, `wechat` and `webhook` in the preview file. Omit `--export-pages`.
2. From the checkout, run the [skill helper](agent-skill.md) preflight.

   ```sh
   uv run python skills/newsradar/scripts/newsradar_ops.py validate_config \
     --params '{"config_path":"data/upgrade-preview.json"}'
   ```

3. Inspect `data.missing_env` and `data.warnings` even if `ok` is true. Correct invalid profile IDs, missing environment variables and empty source selections.
4. When ready for network and model calls, run `uv run newsradar -c data/upgrade-preview.json -d data/upgrade-output --hours 2`. The separate data directory keeps the preview away from your main archive. Inspect the fetch report and resulting languages, sections and counts.
5. Point the scheduled job at the validated file only after checking recipients and enabling the intended channels.

## If you use MCP or process saved items

Use `processing.classification` for the resolved route, `processing.analysis` for `score`, `reason`, `summary` and `tags`, and `processing.artifacts` for language-specific sections. Replace consumers of older flat `ai_*` fields. Older items can omit `comments`. Discussion already embedded in the body remains there.

Pass an optional `threshold` to `hz_filter_items` or `hz_run_pipeline`. Compare `above_threshold` with the final count after merging and quotas. Keep a separate copy of important runs before replaying an upstream stage, which invalidates downstream results. See the [MCP reference](../src/mcp/README.md).

## Roll back

Pause the new job and return the launcher, dependency set, configuration and profiles to the saved version. Point it at the original data directory. Check that only one scheduled job can send a briefing. Review any messages already delivered before resuming.
