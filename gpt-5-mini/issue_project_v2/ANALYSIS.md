# Issue Project — Analysis & Greenfield Design

This document contains: missing data checklist, inferred legacy context, current state scan, root-cause analysis, greenfield design, testing, and rollout guidance.

## 1. Clarifications & Missing Data

Missing data / assumptions:

- Production traffic patterns (requests per second, peak windows).
- Database schema(s) and size (tables for appointments, users, audit logs).
- Existing integration points and contracts (downstream notify endpoints).
- Authentication/authorization requirements (who can schedule/view).
- SLA/SLO targets (p99 latency, availability requirements).
- Persistence guarantees (RDBMS vs NoSQL) and retention policy.
- Monitoring/metrics currently emitted (error counts, latency histograms).
- Any multi-region/failover requirements.
- True failure modes observed historically (stack traces, sample logs).

Checklist to collect before final design (code, logs, traffic, DB snapshots):

1. Source code for legacy system (all services, API specs).
2. Recent logs (last 7 days) including stack traces and request IDs.
3. Traffic capture (10-min samples at peak and off-peak).
4. Database snapshots and schema (DDL + sample rows).
5. Integration contracts (OpenAPI or JSON schema) for downstream systems.
6. Deployment manifests and CI/CD pipeline configuration.
7. Monitoring dashboard exports (Grafana/PagerDuty alerts, Prometheus metrics).
8. Security posture: secrets management, network egress rules.
9. Existing tests and their failure history.
10. Any legal/regulatory constraints for appointment data storage.

## 2. Background Reconstruction (inferred from repo)

Based on available repository (`issue_project`):

- Core domain: scheduling appointments (create, query).
- Legacy flow: API receives create request, persists appointment, calls calendar/notify downstream.
- Likely pain points: missing idempotency, poor retry/circuit-breaker handling, long synchronous calls to downstream causing timeouts.
- Testing surface: limited integration tests in `tests/` focus on API integration and service logic.

Uncertainties:

- Whether DB transactions span downstream calls.
- If message queue/outbox patterns exist in prod.
- Whether requests use unique request IDs or idempotency keys.

## 3. Current-State Scan & Root-Cause Analysis

Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
---|---:|---|---
Functionality | Duplicate appointments when clients retry | No idempotency keys or lookup-by-client-id; create is not idempotent | Need request traces showing repeated create for same user; examine DB for duplicates
Performance | API timeouts during downstream notify | Synchronous downstream calls without timeouts, no circuit breaker | Logs showing request durations; endpoint latency histograms
Reliability | Lost events when downstream fails | No durable outbox / retry; errors not queued for retry | Check for missing retries in logs; DB schema for outbox table
Security | Sensitive fields logged in cleartext | Unstructured logging of request bodies | Search logs for PII; confirm logging format
Maintainability | Tight coupling between API and downstream code | Monolithic call path, no boundaries | Code review for inline HTTP calls in handlers
Cost | Excessive synchronous retries and long threads | Blocking threads waiting on slow downstreams | Resource metrics (thread count, CPU), cloud billing spikes

High-priority issue example — Duplicate appointments

Hypothesis chain:
- Missing idempotency: clients retry after timeout -> server creates another appointment -> duplicates.
- No unique constraint on (client_id, requested_time) -> DB allows duplicates.

Validation:
- Search DB for multiple rows with same user_id + when_ts.
- Reproduce by sending identical requests without idempotency key.

Fix path:
- Add idempotency-key header handling.
- Persist request-id mapping with TTL; enforce uniqueness at DB level.
- Return 409 or idempotent success on retries.

## 4. New System Design (Greenfield Replacement)

Design goals:
- Strong idempotency and deduplication.
- Asynchronous downstream notifications via transactional outbox.
- Clear service boundaries (API layer, scheduling service, outbox worker).
- Observability: structured logs, metrics, trace IDs, SLO targets.
- Resilience: timeouts, retries with exponential backoff, circuit breakers, sagas for compensation.

Service decomposition:
- API Gateway / Ingress — auth, rate-limit, request ID / idempotency header parsing.
- Appointment Service (stateless) — validates, writes to DB, writes outbox record.
- Outbox Worker — reads outbox, sends to downstream, marks processed; contains retry/backoff and circuit-breaker.
- Audit / Reconciliation Job — periodic compare between appointments and downstream confirmations.

Unified state machine (simplified states):
- init -> scheduled -> notify_pending -> notified -> confirmed
- failures: notify_failed -> retrying -> notify_failed -> compensation (if needed)

Idempotency / Retry / Circuit-breaker:
- API accepts `Idempotency-Key`; store mapping (key -> appointment_id, status).
- Create operation is idempotent: if key exists, return existing result.
- Outbox worker applies retries with exponential backoff; after N failures mark `notify_failed` and emit alert.
- Circuit breaker around downstream calls: open on error-rate threshold, close after cooldown.

Compensation (Saga/Outbox):
- If downstream confirms resource creation separately, use outbox + reconciliation to detect drift and issue compensating actions (e.g., cancel appointment).

Architecture ASCII diagram:

API --> Appointment Service --> DB (appointments + outbox)
													\
													 --> Outbox Worker --> Downstream

Key interfaces / JSON schema (v2):

- POST /v2/appointments
	Request:
	{
		"user_id": "string, required",
		"when_ts": "int (ms since epoch), required",
		"meta": {"optional": "object"}
	}
	Headers: `Idempotency-Key` (optional), `X-Request-Id` (recommended)

	Response: 201
	{
		"appointment_id": "uuid",
		"status": "scheduled",
		"created_at": 1690000000000
	}

Field constraints:
- `user_id`: max 128 chars, alphanumeric + limited punctuation.
- `when_ts`: must be >= now - 1 hour and <= now + 1 year.

Migration and parallel run:
- Dual-write not required for initial rollout—use shadow traffic from API Gateway to new service.
- Backfill: read legacy DB, dedupe by (user_id, when_ts) and write into new DB with mapping table.
- Cutover: switch DNS/ingress to point to new API once shadow run metrics are green.
- Rollback: revert ingress to legacy; reconciliation job will detect duplicates and the mapping table allows undo.

## 5. Testing & Acceptance

Integration test suite (>=5 cases) derived from crash points/risks:

1) Happy Path
- Target: scheduling succeeds
- Preconditions: service up, downstream OK
- Steps: POST create, expect 201, GET appointment returns scheduled
- Observability: logs contain request_id, outbox record created and processed

2) Idempotency
- Target: repeated requests with same Idempotency-Key return same appointment
- Preconditions: empty DB
- Steps: POST twice with same key, expect identical response body and appointment_id
- Observability: no duplicate DB rows, request-id mapping present

3) Retry + Backoff
- Target: downstream transient failure is retried by outbox worker
- Preconditions: downstream returns 500 for first N-1 tries, then 200
- Steps: create appointment; observe outbox attempts
- Expected: eventual processed=true, retries counted in metrics

4) Circuit Breaker
- Target: downstream flapping causes breaker to open and prevent cascading failures
- Preconditions: downstream fails consistently
- Steps: cause repeated failures; verify breaker opens and worker backs off
- Expected: breaker metric open, alerts/metrics emitted

5) Compensation / Reconciliation
- Target: detect and fix drift between appointment DB and downstream state
- Preconditions: manual injection of divergence
- Steps: run reconciliation job
- Expected: produce report of drift and create compensating actions or alerts

Acceptance criteria (example SLA):
- Given healthy downstream, 99% of create requests return within 300ms.
- Given transient downstream failures, 95% of notifications are delivered within 30s via outbox retries.
- No duplicate appointments for same `Idempotency-Key` across 1M requests.

Structured logging schema:
- JSON logs with fields: `timestamp`, `level`, `service`, `request_id`, `idempotency_key`, `event`, `user_id`, `appointment_id`, `duration_ms`, `error`.
- Mask PII fields (e.g., user email) before logging.

One-click test fixture:
- `run_all.sh` executes pytest suite and writes `results/results_post.json` and `logs/test_run.txt`.

## 6. Deliverables (in repo)
- `src/` — v2 service prototypes (`api.py`, `service.py`)
- `mocks/` — downstream mock
- `data/` — `test_data.json`
- `tests/` — integration tests
- `run_tests.sh`, `run_all.sh`, `setup.sh`, `requirements.txt`
- `ANALYSIS.md`, `compare_report.md`, `README.md`

## Next Steps / Questions

- Please provide: DB schema, production logs, traffic metrics, downstream API contracts, SLO targets.
- Choose a DB for production (Postgres recommended) and whether to use a managed queue for outbox delivery.

