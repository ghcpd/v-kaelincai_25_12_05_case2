# v2 Greenfield Design — Weather Forecast Service

This document contains: discovered gaps, assumptions, current-state findings, root-cause analysis and a proposed greenfield architecture to replace the legacy `issue_project` service.

1) Missing data and assumptions

- Missing operational data: real production traffic patterns, error/exception logs with timestamps, and downstream consumers of the forecast API.
- Missing SLAs: required latency percentiles (p50/p95), error budgets, and availability goals.
- Missing storage/backing system: there is no existing durable store for idempotency/outbox or audit logs in the legacy system.
- Assumption: replacement can start as a small service that supports parity feature-wise and safer behaviors; any persistence can be a simple datastore or durable message queue later.

Collection checklist (recommended):
- Code: full repo, all branches, CI scripts and deployment manifests
- Logs: 30 days of error logs + request traces (with request IDs) + monitoring alerts
- Traffic: sample request patterns and peak traffic windows
- DB snapshots: if there are downstream stores or users of forecast data
- Contracts: API consumers and any SLAs they depend on

2) Background reconstruction (inferred from repository)

- Business intent: provide multi-day weather forecasts per city.
- Core flows:
  - Client/consumer -> GET /weather/{city}?days=N -> Server fetches from third-party API -> processes daily forecast -> returns JSON payload with city, forecast[], status
  - Health endpoint for readiness/monitoring

- Boundaries and dependencies:
  - Upstream dependency: third-party weather API (mocked locally)
  - Internal components: API layer, Weather Service, API client
  - Consumers: frontends or other services requesting forecasts

- Uncertainties:
  - Whether forecasts must be persisted
  - Required response latencies and SLAs
  - Production-scale reliability requirements (clustered state or serverless)

3) Current-state scan & root-cause table

| Category | Symptom | Likely Root Cause | Evidence / Needed Evidence |
|---|---|---|---|
| Functionality | Requests for cities with null temperature -> 500 error | No null-check when converting temperature | `weather_service.py` _process_forecast: directly uses temperature without None-check; failing test `test_springfield_null_temperature_bug` |
| Functionality | Requesting 7 days while response has 5 -> IndexError | Looping over range(days) without bounds check | `weather_service.py` uses forecasts[i] for i in range(days); failing test `test_springfield_array_index_out_of_bounds_bug` |
| Reliability | All-or-nothing failures for partial data -> service returns 500 | No graceful degradation or defensive validation | Integration tests show 500 for partial/invalid data |
| Maintainability | Monolithic code with un-validated inputs, spread logic | No clear separation of concerns or contracts | Small codebase but loops and conversions in a single function; TODO: create modules and tests per boundary |
| Observability | Poor structured logging & no request ID | No request/request ID propagation, no consistent log schema | No logging in code; tests rely on exceptions only |

High-priority issues & hypotheses
- Null-temperature causes TypeError during conversion. Validation should return a 'unavailable' value or omit the field and log a warning. Validate by adding unit test and checking return value.
- Out-of-range days cause IndexError. Fix by slicing or iterating over available data only and returning partial result with a warning. Validate by enabling partial returns.

4) Target-state design (high-level)

- Capability boundaries
  - API layer: request validation, request ID generation, unified error codes
  - Weather fetcher: encapsulate third-party calls with timeout, retry with exponential backoff, circuit-breaker
  - Processor: idempotent processing of raw forecasts into canonical format with field validation
  - State & outbox: optional persistent store/outbox for durability and eventual consistency
  - Observability: structured logs, request IDs, masked sensitive fields

- Idempotency & retries
  - Every client request receives a request-id (or accepts a client-provided idempotency-key)
  - Processing is idempotent via transient in-memory store for now (pluggable to external key-value store)
  - Network calls use retry + exponential backoff and timeouts; circuit-breaker to protect downstream

- Compensation / Saga
  - For multi-step flows (if we add writes or downstream notifications), adopt a Saga or transactional outbox with retry and reconciliation

5) Architecture & flow (ASCII)

Client --> API Layer (auth/validate/request_id) --> Orchestrator
    Orchestrator -> WeatherFetcher (retry/backoff/timeout/circuit-breaker) -> Raw data
    Orchestrator -> Processor (validation / idempotency / outbox) -> Response + optional Outbox event

6) Validation & migration plan

- Start with a canary instance of v2 behind a proxy or route traffic using shadow / dual-write; implement read-only shadow traffic first to validate outputs against v1; then narrow to small read traffic.
- Backfill: provide a tool that replays historical requests or snapshots into v2 processor for reconciliation
- Rollback: use traffic switching or feature flag to revert to v1 if metrics degrade

7) Acceptance criteria & SLOs (examples)
- p95 latency < 250ms for cached responses; p95 < 1s for fresh fetch with third-party
- Error rate < 0.1% across 30-day window
- Idempotency: repeated requests with same request-id for same inputs produce identical responses & no extra side-effects

8) Next steps & notes
- Implement the v2 runtime scaffolding and create repeatable integration tests that prove hard failure points are fixed and robust behaviors (idempotency, retry/backoff, circuit-breaker, outbox). Use in-memory stores for POC.
