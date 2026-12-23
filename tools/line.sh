#!/bin/bash
# tools/line.sh start [deepseek|claude|fake] | stop | logs [lines]   copies the code to the server and runs it there
set -euo pipefail
cd "$(dirname "$0")/.."
source .server
on_server() { ssh -i "$KEY" "$HOST" "$@"; }
case "${1:-}" in
  start) tools/remote.sh && on_server "bash /opt/voice/trainer/app/deploy/serve.sh up ${2:-}" ;;
  stop) on_server "bash /opt/voice/trainer/app/deploy/serve.sh down" ;;
  logs) on_server "docker compose -f /opt/voice/trainer/app/deploy/compose.yml logs --no-log-prefix --tail ${2:-80} agent" ;;
  *) sed -n 2p "$0"; exit 2 ;;
esac
