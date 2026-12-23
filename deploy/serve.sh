#!/bin/bash
# On the server:  serve.sh up [deepseek|claude|fake] | down | hold [deepseek|claude]
#                 serve.sh open [deepseek|claude|fake] | close
#   fake  fixed answers in the place of a model: free, for testing everything around it
#   hold  up, and down again when the connection ends; falls back to "fake" if the service does not answer
#   open  a second line for other people, next to your own: its own copy of the code and its own ports, without your
#         private interviews. Needs CALLS_PER_VISITOR, CALLS_PER_DAY and CALL_MINUTES. Comes back after a reboot.
set -euo pipefail
APP="$(cd "$(dirname "$0")/.." && pwd)"
FILE="$APP/deploy/compose.yml"
HOME_DIR=${TRAINER_HOME:-/opt/voice/trainer}
KEYS="$HOME_DIR/.env"

own_line() {
  export LINE_NAME=anruf-trainer AGENT_NAME=trainer WEB_PORT=8120 AGENT_PORT=8121 FAKE_PORT=8123 RESTART=no
  export CODE="$HOME_DIR" PRIVATE="${PRIVATE:-$HOME_DIR/private}"  # interviews of your own, if there are any
  if [ -f "$PRIVATE/interview.json" ]; then export INTERVIEW_FILE=/private/interview.json; fi
  if [ -f "$PRIVATE/interview_en.json" ]; then export INTERVIEW_FILE_EN=/private/interview_en.json; fi
}

line_for_others() {
  export LINE_NAME=trainer-open AGENT_NAME=trainer-open WEB_PORT=8130 AGENT_PORT=8131 FAKE_PORT=8133
  export RESTART=unless-stopped CODE="$HOME_DIR/open" PRIVATE="$HOME_DIR/open/private" INTERVIEW_FILE= INTERVIEW_FILE_EN=
}

copy_code() { # you can go on working on the trainer while other people call
  mkdir -p "$CODE" "$PRIVATE"
  rsync -a --delete "$APP/" "$CODE/app/"
  rsync -a --delete "$HOME_DIR/vendor/" "$CODE/vendor/"
}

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
    fake) export MIND=claude MODEL_URL="http://127.0.0.1:$FAKE_PORT" COMPOSE_PROFILES=fake ;;
    deepseek | claude) export MIND=$who ;;
    *) echo "nobody is called $who"; return 2 ;;
  esac
  docker compose -f "$FILE" up -d >/dev/null 2>&1
  for _ in $(seq 60); do
    if docker compose -f "$FILE" logs agent 2>&1 | grep -q 'registered worker' && curl -sf "http://127.0.0.1:$WEB_PORT/health" >/dev/null; then
      echo "ready ($who)"
      return
    fi
    sleep 0.5
  done
  echo "the line did not come up"
  docker compose -f "$FILE" logs --tail 30
  return 1
}

open_for_others() {
  local who=${1:-deepseek} state=ok
  for limit in CALLS_PER_VISITOR CALLS_PER_DAY CALL_MINUTES; do
    if [ -z "${!limit:-}" ]; then echo "a line for others needs $limit"; return 2; fi
  done
  if [ "$who" != fake ]; then state=$(asked "$who"); fi
  if [ "$state" != ok ]; then echo "$state"; return 1; fi
  down
  copy_code
  up "$who"
}

case "${1:-}" in
  up) own_line; up "${2:-deepseek}" ;;
  down) own_line; down ;;
  hold)
    own_line
    trap down EXIT HUP INT TERM
    who=${2:-deepseek}
    state=$(asked "$who")
    if [ "$state" = ok ]; then up "$who"; else echo "$state"; up fake; fi
    cat >/dev/null
    ;;
  open) line_for_others; open_for_others "${2:-deepseek}" ;;
  close) line_for_others; down ;;
  *) sed -n 2,7p "$0"; exit 2 ;;
esac
