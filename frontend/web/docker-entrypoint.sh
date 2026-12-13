#!/bin/sh
# Write /config.js from environment variables so one image serves every env (§10).
set -eu

cat > /usr/share/nginx/html/config.js <<EOF
window.__MOCHE_CONFIG__ = {
  apiBaseUrl: "${API_BASE_URL:?API_BASE_URL is required}",
  cognitoRegion: "${COGNITO_REGION:-us-east-1}",
  userPoolId: "${COGNITO_USER_POOL_ID:?COGNITO_USER_POOL_ID is required}",
  userPoolClientId: "${COGNITO_CLIENT_ID:?COGNITO_CLIENT_ID is required}",
  meshEnabled: ${MESH_ENABLED:-false},
  meshUrl: "${MESH_URL:-}",
};
EOF
