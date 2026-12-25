# Load test results — 2026-12-02

**Setup:** k6 v2.4.0 run from a laptop over the public internet against the deployed API in us-east-2
(API Gateway HTTP API → AWS Lambda, Python 3.13 on arm64 with 256 MB → DynamoDB on-demand).
The API rate limit was raised to 150 req/s (bursts of 300) for the test, then restored to 10/20.
Traffic mix: 70% read one entry, 10% list all entries, 20% write cycle (create → update → delete).
Load ramped in steps, each held for 60 s. Raw data: `results.csv`; summary script: `analyze.py`.

## Client-side (end to end, measured by k6)

| Load step | Requests/s sent | Success rate | p50 | p95 | p99 |
|---|---|---|---|---|---|
| 25 it/s  | 35  | 98.9% | 92 ms | 237 ms | 666 ms* |
| 50 it/s  | 72  | 99.4% | 84 ms | 186 ms | 259 ms |
| 100 it/s | 130 | 72.3% | 82 ms | 201 ms | 270 ms |
| 150 it/s | 177 | 48.2% | 78 ms | 205 ms | 293 ms |

\* includes cold starts while Lambda scaled up from zero.

Whole run: 34,834 requests in 6 minutes.

## Server-side (CloudWatch metrics and Logs Insights)

- Lambda invocations: 24,721. **Application errors: 0.**
- Lambda execution time: p50 **12 ms**, p95 34 ms, p99 109 ms (average 16 ms). Peak memory 100 MB of 256 MB.
- Cold starts: 10 (one per concurrent environment), average init **985 ms**, max 1.44 s.
- Peak concurrency: 10, which is this account's Lambda concurrency quota.

## What limited throughput

Every failed request was a throttle, not a bug:
- **503 (8,419):** Lambda throttled because all 10 concurrent executions were busy. This matches the
  CloudWatch `Throttles` count exactly.
- **429 (1,694):** API Gateway's temporary 150 req/s limit, reached only in the last step.

Successful throughput levelled off at about **95 req/s** — the ceiling set by the account's
10-concurrency quota, not by the code. Most of the ~80 ms end-to-end latency is network and
API Gateway overhead; the function itself typically runs in 12 ms.

## Cost

About 5 cents, estimated from list prices (API Gateway, Lambda, DynamoDB on-demand). Charged
against the project's free-plan credits.

## Next step for a higher ceiling

Request a Lambda concurrent-executions increase in Service Quotas (us-east-2), then rerun:

    sam deploy --parameter-overrides ThrottleRateLimit=150 ThrottleBurstLimit=300
    k6 run --out csv=loadtest/results.csv -e BASE_URL=https://<api-id>.execute-api.us-east-2.amazonaws.com loadtest/loadtest.js
    python3 loadtest/analyze.py
    sam deploy --parameter-overrides ThrottleRateLimit=10 ThrottleBurstLimit=20

Then delete the leftover `loadtest-` entries.
