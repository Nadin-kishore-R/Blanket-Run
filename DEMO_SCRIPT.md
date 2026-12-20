# Blanket Run — Demo Video Script (Under 3:00)

Target length: **2:45 – 2:55** (hard limit: **3:00**).
Resolution: **1080p**, single take on the deployed CloudFront URL (or local server if AWS account setup is pending).

---

## Timestamped Narration

### 0:00 – 0:20 · Problem & Dashboard
- **Show:** Full dashboard, KPI strip, collection points (left), shelters ranked by Cold-Wave Score (right), switch language briefly (`EN` → `हिं` → `தமிழ்` → `EN`).
- **Say:** *"Every winter in India, volunteer groups collect blankets and jackets—but lose precious hours when two volunteers drive to the same pile, or arrive at a shelter whose need just changed. This is Blanket Run, built on AWS for the WeMakeDevs AWS Winter Hacks. On the left are 10 live collection points; on the right, 8 night shelters ranked by an explainable Cold-Wave Priority Score—and the UI supports English, Hindi, and Tamil."*

### 0:20 – 1:05 · Double-Claim Race & Race Storm
- **Show:** Click **Demo Simulator** → **Fire Double Claim (A vs B)** → highlight **WINNER 200** vs **REJECTED 409**. Then click **Race Storm (20 contenders)** → watch 1 winner and 19 red 409 lanes populate. Close modal, click **Activity Log**, point at `ConditionalCheckFailedException`. Click Claim on a claimed bundle or show the **Under the hood** dropdown on a 409 toast.
- **Say:** *"Here's the hard part: concurrency. First, Aarav and Priya click Claim at the exact same instant. Exactly one gets HTTP 200; the other gets HTTP 409 from a DynamoDB `ConditionalCheckFailedException`. Let's push it further with a 20-contender Race Storm—1 winner, 19 conflicts, zero double-claims. In the Activity Log and the 'Under the hood' panel, you can inspect the exact DynamoDB `ConditionExpression` and item version bump."*

### 1:05 – 1:45 · Mid-Route Need Change & 1-Click Redirect
- **Show:** Aarav claims **B-103** for Lucknow **S-202**. Under **S-202**, click **Need → 0**. Point to the amber alert banner inside **My Active Deliveries** (`NEED_FULFILLED`). Click **1-Click Redirect** to the suggested shelter. Also click **Temp → 3°C** on a shelter to show cold-wave auto-escalation.
- **Say:** *"What if a shelter's need changes mid-route? Aarav just claimed B-103 for Lucknow Charbagh. Another volunteer marks that shelter fulfilled—remaining hits zero. Aarav's active card immediately alerts him and offers a 1-click redirect to the highest-priority shelter still needing help. Dropping a shelter's temperature to 3°C also triggers our cold-wave rule, automatically escalating urgency."*

### 1:45 – 2:15 · Atomic Partial Fulfilment (25 vs 10)
- **Show:** Claim **B-101** (Chennai Egmore, **25** blankets) for **S-203** (Chennai Egmore Platform Shelter, remaining **10**). Click **Deliver**. Show **S-203** remaining = **0** (never negative) and **B-101** back to **AVAILABLE** with **15** blankets left.
- **Say:** *"Now watch partial fulfilment. Chennai Egmore has 25 blankets, and the shelter needs exactly 10. Delivering runs a single atomic DynamoDB `TransactWriteItems` across both tables: the shelter hits 0—never negative—and the leftover 15 blankets immediately return to AVAILABLE for the next run."*

### 2:15 – 2:30 · Stale-Claim Countdown & Release
- **Show:** Open **Demo Simulator** → **Reset (90s TTL)**, claim any bundle, zoom on the live SVG countdown ring, then click **Release Claim** (or let it expire). Briefly open **Impact** and show **Download Impact Card (PNG)**.
- **Say:** *"Every claim carries a TTL countdown ring. If a volunteer forgets to deliver, a lazy sweep and an EventBridge rule every 5 minutes auto-release it with a conditional write. Only the claim owner can manually release."*

### 2:30 – 3:00 · Architecture & AWS Proof
- **Show:** Click the **AWS LIVE** / mode badge (**AWS Proof** modal) showing region, table names, API URL, last Request ID. Cut briefly to AWS Console (Lambda, API Gateway HTTP API, DynamoDB tables, CloudFront distribution) with **account ID hidden**.
- **Say:** *"Under the hood, a single AWS SAM stack deploys three on-demand DynamoDB tables, a pure-Python 3.12 Lambda sharing one framework-free router with local dev, API Gateway HTTP API, EventBridge scheduled cleanup, and a private S3 bucket behind CloudFront Origin Access Control. Thanks for watching Blanket Run!"*

---

## Recording Checklist
- [ ] Browser zoom 100%, clean window, 1920×1080 (1080p)
- [ ] Hide AWS Account ID in console tabs (blur or crop top-right menu)
- [ ] Reset demo state right before hitting Record
- [ ] Record in one take; verify audio clarity and captions enabled
- [ ] Confirm final duration is strictly under **3:00**
- [ ] Upload as unlisted/public YouTube (or Loom) and paste link into submission form
