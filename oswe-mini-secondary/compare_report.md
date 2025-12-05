# Comparison Report — Legacy vs v2

Summary:

- Legacy (`issue_project`) test run: 8 tests, 7 passed, 1 failed — problem reproduced (null temp & short days caused 500 error). Duration ~1.45s.
- v2 (`oswe-mini-secondary`) test run: 6 tests, 6 passed — all targeted hard-failure scenarios are handled. Duration ~0.63s.

Key correctness deltas

| Area | Legacy | v2 | Notes |
|---|---:|---:|---|
| Handling null temperature | 500 error (uncaught TypeError) | temperature_f marked null and returned; no exception | v2 performs defensive checks and logs warnings |
| Handling insufficient days | 500 error (IndexError) | returns partial forecast array; status indicates partial | v2 slices forecasts and returns available_days + requested_days metadata |
| Idempotency | None | In-memory idempotency key prevents duplicate side effects | Tests show single outbox event per idempotency key |
| Retry/Circuit | none | client implements a circuit breaker; repeated transient failures open circuit | protects service from repeated external outages in short window |
| Observability | None | Structured JSON-like logs with request_id and masked fields | Ease of correlation and diagnostics |

Quantified improvements
- Correctness: 100% tests covering crash scenarios pass in v2 (6/6) vs 7/8 for legacy
- Reliability: v2 fails more gracefully and isolates repeated upstream errors with circuit breaker

Rollout guidance

1. Start with shadow traffic: route 100% of reads to legacy and copy read requests to v2 (no writes) for 1-2 days.
2. Validate that outputs match for a sample of requests. Pay attention to partial-data cases where v2 will intentionally return partial results and warnings; map these to monitoring.
3. Canary: enable 1% of production traffic reads to v2 and compare metrics (latency, error rate, partial result frequency).
4. Increase progressively while monitoring SLOs. If differences are acceptable, cutover reads fully and evaluate for writes/outbox features.

Rollback
- Rollback by switching the traffic routing back to the legacy service. Maintain a short retention of v2 logs for post-rollback for diagnostics.
