# Scheduling and delivery

1. Establish the requested local time, time zone, channel, recipient scope, language and data directory. Check the existing scheduler for duplicates. Identify the account that will run the job and where it can read configuration and write summaries.
2. Use the [pipeline checks](pipeline.md) under that account. A shell, service, container and CI runner may inherit different environments. Refer to secret variable names only. Keep provider keys and webhook addresses out of command lines and repository files.
3. For a webhook preview use `uv run --locked newsradar-webhook --dry-run`. For WeChat use `uv run --locked newsradar-wechat test --lang zh --dry-run`. Apply the same `--config` and `--data-dir` flags as production. Confirm the target and scope before a live test or activating delivery. A preview establishes formatting only.
4. Use one scheduler. A local job should call the absolute path to `scripts/daily-run.sh` with a PATH containing uv. The wrapper runs the CLI with a 24-hour window and forwards additional arguments. Set `NEWSRADAR_RUN_TIMEOUT_SEC` to change the one-hour limit where GNU timeout is available. Use a scheduler timeout if needed. Prevent overlapping invocations.
5. For CI, review `.github/workflows/daily-summary.yml.disabled` and the runner's persistence rules. Convert the desired time to the scheduler's time zone and account for daylight saving. For example, 08:00 Asia/Shanghai is 00:00 UTC. Keep generated posts and public Pages deployment separate from private delivery.
6. Verify the resulting schedule, next run, destination and where failures are logged. State how to pause that specific job. Distinguish a scheduled job, a successful digest and confirmed receipt.

The regular `newsradar` CLI may immediately send to every enabled channel. Use the staged helper for a local preview. Avoid retrying the full job after an uncertain send until delivery status is clear.
