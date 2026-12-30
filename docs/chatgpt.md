# Use your ChatGPT plan

Choose `openai-chatgpt` for a ChatGPT account that permits plan usage. The separate `openai` provider reads an API key. Plan access depends on the account and the models returned at sign-in.

## Connect and verify

Install dependencies with `uv sync`. Use `uv run newsradar-wizard` for guided setup or run the following commands from the same user account that will generate briefings.

```sh
uv run newsradar-chatgpt login --enable-plan
uv run newsradar-chatgpt status
uv run newsradar-chatgpt models
```

Review the consent screen in the browser. Signing in establishes identity. Inference also needs the plan permission requested by `--enable-plan`. If the browser does not launch, add `--no-browser` and open the displayed URL on the machine running the command. The callback uses the loopback interface. Keep the URL and callback private.

Choose a model slug from `models`. To make one real inference request, substitute that slug in `uv run newsradar-chatgpt check --model MODEL_SLUG`. This uses plan capacity.

Replace the `ai` section of your configuration with the following, substituting the chosen model and saved client ID. Omit `chatgpt_account` to use the active account.

```json
{
  "ai": {
    "provider": "openai-chatgpt",
    "model": "MODEL_SLUG",
    "chatgpt_account": "CLIENT_ID",
    "languages": ["en"]
  }
}
```

Leave out `base_url`, `extra_body`, API key settings and any embedded credentials. For a [model list](configuration.md#ai-providers), put the provider, model and account in one entry and keep languages at the `ai` level.

## Account commands

Append these arguments to `uv run newsradar-chatgpt`.

| Arguments | Effect |
| --- | --- |
| `accounts` | List registrations and identify the active one. |
| `select CLIENT_ID` | Change the default for subsequent use. |
| `status --account CLIENT_ID` | Inspect one account's connection and permissions. |
| `login --new-account --enable-plan` | Register an additional account. |
| `login --account CLIENT_ID --enable-plan` | Reconnect an existing registration with its original identity. |
| `models --account CLIENT_ID` | Query that account's model catalog. |
| `logout --account CLIENT_ID` | End the session while retaining the registration for future reconnection. |
| `init` | Initialize this runtime's host identity. |

## Storage, scheduled runs, and self-hosting

The default directory is `$XDG_CONFIG_HOME/newsradar/chatgpt/` or `~/.config/newsradar/chatgpt/`. Set `NEWSRADAR_CHATGPT_AUTH_DIR` to use another private directory. Protect `credentials.json` and `host.json` from other users, version control, shared logs and build artifacts.

For scheduled tasks, use the same account, environment and writable credentials directory used at login. Pin the client ID for predictable selection. An MCP run keeps its account across stages even if the active account changes. Initialize a separate runtime with `init` before following the [self-hosting instructions](https://developers.openai.com/siwc/token-sharing-open-source/self-hosted-vms). Keep each runtime's host identity separate.

## Preview behavior and failures

NewsRadar sends streamed Responses requests with storage disabled. The client waits for a completed response before accepting generated text. Do not rely on the usual API-key controls for temperature, output token limits or arbitrary request fields in this mode.

- **Connected but inference fails** — Check plan permission, then verify the model against the same account's catalog.
- **Session expired or revoked** — Reconnect the saved registration. A temporary network problem can often be retried without signing in again.
- **Usage limit reached** — Check [account usage](https://chatgpt.com/settings/usage). Plan limits stop the batch without switching billing paths.
- **Scheduled job fails** — Compare its home directory and account selection with the working terminal. The configuration validator can check local readiness. Only a live request confirms inference.

## References

See the provider's [sign-in flow](https://developers.openai.com/siwc/token-sharing-open-source/sign-in), [session handling](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions), [model access](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference) and [preview limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations).
