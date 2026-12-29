#!/usr/bin/env bash
# Run the local daily digest with the user's configured delivery channels.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
limit="${NEWSRADAR_RUN_TIMEOUT_SEC:-3600}"
command_args=(uv run --locked newsradar --hours 24 "$@")

if command -v timeout >/dev/null 2>&1; then
    exec timeout --signal=TERM --kill-after=60s "${limit}s" "${command_args[@]}"
elif command -v gtimeout >/dev/null 2>&1; then
    exec gtimeout --signal=TERM --kill-after=60s "${limit}s" "${command_args[@]}"
fi
exec "${command_args[@]}"
