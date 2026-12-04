#!/usr/bin/env bash
# The hybrid runtime's built-in config hard-codes its PIP v2 URLs to the cloud template
# https://api.{cell}.{domain}/1.0/views/search. This copies the runtime's own config,
# points both URLs at the in-cluster pip2 service and stores it as a ConfigMap.
# Run after the PAA is installed, then helm upgrade with paa-values.yaml and restart the runtime.
set -euo pipefail
NS="${1:-plainid}"
REL="${2:-plainid}"
PIP2="http://${REL}-plainid-paa-pip2.${NS}.svc.cluster.local:8080/1.0/views/search"
TMP="$(mktemp -d)"
kubectl -n "$NS" exec "deploy/${REL}-plainid-paa-runtime" -- cat /app/conf/config-hybrid.json > "$TMP/config-hybrid.json"
sed -i -E "s#\"url\": \"[^\"]*/1\.0/views/search\"#\"url\": \"${PIP2}\"#g" "$TMP/config-hybrid.json"
grep -c "$PIP2" "$TMP/config-hybrid.json" | grep -q '^2$' || { echo "expected 2 views/search URLs to replace" >&2; exit 1; }
kubectl -n "$NS" create configmap paa-runtime-config --from-file="$TMP/config-hybrid.json" --dry-run=client -o yaml | kubectl apply -f -
rm -rf "$TMP"
echo "ConfigMap $NS/paa-runtime-config points PIP v2 at $PIP2"
echo "Restart the runtime after any change: kubectl -n $NS rollout restart deploy/${REL}-plainid-paa-runtime"
