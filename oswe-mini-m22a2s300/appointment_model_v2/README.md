Appointment Model v2 — Greenfield replacement for legacy appointment/booking flows

Purpose:
- Design and implement a greenfield replacement focused on appointment lifecycles (init, in-progress, success/failure), idempotency, retries, timeouts, circuit breakers, and Saga/outbox compensation.

How to run:
- Setup: ./setup.sh
- Run tests: ./run_tests.sh
- Run all: ./run_all.sh

Project structure:
- src/: runtime code
- mocks/: mock external services
- data/: canonical test data
- tests/: integration tests
- logs/, results/: artifacts

See compare_report.md for rollout guidelines and performance comparisons.