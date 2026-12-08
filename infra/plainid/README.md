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
| `mcp-gateway-values.example.yaml` | PlainID MCP Gateway chart (`mcp-gateway` 1.0.6, namespace `kestrel-ai`) | Gateway release values: the `kestrel` MCP server, the PAA runtime, the tools asset, port 5235 |


## AI assistant: PlainID MCP Gateway (chart 1.2.0)

```
assistant-svc (kestrel) --Authorization + X-End-User-Token (user's Cognito token)-->
  kestrel-mcp-gateway.kestrel-ai:5235 (PlainID MCP Gateway) --asks the PAA runtime which tools-->
  kestrel-mcp.kestrel:8000/mcp --same token--> /api/* (PlainID sidecar + data scope, as on the website)
```

The assistant has two layers of PlainID authorization:

1. **Tool level.** The MCP Gateway lists to each user only the tools PlainID allows them, and refuses
   calls to the others. Tool names are not prefixed (`get_customer`, not `kestrel___get_customer`).
2. **Data level (unchanged).** Every tool calls the normal `/api` endpoints with the user's own token,
   so the PlainID sidecar and the app's data scope (rows, masking, limits) apply as on the website.

How the pods are set up:

| Pod | Namespace | `plainid-authz: enabled` | Why |
| --- | --- | --- | --- |
| `assistant-svc` | kestrel | yes | the sidecar checks `POST /api/assistant/chat` (`bank_api` asset `assistant`) |
| `kestrel-mcp` | kestrel | **no** | the gateway authorizes tools; API enforcement would deny `/mcp` |
| `kestrel-mcp-gateway` | kestrel-ai | no (no PlainID injection there) | |

Namespace `kestrel` has `pid-injection=enabled`, so every pod there gets a `plainid-authz` container. Only
labeled pods are enforced (the `PlainidSidecar` workloadSelector). `kestrel-mcp` has no route from
outside. An Istio `AuthorizationPolicy` lets only `cluster.local/ns/kestrel-ai/sa/kestrel-mcp-gateway` call
it (`assistant.mcpGateway.namespace` and `.serviceAccount`). A `RequestAuthentication` validates the user's
token whether it arrives in `X-End-User-Token` or `Authorization`. `initialize` and `tools/list` need no user
token, because the gateway lists tools at startup. `tools/call` without one gets a 401 and never reaches
`/api`.

### 1. Namespace and pull secret

```bash
kubectl create namespace kestrel-ai
kubectl label namespace kestrel-ai istio-injection=enabled     # Istio only: no pid-injection label
kubectl -n kestrel-ai create secret docker-registry plainid-acr \
  --docker-server=registry.plainid.io --docker-username=<user> --docker-password=<token>
```

Namespace `kestrel` enforces strict mTLS, so the gateway must have the Istio sidecar to reach `kestrel-mcp`.

### 2. Install the gateway

```bash
cp infra/plainid/mcp-gateway-values.example.yaml infra/plainid/mcp-gateway-values.yaml   # git-ignored
# fill in plainID.toolsAsset (step 3) and plainID.clientID (the scope's Client ID)
helm upgrade --install kestrel-mcp-gateway oci://registry.plainid.io/helm/mcp-gateway --version 1.0.6 \
  -n kestrel-ai -f infra/plainid/mcp-gateway-values.yaml
```

The values give it fixed names (`fullnameOverride` and `serviceAccount.name` `kestrel-mcp-gateway`), so the
Kestrel chart's defaults match. Its config:
- `mcpServers.kestrel` points at `http://kestrel-mcp.kestrel.svc.cluster.local:8000/mcp` and forwards
  `Authorization`, `X-End-User-Token` and `X-Agent-Token`.
- `plainID.runtimeBaseURL` is the in-cluster PAA runtime, and it sends `Authorization` with each decision
  request (the scope uses Authorization JWT, so `clientSecret` stays empty).
- `mcpProxy.addr` is `:5235`.

**Restart the gateway after kestrel-mcp is deployed** (and after every kestrel-mcp change to its tools).
It reads the tool list when it starts:

```bash
kubectl -n kestrel-ai rollout restart deploy/kestrel-mcp-gateway
```

### 3. PlainID setup

1. **Tools asset type.** Create the asset type that holds the MCP tools, and put its name in
   `plainID.toolsAsset`. Add one asset per tool, named exactly as kestrel-mcp lists them: `get_my_access`,
   `search_customers`, `get_customer`, `list_accounts`, `get_account_transactions`, `list_payments`,
   `get_reports_summary`, `get_audit_events`.
2. **Per-role tool policies.** Tools are denied by default. Grant them per role, for example:

   | Role | Tools |
   | --- | --- |
   | admin | all eight |
   | manager | `get_my_access`, `search_customers`, `get_customer`, `list_accounts`, `get_account_transactions`, `list_payments`, `get_reports_summary` |
   | analyst | `get_my_access`, `search_customers`, `get_customer`, `list_accounts`, `get_account_transactions`, `get_reports_summary` |
   | support | `get_my_access`, `search_customers`, `get_customer`, `list_accounts`, `list_payments` |
   | auditor | `get_my_access`, `search_customers`, `list_accounts`, `list_payments`, `get_reports_summary`, `get_audit_events` |

   A tool missing from a user's list is shown to them as "not permitted by policy". The data a permitted
   tool returns is still limited by the data-level policy.
3. **`bank_api` asset `assistant`.** `assistant-svc` carries the `plainid-authz` label, so the sidecar
   checks `POST /api/assistant/chat` like any other API call. In the `bank_api` resource type, add the
   asset **`assistant`** with action **`POST`**, and grant it to the roles that may use the assistant.
   Without it the chat panel shows a 403 from the mesh.

### Optional: agent identity

If `assistant.agentTokenSecret` names a Secret with key `agent-token`, the assistant sends it as
`X-Agent-Token` on every MCP call. The gateway forwards it to kestrel-mcp (which ignores it). To send it
to the PlainID runtime too, add it to `plainID.headersToForward`. Without it the header is omitted.

## AI assistant without the gateway: `assistant.toolAuthz: plainid` (chart 1.2.2)

assistant-svc authorizes tools itself with the PlainID runtime, and calls kestrel-mcp directly. The pattern
is "prepare the eligible toolset per question, recheck every invocation, execute only if authorized".

```
assistant-svc (kestrel)
  1. prepare  POST <plainidToolsRuntimeUrl>/runtime/token/v3        -> tools this user may be offered
  2. recheck  POST <plainidToolsRuntimeUrl>/runtime/permit-deny/v3  -> before every call; only PERMIT runs
  3. call     kestrel-mcp.kestrel:8000/mcp --same token--> /api/* (PlainID sidecar + data scope)
```

- Both runtime calls send the user's Cognito token as `Authorization: Bearer` and
  `{"clientId": <plainid.clientId>, "clientSecret": ""}`. The scope's Scope Auth Method is Authorization JWT.
- **Prepare.** The eligible tools are the `path` of every access entry whose `resourceType` is
  `assistant.toolsAsset` (default `tools`). The model is offered only those. None is valid: the assistant then
  answers as a plain chat, without bank data. The others show as "not permitted" in the panel.
- **Recheck.** Before each call: `listOfResources: [{resourceType: tools, resources: [{path: <tool>,
  actions: [{action: <assistant.toolsAction, default call>}]}]}]`. Only `"result": "PERMIT"` executes. DENY,
  or any error, gives the model a "not permitted by policy" tool result. kestrel-mcp is not called, and the
  chat goes on.
- Each decision is logged by `bank.tool_authz` (`tool=… decision=… user=…`), never with a token.
- The check sits behind the `ToolAuthorizer` interface (`services/bank/tool_authz.py`). A PlainID V5 SDK
  implementation, with the native tool asset and the call arguments, can replace it.

Setup:

```bash
helm upgrade kestrel charts/kestrel-bank -n kestrel --reset-then-reuse-values \
  --set assistant.toolAuthz=plainid \
  --set plainid.clientId=<scope client ID>      # unless plainid.credentialsSecret is set
# optional: --set assistant.plainidToolsRuntimeUrl=http://plainid-plainid-paa-runtime.plainid/api
#           --set assistant.toolsAsset=tools --set assistant.toolsAction=call
```

- The chart sets `MCP_URL` to `http://kestrel-mcp.<namespace>.svc.cluster.local:8000/mcp`. kestrel-mcp's
  `AuthorizationPolicy` then allows only `cluster.local/ns/<namespace>/sa/assistant-svc` (the gateway's
  service account is no longer allowed).
- The `kestrel-mcp-gateway` release isn't needed in this mode.
- PlainID: the same setup as step 3 above. The tools asset type is named `tools` (or set
  `assistant.toolsAsset`). Give it the eight tool assets with action `call`, the per-role tool policies,
  and the `bank_api` asset `assistant` with `POST`. The scope must list the tools asset type, so that
  `token/v3` returns it.

### Alternative (not deployed)

An Amazon Bedrock AgentCore Gateway design is kept in [`docs/alternatives/agentcore/`](../../docs/alternatives/agentcore/README.md).