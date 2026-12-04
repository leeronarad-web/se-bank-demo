# Kestrel Bank: a PlainID authorization test application

A fictional bank's operations portal for testing PlainID with real users, roles,
data and service-to-service calls on AWS.

| Part | Where | What it is |
| --- | --- | --- |
| Frontend | `frontend/` | React + TypeScript (Vite), served by nginx. Persona sign-in through Cognito, role-dependent views, an access trace and an access lab. |
| Backend | `services/` | One Python (FastAPI) image running four services: accounts, customers, payments, reporting. |
| Database | `services/sql/` | Postgres schema, seed data (24 customers, 69 accounts, ~3,100 transactions, 12 payments) and read-only `pip.*` views for PlainID's PIP. |
| Helm chart | `charts/kestrel-bank/` | Services, frontend, optional in-cluster Postgres, migration job, Istio gateway, routes, JWT validation and strict mTLS. |
| Infrastructure | `infra/` | eksctl cluster, gp3 storage class, Istio ingress values, Cognito variables, and PlainID PAA and sidecar settings (`infra/plainid/`). |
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

## Local development

```bash
cp local/.env.example .env          # fill from the IdP Terraform outputs
docker compose up --build -d        # Postgres, migrations, services, gateway on :8080
cd frontend && cp .env.example .env.local && npm install && npm run dev   # http://localhost:5173
```
