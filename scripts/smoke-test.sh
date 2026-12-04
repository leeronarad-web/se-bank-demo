#!/usr/bin/env bash
# Calls /api/me and /api/accounts as each persona through the gateway.
# Usage: ./scripts/smoke-test.sh <path-to-plainid-harness-idp> https://bank.example.com
set -euo pipefail
IDP="${1:?path to plainid-harness-idp}"; BASE="${2:?base URL}"
for p in alice_admin bob_manager carol_analyst_eu dave_support erin_auditor frank_no_role; do
  TOKEN=$("$IDP/scripts/get-user-token.sh" "$p")
  me=$(curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $TOKEN" "$BASE/api/me")
  accts=$(curl -s -H "Authorization: Bearer $TOKEN" "$BASE/api/accounts" | jq -r 'if .items then "\(.items|length) accounts" else "denied: \(.reason // .detail.reason // "?")" end')
  printf "%-18s /api/me %s   /api/accounts %s\n" "$p" "$me" "$accts"
done
