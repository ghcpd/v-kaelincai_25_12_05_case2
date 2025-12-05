Compare Report — Pre vs Post

Summary:
- All new integration tests (7) pass in v2 implementation. Key crash points (nulls, index errors) in legacy system replaced by robust idempotency, retries, circuit-breaker and compensation logic.

Metrics (post-change):
- total_tests: 7, failures: 0
- p50/p95 latency: not representative in unit tests; measure under load in canary.
- errors/retries: provider retries exercised (transient/timeouts); circuit-breaker opens after threshold.

Rollout guidance:
1) Deploy v2 as an independent service (greenfield) behind facade routing.
2) Start with shadow traffic (dual-write/read from v2) to compare behavior; collect metrics for 24 hours.
3) Promote to canary: 1% traffic, monitor error budget, latency p95, idempotency conflicts.
4) Gradual ramp with automated rollback when error-rate > 3x baseline or p95 latency > 2x baseline.

Acceptance criteria:
- Functional: v2 handles nulls, missing data without exceptions.
- Reliability: retries + circuit-breaker reduce downstream error propagation; SLO: 99.9% success for happy path.
- Observability: Structured logs with request/appointment id; outbox/audit entries for reconcilers.

Notes:
- See src/ and tests/ for concrete behavior and test fixtures.
