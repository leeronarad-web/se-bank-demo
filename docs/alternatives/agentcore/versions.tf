terraform {
  required_version = ">= 1.6"
  required_providers {
    # aws_bedrockagentcore_gateway and _gateway_target, with interceptor_configuration,
    # mcp_server.listing_mode and metadata_configuration, were checked against 6.75.0.
    aws = { source = "hashicorp/aws", version = ">= 6.75.0, < 7.0.0" }
  }
}

provider "aws" {
  region = var.region
}
