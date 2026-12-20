# Compliance & Judging Checklist — WeMakeDevs x AWS Winter Hacks

| Rule / Criterion | Evidence in Repository | Status |
|---|---|---|
| **Built on AWS (mandatory)** | `template.yaml` provisions DynamoDB (3 tables + GSI + TTL), Lambda (Python 3.12, pure `boto3`), API Gateway HTTP API, EventBridge (`rate(5 minutes)`), private S3 + CloudFront (OAC). Local emulation uses `moto[dynamodb]` (`backend/tests/test_dynamo_moto.py`). | Implemented |
| **Theme: Winter & festive season** | Indian winter night shelters across 8 cities (Delhi, Lucknow, Chennai, Jaipur, Kolkata, Patna, Amritsar, Varanasi), Cold-Wave Priority Score, optional snowfall overlay, Impact Card ("Warmth Nights"). | Implemented |
| **Problem: "Blanket Run"** | Live collection points, nearby shelter needs, volunteer claims, releases, mid-route redirects, partial fulfilment, and auto-release sweep. | Implemented |
| **Hard part: race conditions & mid-route changes** | Conditional `update_item` (`#status = :available`), atomic `TransactWriteItems`, 20-contender **Race Storm**, **Under the hood** 409 panel, `NEED_FULFILLED` & `URGENCY_SPIKE` alerts with 1-click redirect. | Implemented & Tested |
| **Design & Usability** | React 18 + TypeScript (strict) + Tailwind CSS + lucide-react, dark slate/amber palette, WCAG AA contrast, responsive stacking below `lg`, `prefers-reduced-motion`, EN/HI/TA multilingual UI. | Implemented |
| **Execution & Quality** | 13 pytest tests (local + moto DynamoDB), `tsc --noEmit`, `npm run build`, GitHub Actions CI (`.github/workflows/ci.yml`), idempotent `scripts/deploy.sh`, `scripts/smoke_test.py`, `scripts/destroy.sh`. | Verified Locally |
| **Demo Video clarity (< 3 min)** | Timestamped narration & recording checklist in [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md). | Human to record |
| **Short writeup (< 300 words)** | [`WRITEUP.md`](./WRITEUP.md). | Ready |
| **Security hygiene** | No secrets committed, `.gitignore` covers `.env`/`.aws-sam/`/`node_modules/`/`dist/`, private S3 bucket (OAC only), `Idempotency-Key` support, structured errors with no stack traces. | Verified |

## Pre-Submission Checklist
- [x] Public GitHub repo: `https://github.com/Nadin-kishore-R/Blanket-Run`
- [x] All backend tests pass (local + `moto`)
- [x] Frontend `tsc --noEmit` and `npm run build` pass with zero errors
- [x] No secrets, AWS keys, `.env`, `.aws-sam/`, `node_modules/`, or `dist/` committed
- [x] `WRITEUP.md` under 300 words ready to paste
- [ ] Run `scripts/deploy.sh` on a machine with AWS CLI v2, SAM CLI, and configured AWS credentials
- [ ] Verify hosted CloudFront URL works and `DEPLOYMENT.md` is updated & pushed
- [ ] Record demo video strictly under 3:00 and paste link into submission form
