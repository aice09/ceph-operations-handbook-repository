#!/usr/bin/env bash
# Read-only example: log in to the Ceph dashboard API, read minimal health, log out.
# Credentials come only from the environment and from a password file. Nothing is printed except the health JSON.
set -euo pipefail

: "${DASH_URL:?set DASH_URL, for example https://dashboard.example.com:8443}"
: "${DASH_USER:?set DASH_USER to a dashboard user with read permissions}"
: "${DASH_PASS_FILE:?set DASH_PASS_FILE to a file readable only by you}"

ACCEPT="Accept: application/vnd.ceph.api.v1.0+json"
BASE="${DASH_URL%/}"

# The password is read by Python and sent on standard input, so it never appears in the process list.
TOKEN=$(python3 - "$DASH_USER" "$DASH_PASS_FILE" <<'PY' | curl -sS --fail -X POST "$BASE/api/auth" \
    -H "$ACCEPT" -H "Content-Type: application/json" --data-binary @- \
    | python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])'
import json, sys
print(json.dumps({"username": sys.argv[1], "password": open(sys.argv[2]).read().strip(), "ttl": 1}))
PY
)

logout() {
    curl -sS -o /dev/null -X POST "$BASE/api/auth/logout" -H "$ACCEPT" -H "Authorization: Bearer $TOKEN" || true
}
trap logout EXIT

curl -sS --fail -H "$ACCEPT" -H "Authorization: Bearer $TOKEN" "$BASE/api/health/minimal"
echo
