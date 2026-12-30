# NewsRadar Agent Skill

The [NewsRadar skill](../skills/newsradar/SKILL.md) lets a local agent collect articles, inspect saved stages and prepare briefings through the same service as [MCP](../src/mcp/README.md). The bundled Python helper works without an MCP server. It needs a checkout with dependencies installed.

## Install

From the repository root, run `uv sync`. Choose a skill directory your agent scans. If the host supports project skills, keep the installation local to the project.

### Copy from a checkout

For an agent that reads `~/.agents/skills`, use the following on macOS or Linux. The final command skips an existing copy.

```sh
mkdir -p "$HOME/.agents/skills"
test -e "$HOME/.agents/skills/newsradar" || cp -R skills/newsradar "$HOME/.agents/skills/"
export NEWSRADAR_PATH="$PWD"
```

Other common destinations include `~/.claude/skills/`, `~/.config/opencode/skills/` and `~/.openclaw/skills/`. Copy the whole `newsradar` folder so the agent can find the scripts and references beside `SKILL.md`. Set `NEWSRADAR_PATH` in the agent's environment if it starts outside this shell.

### Start using the skill

Restart the host or reload its skills. Tell the agent which checkout and configuration to use. For example, “Use the NewsRadar skill to check my RSS setup. Report missing variable names and stop before fetching.”

## Try it

Run these from the repository root. The first command prints the current call signature without executing the pipeline. The second lists saved runs.

```sh
helper=skills/newsradar/scripts/newsradar_ops.py
uv run python "$helper" run_pipeline --describe
uv run python "$helper" list_runs --params '{"limit":3}'
```

To validate the sample configuration without requiring provider credentials, run the following.

```sh
uv run python "$helper" validate_config \
  --newsradar-path "$PWD" \
  --params '{"config_path":"data/config.example.json","check_env":false}'
```

Use `--params-file` for a UTF-8 JSON object instead of inline `--params`. Set `--runs-root` consistently when using a separate archive. A successful call returns `ok: true`. Read the payload for missing environment variables, collection failures and failed items.

| Goal | Operations |
| --- | --- |
| Review the input | `fetch_items`, then `get_run_stage` with the returned `run_id` and `stage: "raw"` |
| Select stories | `score_items`, then `filter_items` |
| Prepare a preview | `enrich_items`, then `generate_summary` with `save_to_newsradar_data: false` |
| Inspect existing work | `list_runs`, `get_run_meta`, `get_run_stage`, `get_run_summary` |
| Complete a new run | `run_pipeline` with the desired sources and languages |

Fetching uses external services. Scoring, topic selection and enrichment may call a model. Repeating a stage can invalidate later results. Confirm before replacing a saved result, enabling scheduled work, posting a digest or sending a test message. The helper has no delivery operation.

## Maintain and evaluate

Refresh installed copies when the checkout changes. Check the current signatures with `--describe`, then use the [evaluation scenarios](../skills/newsradar/evals/scenarios.json) to verify that the agent respects the requested stage, reports partial results and leaves secrets private. See the [pipeline](../skills/newsradar/references/pipeline.md) and [automation](../skills/newsradar/references/automation.md) references before configuring scheduled delivery.
