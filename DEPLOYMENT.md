# Deployment Status — Blanket Run

Status: **Not deployed yet** (blocked in this environment: `aws` CLI v2, `sam` CLI, and `~/.aws/credentials` are not installed/configured on this machine).

```
==================== BLANKET RUN: DEPLOYMENT STATUS ====================
HOSTED URL (frontend): not deployed yet (missing aws, sam CLI & AWS credentials)
API URL:               not deployed yet (missing aws, sam CLI & AWS credentials)
REPO:                  https://github.com/Nadin-kishore-R/Blanket-Run
COMMIT:                (updated on every scripts/deploy.sh run)
SMOKE TESTS:           LOCAL PASS (7/7); 13/13 pytest incl. moto PASS
=======================================================================
```

## Exact Commands to Deploy to AWS (`ap-south-1`)

1. Install **AWS CLI v2** and **AWS SAM CLI** (and verify `aws --version` and `sam --version`).
2. Configure AWS credentials:
   ```bash
   aws configure
   # or, if using IAM Identity Center (SSO):
   aws sso login
   ```
3. Run the single idempotent deploy script:
   ```bash
   bash scripts/deploy.sh
   ```
   This script validates `template.yaml`, builds and deploys the entire SAM stack (3 DynamoDB tables, Lambda, HTTP API, EventBridge sweep, private S3 bucket, CloudFront OAC), seeds DynamoDB, builds and syncs `frontend/dist`, invalidates CloudFront, runs `scripts/smoke_test.py` against the live AWS endpoints (including the real 200/409 race), and rewrites this file with the real URLs and UTC timestamp.
4. Commit the updated `DEPLOYMENT.md`:
   ```bash
   bash scripts/ship.sh "docs: update DEPLOYMENT.md with live AWS URLs"
   ```

## Fallback: AWS Amplify Manual ZIP Deploy
If CloudFront creation is blocked on a brand-new AWS account awaiting verification:
1. Run the backend stack deploy and note `ApiUrl`.
2. Build the frontend locally: `cd frontend && VITE_API_URL=<ApiUrl> npm run build`.
3. Zip the contents of `frontend/dist/` (with `index.html` at the root of the zip).
4. In AWS Console → **AWS Amplify** → **Create new app** → **Deploy without Git provider** → upload the zip → Save and deploy.
