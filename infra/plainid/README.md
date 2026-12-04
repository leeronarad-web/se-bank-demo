# PlainID hybrid PAA and sidecar settings for Kestrel

Files used in guide Step 8. Copy the `*.example.yaml` files, fill in your values,
and keep the filled copies out of git (they hold secrets).

| File | Goes with | Purpose |
| --- | --- | --- |
| `paa-values.yaml` | PlainID PAA chart (`plainid-paa`) | Turns on `pip2` and `secretsMgmt`, sets `apiBaseUrl`, mounts the corrected runtime config |
| `paa-platform-entities.example.yaml` | PAA chart | API client `pip2` uses to fetch Platform assets from the tenant |
| `make-runtime-config.sh` | PAA | Builds the `paa-runtime-config` ConfigMap: runtime PIP v2 URLs pointed at `pip2` |
| `kestrel-sidecar.example.yaml` | PlainID authz-envoy operator | `PlainidSidecar` for the four Kestrel services |
| `kestrel-filter.yaml` | Istio | `EnvoyFilter` sending inbound requests on port 8000 to the PlainID sidecar |
