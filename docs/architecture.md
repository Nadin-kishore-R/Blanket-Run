# Blanket Run — Architecture

## Overview

Blanket Run is a 100% serverless AWS application deployed with a single AWS SAM stack (`template.yaml`).

```mermaid
flowchart LR
    U["Volunteers (Web / Mobile)<br/>Aarav · Priya · Karthik"] -->|HTTPS| CF["Amazon CloudFront<br/>(OAC + SPA Fallback)"]
    CF -->|SigV4 Private Read| S3["Amazon S3<br/>(Private Bucket, SSE)"]
    U -->|REST JSON + X-Volunteer-Id<br/>+ Idempotency-Key| APIGW["Amazon API Gateway<br/>(HTTP API, CORS, Throttling)"]
    APIGW --> L["AWS Lambda<br/>(Python 3.12, pure boto3)<br/>app/router.py"]
    EB["Amazon EventBridge<br/>rate(5 minutes)"] -->|Scheduled Sweep| L
    L -->|Conditional update_item<br/>& TransactWriteItems| D1[("DynamoDB<br/>DonationsTable<br/>+ status-index GSI")]
    L -->|Atomic remaining_needed >= :q| D2[("DynamoDB<br/>SheltersTable")]
    L -->|Logs + Idempotency Keys<br/>TTL 24h| D3[("DynamoDB<br/>ActivityLogTable")]
    U -.->|Optional Live Temp<br/>No API key| OM["Open-Meteo API"]
```

## Concurrency Flow (Double-Claim Prevention)

```mermaid
sequenceDiagram
    participant A as Aarav (vol_a)
    participant B as Priya (vol_b)
    participant L as AWS Lambda
    participant DB as DynamoDB DonationsTable

    par Simultaneous Claim Requests
        A->>L: POST /bundles/B-101/claim (S-203)
        B->>L: POST /bundles/B-101/claim (S-203)
    end
    L->>DB: update_item Condition: #status = :available
    DB-->>L: SUCCESS (version 1 -> 2, status = CLAIMED)
    L-->>A: HTTP 200 OK (WINNER)
    L->>DB: update_item Condition: #status = :available
    DB-->>L: ConditionalCheckFailedException
    L->>DB: get_item (ConsistentRead=True)
    L-->>B: HTTP 409 ALREADY_CLAIMED ("Just claimed by Aarav...")
```

## Atomic Partial Fulfilment (`TransactWriteItems`)

When delivering bundle `B-101` (25 blankets) to Chennai Egmore Shelter `S-203` (remaining need 10):
1. Compute `q = min(bundle.quantity_remaining, shelter.remaining_needed) = 10`.
2. Execute `TransactWriteItems` across BOTH tables atomically:
   - **SheltersTable:** `remaining_needed = remaining_needed - 10`, `fulfilled = fulfilled + 10` with `ConditionExpression: remaining_needed >= 10`.
   - **DonationsTable:** `quantity_remaining = 25 - 10 = 15`, `status = AVAILABLE` (removes claim fields) with `ConditionExpression: #status = :claimed AND claimed_by = :vid AND quantity_remaining = 25 AND claim_expires_at >= :now`.
3. If either condition fails (shelter fulfilled mid-route or claim expired), DynamoDB cancels **both** updates atomically.

## Shared Router Pattern

`backend/app/router.py` is completely framework-free (zero FastAPI/pydantic in the Lambda bundle).
- **AWS Lambda:** `backend/app/handlers.py` translates API Gateway HTTP API v2 and EventBridge events into calls to `router.dispatch()`.
- **Local dev:** `backend/local_server.py` wraps the exact same `router.dispatch()` behind FastAPI.
- **Storage parity:** `LocalStore` uses a `threading.Lock` and emits identical error codes, `db_result` values, and `ConditionExpression` strings as `DynamoStore`.
