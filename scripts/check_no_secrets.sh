#!/usr/bin/env bash
# Pre-commit guard: block .env files and the private AU data package.
set -euo pipefail
bad=$(git diff --cached --name-only | grep -E '(^|/)\.env($|\.)|^data/private/' | grep -vE '\.env\.example$|^data/private/README\.md$' || true)
if [ -n "$bad" ]; then
  echo "Blocked: these files must not be committed:"; echo "$bad"; exit 1
fi
if git diff --cached -U0 | grep -E '^\+.*(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,})' >/dev/null; then
  echo "Blocked: staged changes look like they contain an API key."; exit 1
fi
