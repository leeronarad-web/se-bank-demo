variable "region" {
  description = "AWS region for the gateway (same region as Bedrock for the assistant)."
  type        = string
  default     = "us-east-2"
}

variable "name" {
  description = "Gateway name. Also prefixes the IAM role."
  type        = string
  default     = "kestrel-assistant"
}

variable "cognito_discovery_url" {
  description = "OpenID discovery URL of the Cognito user pool: <issuer>/.well-known/openid-configuration (the chart's cognito.issuer plus that suffix)."
  type        = string
  validation {
    condition     = can(regex("^https://.+/\\.well-known/openid-configuration$", var.cognito_discovery_url))
    error_message = "Use the full discovery URL, ending in /.well-known/openid-configuration."
  }
}

variable "ui_client_id" {
  description = "Cognito app client ID of the Kestrel UI (the chart's cognito.uiClientId). Only access tokens issued to this client get through the gateway."
  type        = string
}

variable "mcp_endpoint" {
  description = "kestrel-mcp on the Istio ingress: https://mcp.<domain>/mcp."
  type        = string
  validation {
    condition     = can(regex("^https://[^/]+/mcp$", var.mcp_endpoint))
    error_message = "Expected https://<host>/mcp."
  }
}

variable "interceptor_lambda_arn" {
  description = <<-EOT
    ARN of PlainID's AgentCore Gateway Authorizer Lambda, attached as the REQUEST and RESPONSE
    interceptor. Leave empty when PlainID's CloudFormation stack attaches the interceptor itself
    (see README: confirm with PlainID which of the two your stack version expects).
  EOT
  type        = string
  default     = ""
}

variable "target_name" {
  description = "Gateway target name. AgentCore lists tools as <target_name>___<tool>."
  type        = string
  default     = "kestrel"
}

variable "target_outbound_auth" {
  description = <<-EOT
    How the gateway authenticates to kestrel-mcp:
      jwt_passthrough  forward the caller's Cognito JWT in Authorization (the mesh requires it on
                       mcp.<domain>). The provider has the block; AWS's MCP-target docs don't list it,
                       so if apply rejects it, use "none" (see README).
      none             no outbound credential. Then Authorization reaches kestrel-mcp only if the
                       interceptor sets it; otherwise the mesh can't require a JWT on mcp.<domain>.
  EOT
  type        = string
  default     = "jwt_passthrough"
  validation {
    condition     = contains(["jwt_passthrough", "none"], var.target_outbound_auth)
    error_message = "jwt_passthrough or none."
  }
}

variable "listing_mode" {
  description = <<-EOT
    DYNAMIC: tools/list is forwarded to kestrel-mcp when a client lists tools (as the user, so PlainID
    can filter it). DEFAULT makes the gateway synchronize tools at create time without a user token,
    which kestrel-mcp refuses.
  EOT
  type        = string
  default     = "DYNAMIC"
  validation {
    condition     = contains(["DYNAMIC", "DEFAULT"], var.listing_mode)
    error_message = "DYNAMIC or DEFAULT."
  }
}

variable "tags" {
  type    = map(string)
  default = { app = "kestrel-bank" }
}
