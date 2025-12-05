# Greenfield Replacement Design (v2)

## Design goals
- Robust to upstream failures: retries, backoff, circuit breaker
- Idempotent processing for safe retries
- Observable: structured logs, request IDs, metrics
- Scalable: stateless service + durable outbox for writes
- Safe migration: dual-write/shadow traffic + backfill options

## Capability Boundaries
- API Gateway / Ingress: authentication, rate limiting, request ID injection
- Forecast Service (stateless): normalizes and enriches data, orchestrates retries
- Upstream Adapter: encapsulates 3rd-party API calls with retry/circuit-breaker
- Outbox/Worker: durable queue + worker for eventual writes/backfills/compensation
- Audit Store: append-only store for reconciliation and idempotency keys (lightweight DB)

## Service Decomposition
- forecast-api: HTTP API, handles requests, validation, and returned responses
- adapter-weather: encapsulates fetch logic and circuit breaker
- outbox-worker: persistent outbox (SQLite or Postgres) processes write side-effects asynchronously
- audit-service: reconciliation and reports

## Unified State Machine (per request)
States: RECEIVED -> VALIDATED -> FETCHING -> NORMALIZED -> ENRICHED -> STORED (or SKIPPED) -> COMPLETED/FAILED

Transitions include idempotency checks and compensation for failures.

## Idempotency & Retry Strategy
- Clients may supply `Idempotency-Key` for write operations; server will store key with operation result (TTL 24h). For read-only forecasts, idempotency ensures repeated cacheable operations.
- Upstream adapter uses retry with jittered exponential backoff (max 3 attempts) for 5xx/timeouts.
- Circuit breaker: open after N consecutive failures (e.g., 5) for a cool-down window (e.g., 60s).

## Compensation / Saga / Outbox
- For operations that produce side effects (e.g., store snapshot to DB), use transactional outbox pattern: write the outbound event to outbox table within local DB transaction; worker reads outbox and attempts delivery with idempotency keys.

## Timeouts and Circuit Breakers
- Request timeout at API gateway: 5s default for upstream fetch, but support client override within SLO bounds.
- Circuit breaker state is stored in-memory or central store (Redis) for multi-instance deployments.

## Data Schema (Forecast)

Example v2 response schema (JSON):
{
  "request_id": "uuid",
  "city": "string",
  "requested_days": "int",
  "available_days": "int",
  "forecast": [
    {
      "date": "YYYY-MM-DD",
      "temperature_c": "float|null",
      "temperature_f": "float|null",
      "condition": "string|null",
      "humidity": "int|null"
    }
  ],
  "status": "success|partial|error",
  "warnings": ["list of strings - e.g., 'only 5 days available'"]
}

Field constraints:
- requested_days: 1..14
- temperature in Celsius: -100.0 .. 100.0 or null
- humidity: 0..100 or null

## API Example
- GET /v2/weather/{city}?days=7
- Headers: Idempotency-Key (optional), X-Request-ID (optional)

## Migration & Parallel Run
- Strategy: deploy v2 API on /v2 endpoints; enable shadow traffic to upstreams and dual-write for outbox when configured.
- Backfill: run a worker to replay v1 logs into v2 outbox for eventual consistency.
- Cutover: Route subsets of traffic to v2 progressively; roll back by shifting traffic back to v1.

## Rollback Paths
- Toggle in gateway routing to disable v2
- Expire idempotency keys quickly for safe retries if needed
- Run reconciliation job to revert partial upgrades


ASCII Architecture Diagram

Client --> API Gateway --> forecast-api (FastAPI) --> adapter-weather --> 3rd-party
                                     |
                                     --> outbox DB --> outbox-worker --> downstream


