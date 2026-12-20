#!/usr/bin/env bash
set -euo pipefail

STACK_NAME="${STACK_NAME:-blanket-run}"
AWS_REGION="${AWS_REGION:-ap-south-1}"
REPO_URL="https://github.com/Nadin-kishore-R/Blanket-Run"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Pick python executable
if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
elif [ -x "$REPO_ROOT/.venv/Scripts/python.exe" ]; then
  PY="$REPO_ROOT/.venv/Scripts/python.exe"
elif command -v python3 >/dev/null 2>&1 && python3 --version >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
else
  PY=""
fi

echo "==> [1/7] Preflight checks..."
MISSING=()
for tool in aws sam node npm; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    MISSING+=("$tool")
  fi
done
if [ -z "$PY" ]; then
  MISSING+=("python3")
fi

if [ ${#MISSING[@]} -gt 0 ]; then
  echo "FAIL: Missing required tools: ${MISSING[*]}"
  echo "BLOCKED: install AWS CLI v2 and AWS SAM CLI, configure AWS credentials (aws configure / aws sso login), then rerun scripts/deploy.sh"
  exit 1
fi

if ! IDENTITY_JSON="$(aws sts get-caller-identity --output json 2>/dev/null)"; then
  echo "FAIL: Unable to verify AWS credentials via sts get-caller-identity"
  echo "BLOCKED: configure AWS credentials (aws configure / aws sso login), then rerun scripts/deploy.sh"
  exit 1
fi

ACCT_LAST4="$("$PY" -c "import json,sys; d=json.loads(sys.stdin.read()); a=d.get('Account',''); print('****'+a[-4:] if len(a)>=4 else '****')" <<<"$IDENTITY_JSON")"
echo "PASS: Authenticated AWS account ${ACCT_LAST4} in region ${AWS_REGION}"

echo "==> [2/7] Validating and building SAM stack..."
sam validate --lint --region "$AWS_REGION"
sam build
echo "PASS: sam validate --lint && sam build"

echo "==> [3/7] Deploying SAM stack (${STACK_NAME})..."
sam deploy \
  --stack-name "$STACK_NAME" \
  --resolve-s3 \
  --capabilities CAPABILITY_IAM \
  --no-confirm-changeset \
  --no-fail-on-empty-changeset \
  --region "$AWS_REGION"
echo "PASS: sam deploy"

echo "==> [4/7] Reading stack outputs..."
get_output() {
  aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --region "$AWS_REGION" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" \
    --output text
}

API_URL="$(get_output ApiUrl)"
WEBSITE_URL="$(get_output WebsiteUrl)"
BUCKET_NAME="$(get_output BucketName)"
DIST_ID="$(get_output DistributionId)"
DONATIONS_TBL="$(get_output DonationsTableName)"
SHELTERS_TBL="$(get_output SheltersTableName)"
ACTIVITY_TBL="$(get_output ActivityLogTableName)"
echo "PASS: Outputs loaded (ApiUrl=${API_URL}, WebsiteUrl=${WEBSITE_URL})"

echo "==> [5/7] Seeding DynamoDB tables..."
AWS_REGION="$AWS_REGION" \
DONATIONS_TABLE="$DONATIONS_TBL" \
SHELTERS_TABLE="$SHELTERS_TBL" \
ACTIVITY_LOG_TABLE="$ACTIVITY_TBL" \
  "$PY" backend/seed_data.py --target aws --reset
echo "PASS: Seeded DynamoDB"

echo "==> [6/7] Building and uploading frontend to S3 + CloudFront..."
(cd frontend && VITE_API_URL="$API_URL" npm run build)
aws s3 sync frontend/dist "s3://${BUCKET_NAME}" --delete \
  --exclude "index.html" \
  --cache-control "public,max-age=31536000,immutable" \
  --region "$AWS_REGION"
aws s3 cp frontend/dist/index.html "s3://${BUCKET_NAME}/index.html" \
  --cache-control "no-cache,no-store,must-revalidate" \
  --content-type "text/html" \
  --region "$AWS_REGION"

INVALIDATION_ID="$(aws cloudfront create-invalidation \
  --distribution-id "$DIST_ID" \
  --paths "/*" \
  --query "Invalidation.Id" \
  --output text)"
aws cloudfront wait invalidation-completed \
  --distribution-id "$DIST_ID" \
  --id "$INVALIDATION_ID"
echo "PASS: S3 sync & CloudFront invalidation (${INVALIDATION_ID}) completed"

echo "==> [7/7] Running smoke tests against deployed stack..."
if ! "$PY" scripts/smoke_test.py --api-url "$API_URL" --web-url "$WEBSITE_URL"; then
  echo "FAIL: Smoke tests failed. Inspect logs with: sam logs --stack-name ${STACK_NAME} --tail"
  exit 1
fi
echo "PASS: Smoke tests passed (7/7)"

GIT_SHA="$(git rev-parse --short HEAD 2>/dev/null || echo 'unknown')"
COMMIT_URL="${REPO_URL}/commit/${GIT_SHA}"
UTC_NOW="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"

cat > "$REPO_ROOT/DEPLOYMENT.md" <<EOF
# Deployment Status — Blanket Run

Last updated: \`${UTC_NOW}\`
Stack: \`${STACK_NAME}\` · Region: \`${AWS_REGION}\`

\`\`\`
==================== BLANKET RUN: DEPLOYMENT STATUS ====================
HOSTED URL (frontend): ${WEBSITE_URL}
API URL:               ${API_URL}
REPO:                  ${REPO_URL}
COMMIT:                ${GIT_SHA}   (${COMMIT_URL})
SMOKE TESTS:           PASS (7/7)
=======================================================================
\`\`\`

## Cloud Resources

| Output | Value |
|---|---|
| \`ApiUrl\` | \`${API_URL}\` |
| \`WebsiteUrl\` | \`${WEBSITE_URL}\` |
| \`BucketName\` | \`${BUCKET_NAME}\` |
| \`DistributionId\` | \`${DIST_ID}\` |
| \`DonationsTableName\` | \`${DONATIONS_TBL}\` |
| \`SheltersTableName\` | \`${SHELTERS_TBL}\` |
| \`ActivityLogTableName\` | \`${ACTIVITY_TBL}\` |
EOF

echo ""
echo "==================== BLANKET RUN: DEPLOYMENT STATUS ===================="
echo "HOSTED URL (frontend): ${WEBSITE_URL}"
echo "API URL:               ${API_URL}"
echo "REPO:                  ${REPO_URL}"
echo "COMMIT:                ${GIT_SHA}   (${COMMIT_URL})"
echo "SMOKE TESTS:           PASS (7/7)"
echo "======================================================================="
