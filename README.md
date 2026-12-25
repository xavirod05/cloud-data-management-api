# Cloud Data Management API

A REST API for creating, reading, updating and deleting entries. It's a Flask app that runs two ways from the same code:

- **On AWS:** API Gateway, Lambda and DynamoDB, deployed with AWS SAM
- **Locally:** Docker Compose, with entries stored in a CSV file

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/entries` | List all entries |
| GET | `/entries/<id>` | Get one entry |
| POST | `/entries` | Create an entry (`name` and `status` required) |
| PUT | `/entries/<id>` | Update `name`, `status` or both |
| DELETE | `/entries/<id>` | Delete an entry |

## Run it locally

```bash
docker compose up --build
curl http://localhost:8000/entries
```

## Deploy to AWS

`samconfig.toml` sets the AWS profile and region. Change them to yours first.

```bash
sam build
sam deploy
```

The API has no authentication. Rate limits default to 10 requests per second with bursts of 20, and are set in `template.yaml`.

## Design notes

- `TABLE_NAME` decides the storage: DynamoDB when it's set, the CSV file when it isn't.
- New IDs come from an atomic DynamoDB counter, so two requests can't get the same one.
- The Lambda function can only read and write its own two tables.

## Load test

Tested with k6 in four steps, 34,834 requests in total:

- At about 72 requests per second: 99.4% success, 186 ms p95 latency
- Successful throughput levelled off near 95 requests per second, the limit set by the account's 10 concurrent Lambda executions
- Requests above that were throttled, with no application errors

Full results are in [loadtest/RESULTS.md](loadtest/RESULTS.md).
