# oswe-mini-m22a1s385 - Greenfield Replacement Scaffold

This folder contains a greenfield scaffold for a resilient forecast service (v2). It demonstrates idempotency, retry/backoff, circuit-breaker, structured logging, and tests.

Run tests:
- Unix: ./run_tests.sh
- Windows PowerShell: run_tests.ps1

Contents:
- src/: v2 service, adapter and FastAPI app
- tests/: integration tests covering null temps, insufficient days, idempotency, retries, and circuit breaker
- MISSING_DATA_AND_ASSUMPTIONS.md, GREENFIELD_DESIGN.md, CURRENT_STATE_RCA.md

