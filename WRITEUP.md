# Blanket Run

**Winter relief fails in the last mile when two volunteers drive to the same pile of blankets—or deliver to a shelter that no longer needs them.**

Blanket Run helps volunteer groups turn donated winter blankets, jackets, and thermal kits into verified deliveries across Indian cities. It shows what each collection point holds, ranks nearby night shelters by live cold-wave need, and coordinates pickups safely under concurrency.

## How it works (and the hard problem)
Volunteers switch identity, pick a shelter (with Smart Match recommendations), and claim, release, redirect, or deliver bundles. Keeping stock accurate under real-world races is the core engineering focus:
- **Double-claim race:** Every claim runs a DynamoDB conditional `update_item` (`#status = :available`). Two simultaneous clicks—or a 20-contender **Race Storm**—always produce **1 winner (200)** and **N−1 rejections (409 `ConditionalCheckFailedException`)**, surfacing an expandable *"Under the hood"* panel with the exact condition expression and item version.
- **Atomic partial fulfilment:** Delivering a 25-blanket bundle to a shelter needing 10 runs DynamoDB `TransactWriteItems` across both tables: shelter need hits `0` (never negative) and the leftover `15` returns to `AVAILABLE`.
- **Mid-route changes & expiry:** Dropping a shelter's need to `0` or triggering a cold wave (`≤ 5°C`, auto-escalating urgency) raises an alert with a **1-click redirect**. Stale claims auto-release via lazy sweep and an EventBridge schedule.

## Built on AWS
One AWS SAM stack deploys **Amazon DynamoDB** (3 on-demand tables, GSI, TTL), **AWS Lambda** (Python 3.12, pure `boto3`, framework-free router), **API Gateway HTTP API**, **EventBridge** (`rate(5 minutes)`), and **private S3 + CloudFront (OAC)**.

## Innovation & Bharat Focus
Explainable Cold-Wave Priority Score, **Plan my Blanket Run**, **Idempotency-Key** retries, optional Open-Meteo live temperature sync, **English/Hindi/Tamil** UI, countdown ring, and a downloadable PNG **Impact Card**.

**Next:** SMS/WhatsApp claim confirmations via SNS and route clustering for multi-stop vans.
