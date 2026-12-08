# Amazon Bedrock AgentCore Gateway in front of kestrel-mcp:
#   assistant-svc --(user's Cognito access token)--> gateway [JWT authorizer, PlainID interceptor]
#     --> https://mcp.<domain>/mcp (Istio ingress) --> kestrel-mcp --> /api/* as the user

data "aws_caller_identity" "current" {}

locals {
  interceptor = var.interceptor_lambda_arn != ""
}

# ---------- gateway service role ----------

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["bedrock-agentcore.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "gateway" {
  name               = "${var.name}-gateway"
  assume_role_policy = data.aws_iam_policy_document.trust.json
  tags               = var.tags
}

# The gateway invokes the interceptor with its service role.
data "aws_iam_policy_document" "invoke_interceptor" {
  count = local.interceptor ? 1 : 0
  statement {
    actions   = ["lambda:InvokeFunction"]
    resources = [var.interceptor_lambda_arn]
  }
}

resource "aws_iam_role_policy" "invoke_interceptor" {
  count  = local.interceptor ? 1 : 0
  name   = "invoke-plainid-interceptor"
  role   = aws_iam_role.gateway.id
  policy = data.aws_iam_policy_document.invoke_interceptor[0].json
}

# ---------- gateway ----------

resource "aws_bedrockagentcore_gateway" "this" {
  name          = var.name
  description   = "Kestrel Bank assistant tools (kestrel-mcp), authorized per tool by PlainID"
  role_arn      = aws_iam_role.gateway.arn
  protocol_type = "MCP"

  # Inbound: the user's Cognito access token, issued to the Kestrel UI client.
  authorizer_type = "CUSTOM_JWT"
  authorizer_configuration {
    custom_jwt_authorizer {
      discovery_url   = var.cognito_discovery_url
      allowed_clients = [var.ui_client_id]
    }
  }

  # PlainID's AgentCore Gateway Authorizer: sees every request (tools/list, tools/call) and
  # response, with the request headers (Authorization, X-End-User-Token, X-Agent-Token).
  dynamic "interceptor_configuration" {
    for_each = local.interceptor ? [1] : []
    content {
      interception_points = ["REQUEST", "RESPONSE"]
      input_configuration {
        pass_request_headers = true
      }
      interceptor {
        lambda {
          arn = var.interceptor_lambda_arn
        }
      }
    }
  }

  # PlainID's stack may attach the interceptor itself: don't remove it on the next apply.
  # To change interceptor_lambda_arn later, run: terraform apply -replace=aws_bedrockagentcore_gateway.this
  lifecycle {
    ignore_changes = [interceptor_configuration]
  }

  tags = var.tags

  depends_on = [aws_iam_role_policy.invoke_interceptor]
}

# ---------- target: kestrel-mcp ----------

resource "aws_bedrockagentcore_gateway_target" "kestrel" {
  name               = var.target_name
  gateway_identifier = aws_bedrockagentcore_gateway.this.gateway_id
  description        = "kestrel-mcp: read-only Kestrel Bank tools, called as the signed-in user"

  target_configuration {
    mcp {
      mcp_server {
        endpoint     = var.mcp_endpoint
        listing_mode = var.listing_mode
      }
    }
  }

  # Forward the caller's JWT in Authorization (the mesh in front of kestrel-mcp requires a
  # valid Cognito JWT). Omitted for "none".
  dynamic "credential_provider_configuration" {
    for_each = var.target_outbound_auth == "jwt_passthrough" ? [1] : []
    content {
      jwt_passthrough {}
    }
  }

  # The user's token, as sent by assistant-svc. Authorization can't be allowlisted here.
  metadata_configuration {
    allowed_request_headers = ["X-End-User-Token"]
  }
}
