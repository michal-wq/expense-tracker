#!/usr/bin/env bash
#
# Smoke test for a running Expense Tracker instance.
#
# Usage: checks/smoke-test.sh <base-url>
# Example: checks/smoke-test.sh https://expense-tracker.onrender.com
#
# Checks:
#   1. GET  /health         -> 200 and "status":"ok" (retried: Render free
#                              instances need up to ~1 minute to cold start)
#   2. GET  /expenses       -> 200
#   3. POST /api/expenses   -> 400 for an invalid body (no database needed)
#
# Needs only bash, curl and grep. Exits non-zero on the first failure.

set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: $0 <base-url>" >&2
  exit 2
fi

BASE_URL="${1%/}"
HEALTH_RETRIES="${HEALTH_RETRIES:-12}"
BACKOFF_SECONDS="${BACKOFF_SECONDS:-5}"

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

echo "Target: ${BASE_URL}"

echo "== 1/3 GET /health (waits for cold start) =="
for attempt in $(seq 1 "$HEALTH_RETRIES"); do
  if body="$(curl -sS --max-time 30 -w $'\n%{http_code}' "${BASE_URL}/health" 2>/dev/null)"; then
    status="${body##*$'\n'}"
    body="${body%$'\n'*}"
    if [ "$status" = "200" ] && printf '%s' "$body" | grep -Eq '"status":[[:space:]]*"ok"'; then
      echo "  OK (attempt ${attempt}): ${body}"
      break
    fi
  fi
  [ "$attempt" -lt "$HEALTH_RETRIES" ] || fail "/health not healthy after ${HEALTH_RETRIES} attempts"
  echo "  not ready (attempt ${attempt}/${HEALTH_RETRIES}), waiting $((BACKOFF_SECONDS * attempt))s..."
  sleep $((BACKOFF_SECONDS * attempt))
done

echo "== 2/3 GET /expenses =="
status="$(curl -sS --max-time 30 -o /dev/null -w '%{http_code}' "${BASE_URL}/expenses")" || fail "request failed"
[ "$status" = "200" ] || fail "/expenses returned HTTP ${status} (expected 200)"
echo "  OK: 200"

echo "== 3/3 POST /api/expenses with invalid body =="
status="$(curl -sS --max-time 30 -o /dev/null -w '%{http_code}' \
  -H 'Content-Type: application/json' -d '{}' "${BASE_URL}/api/expenses")" || fail "request failed"
[ "$status" = "400" ] || fail "POST /api/expenses returned HTTP ${status} (expected 400)"
echo "  OK: 400"

echo
echo "SMOKE TEST PASSED"
