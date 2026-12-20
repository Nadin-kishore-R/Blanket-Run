#!/usr/bin/env bash
set -euo pipefail

STACK_NAME="${STACK_NAME:-blanket-run}"
AWS_REGION="${AWS_REGION:-ap-south-1}"

echo "==> Checking S3 bucket for stack ${STACK_NAME} (${AWS_REGION})..."
BUCKET_NAME="$(aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --region "$AWS_REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='BucketName'].OutputValue" \
  --output text 2>/dev/null || true)"

if [ -n "$BUCKET_NAME" ] && [ "$BUCKET_NAME" != "None" ]; then
  echo "==> Emptying s3://${BUCKET_NAME}..."
  aws s3 rm "s3://${BUCKET_NAME}" --recursive --region "$AWS_REGION"
fi

echo "==> Deleting SAM stack ${STACK_NAME}..."
sam delete --stack-name "$STACK_NAME" --region "$AWS_REGION" --no-prompts
echo "PASS: Stack ${STACK_NAME} deleted."
