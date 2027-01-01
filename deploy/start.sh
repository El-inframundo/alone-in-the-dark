#!/usr/bin/env bash
# Official launcher for ALONE IN THE DARK.
#
#   ./deploy/start.sh          start (restarts any old instance first)
#   ./deploy/start.sh stop     stop the running instance
#
# The onion URL is read from the ONION_URL environment variable, or from
# a .onion_url file in the repository root (never committed).
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DIR"

if [ -z "${ONION_URL:-}" ] && [ -f "$DIR/.onion_url" ]; then
  ONION_URL="$(cat "$DIR/.onion_url")"
fi

stop_instance() {
  local pids
  pids="$(pgrep -f '[a]pp.py' || true)"
  if [ -n "$pids" ]; then
    echo "stopping old instance (pid $(echo "$pids" | tr '\n' ' '))"
    kill $pids
    sleep 1
  fi
}

if [ "${1:-}" = "stop" ]; then
  stop_instance
  echo "stopped."
  exit 0
fi

: "${ONION_URL:?Set ONION_URL in the environment, or put the onion address in .onion_url}"

stop_instance
export ONION_URL
echo "starting on http://127.0.0.1:8000 (onion: ${ONION_URL})"
exec python3 app.py
