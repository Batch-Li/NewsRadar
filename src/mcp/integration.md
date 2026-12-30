# NewsRadar MCP Integration

## Recommended Command

Install dependencies once with `uv sync` in the repository. Configure the client to start `uv run newsradar-mcp` over stdio. Keep stdout available for protocol messages. If the desktop client cannot find `uv`, replace it with the absolute executable path reported by `command -v uv`.

## Two Setup Modes

### Option A: Client Config With Explicit `cwd`

Use this form when the client supports a working directory. Replace the example path with your checkout.

```json
{
  "mcpServers": {
    "newsradar": {
      "command": "uv",
      "args": ["run", "newsradar-mcp", "--log-level", "WARNING"],
      "cwd": "/home/reader/NewsRadar"
    }
  }
}
```

For clients that ignore `cwd`, remove it and use `["--directory", "/home/reader/NewsRadar", "run", "newsradar-mcp"]` as the arguments. When configuration lives elsewhere, set `NEWSRADAR_PATH` in the server environment or pass `newsradar_path` to the tool.

### Option B: Local Start Without Any Path In Config

Use this shorter entry when the host launches child processes from the checkout.

```json
{
  "mcpServers": {
    "newsradar": {
      "command": "uv",
      "args": ["run", "newsradar-mcp"]
    }
  }
}
```

For a terminal-based stdio inspector, open the repository first and supply the same command. A separately launched terminal process cannot receive a desktop client's stdio messages.

## Secret Files

Supply environment variables to the server process. The workspace can also provide a private `.env` or a JSON file selected with `NEWSRADAR_MCP_SECRETS_PATH`. The latter should point to an absolute path readable only by the account running the server.

```json
{
  "env": {
    "DEEPSEEK_API_KEY": "<value supplied privately on this machine>"
  }
}
```

Use uppercase environment names. Existing setups may use `data/mcp.secrets.json`, `data/mcp-secrets.json`, `.cursor/mcp.secrets.local.json`, `.cursor/mcp.secrets.json`, `config/mcp.secrets.local.json` or `config/mcp.secrets.json`. Keep one source of credentials and restart the client after changing it. Never put real credentials in a tracked client configuration, tool arguments or chat.

## Smoke Check

1. Read `newsradar://server/info` to confirm that the client and server can communicate.
2. Call `hz_get_metrics` with `{}`. This does not collect articles.
3. Call `hz_validate_config` with `{"config_path":"data/config.example.json","check_env":false}` inside a checkout. Then validate your own configuration with `{}` and inspect `data.missing_env` and `data.warnings` before fetching.
4. Call `hz_list_runs` with `{"limit":1}`. An empty list is expected on a new installation.

If a terminal works but a desktop client fails, compare the executable, working directory, environment and account. For saved runs, compare the run directory too. See the [tool and resource reference](README.md).
