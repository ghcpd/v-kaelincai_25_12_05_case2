# Current-State Scan & Root Cause Analysis

## Categories and Findings

| Category | Symptom | Likely Root Cause | Evidence / Needed Evidence |
|---|---|---|---|
| Functionality | 500 errors when external API returns null or fewer days | Missing null checks and array bounds checks in `WeatherService._process_forecast` | Tests in `KNOWN_ISSUE.md`, code lines in `src/weather_service.py` |
| Reliability | Single-host synchronous processing, no retries | No retry/backoff or circuit breaker; external API transient failures produce direct 500s | No retry logic in code; need logs for transient errors and error rates |
| Performance | Synchronous full blocking calls; no caching | No caching layer or background enrichment; naive loop processing | No cache usage in code; traffic metrics missing |
| Maintainability | Monolithic service with mixed responsibilities | Business logic mixed with API handling; no adapters or interfaces | Small codebase shows coupling between API and service logic |
| Security | No request IDs, unmasked PII in logs | Logging absent; no structured logging, no auth | Need production logs and authentication docs |
| Cost | No rate limiting or quotas; may incur 3rd-party cost | Synchronous retries/backfills could cause overuse | 3rd-party contract missing; need billing metrics |


## High Priority Hypotheses & Validation Methods

1) Hypothesis: Null temperature values in third-party responses cause uncaught TypeError and 500 responses.
   - Validation: Re-run unit tests that mock null temperature (existing tests) and capture exception stack traces; add integration test where API returns NULL.

2) Hypothesis: Requesting more days than returned triggers IndexError causing 500s.
   - Validation: Integration test with only 5-day payload and request days=7; reproduce IndexError and confirm logs.

3) Hypothesis: Lack of idempotency causes duplicate processing for retries and may lead to inconsistent downstream state.
   - Validation: Add test where client retries same request and confirm duplicate side effects (simulate worker writes).

4) Hypothesis: Absent circuit breaker causes availability and cascading failure when third-party is unhealthy.
   - Validation: Simulate rapid failing responses and measure error rate until client-side thresholds become throttled or system status degrades.

## Fix Path Examples (High Priority)
- Add validation and normalization at API boundary: sanitize and normalize 'temperature' and ensure available days <= requested days.
- Implement retry with exponential backoff for transient upstream failures and a client-side circuit breaker to avoid thrashing.
- Introduce idempotency keys for write operations and store successful operation IDs in a durable store or an outbox.
- Add structured logging and request ID propagation across services.


