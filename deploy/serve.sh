#!/bin/bash
# On the server:  serve.sh up [deepseek|claude|fake] | down | hold [deepseek|claude]
#   fake  fixed answers in the place of a model: free, for testing everything around it
#   hold  up, and down again when the connection ends; falls back to "fake" if the service does not answer
set -euo pipefail
FILE="$(cd "$(dirname "$0")" && pwd)/compose.yml"
KEYS=/opt/voice/trainer/.env
PRIVATE=${PRIVATE:-/opt/voice/trainer/private}  # interviews of your own, if there are any
[ -f "$PRIVATE/interview.json" ] && export INTERVIEW_FILE=/private/interview.json
[ -f "$PRIVATE/interview_en.json" ] && export INTERVIEW_FILE_EN=/private/interview_en.json

down() { COMPOSE_PROFILES=fake docker compose -f "$FILE" down --timeout 5 >/dev/null 2>&1 || true; }

asked() { # says "ok", "no credit" or "no answer"; asking for one word is the only way to find out
  local url key model answer
  case "$1" in
    claude) url=https://api.anthropic.com key=ANTHROPIC_API_KEY model=claude-haiku-5-5 ;;
    deepseek) url=https://api.deepseek.com/anthropic key=DEEPSEEK_API_KEY model=deepseek-flash ;;
  esac
  answer=$(curl -s -m 15 "$url/v1/messages" \
    --config <(sed -n "s/^$key=\(.*\)/header = \"x-api-key: \1\"/p" "$KEYS") \
    -H "anthropic-version: 2023-06-01" -H "content-type: application/json" \
    -d '{"model":"'$model'","max_tokens":1,"thinking":{"type":"disabled"},"messages":[{"role":"user","content":"Hi"}]}') || true
  case "$answer" in
    *'"type":"message"'*) echo ok ;;
    *"credit balance"* | *"Insufficient Balance"*) echo "no credit" ;;
    *) echo "no answer" ;;
  esac
}

up() {
  local who=${1:-deepseek}
  down
  case "$who" in
    fake) export MIND=claude MODEL_URL=http://127.0.0.1:8123 COMPOSE_PROFILES=fake ;;
    deepseek | claude) export MIND=$who ;;
    *) echo "nobody is called $who"; return 2 ;;
  esac
  docker compose -f "$FILE" up -d >/dev/null 2>&1
  for _ in $(seq 60); do
    if docker compose -f "$FILE" logs agent 2>&1 | grep -q 'registered worker' && curl -sf http://127.0.0.1:8120/health >/dev/null; then
      echo "ready ($who)"
      return
    fi
    sleep 0.5
  done
  echo "the line did not come up"
  docker compose -f "$FILE" logs --tail 30
  return 1
}

case "${1:-}" in
  up) up "${2:-deepseek}" ;;
  down) down ;;
  hold)
    trap down EXIT HUP INT TERM
    who=${2:-deepseek}
    state=$(asked "$who")
    if [ "$state" = ok ]; then up "$who"; else echo "$state"; up fake; fi
    cat >/dev/null
    ;;
  *) sed -n 2,4p "$0"; exit 2 ;;
esac
