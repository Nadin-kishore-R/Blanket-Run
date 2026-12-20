# Blanket Run

**Turn donated winter blankets and jackets into conflict-free deliveries.**
Built for the **WeMakeDevs x AWS Winter Hacks** hackathon (Bharat Builds Tour).

```
==================== BLANKET RUN: DEPLOYMENT STATUS ====================
HOSTED URL (frontend): not deployed yet (missing aws, sam CLI & AWS credentials)
API URL:               not deployed yet (missing aws, sam CLI & AWS credentials)
REPO:                  https://github.com/Nadin-kishore-R/Blanket-Run
SMOKE TESTS:           Verified locally (13/13 pytest incl. moto DynamoDB)
=======================================================================
```

See [`DEPLOYMENT.md`](./DEPLOYMENT.md) for exact one-command AWS deployment steps.

---

## What It Does

Volunteer groups lose hours in the winter last mile to two hard distributed-systems problems:
1. **Race conditions (double-claims):** Aarav and Priya both tap *Claim* on the same bundle at the same instant.
2. **Stale routes (mid-route changes):** A shelter's need drops to `0`—or a cold wave spikes urgency—after a volunteer has already claimed a pickup.

Blanket Run solves both with **Amazon DynamoDB conditional writes** and **atomic `TransactWriteItems`**, surfaced right in the UI through a live Activity Log, a 20-contender **Race Storm**, and an expandable **"Under the hood"** conflict panel.

### Key Features
- **Collection Points & Shelters:** 10 seeded Indian winter donation points and 8 shelters across Delhi, Lucknow, Chennai, Jaipur, Kolkata, Patna, Amritsar, and Varanasi.
- **Double-Claim Prevention:** `update_item` with `ConditionExpression: #status = :available` guarantees exactly **1 × HTTP 200** and **N−1 × HTTP 409 (`ConditionalCheckFailedException`)**.
- **Atomic Partial Fulfilment:** Deliver 25 blankets (`B-101`) to a shelter needing 10 (`S-203`, Chennai Egmore) → shelter hits `0` (never negative) and leftover `15` returns to `AVAILABLE`.
- **Mid-Route Alerts & 1-Click Redirect:** Dropping need to `0` or triggering a cold wave (`≤ 5°C`, auto-escalating urgency) alerts the volunteer with a 1-click redirect to the best open shelter.
- **Stale-Claim Auto-Release:** Live SVG countdown ring + lazy sweep on reads + EventBridge rule (`rate(5 minutes)`).
- **Explainable Cold-Wave Priority Score:** `100 × (0.40·cold + 0.30·unmet + 0.20·wait + 0.10·scale)` with a **"Why?"** breakdown popover.
- **Smart Match Engine & Plan my Blanket Run:** Ranks best matches by `priority × fit × proximity` (haversine tiebreak) and proposes the top 3 non-overlapping claims.
- **Race Storm (20 contenders):** Animated side-by-side lanes proving 1 winner and 19 conflicts.
- **Multilingual (Bharat Builds):** English, Hindi (`हिन्दी`), and Tamil (`தமிழ்`) with `localStorage` persistence.
- **Optional Live Temperatures:** Zero-API-key Open-Meteo sync with graceful fallback.
- **Impact Card (PNG):** Downloadable branded `<canvas>` card showing delivered items, warmth nights, shelters helped, and cities reached.
- **Idempotency Keys & AWS Proof Panel:** Safe mobile retries (`Idempotency-Key`) and live runtime metadata panel.

---

## Architecture

```mermaid
flowchart LR
    U["Volunteers (Web / Mobile)"] -->|HTTPS| CF["Amazon CloudFront<br/>(OAC + SPA Fallback)"]
    CF -->|SigV4| S3["Amazon S3<br/>(Private Bucket, SSE)"]
    U -->|REST JSON| APIGW["API Gateway HTTP API<br/>(CORS + Throttling)"]
    APIGW --> L["AWS Lambda (Python 3.12)<br/>Pure boto3 + shared router.py"]
    EB["EventBridge<br/>rate(5 minutes)"] --> L
    L --> D1[("DynamoDB: Donations<br/>+ status-index GSI")]
    L --> D2[("DynamoDB: Shelters")]
    L --> D3[("DynamoDB: ActivityLog<br/>+ Idempotency (TTL 24h)")]
```

Full sequence diagrams and transaction details: [`docs/architecture.md`](./docs/architecture.md).

---

## Why DynamoDB Conditional Writes?

Instead of optimistic read-then-write (which silently overwrites claims) or spinning up Redis/RDS locks (costly and complex for a hackathon), DynamoDB enforces invariants atomically inside the storage engine:
- **Claim:** `#status = :available`
- **Release / Redirect:** `#status = :claimed AND claimed_by = :vid`
- **Auto-release sweep:** `#status = :claimed AND claim_expires_at < :now`
- **Deliver (`TransactWriteItems`):** shelter `remaining_needed >= :q` AND bundle `#status = :claimed AND claimed_by = :vid AND quantity_remaining = :expected AND claim_expires_at >= :now`

On conflict, DynamoDB raises `ConditionalCheckFailedException` / `TransactionCanceledException`—zero double-claims, zero negative inventory.

---

## Local Quickstart

### Prerequisites
- Python 3.12+ (or 3.13)
- Node.js 20+ and npm

### Setup & Run
```bash
# 1. Backend virtual environment & dev deps
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt

# 2. Frontend dependencies
cd frontend && npm install && cd ..

# 3. Run backend (in terminal 1)
make dev-backend            # http://localhost:8000 (USE_LOCAL_STORE=true)

# 4. Run frontend (in terminal 2)
make dev-frontend           # http://localhost:5173
```

### Tests & Build
```bash
pytest backend/tests -v                       # 13 tests (local + moto DynamoDB)
cd frontend && npx tsc --noEmit && npm run build
python scripts/smoke_test.py --api-url http://localhost:8000 --expect-mode local
```

---

## AWS Deployment (Single SAM Stack)

### Prerequisites
- AWS CLI v2 (`aws configure` or `aws sso login`)
- AWS SAM CLI
- Node.js 20+ and Python 3.12+

```bash
make deploy                 # runs scripts/deploy.sh (default region: ap-south-1)
# Override region if desired:
AWS_REGION=ap-south-1 bash scripts/deploy.sh
```

`scripts/deploy.sh` runs:
1. Preflight check (`aws`, `sam`, `node`, `npm`, `python`, `sts get-caller-identity`)
2. `sam validate --lint` && `sam build`
3. `sam deploy` (stack `blanket-run`)
4. Reads stack Outputs (`ApiUrl`, `WebsiteUrl`, `BucketName`, `DistributionId`, tables)
5. Seeds DynamoDB (`python backend/seed_data.py --target aws --reset`)
6. Builds frontend with `VITE_API_URL=<ApiUrl>`, syncs to private S3, invalidates CloudFront
7. Runs `scripts/smoke_test.py` (including real `200`/`409` race against AWS) and updates `DEPLOYMENT.md`

### Teardown
```bash
make destroy                # empties S3 bucket and deletes the SAM stack
```

### Amplify Fallback (if CloudFront creation is restricted on a new AWS account)
1. Deploy backend stack and copy `ApiUrl`.
2. Run `cd frontend && VITE_API_URL=<ApiUrl> npm run build`.
3. Zip the contents of `frontend/dist/` (`index.html` at zip root).
4. AWS Console → **AWS Amplify** → **Create new app** → **Deploy without Git provider** → upload the zip.

---

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `USE_LOCAL_STORE` | `true` (local) / `false` (Lambda) | Switch between thread-safe `LocalStore` and `DynamoStore` |
| `AWS_REGION` | `ap-south-1` | Target AWS region |
| `DONATIONS_TABLE` | `blanket-run-donations` | DynamoDB donations table |
| `SHELTERS_TABLE` | `blanket-run-shelters` | DynamoDB shelters table |
| `ACTIVITY_LOG_TABLE` | `blanket-run-activity-log` | Activity log + idempotency table (24h TTL) |
| `CLAIM_TTL_SECONDS` | `600` | Claim expiry before auto-release sweep |
| `ALLOWED_ORIGINS` | `*` | CORS origin (hackathon default; tighten to CloudFront domain in production) |
| `VITE_API_URL` | `http://localhost:8000` | Frontend build-time API endpoint |

---

## Decisions
- **Pure Python + boto3 Lambda bundle:** Zero FastAPI/pydantic/compiled wheels in `backend/app/` to eliminate Linux/Windows packaging errors on Lambda.
- **Framework-free `app/router.py`:** Identical request routing and error envelope between AWS Lambda and local FastAPI dev server.
- **Single SAM stack:** Frontend S3 + CloudFront OAC live in `template.yaml` alongside DynamoDB, Lambda, HTTP API, and EventBridge, so one `sam delete` cleans everything up.
- **No `ReservedConcurrentExecutions`:** Avoids account quota deployment failures on new AWS accounts.
- **CORS default `*`:** Documented hackathon-only choice so both localhost and CloudFront work immediately; tighten `AllowedOrigins` parameter to the CloudFront domain for production.
- **Deterministic Chennai pairing:** `B-101` (25 blankets) vs `S-203` (remaining 10) guarantees a repeatable partial-fulfilment demo.
- **Open-Meteo weather sync:** Free, no API key, called client-side with silent fallback to simulated temperatures.

---

## Troubleshooting
- **Missing AWS credentials:** Run `aws configure` or `aws sso login`, verify with `aws sts get-caller-identity`.
- **Region mismatch:** Pass `AWS_REGION=ap-south-1` consistently to `deploy.sh` and `destroy.sh`.
- **CORS errors:** Confirm `ALLOWED_ORIGINS` matches your frontend origin or `*`, and re-run `deploy.sh`.
- **CloudFront propagation:** First deployment takes 5–15 minutes; `deploy.sh` waits for invalidation automatically.
- **SAM build issues:** Ensure `sam validate --lint` passes and you run from repo root.

## Cost Note
At hackathon/demo traffic, all services (DynamoDB on-demand, Lambda, HTTP API, EventBridge, S3, CloudFront `PriceClass_100`) fit comfortably within the **AWS Free Tier**. Run `make destroy` after judging if you want zero ongoing storage cost.

---

## Submission Docs
- [`WRITEUP.md`](./WRITEUP.md) — < 300-word project writeup
- [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md) — Timestamped < 3:00 demo video narration & checklist
- [`COMPLIANCE.md`](./COMPLIANCE.md) — Rules & judging checklist
- [`DEPLOYMENT.md`](./DEPLOYMENT.md) — Live URLs & deploy commands
- [`LICENSE`](./LICENSE) — MIT License
