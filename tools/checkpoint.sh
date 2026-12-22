#!/bin/bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
msg="${1:-chore(relay): checkpoint}"
[ -f .opencode-relay.md ] || { echo "FAIL: .opencode-relay.md missing" >&2; exit 1; }
name="$(git config --get user.name || true)"
mail="$(git config --get user.email || true)"
[ "$name" = "opencode-agent[bot]" ] || { echo "FAIL: user.name is '$name'" >&2; exit 1; }
[ "$mail" = "41898282+opencode-agent[bot]@users.noreply.github.com" ] || { echo "FAIL: user.email is '$mail'" >&2; exit 1; }
git add .opencode-relay.md
if git diff --cached --quiet; then
  echo "relay unchanged"
  exit 0
fi
git commit -q -m "$msg"
git fetch -q origin main
git pull --rebase --autostash -q origin main
git push -q origin main
echo "pushed relay checkpoint $(git rev-parse --short HEAD)"
