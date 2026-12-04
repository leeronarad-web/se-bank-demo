#!/usr/bin/env bash
# Reads the IdP Terraform outputs and:
#   1. writes values.cognito.yaml (non-secret settings) for the Helm chart
#   2. creates/updates the kestrel-service-credentials Secret in the namespace
# Usage: ./scripts/cognito-to-helm.sh <path-to-plainid-harness-idp> [namespace]
set -euo pipefail
IDP="${1:?path to the plainid-harness-idp Terraform folder}"
NS="${2:-kestrel}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tf() { terraform -chdir="$IDP" output "$@"; }

IDS=$(tf -json service_client_ids)
SECRETS=$(tf -json service_client_secrets)
for s in accounts-svc customers-svc payments-svc reporting-svc; do
  [ "$(echo "$IDS" | jq -r --arg s "$s" '.[$s] // empty')" ] || { echo "Missing Cognito client for $s. Apply infra/cognito/kestrel.auto.tfvars first." >&2; exit 1; }
done

cat > "$ROOT/values.cognito.yaml" <<YAML
cognito:
  issuer: "$(tf -raw oidc_issuer)"
  tokenEndpoint: "$(tf -raw token_endpoint)"
  hostedLoginBaseUrl: "$(tf -raw hosted_login_base_url)"
  uiClientId: "$(tf -raw ui_client_id)"
  userClientIds: ["$(tf -raw ui_client_id)", "$(tf -raw test_runner_client_id)"]
  uiScopes: "$(tf -raw ui_scopes)"
  serviceScope: "$(tf -raw service_scope)"
YAML

kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
ARGS=()
for s in accounts-svc customers-svc payments-svc reporting-svc; do
  ARGS+=(--from-literal="$s-client-id=$(echo "$IDS" | jq -r --arg s "$s" '.[$s]')")
  ARGS+=(--from-literal="$s-client-secret=$(echo "$SECRETS" | jq -r --arg s "$s" '.[$s]')")
done
# client_id -> service name, used by every service to name its callers
MAP=$(echo "$IDS" | jq -c 'with_entries({key: .value, value: .key})')
kubectl -n "$NS" create secret generic kestrel-service-credentials "${ARGS[@]}" \
  --from-literal="client-id-map=$MAP" --dry-run=client -o yaml | kubectl apply -f -
echo "Wrote $ROOT/values.cognito.yaml and secret $NS/kestrel-service-credentials"
