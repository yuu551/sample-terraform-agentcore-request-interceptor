"""
Request Interceptor Lambda for AgentCore Gateway

tools/call のリクエストをユーザーの権限に基づいて認可チェックし、
権限がない場合は早期に拒否レスポンスを返却する
"""

import json
import logging
import base64
import os
from typing import Any

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# 環境変数からツール権限マッピングを取得
TOOL_PERMISSIONS = json.loads(os.environ.get('TOOL_PERMISSIONS', '{}'))


def decode_jwt_payload(token: str) -> dict:
    """JWTのペイロード部分をデコード（署名検証はGatewayが実施済み）"""
    try:
        # Bearer プレフィックスを除去
        if token.startswith('Bearer '):
            token = token[7:]

        # JWTのペイロード部分を取得（ヘッダー.ペイロード.署名）
        parts = token.split('.')
        if len(parts) != 3:
            return {}

        # Base64デコード（パディング調整）
        payload = parts[1]
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += '=' * padding

        decoded = base64.urlsafe_b64decode(payload)
        return json.loads(decoded)
    except Exception as e:
        logger.warning(f"Failed to decode JWT: {e}")
        return {}


def get_user_groups(event: dict) -> list[str]:
    """リクエストからユーザーのCognitoグループを取得"""
    try:
        gateway_request = event.get('mcp', {}).get('gatewayRequest', {})
        headers = gateway_request.get('headers', {})

        # Authorization ヘッダーから JWT を取得
        auth_header = headers.get('Authorization', '') or headers.get('authorization', '')
        if not auth_header:
            logger.info("No Authorization header found")
            return ['guest']

        payload = decode_jwt_payload(auth_header)

        # Cognito の cognito:groups クレームを取得
        groups = payload.get('cognito:groups', [])
        if not groups:
            # カスタム属性もチェック
            custom_groups = payload.get('custom:groups', '')
            if custom_groups:
                groups = custom_groups.split(',')

        logger.info(f"User groups: {groups}")
        return groups if groups else ['guest']

    except Exception as e:
        logger.error(f"Error getting user groups: {e}")
        return ['guest']


def get_allowed_tools(groups: list[str]) -> set[str]:
    """グループに基づいて許可されたツール名のセットを返す"""
    allowed = set()

    for group in groups:
        group_tools = TOOL_PERMISSIONS.get(group, [])
        if '*' in group_tools:
            # 全ツールアクセス可
            return {'*'}
        allowed.update(group_tools)

    # デフォルトでguestの権限
    if not allowed:
        allowed.update(TOOL_PERMISSIONS.get('guest', ['list']))

    return allowed


def get_tool_name_from_request(request_body: dict) -> str:
    """tools/call リクエストからツール名を取得"""
    params = request_body.get('params', {})
    full_tool_name = params.get('name', '')

    # AgentCore Gateway のツール名形式: {target-name}___{tool-name}
    # 例: request-interceptor-demo-delete-document___delete_document
    if '___' in full_tool_name:
        return full_tool_name.split('___')[-1]  # delete_document
    return full_tool_name


def is_tool_allowed(tool_name: str, allowed_tools: set[str]) -> bool:
    """ツールが許可されているかチェック"""
    if '*' in allowed_tools:
        return True

    # ツール名のカテゴリでマッチング
    # 例: delete_document -> delete
    tool_category = tool_name.split('_')[0] if '_' in tool_name else tool_name

    logger.info(f"Checking tool: {tool_name} -> category: {tool_category}")
    logger.info(f"Allowed tools: {allowed_tools}")

    return tool_name in allowed_tools or tool_category in allowed_tools


def passthrough_request(gateway_request: dict) -> dict:
    """リクエストをそのまま通過させる"""
    return {
        "interceptorOutputVersion": "1.0",
        "mcp": {
            "transformedGatewayRequest": {
                "body": gateway_request.get('body', {})
            }
        }
    }


def deny_response(request_body: dict, tool_name: str, user_groups: list[str]) -> dict:
    """権限なしの拒否レスポンスを返却（ターゲット呼び出しをスキップ）"""
    request_id = request_body.get('id', 1)

    return {
        "interceptorOutputVersion": "1.0",
        "mcp": {
            "transformedGatewayResponse": {
                "statusCode": 403,
                "body": {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32000,
                        "message": f"Permission denied: Tool '{tool_name}' is not allowed for groups {user_groups}"
                    }
                }
            }
        }
    }


def lambda_handler(event: dict, context: Any) -> dict:
    """
    AgentCore Gateway Request Interceptor

    tools/call のリクエストをユーザーの権限に基づいて認可チェックする
    - 権限あり: リクエストをそのまま通過させる（ターゲットを呼び出す）
    - 権限なし: 早期に拒否レスポンスを返却（ターゲット呼び出しをスキップ）
    """
    logger.info(f"Request Interceptor invoked with event keys: {list(event.keys())}")

    mcp_data = event.get('mcp', {})
    gateway_request = mcp_data.get('gatewayRequest', {})
    request_body = gateway_request.get('body', {})

    # MCP メソッドを確認
    mcp_method = request_body.get('method', '')
    logger.info(f"MCP method: {mcp_method}")

    # tools/call 以外はパススルー
    if mcp_method != 'tools/call':
        logger.info(f"Method '{mcp_method}' - passing through unchanged")
        return passthrough_request(gateway_request)

    # tools/call の場合: 権限チェック
    logger.info("Processing tools/call - checking permissions")

    # ユーザーのグループを取得
    user_groups = get_user_groups(event)

    # 呼び出されるツール名を取得
    tool_name = get_tool_name_from_request(request_body)
    logger.info(f"Tool name from request: {tool_name}")

    # 許可されたツールを取得
    allowed_tools = get_allowed_tools(user_groups)
    logger.info(f"Allowed tools for groups {user_groups}: {allowed_tools}")

    # 権限チェック
    if is_tool_allowed(tool_name, allowed_tools):
        logger.info(f"Permission granted: Tool '{tool_name}' is allowed for groups {user_groups}")
        return passthrough_request(gateway_request)
    else:
        logger.warning(f"Permission denied: Tool '{tool_name}' is NOT allowed for groups {user_groups}")
        return deny_response(request_body, tool_name, user_groups)
