#!/usr/bin/env bash
# Run from the checkout even when cron starts in a different directory.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."

job=(uv run --locked newsradar --hours 24 "$@")
limit=${NEWSRADAR_RUN_TIMEOUT_SEC:-3600}
for timer in timeout gtimeout; do
    if command -v "$timer" >/dev/null; then
        exec "$timer" --signal=TERM --kill-after=60s "${limit}s" "${job[@]}"
    fi
done
exec "${job[@]}"
