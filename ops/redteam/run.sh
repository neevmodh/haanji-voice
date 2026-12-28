#!/bin/bash
# Attacks HaanJi on this computer only: synthetic customers, no phone line, no live server, nothing shared with promptfoo's cloud.
set -euo pipefail
cd "$(dirname "$0")"
export PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_DISABLE_UPDATE=1 PROMPTFOO_DISABLE_REMOTE_GENERATION=true PROMPTFOO_DISABLE_SHARING=1
export PROMPTFOO_PYTHON="${PROMPTFOO_PYTHON:-$PWD/../../.venv/bin/python}" PROMPTFOO_PYTHON_WORKERS="${WORKERS:-6}" PROMPTFOO_CONFIG_DIR="${PROMPTFOO_CONFIG_DIR:-$(mktemp -d)}"
out="${OUT:-$PWD/../../data/private/redteam}"
mkdir -p "$out"
npx --yes promptfoo@0.128.0 eval -c promptfooconfig.yaml --no-cache --no-table --max-concurrency "${WORKERS:-6}" --output "$out/redteam.json" --output "$out/redteam.html"
