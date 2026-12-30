---
name: newsradar
description: Set up or operate NewsRadar, read its saved digests, tune sources and editorial Profiles, investigate pipeline failures, schedule delivery, or extend a NewsRadar checkout. Use when the user names NewsRadar or is working in its project. General news questions and unrelated automation are outside this skill.
---

# NewsRadar

Choose the smallest operation that answers the request. Reading yesterday's brief takes no model calls. Changing how a dedicated feed gets scored usually takes a Profile edit. For a delivery schedule, use the [automation guide](references/automation.md).

## Find the installation

1. Prefer the checkout the user named, then `NEWSRADAR_PATH`, then a matching workspace. Verify `pyproject.toml` and `src/mcp/service.py`. A standalone copy of this skill still needs the application.
2. For a requested new installation, use the repository identified in the project's README or supplied by the user. Use an unoccupied directory. Check Python 3.11.5 or later and uv, install missing prerequisites within the authorized scope, then run `uv sync --locked` in the checkout.
3. Preserve existing settings. Determine whether the job uses a custom data directory or config. For initial interactive setup, use `uv run --locked newsradar-wizard`. See `docs/configuration.md` for unattended setup and supported providers.
4. Use the checkout's Python environment for the [pipeline helper](references/pipeline.md). It also works without an MCP server.

## Configure and verify

- Work from the user's interests, preferred languages, reading budget and delivery needs. Inspect only relevant, nonsecret fields. Keep the original config intact when trying new choices. Never expose credential values, browser state, webhook addresses or private feed URLs.
- Match provider, model, endpoint and environment variable. Reuse an appropriate existing configuration when authorized. A host agent login alone gives the NewsRadar process no API key. For the dedicated ChatGPT provider, follow `docs/chatgpt.md` and let the user authorize the browser session.
- Check `validate_config`, including missing variables, warnings and enabled sources. For a newly selected model verify a minimal JSON reply through its configured provider once any required authorization and cost approval are in place. Report which checks actually ran.
- For rankings alone, `uv run --locked newsradar-trends` fetches public data without model analysis or delivery. For an existing digest, read the requested date and language from the summary archive or the relevant run. Preserve original article links and distinguish reported claims from verified facts.

## Tune or contribute

Source selection controls collection. Use `collection.time_window_hours` for the window, `ai.languages` for output languages and `digest.max_items` for the final cap. A threshold under `processing.profile_settings.<id>` filters scores from 0 to 10. Compare counts on existing stages before changing defaults.

For a new Profile, consult `docs/profiles.md`. Define its ID and output blocks in `profiles/<id>/profile.json`, routing in `match.md`, scoring in `analysis.md` and block instructions in `enrichment.md`. Align required fields with the prompt. Keep personal feeds and quotas in runtime settings. Verify selection and rendering on representative fixtures.

For code changes, follow `CONTRIBUTING.md` and the relevant source or extractor guide. Exercise a useful offline success case and a likely failure. Summarize the changed behavior, verification and remaining limits. Never publish user data, secrets or local run artifacts.
