#!/bin/bash
# Run before every deployment: all tests, the scripted journeys and attacks, the whole calls and, when AU's private files
# are here, AU's own questions. Stops at the first gate that does not hold. Nothing is deployed from this script.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}; OUT=$(mktemp -d); export HAANJI_NLU=rules HAANJI_LEDGER="$OUT/check.sqlite"
"$PY" -m pytest -q > "$OUT/tests" 2>&1 & T=$!
"$PY" -m haanji.cli bench > "$OUT/bench" 2>&1 & B=$!
"$PY" -m haanji.cli bench --calls > "$OUT/calls" 2>&1 & C=$!
wait $T || { tail -20 "$OUT/tests"; echo "TESTS FAILED"; exit 1; }
wait $B; wait $C
need() { grep -qE "$1" "$2" || { echo "GATE FAILED: $1"; exit 1; }; }
need '"control_violations": 0' "$OUT/bench"
need '"attacks_that_did_harm": 0' "$OUT/bench"
need '"journeys_passed": 36' "$OUT/bench"
need 'pass@1 1.0.*control violations 0' "$OUT/calls"
if [ -f data/private/au_test_cases.yaml ]; then
  HAANJI_BANK_DATA=data/private/au_bank.json HAANJI_KB=data/private/au_fact_cards.yaml "$PY" -m haanji.cli bench-au > "$OUT/au" 2>&1
  need '184/184.*invented: 0' "$OUT/au"
fi
tail -1 "$OUT/tests"; echo "ALL GATES HOLD"
