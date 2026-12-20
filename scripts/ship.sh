#!/usr/bin/env bash
set -euo pipefail

MSG="${1:-}"
if [ -z "$MSG" ]; then
  echo "Usage: scripts/ship.sh \"<commit message>\""
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Pick python executable (supports venv + Windows + Linux)
if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
elif [ -x "$REPO_ROOT/.venv/Scripts/python.exe" ]; then
  PY="$REPO_ROOT/.venv/Scripts/python.exe"
elif command -v python3 >/dev/null 2>&1 && python3 --version >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
else
  echo "FAIL: python not found"
  exit 1
fi

echo "==> [ship] Running backend tests..."
if [ -d "$REPO_ROOT/backend/tests" ]; then
  (cd "$REPO_ROOT/backend" && "$PY" -m pytest -q)
  echo "PASS: backend pytest"
else
  echo "SKIP: backend/tests not created yet"
fi

echo "==> [ship] Running frontend type-check..."
if [ -f "$REPO_ROOT/frontend/package.json" ] && [ -d "$REPO_ROOT/frontend/node_modules" ]; then
  (cd "$REPO_ROOT/frontend" && npx tsc --noEmit)
  echo "PASS: frontend tsc --noEmit"
else
  echo "SKIP: frontend not initialized yet"
fi

echo "==> [ship] Staging and committing..."
git add -A
if git diff --cached --quiet; then
  echo "INFO: No staged changes to commit."
else
  git commit -m "$MSG"
fi

echo "==> [ship] Syncing with origin/main..."
if git ls-remote --exit-code --heads origin main >/dev/null 2>&1; then
  git pull --rebase origin main || {
    echo "WARN: git pull --rebase origin main failed (possibly auth or conflict)."
  }
fi

echo "==> [ship] Pushing to origin/main..."
if git push -u origin main; then
  SHA="$(git rev-parse --short HEAD)"
  echo "PASS: pushed $SHA"
  echo "Commit URL: https://github.com/Nadin-kishore-R/Blanket-Run/commit/${SHA}"
else
  echo "Push blocked: run \`gh auth login\` (or configure a Git credential helper / PAT), then run \`git push origin main\`."
fi
