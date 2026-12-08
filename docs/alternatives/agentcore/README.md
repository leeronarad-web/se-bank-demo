# Alternative: Amazon Bedrock AgentCore Gateway for the Kestrel assistant

> **Not deployed.** Kestrel Bank uses PlainID's MCP Gateway (`infra/plainid/README.md`). This is an
> alternative design kept for reference: Amazon Bedrock AgentCore Gateway with PlainID's AgentCore
> Gateway Authorizer. It validated (`terraform validate`, hashicorp/aws 6.75.0) but was never applied.
> Chart 1.2.0 doesn't support it as shipped. It would need back the `mcp.<domain>` ingress host,
> VirtualService and an ingress-only AuthorizationPolicy for kestrel-mcp. assistant-svc already strips
> AgentCore's `<target>___` tool prefix.

Terraform for the MCP gateway that sits between `assistant-svc` and `kestrel-mcp`. PlainID's
**Amazon Bedrock AgentCore Gateway Authorizer** (a Lambda interceptor, set up in
PlainID's docs) decides which tools each user's agent may list and call.

```
assistant-svc --Authorization: Bearer <user's Cognito access token>, X-End-User-Token--> AgentCore gateway
   inbound CUSTOM_JWT authorizer (Cognito, UI client only)
   PlainID interceptor (REQUEST + RESPONSE): filters tools/list, refuses tools/call
 --> https://mcp.<domain>/mcp  (Istio ingress, NLB TLS)
 --> kestrel-mcp (only from the ingress gateway, Cognito JWT required) --> /api/* as the user
```

Checked with Terraform 1.17 and hashicorp/aws 6.75.0: `terraform validate` passes. Every resource and
argument used here exists in that provider version, so no AWS CLI fallback is needed.

## What it creates

| Resource | Notes |
| --- | --- |
| `aws_iam_role.gateway` | Gateway service role, trusted by `bedrock-agentcore.amazonaws.com` in this account. PlainID's stack needs its name (`GatewayServiceRoleName`). |
| `aws_bedrockagentcore_gateway.this` | `protocol_type = "MCP"`, `authorizer_type = "CUSTOM_JWT"` with the Cognito discovery URL, `allowed_clients = [ui_client_id]`. Optional `interceptor_configuration`: `REQUEST` and `RESPONSE`, `pass_request_headers = true`, Lambda `interceptor_lambda_arn`. |
| `aws_bedrockagentcore_gateway_target.kestrel` | MCP server target `https://mcp.<domain>/mcp`, `listing_mode = "DYNAMIC"`, `jwt_passthrough` outbound auth, propagates `X-End-User-Token`. Tools appear as `kestrel___<tool>`. |

Outputs: `gateway_url` (the chart's `assistant.mcpUrl`), `gateway_id`, `gateway_arn`, `gateway_role_name`, `target_id`.

## Before you apply

1. **DNS and TLS for `mcp.<domain>`.** Point `mcp.<domain>` at the Istio ingress NLB (the same target as
   `<domain>`), and make sure the NLB's ACM certificate covers it (add it as a SAN, or use `*.<domain>`).
   The gateway calls `https://mcp.<domain>/mcp` from the internet.
2. **Deploy the chart with the assistant on** (it serves `mcp.<domain>`). It needs `assistant.mcpUrl`,
   which you only get from this module. Apply this module first, then the chart. The target won't be
   called until a user lists tools (`DYNAMIC`).

## Apply

```bash
cd docs/alternatives/agentcore
cp terraform.tfvars.example terraform.tfvars     # fill in; no secrets in it
terraform init
terraform apply
terraform output -raw gateway_url                 # -> helm --set assistant.mcpUrl=...
terraform output -raw gateway_id                  # -> PlainID stack GatewayIdentifier
terraform output -raw gateway_role_name           # -> PlainID stack GatewayServiceRoleName
```

`cognito_discovery_url` is the chart's `cognito.issuer` plus `/.well-known/openid-configuration`.
`ui_client_id` is `cognito.uiClientId`. The assistant forwards the user's access token from the UI client,
so restricting `allowed_clients` to that client is enough.

## The interceptor: two ways

PlainID's documentation says its CloudFormation stack **attaches the Authorizer to the gateway itself**,
as its last step, and **refuses to install if the gateway already has an interceptor**. So:

- **Recommended:** leave `interceptor_lambda_arn = ""`, apply, then deploy PlainID's stack with this
  gateway's ID and role name. Terraform ignores later changes to `interceptor_configuration`
  (`lifecycle.ignore_changes`), so the next `terraform apply` won't detach PlainID's interceptor.
- **Terraform attaches it:** set `interceptor_lambda_arn` to the Authorizer Lambda's ARN. The module
  attaches it to `REQUEST` and `RESPONSE` with `pass_request_headers = true` and gives the gateway role
  `lambda:InvokeFunction` on it. *Confirm with PlainID* that the Authorizer works when it was not attached
  by its own stack, and which interception points and options it expects. PlainID's docs say it uses both
  request and response but don't name the points or mention `passRequestHeaders`.

To change an interceptor Terraform attached, run `terraform apply -replace=aws_bedrockagentcore_gateway.this`.
That creates a new gateway with a new URL and ID, so update the chart and PlainID's stack afterwards.

## Things AWS's documentation doesn't settle

- **`jwt_passthrough` on an MCP server target.** The provider has the block, but AWS's MCP-target guide
  lists only OAuth, IAM (SigV4), API key and no auth for MCP servers. It's what forwards the user's JWT in
  `Authorization`, which the mesh requires on `mcp.<domain>`. If `apply` rejects it:
  1. set `target_outbound_auth = "none"`;
  2. check whether PlainID's interceptor puts the user's token in `Authorization` on the way to the
     target (AWS: "Authorization header cannot be allowlisted during target creation. However it will be
     forwarded to the target when provided by an interceptor lambda"). *Confirm with PlainID.*
  3. If nothing forwards it, drop the JWT requirement from that ingress-only policy. The ingress-only
     AuthorizationPolicy stays. kestrel-mcp still refuses calls without `X-End-User-Token`, and every
     `/api` service still validates that token (mesh `RequestAuthentication` and the app).
- **`X-End-User-Token`** is propagated by `metadata_configuration.allowed_request_headers`. That is
  documented (at most 10 headers, names `[A-Za-z0-9_-]`, no `X-Amzn-` prefix, `Authorization` not allowed).
- **`listing_mode = "DYNAMIC"`.** With `DEFAULT`, creating the target makes the gateway synchronize tools
  (`tools/list`) with the target's outbound credential, and no user token is available then. kestrel-mcp
  and the mesh refuse that call. `DYNAMIC` forwards `tools/list` when a client lists tools. If your
  account or region doesn't support it, a static `mcp_tool_schema` is the documented alternative (it turns
  off synchronization). Its inline format is "aligned with the MCP specification" and not spelled out further.
- **Session header.** kestrel-mcp is stateless (`Mcp-Session-Id` isn't used), so it isn't propagated.

## Teardown

Remove PlainID's stack first (it modified the gateway and its role), then run `terraform destroy`.
