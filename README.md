# Amazon Bedrock AgentCore Gateway - Request Interceptor Demo

Amazon Bedrock AgentCore Gateway の Request Interceptor を使って、ツール実行時の認可制御を実装するサンプルです。

## 概要

Request Interceptor を使用して、`tools/call` のリクエスト時にユーザーの権限をチェックし、許可されていないツールの実行を拒否します。

- 権限あり → リクエストをそのまま通過（ターゲットを呼び出す）
- 権限なし → 早期に拒否レスポンスを返却（ターゲット呼び出しをスキップ）

## 構成

```
├── gateway.tf           # AgentCore Gateway（Request Interceptor 設定）
├── lambda.tf            # Lambda 関数
├── cognito.tf           # Cognito User Pool
├── variables.tf         # 変数定義
├── outputs.tf           # 出力値
├── versions.tf          # Provider 設定
└── lambda/
    ├── request_interceptor/
    │   └── handler.py   # 権限チェック & 早期拒否
    └── mcp_tools/
        └── handler.py   # MCP Tools 実装
```

## 権限モデル

| グループ | 許可されるツール |
|---------|----------------|
| admin | 全ツール |
| power_user | search, read, write, list |
| reader | search, read, list |
| guest | list |

## 使い方

### デプロイ

```bash
terraform init
terraform apply
```

### 環境変数の設定

```bash
export GATEWAY_URL=$(terraform output -raw gateway_url)
export USER_POOL_ID=$(terraform output -raw cognito_user_pool_id)
export CLIENT_ID=$(terraform output -raw cognito_client_id)
```

### テストユーザーの作成

```bash
# ユーザー作成
aws cognito-idp admin-create-user \
  --user-pool-id ${USER_POOL_ID} \
  --username test-user \
  --user-attributes Name=email,Value=test@example.com \
  --temporary-password 'TempPass123!'

# グループに追加
aws cognito-idp admin-add-user-to-group \
  --user-pool-id ${USER_POOL_ID} \
  --username test-user \
  --group-name reader

# パスワード変更
aws cognito-idp admin-set-user-password \
  --user-pool-id ${USER_POOL_ID} \
  --username test-user \
  --password 'NewPass123!' \
  --permanent
```

### トークン取得

```bash
TOKEN=$(aws cognito-idp admin-initiate-auth \
  --user-pool-id ${USER_POOL_ID} \
  --client-id ${CLIENT_ID} \
  --auth-flow ADMIN_USER_PASSWORD_AUTH \
  --auth-parameters USERNAME=test-user,PASSWORD='NewPass123!' \
  --query 'AuthenticationResult.IdToken' \
  --output text)
```

### ツール実行

```bash
curl -s -X POST ${GATEWAY_URL} \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${TOKEN}" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {
      "name": "request-interceptor-demo-list-documents___list_documents",
      "arguments": {}
    }
  }' | jq .
```

## 前提条件

- Terraform >= 1.5.0
- AWS Provider >= 6.25.0
- AWS CLI（テスト用）

## クリーンアップ

```bash
terraform destroy
```
