output "gateway_url" {
  description = "The gateway's MCP URL: the chart's assistant.mcpUrl."
  value       = aws_bedrockagentcore_gateway.this.gateway_url
}

output "gateway_id" {
  description = "Gateway ID, for PlainID's AgentCore Gateway Authorizer stack."
  value       = aws_bedrockagentcore_gateway.this.gateway_id
}

output "gateway_arn" {
  value = aws_bedrockagentcore_gateway.this.gateway_arn
}

output "gateway_role_name" {
  description = "The gateway's service role."
  value       = aws_iam_role.gateway.name
}

output "target_id" {
  value = aws_bedrockagentcore_gateway_target.kestrel.target_id
}
