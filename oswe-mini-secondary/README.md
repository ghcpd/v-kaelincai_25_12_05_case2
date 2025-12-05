# oswe-mini-secondary — Weather API v2 (Greenfield)

This folder contains a greenfield replacement for the legacy `issue_project` weather service.

Purpose
- Demonstrates a robust, testable, small microservice runtime implementing defensive data handling,
  idempotency, retry/timeout/circuit-breakers, a simple outbox for eventual consistency, structured logging,
  and a test harness that runs integration scenarios.

Structure
- src/ : v2 runtime code (service, client, idempotency, outbox)
- mocks/ : deterministic mock API client behaviors (immediate, delayed, failing)
- data/ : canonical test inputs and expected outputs
- tests/ : integration tests (>=5 scenarios, idempotency, retries, timeouts, saga/outbox)
- logs/ : example logs produced by the test run
- results/ : generated results and metrics from test runs
- run_all.sh / run_all.ps1 : single command to run all tests and collect artifacts

See `DESIGN.md` for architecture, acceptance tests and migration guidance.
