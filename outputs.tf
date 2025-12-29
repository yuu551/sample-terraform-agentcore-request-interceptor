# =============================================================================
# Outputs
# =============================================================================

# -----------------------------------------------------------------------------
# Cognito Outputs
# -----------------------------------------------------------------------------

output "cognito_user_pool_id" {
  description = "Cognito User Pool ID"
  value       = aws_cognito_user_pool.main.id
}

output "cognito_user_pool_endpoint" {
  description = "Cognito User Pool endpoint"
  value       = aws_cognito_user_pool.main.endpoint
}

output "cognito_client_id" {
  description = "Cognito User Pool Client ID"
  value       = aws_cognito_user_pool_client.gateway.id
}

output "cognito_domain" {
  description = "Cognito domain for OAuth"
  value       = "https://${aws_cognito_user_pool_domain.main.domain}.auth.${var.aws_region}.amazoncognito.com"
}

output "cognito_token_endpoint" {
  description = "Cognito token endpoint"
  value       = "https://${aws_cognito_user_pool_domain.main.domain}.auth.${var.aws_region}.amazoncognito.com/oauth2/token"
}

# -----------------------------------------------------------------------------
# AgentCore Gateway Outputs
# -----------------------------------------------------------------------------

output "gateway_id" {
  description = "AgentCore Gateway ID"
  value       = aws_bedrockagentcore_gateway.main.gateway_id
}

output "gateway_arn" {
  description = "AgentCore Gateway ARN"
  value       = aws_bedrockagentcore_gateway.main.gateway_arn
}

output "gateway_url" {
  description = "AgentCore Gateway URL (MCP endpoint)"
  value       = aws_bedrockagentcore_gateway.main.gateway_url
}

# -----------------------------------------------------------------------------
# Lambda Outputs
# -----------------------------------------------------------------------------

output "request_interceptor_lambda_arn" {
  description = "Request Interceptor Lambda ARN"
  value       = aws_lambda_function.request_interceptor.arn
}

output "mcp_tools_lambda_arn" {
  description = "MCP Tools Lambda ARN"
  value       = aws_lambda_function.mcp_tools.arn
}

# -----------------------------------------------------------------------------
# Gateway Targets
# -----------------------------------------------------------------------------

output "gateway_targets" {
  description = "Gateway Target IDs"
  value       = { for k, v in aws_bedrockagentcore_gateway_target.tools : k => v.target_id }
}

# -----------------------------------------------------------------------------
# Usage Information
# -----------------------------------------------------------------------------

output "usage_info" {
  description = "How to use the deployed gateway"
  value       = <<-EOT

    =====================================================
    AgentCore Gateway with Request Interceptor
    (Permission-based Tool Authorization)
    =====================================================

    Gateway URL: ${aws_bedrockagentcore_gateway.main.gateway_url}

    ## 1. Get ID Token

    aws cognito-idp admin-initiate-auth \
      --user-pool-id ${aws_cognito_user_pool.main.id} \
      --client-id ${aws_cognito_user_pool_client.gateway.id} \
      --auth-flow ADMIN_USER_PASSWORD_AUTH \
      --auth-parameters USERNAME=<email>,PASSWORD=<password> \
      --query 'AuthenticationResult.IdToken' \
      --output text

    ## 2. Call MCP tools/list

    curl -X POST "${aws_bedrockagentcore_gateway.main.gateway_url}" \
      -H "Authorization: Bearer <ID_TOKEN>" \
      -H "Content-Type: application/json" \
      -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}'

    ## 3. Call MCP tools/call (with Request Interceptor authorization)

    # Admin user - allowed to call delete_document
    curl -X POST "${aws_bedrockagentcore_gateway.main.gateway_url}" \
      -H "Authorization: Bearer <ADMIN_TOKEN>" \
      -H "Content-Type: application/json" \
      -d '{
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
          "name": "${var.project_name}-delete-document___delete_document",
          "arguments": {"document_id": "doc1"}
        }
      }'

    # Reader user - DENIED (Permission denied error)
    curl -X POST "${aws_bedrockagentcore_gateway.main.gateway_url}" \
      -H "Authorization: Bearer <READER_TOKEN>" \
      -H "Content-Type: application/json" \
      -d '{
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
          "name": "${var.project_name}-delete-document___delete_document",
          "arguments": {"document_id": "doc1"}
        }
      }'

    ## 4. User Groups and Tool Access

    | Group      | Allowed Tools                   |
    |------------|--------------------------------|
    | admin      | All tools (*)                  |
    | power_user | search, read, write, list      |
    | reader     | search, read, list             |
    | guest      | list only                      |

  EOT
}
