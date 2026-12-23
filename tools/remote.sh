#!/bin/bash
# Copies the project to the server and runs a command there, inside the image that already has LiveKit.
#   tools/remote.sh python -m pytest -q
# Needs a file ".server" next to the README with two lines: HOST=user@address and KEY=path/to/ssh/key
set -euo pipefail
cd "$(dirname "$0")/.."
source .server
rsync -a --delete -e "ssh -i $KEY" --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude .git \
  --exclude .server --exclude '*.command' ./ "$HOST:/opt/voice/trainer/app/"
rsync -a --delete -e "ssh -i $KEY" --exclude __pycache__ ../quoteguard/src/ "$HOST:/opt/voice/trainer/vendor/"
[ $# -eq 0 ] && exit 0
ssh -i "$KEY" "$HOST" "docker run --rm --network host --env-file /opt/voice/trainer/.env \
  -v /opt/voice/trainer/app:/app:ro -v /opt/voice/trainer/vendor:/vendor:ro -v /opt/voice/trainer/out:/out \
  -v /opt/voice/trainer/private:/private:ro \
  -e PYTHONPATH=/app/src:/vendor -e PYTHONDONTWRITEBYTECODE=1 -w /app --memory 2g --cpus 3 \
  anruf-trainer-base:1 $(printf '%q ' "$@")"
