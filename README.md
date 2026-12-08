# Kestrel Bank: a PlainID authorization test application

A fictional bank's operations portal for testing PlainID with real users, roles,
data and service-to-service calls on AWS.

| Part | Where | What it is |
| --- | --- | --- |
| Frontend | `frontend/` | React + TypeScript (Vite), served by nginx. Persona sign-in through Cognito, role-dependent views, an access trace and an access lab. |
| Backend | `services/` | One Python (FastAPI) image running four services: accounts, customers, payments, reporting; plus, with the assistant on, assistant-svc and the kestrel-mcp MCP server. |
| Database | `services/sql/` | Postgres schema, seed data (24 customers, 69 accounts, ~3,100 transactions, 12 payments) and read-only `pip.*` views for PlainID's PIP. |
| Helm chart | `charts/kestrel-bank/` | Services, frontend, optional in-cluster Postgres, migration job, Istio gateway, routes, JWT validation and strict mTLS. |
| Infrastructure | `infra/` | eksctl cluster, gp3 storage class, Istio ingress values, Cognito variables, PlainID PAA and sidecar settings (`infra/plainid/`), including the PlainID MCP Gateway values for the assistant. |
| Scripts | `scripts/` | Build and push images, turn Terraform outputs into Helm values and a Secret, smoke test. |
| Local | `docker-compose.yml`, `local/` | Postgres + services + gateway on your machine. |

The step-by-step deployment guide is a separate document ("Kestrel Bank on EKS").

## Policy modes

`authz.mode: demo` uses built-in rules (`services/bank/policy/demo.py`) so the app works
before PlainID is connected. `authz.mode: plainid` gets each user's data scope from the
PlainID Resolution API (`services/bank/policy/plainid.py`), sending the signed-in
user's Cognito token as the credential (`plainid.authMode: jwt`, matching a scope set
to Authorization JWT). Endpoint-level enforcement then comes from the PlainID Istio
sidecar authorizer (`infra/plainid/`).

## AI assistant (chart 1.2.2, `assistant.enabled`)

A chat panel (top bar, "Assistant") answers questions about the bank data the signed-in user may see.

```
chat panel -> assistant-svc (agent, Claude on Amazon Bedrock)
  -> PlainID MCP Gateway (release kestrel-mcp-gateway, namespace kestrel-ai, port 5235)
  -> kestrel-mcp (namespace kestrel, in-cluster only) -> /api/* services
```

- **Tool level:** the PlainID MCP Gateway asks the PlainID runtime which of kestrel-mcp's eight read-only
  tools this user's agent may list and call. A tool that isn't listed, or is refused, is reported as
  "not permitted by policy".
- **Data level (unchanged):** every tool calls the normal `/api` endpoints with the user's own Cognito token,
  so the mesh, the PlainID sidecar and each service's data scope (rows, masking, limits) apply as on the website.
- `assistant-svc` sends the user's token in `Authorization` and `X-End-User-Token`, and the gateway forwards
  both. kestrel-mcp answers `initialize` and `tools/list` without a token, but refuses `tools/call` without one.
- Only the gateway's service account may call kestrel-mcp (Istio `AuthorizationPolicy`). kestrel-mcp has no
  `plainid-authz` label, while `assistant-svc` keeps it, so the sidecar checks `POST /api/assistant/chat`.
- The agent has no identity of its own and no database access. `kestrel-mcp` has no database credentials.
  `assistant-svc` writes one `audit_events` row per question. Version 1 is read-only.

Setup, in order:
1. `infra/eks/assistant-pod-identity.md`: Bedrock access.
2. `infra/plainid/README.md` "AI assistant", steps 1–2: namespace `kestrel-ai` (Istio injection, no PlainID
   injection), the `plainid-acr` pull secret, and the gateway release from `infra/plainid/mcp-gateway-values.example.yaml`:
   ```bash
   helm upgrade --install kestrel-mcp-gateway oci://registry.plainid.io/helm/mcp-gateway --version 1.0.6 \
     -n kestrel-ai -f infra/plainid/mcp-gateway-values.yaml
   ```
3. Turn the assistant on in Kestrel:
   ```bash
   helm upgrade kestrel charts/kestrel-bank -n kestrel --reset-then-reuse-values \
     --set assistant.enabled=true --set assistant.bedrockModelId=<model or inference profile id>
   ```
   `assistant.mcpUrl` defaults to `http://kestrel-mcp-gateway.kestrel-ai.svc.cluster.local:5235/mcp`.
4. Restart the gateway so it reads kestrel-mcp's tools:
   `kubectl -n kestrel-ai rollout restart deploy/kestrel-mcp-gateway`.
5. PlainID (`infra/plainid/README.md` step 3): the tools asset type, per-role tool policies, and the
   `bank_api` asset `assistant` with `POST`.

**Without the gateway (`assistant.toolAuthz: plainid`).** assistant-svc checks tools itself with the PlainID
runtime and calls kestrel-mcp directly:
- Per question, `token/v3` gives the eligible tools. The model is offered only those, and none means a
  plain chat.
- Before every call, `permit-deny/v3` must answer PERMIT. Otherwise the model gets "not permitted by
  policy" and nothing is called.
- Only assistant-svc's service account may call kestrel-mcp.
- Setup: `--set assistant.toolAuthz=plainid --set plainid.clientId=<scope client ID>`. There is no gateway
  release, and the PlainID setup is the same as in step 5. See `infra/plainid/README.md`, "AI assistant
  without the gateway".

Code: `services/bank/services/assistant.py`, `services/bank/tool_authz.py`, `services/bank/services/mcp_server.py`,
`frontend/src/components/AssistantPanel.tsx`.

Tests: `cd services && pip install -r requirements-dev.txt && pytest` (fake Bedrock, fake PlainID MCP
Gateway, fake PlainID runtime, fake REST backend, real kestrel-mcp).

An Amazon Bedrock AgentCore Gateway design (not deployed) is kept in `docs/alternatives/agentcore/`.
## Local development

```bash
cp local/.env.example .env          # fill from the IdP Terraform outputs
docker compose up --build -d        # Postgres, migrations, services, gateway on :8080
cd frontend && cp .env.example .env.local && npm install && npm run dev   # http://localhost:5173
```
