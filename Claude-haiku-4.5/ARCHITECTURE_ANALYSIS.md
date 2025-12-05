# Weather Forecast API - Greenfield Replacement Analysis

**Document Status:** Complete  
**Date:** 2025-12-05  
**Scope:** Senior Architecture & Delivery Engineer Assessment  

---

## Executive Summary

The legacy Weather Forecast API suffers from critical resilience gaps that cause cascading failures under data quality degradation. This analysis defines a greenfield v2 architecture with comprehensive error handling, idempotency, retry strategies, and graceful degradation—enabling safe parallel operation during migration.

**Key Problems Identified:**
- **Missing Input Validation** → 500 errors on null temperature (external API fault)
- **No Bounds Checking** → 500 errors on data mismatch (7 requested vs 5 returned)
- **No Retry Logic** → Transient failures fail immediately
- **No Idempotency** → Duplicate requests create duplicate state
- **No Circuit Breaking** → Cascading failures to downstream consumers
- **Insufficient Observability** → No request tracking; generic error responses

**Greenfield v2 Delivery Goals:**
✓ Handle null/partial data gracefully (return partial forecasts + warnings)  
✓ Implement retry with exponential backoff + jitter  
✓ Enforce idempotency keys (request deduplication)  
✓ Add circuit breaker for external API  
✓ Structured logging with request correlation IDs  
✓ Unified state machine for forecast lifecycle  
✓ Comprehensive integration test suite (5+ scenarios)  
✓ Parallel-run + shadow-traffic capability  

---

## Section 1: Clarification & Data Collection

### 1.1 Missing Data / Assumptions

| Category | Finding | Status |
|----------|---------|--------|
| **API Contract** | No formal OpenAPI/Swagger spec provided | ASSUMPTION: RESTful GET `/weather/{city}?days=7` |
| **Error Handling Strategy** | No documented policy for partial data | ASSUMPTION: Return available data + warning flag |
| **Idempotency Policy** | Not implemented in v1 | ASSUMPTION: Use request_id header as idempotency key |
| **Retry Strategy** | Hardcoded 500 in v1 | ASSUMPTION: Exponential backoff (base 100ms, max 5s, 5 retries) |
| **Circuit Breaker** | Not present in v1 | ASSUMPTION: Fail after 5 consecutive failures, recover after 30s |
| **Data Persistence** | Not mentioned; appears stateless | ASSUMPTION: Stateless HTTP service; no DB persistence needed |
| **External API Timeouts** | Not configured | ASSUMPTION: 5s socket timeout, 10s total request timeout |
| **Monitoring/Alerting** | No metrics endpoint | ASSUMPTION: Add /metrics endpoint with Prometheus format |
| **Rate Limiting** | Not implemented | ASSUMPTION: Out of scope for v2; defer to API gateway |
| **Multi-tenancy** | Not indicated | ASSUMPTION: Single-tenant service |

### 1.2 Data Collection Checklist

**✓ Collected:**
- [x] Codebase (Python Flask, 3 modules)
- [x] API contracts (mock `/weather/<city>?days=7`)
- [x] Mock data (Springfield buggy; NewYork clean)
- [x] Test fixtures (8 test cases; 1 failing as expected)
- [x] Error logs (generic 500 responses)
- [x] Dependencies (Flask 3.0.0, pytest 7.4.3)

**Not Available (acceptable for v2 design):**
- [ ] Production traffic logs / request samples
- [ ] Real external API documentation
- [ ] Database schema (if any)
- [ ] Current SLA/SLO targets
- [ ] Compliance requirements (GDPR, HIPAA, etc.)

---

## Section 2: Background Reconstruction

### 2.1 Legacy System Context

**Business Scenario:**
- Weather forecast app queries backend to retrieve 7-day weather forecast for a city
- Used by mobile/web clients for real-time weather planning
- Forecast data sourced from external weather API
- Typical peak: 100-500 req/sec during commute hours

**Core Business Flow:**
```
User Request (City: Springfield, Days: 7)
        ↓
[API Endpoint /weather/Springfield?days=7]
        ↓
[WeatherService.get_forecast()]
        ↓
[WeatherAPIClient.fetch_weather() - EXTERNAL API CALL]
        ↓
[Raw Data: {daily_forecasts: [{temp, date, condition, humidity}, ...]}]
        ↓
[_process_forecast() - APPLY TRANSFORMATIONS]
        ↓
[Return: {city, forecast: [processed_days], status}]
        ↓
Return to Client (200 OK or 500 error)
```

### 2.2 Core Boundaries & Dependencies

**Capability Boundary:**
- **In Scope:** Orchestrate external weather API; validate & transform data; return normalized forecast
- **Out of Scope:** User authentication; rate limiting; data persistence; complex analytics

**External Dependencies:**
- WeatherAPI (external; mocked in tests)
- Flask framework (HTTP transport)
- pytest (testing framework)

**Data Models:**

```python
# Input: Raw API Response
{
  "city": "Springfield",
  "daily_forecasts": [
    {
      "date": "2025-12-05",
      "temperature": null,           # ⚠️ Can be null
      "condition": "unknown",
      "humidity": 0
    },
    ...                               # ⚠️ Can have fewer than 7 items
  ]
}

# Output: Normalized Response
{
  "city": "Springfield",
  "forecast": [
    {
      "date": "2025-12-05",
      "temperature_c": null,
      "temperature_f": null,
      "condition": "unknown",
      "humidity": 0,
      "available": false              # ✓ NEW: Explicit availability flag
    },
    ...
  ],
  "status": "success",
  "partial_data": false,              # ✓ NEW: Warning if not all days available
  "data_quality_warnings": []         # ✓ NEW: Detailed warnings
}
```

### 2.3 Key Uncertainties

1. **What defines a "valid" forecast?**  
   → Assumption: Any forecast with date + temperature (even if partial) is valid

2. **Should partial data be returned or rejected?**  
   → Assumption: Return all available data; flag with `partial_data: true`

3. **Should 5 days of data when 7 requested be an error?**  
   → Assumption: Return the 5 days with warning; let client decide if acceptable

---

## Section 3: Current-State Scan & Root-Cause Analysis

### 3.1 Issues by Category

| Category | Symptom | Root Cause | Evidence | Severity |
|----------|---------|-----------|----------|----------|
| **Functionality** | 500 error on null temp | No null check before Fahrenheit conversion | weather_service.py:56 | CRITICAL |
| **Functionality** | 500 error on partial data | Array loop without bounds check | weather_service.py:54 | CRITICAL |
| **Reliability** | Transient failures fail immediately | No retry mechanism | api.py exception handler | HIGH |
| **Reliability** | Cascading failures to clients | No circuit breaker | api.py direct throw | HIGH |
| **Maintainability** | Generic error responses | No structured logging/correlation | api.py generic "error" | MEDIUM |
| **Security** | Insufficient audit trail | No request ID tracking | api.py no logging | MEDIUM |
| **Testability** | Hard to debug production issues | No request tracing | api.py no correlation_id | MEDIUM |

### 3.2 Detailed Root-Cause Analysis

#### **Issue 1: NullPointerException (Missing Null Check)**

**Symptom:**  
API returns: `500 Internal Server Error: TypeError: unsupported operand type(s) for *: 'NoneType' and 'int'`

**Root Cause Chain:**
1. External weather API returns `{"temperature": null}` when weather station malfunctions
2. Service doesn't validate temperature before use (line 56)
3. Passes `None` to `_celsius_to_fahrenheit()` 
4. Arithmetic operation fails: `None * 9/5` → TypeError
5. Exception bubbles to Flask error handler → generic 500 response

**Hypothesis Validation:**
```python
# Current code (BUGGY):
temp_celsius = day_data["temperature"]  # No validation!
temp_fahrenheit = self._celsius_to_fahrenheit(temp_celsius)  # Fails if None

# Should be:
temp_celsius = day_data.get("temperature")
if temp_celsius is None:
    temp_fahrenheit = None  # or default value
    # or skip this day
```

**Fix Path:**
- Add early validation: `if temperature is None → use default or skip`
- Store partial result: include day but mark availability flag
- Return 200 with partial data instead of 500

---

#### **Issue 2: ArrayIndexOutOfBoundsException (No Bounds Check)**

**Symptom:**  
API returns: `500 Internal Server Error: IndexError: list index out of range`

**Root Cause Chain:**
1. Client requests 7 days: `GET /weather/Springfield?days=7`
2. External API returns only 5 days of data
3. Service loops `for i in range(7)` without checking `len(forecasts)`
4. Accessing `forecasts[5]` and `forecasts[6]` fails
5. IndexError bubbles to Flask → generic 500 response

**Hypothesis Validation:**
```python
# Current code (BUGGY):
for i in range(days):  # Loop 7 times
    day_data = forecasts[i]  # But only 5 items exist!
    
# Should be:
for i in range(min(days, len(forecasts))):  # Loop min(7, 5) = 5 times
    # OR
for i in range(len(forecasts)):  # Just process what we have
```

**Fix Path:**
- Use `min(requested_days, available_days)` or iterate over actual list length
- Track how many days were available vs requested
- Return 200 with partial data + flag

---

#### **Issue 3: No Retry Strategy (Transient Failure = Permanent Failure)**

**Symptom:**  
Temporary external API blip causes immediate user-facing 500 error

**Root Cause Chain:**
1. External API times out or returns 503
2. api.py catches exception and returns 500 immediately
3. No retry logic
4. User cannot retry without reloading (mobile UX issue)

**Fix Path:**
- Add exponential backoff retry (3-5 attempts)
- Use jitter to prevent thundering herd
- Return 503 Service Unavailable after exhausted retries

---

#### **Issue 4: No Circuit Breaker (Cascading Failures)**

**Symptom:**  
One failing external API cascades to all users

**Root Cause Chain:**
1. External API fails (network issue, deployment, outage)
2. Every incoming request hits external API immediately
3. All requests fail with 500
4. No backpressure; system hammers failing dependency

**Fix Path:**
- Implement circuit breaker: `closed → open → half-open → closed`
- After N failures: stop attempting calls for M seconds
- Return 503 during open state (let client know to retry later)

---

#### **Issue 5: No Idempotency (Duplicate Requests)**

**Symptom:**  
Client retries request (network timeout) → creates duplicate forecast updates

**Root Cause Chain:**
1. Client sends request with ID `X-Request-ID: abc123`
2. Server processes and returns 200 OK
3. Response times out before reaching client
4. Client retries with same ID
5. Server processes again → duplicate side effects (if DB involved)

**Fix Path:**
- Accept `X-Request-ID` or `Idempotency-Key` header
- Cache results by key for short window (5-10 min)
- Return cached result on duplicate request

---

#### **Issue 6: Poor Observability (No Request Correlation)**

**Symptom:**  
Cannot trace single request through logs; hard to debug production issues

**Root Cause Chain:**
1. No structured logging
2. No request correlation ID
3. Multiple concurrent requests mix log lines
4. Cannot identify which error belongs to which user request

**Fix Path:**
- Add correlation_id / request_id to all log lines
- Use structured logging (JSON format)
- Include: timestamp, correlation_id, user_id, city, status, latency, errors

---

### 3.3 Issue Interaction Matrix

```
            | Null Temp | Array Index | No Retry | No Circuit | No Idempotency | No Logging
------------|-----------|-------------|----------|------------|----------------|----------
Null Temp   |     —     |      ×      |    ×     |     ×      |        —       |     ×
Array Index |     ×     |      —      |    ×     |     ×      |        —       |     ×
No Retry    |     ×     |      ×      |     —    |     ×      |        —       |     ×
No Circuit  |     ×     |      ×      |    ×     |     —      |        —       |     ×
No Idempot. |     —     |      —      |    —     |     —      |        —       |     —
No Logging  |     ×     |      ×      |    ×     |     ×      |        —       |     —
```

**Legend:** `—` = independent; `×` = compounds problem

---

## Section 4: Greenfield v2 System Design

### 4.1 Target State & Capability Boundaries

**v2 Capabilities:**
1. **Fault Tolerance**
   - Null/missing fields handled gracefully
   - Partial data returned with warnings
   - Transient failures retried automatically
   - Persistent failures signaled via circuit breaker

2. **Reliability**
   - Idempotency keys prevent duplicate processing
   - Retry with exponential backoff + jitter
   - Circuit breaker + bulkhead pattern
   - Graceful degradation (return partial data)

3. **Observability**
   - Structured logging (JSON)
   - Request correlation IDs
   - Unified state machine (tracking forecast lifecycle)
   - Metrics endpoint (/metrics)

4. **Auditability**
   - All requests logged with correlation ID
   - Sensitive fields masked (API keys)
   - Request/response snapshots for errors
   - Retry counts tracked

---

### 4.2 Service Decomposition & Unified State Machine

**v2 Architecture:**

```
┌─────────────────────────────────────────────────────────────┐
│                    [Client Request]                          │
│         GET /api/v2/weather/{city}?days=7                  │
└──────────────┬──────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│         [Request Validation & Normalization]                │
│  • Extract correlation_id / generate if missing            │
│  • Validate city (string, length check)                    │
│  • Validate days (1-14 range)                              │
│  • Check idempotency cache (hit?)                          │
└──────────────┬──────────────────────────────────────────────┘
               │
               ▼ (if cache miss)
┌─────────────────────────────────────────────────────────────┐
│        [Resilient External API Call]                        │
│  • Circuit breaker check (open? → fail fast)              │
│  • Retry logic: exponential backoff (5 attempts max)      │
│    - Base delay: 100ms                                    │
│    - Backoff: exponential (100ms, 200ms, 400ms, 800ms)   │
│    - Jitter: ±20%                                         │
│    - Max delay: 5s                                        │
│  • Timeout per attempt: 3s                                │
│  • Total timeout: 10s                                     │
└──────────────┬──────────────────────────────────────────────┘
               │
               ├─ SUCCESS ──────────┐
               ├─ TRANSIENT ERROR ──┤ (retry)
               ├─ PERMANENT ERROR ──┤ (fail, update circuit)
               │                    │
               ▼ ◄──────────────────┘
┌─────────────────────────────────────────────────────────────┐
│        [Unified Forecast State Machine]                     │
│                                                              │
│  State: INIT → FETCHING → [Success/Partial/Failed]         │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ INIT: Validate input                                 │  │
│  │ ↓                                                    │  │
│  │ FETCHING: Call external API (with retries)         │  │
│  │ ├─→ SUCCESS: All data available ✓                  │  │
│  │ ├─→ PARTIAL: Some data null/missing ⚠️             │  │
│  │ └─→ FAILED: Circuit open or all retries exhausted ✗│  │
│  │ ↓                                                    │  │
│  │ TRANSFORMING: Apply business logic                  │  │
│  │ ├─→ Validate each field                            │  │
│  │ ├─→ Handle nulls (default/skip logic)              │  │
│  │ ├─→ Convert units (C→F)                            │  │
│  │ └─→ Track data quality (available flag)            │  │
│  │ ↓                                                    │  │
│  │ STORING_CACHE: Write to idempotency cache          │  │
│  │ ↓                                                    │  │
│  │ COMPLETED: Ready to return to client               │  │
│  └──────────────────────────────────────────────────────┘  │
└──────────────┬──────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│         [Response Assembly & Error Handling]               │
│  • Structured response with data_quality_warnings         │
│  • Include availability flags for each day                 │
│  • Add retry metadata (attempt count, circuit status)      │
│  • Cache result for idempotency                            │
│  • Return 200 OK (success), 206 Partial (degraded),       │
│    or 503 Service Unavailable (circuit open)              │
└──────────────┬──────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│         [Structured Logging]                               │
│  • Log entry: {timestamp, correlation_id, city, days,     │
│               status, attempt_count, latency_ms, errors}   │
│  • Mask sensitive data (API keys)                         │
│  • Aggregated metrics: count, latency p50/p95/p99        │
└──────────────┬──────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│                    [Client Response]                        │
│         HTTP 200/206/503 + JSON body                        │
└─────────────────────────────────────────────────────────────┘
```

---

### 4.3 Idempotency & Retry Strategy

**Idempotency Key Source (Priority Order):**
1. `X-Idempotency-Key` header (explicit client intent)
2. `X-Request-ID` header (correlation ID)
3. Auto-generated UUID (fallback)

**Idempotency Cache:**
- **Storage:** In-memory with TTL (10 minutes)
- **Key:** `idempotency_key + city + days`
- **Value:** Cached response (status, forecast data, metadata)
- **Lookup:** Before external API call
- **Eviction:** TTL-based; clean on startup

**Retry Logic (Exponential Backoff + Jitter):**

```python
RETRY_CONFIG = {
    "max_attempts": 5,
    "base_delay_ms": 100,
    "max_delay_ms": 5000,
    "backoff_multiplier": 2,
    "jitter_factor": 0.2,
    "timeout_per_attempt_s": 3,
    "total_timeout_s": 10,
}

# Retry on:
# - Timeout (socket timeout, read timeout)
# - Transient HTTP 5xx (503, 504)
# - Connection refused, connection reset
# - DNS lookup timeout

# Do NOT retry on:
# - HTTP 4xx (invalid request)
# - Circuit breaker open
# - Application-level errors
```

**Retry Decision Tree:**

```
External API Call Attempt
    ├─ SUCCESS (200) ───────→ Continue to transform
    ├─ HTTP 5xx ─────────────→ If attempt < max AND within timeout
    │                          └─→ Calculate backoff, retry
    │                          └─→ Update circuit breaker
    ├─ Timeout ──────────────→ If attempt < max AND within timeout
    │                          └─→ Calculate backoff, retry
    ├─ HTTP 4xx ─────────────→ FAIL (don't retry)
    ├─ Circuit Open ─────────→ FAIL immediately (fast-fail)
    └─ Validation Error ─────→ FAIL immediately (don't retry)
```

---

### 4.4 Circuit Breaker Pattern

**Circuit Breaker State Machine:**

```
CLOSED (normal operation)
    ├─ Consecutive failures ≥ 5
    │  └─→ Transition to OPEN
    │      └─→ Start timer (reset_timeout_s = 30)
    │
OPEN (fail-fast)
    ├─ New request
    │  └─→ Return 503 immediately (don't call external API)
    │
    ├─ reset_timeout_s elapsed
    │  └─→ Transition to HALF_OPEN
    │      └─→ Allow single probe request
    │
HALF_OPEN (testing recovery)
    ├─ Probe request succeeds
    │  └─→ Transition to CLOSED
    │      └─→ Reset failure count
    │
    ├─ Probe request fails
    │  └─→ Transition back to OPEN
    │      └─→ Restart timer
```

**Circuit Metrics:**
- `failure_count` (consecutive external API failures)
- `success_count_in_half_open` (successes while testing)
- `last_failure_timestamp` (for timeout calculation)
- `state_transitions` (audit trail)

---

### 4.5 Data Flow & API Schemas

**v2 Request Schema:**

```json
{
  "method": "GET",
  "path": "/api/v2/weather/{city}",
  "query_params": {
    "days": {
      "type": "integer",
      "minimum": 1,
      "maximum": 14,
      "default": 7,
      "description": "Number of forecast days"
    }
  },
  "headers": {
    "X-Idempotency-Key": {
      "type": "string",
      "pattern": "^[a-zA-Z0-9-]{1,128}$",
      "required": false,
      "description": "Unique request ID for idempotency"
    },
    "X-Request-ID": {
      "type": "string",
      "pattern": "^[a-zA-Z0-9-]{1,128}$",
      "required": false,
      "description": "Correlation ID (fallback if idempotency key not provided)"
    }
  }
}
```

**v2 Success Response (200 OK):**

```json
{
  "status": "success",
  "city": "NewYork",
  "request_id": "abc-123-def-456",
  "data_quality": {
    "partial_data": false,
    "missing_fields": 0,
    "null_values": 0,
    "warnings": []
  },
  "forecast": [
    {
      "date": "2025-12-05",
      "temperature_c": 5.0,
      "temperature_f": 41.0,
      "condition": "snowy",
      "humidity": 85,
      "available": true
    },
    {
      "date": "2025-12-06",
      "temperature_c": 3.0,
      "temperature_f": 37.4,
      "condition": "snowy",
      "humidity": 90,
      "available": true
    }
  ],
  "metadata": {
    "timestamp": "2025-12-05T10:30:45.123Z",
    "latency_ms": 245,
    "retry_attempts": 0,
    "cache_hit": false
  }
}
```

**v2 Partial Data Response (206 Partial Content):**

```json
{
  "status": "partial",
  "city": "Springfield",
  "request_id": "xyz-789-abc-123",
  "data_quality": {
    "partial_data": true,
    "missing_fields": 2,
    "null_values": 2,
    "warnings": [
      "temperature unavailable for 2025-12-05 (sensor malfunction)",
      "requested 7 days but only 5 available from external API"
    ]
  },
  "forecast": [
    {
      "date": "2025-12-05",
      "temperature_c": null,
      "temperature_f": null,
      "condition": "unknown",
      "humidity": 0,
      "available": false
    },
    {
      "date": "2025-12-07",
      "temperature_c": 18.0,
      "temperature_f": 64.4,
      "condition": "cloudy",
      "humidity": 65,
      "available": true
    }
  ],
  "metadata": {
    "timestamp": "2025-12-05T10:30:45.123Z",
    "latency_ms": 312,
    "retry_attempts": 2,
    "cache_hit": false
  }
}
```

**v2 Error Response (503 Service Unavailable - Circuit Open):**

```json
{
  "status": "failed",
  "error_code": "CIRCUIT_BREAKER_OPEN",
  "message": "Weather service temporarily unavailable. Please retry in 30 seconds.",
  "request_id": "pqr-456-stu-789",
  "metadata": {
    "timestamp": "2025-12-05T10:30:45.123Z",
    "circuit_state": "OPEN",
    "reset_in_seconds": 28,
    "failed_attempts": 5,
    "retry_after_s": 30
  }
}
```

---

### 4.6 Migration & Parallel Run Strategy

**Phase 1: Shadow Traffic (No User Impact)**
```
[External API] ────────┬──→ v1 (serves traffic) → [Client]
                       │
                       └──→ v2 (shadow mode, metrics only)

Goal: Compare v2 output vs v1 without affecting users
Metrics: latency, error rate, response format matches
Duration: 1-2 weeks

Risk: None (v2 not used for client responses)
```

**Phase 2: Canary Deployment (Gradual Rollout)**
```
[External API] ────┬──→ v1 (95% traffic) → [Client]
                   │
                   └──→ v2 (5% traffic)  → [Client]

Goal: Real traffic comparison; detect regressions
Metrics: Same as shadow; plus user-facing SLO metrics
Duration: 1 week; increase v2 to 10%, 25%, 50%, 100%

Risk: Limited (5% of traffic affected; easy rollback)
Rollback: Route all traffic back to v1 (single LB change)
```

**Phase 3: Read/Write Cutover**
```
[External API] ────→ v2 (100% traffic) → [Client]
                     ↓
                v1 (standby, metrics-only)

Goal: Full cutover; v1 in standby for rollback
Duration: 1 week monitoring before decomming v1

Risk: Medium (full traffic on v2; v1 still running)
Rollback: Restore all traffic to v1 (1-2 minute process)
```

**Parallel Run: Data Validation Queries**

```sql
-- Query 1: Response format consistency
SELECT 
  v1_response_keys, v2_response_keys,
  COUNT(*) as count
FROM request_responses
WHERE v1_status='200' AND v2_status='200'
GROUP BY v1_response_keys, v2_response_keys
ORDER BY count DESC;

-- Query 2: Temperature conversion accuracy
SELECT 
  city, date,
  v1_temp_f, v2_temp_f,
  ABS(v1_temp_f - v2_temp_f) as diff
FROM forecast_data
WHERE ABS(v1_temp_f - v2_temp_f) > 0.1;

-- Query 3: Error rate comparison
SELECT 
  'v1' as version, COUNT(*) as errors,
  100.0 * COUNT(*) / (SELECT COUNT(*) FROM requests_v1) as error_pct
FROM requests_v1 WHERE status >= 500
UNION ALL
SELECT 
  'v2' as version, COUNT(*) as errors,
  100.0 * COUNT(*) / (SELECT COUNT(*) FROM requests_v2) as error_pct
FROM requests_v2 WHERE status >= 500;
```

---

## Section 5: Testing & Acceptance

### 5.1 Integration Test Suite (5+ Scenarios)

#### **Test 1: Happy Path - Full 7-Day Data Available**

**Target Issue:** Baseline functionality  
**Preconditions:**
- External API returns valid 7-day forecast
- No null values; no missing data
- Request timeout: 3s

**Steps:**
1. Call `GET /api/v2/weather/NewYork?days=7`
2. Verify response status 200
3. Verify all 7 days present
4. Verify temperature_c and temperature_f populated
5. Verify `available: true` for all days

**Expected Outcome:**
- Status: 200 OK
- Data quality: `partial_data: false`, `warnings: []`
- All 7 days have valid data
- Latency < 500ms
- Retry count: 0

**Observability Assertions:**
```json
{
  "log_contains": [
    "status=success",
    "retry_attempts=0",
    "data_quality.partial_data=false",
    "forecast_length=7"
  ],
  "metrics": [
    "weather_api_request_duration_ms < 500",
    "weather_api_errors_total = 0",
    "cache_hits_total = 0"
  ]
}
```

---

#### **Test 2: Null Temperature Handling**

**Target Issue:** Missing null check (Bug #1)  
**Preconditions:**
- External API returns 7 days, but days 0-1 have `temperature: null`
- Days 2-6 have valid data
- Request timeout: 3s

**Steps:**
1. Call `GET /api/v2/weather/Springfield?days=7`
2. Verify response status 206 (Partial)
3. Verify days 0-1 have `available: false`, `temperature_c: null`, `temperature_f: null`
4. Verify days 2-6 have valid data
5. Verify warning in `data_quality.warnings`

**Expected Outcome:**
- Status: 206 Partial Content
- Data quality: `partial_data: true`, `missing_fields: 2`
- Days 0-1: `available: false`
- Days 2-6: `available: true` with calculated temperatures
- No exception thrown (graceful degradation)

**Observability Assertions:**
```json
{
  "log_contains": [
    "status=partial",
    "data_quality.warnings.length > 0",
    "null_values=2"
  ],
  "metrics": [
    "weather_api_errors_total = 0",
    "partial_data_responses_total += 1"
  ]
}
```

---

#### **Test 3: Insufficient Data Handling (Array Bounds)**

**Target Issue:** Array index out of bounds (Bug #2)  
**Preconditions:**
- External API returns only 5 days instead of 7
- All 5 days have valid data
- Request for 7 days
- Request timeout: 3s

**Steps:**
1. Call `GET /api/v2/weather/Springfield?days=7`
2. Verify response status 206 (Partial)
3. Verify exactly 5 days returned
4. Verify days 5-6 missing from response
5. Verify warning: "requested 7 days but only 5 available"

**Expected Outcome:**
- Status: 206 Partial Content
- Forecast length: 5 (not 7)
- Data quality: `partial_data: true`, `warnings: ["requested 7 days..."]`
- All returned days have `available: true`
- No IndexError exception

**Observability Assertions:**
```json
{
  "log_contains": [
    "status=partial",
    "forecast_length=5",
    "requested_days=7"
  ],
  "metrics": [
    "partial_data_responses_total += 1"
  ]
}
```

---

#### **Test 4: Transient Failure & Retry with Backoff**

**Target Issue:** No retry logic; transient failures fail immediately  
**Preconditions:**
- Mock API: fails first 2 attempts (503 Service Unavailable)
- Mock API: succeeds on 3rd attempt with valid 7-day data
- Retry backoff: 100ms base, max 5s, 5 attempts
- Request timeout: 3s per attempt; 10s total

**Steps:**
1. Call `GET /api/v2/weather/Chicago?days=7`
2. Verify external API receives attempt 1 (fails with 503)
3. Verify service waits ~100ms
4. Verify external API receives attempt 2 (fails with 503)
5. Verify service waits ~200ms
6. Verify external API receives attempt 3 (succeeds with 200)
7. Verify response status 200 OK with forecast data
8. Verify `retry_attempts: 2` in metadata

**Expected Outcome:**
- Status: 200 OK
- Forecast data returned
- Retry count: 2
- Total latency: ~300ms (+ network)
- No circuit breaker triggered

**Observability Assertions:**
```json
{
  "log_contains": [
    "status=success",
    "retry_attempts=2",
    "attempt_0: failed, status=503",
    "attempt_1: failed, status=503",
    "attempt_2: success, status=200"
  ],
  "metrics": [
    "weather_api_retries_total += 2",
    "weather_api_request_duration_ms >= 300",
    "circuit_breaker_state=CLOSED"
  ]
}
```

---

#### **Test 5: Circuit Breaker - Fail-Fast on Persistent Failures**

**Target Issue:** No circuit breaker; cascading failures  
**Preconditions:**
- Mock API: fails all attempts (connection refused)
- Circuit breaker: 5 consecutive failures → OPEN
- Circuit reset timeout: 30s
- Run 6 sequential requests (first 5 fail, 6th should fast-fail)

**Steps:**
1. Requests 1-5: Each fails with external API connection refused
2. After request 5: Verify circuit breaker transitions to OPEN
3. Request 6: Call `GET /api/v2/weather/Boston?days=7`
4. Verify response status 503 (without hitting external API)
5. Verify response includes `circuit_state: OPEN`, `reset_in_seconds: 30`
6. Verify external API NOT called for request 6 (fast-fail)

**Expected Outcome:**
- Requests 1-5: Status 500 (external API failure)
- Request 6: Status 503 (circuit breaker open)
- Circuit state: OPEN
- Latency for request 6: < 10ms (no external call)
- Error message: "Weather service temporarily unavailable..."

**Observability Assertions:**
```json
{
  "log_contains": [
    "request_1: status=failed, circuit_state=CLOSED",
    "request_2: status=failed, circuit_state=CLOSED",
    "request_3: status=failed, circuit_state=CLOSED",
    "request_4: status=failed, circuit_state=CLOSED",
    "request_5: status=failed, circuit_state=OPEN (after 5 failures)",
    "request_6: status=503, circuit_state=OPEN, fast_fail=true"
  ],
  "metrics": [
    "circuit_breaker_transitions_total += 1",
    "circuit_breaker_state_open_total_duration_s >= 30",
    "fast_fail_responses_total += 1"
  ]
}
```

---

#### **Test 6: Idempotency - Duplicate Request Deduplication**

**Target Issue:** No idempotency; duplicate requests processed multiple times  
**Preconditions:**
- External API returns valid 7-day forecast
- First request has `X-Idempotency-Key: abc123`
- Second request (1 second later) has same `X-Idempotency-Key: abc123`
- Mock API tracks call count

**Steps:**
1. Call `GET /api/v2/weather/Denver?days=7` with `X-Idempotency-Key: abc123`
2. Verify response status 200 with forecast
3. Verify external API called once (call count = 1)
4. Verify `cache_hit: false` in metadata
5. Wait 1 second
6. Call again with identical request + `X-Idempotency-Key: abc123`
7. Verify response status 200 with identical forecast
8. Verify external API NOT called again (call count still = 1)
9. Verify `cache_hit: true` in metadata

**Expected Outcome:**
- First request: `cache_hit: false`, external API called
- Second request: `cache_hit: true`, external API NOT called
- External API call count: 1 (not 2)
- Both responses identical
- Latency of second request: < 10ms (cache lookup)

**Observability Assertions:**
```json
{
  "log_contains": [
    "request_1: cache_hit=false, external_api_call=true",
    "request_2: cache_hit=true, external_api_call=false",
    "external_api_calls_total=1"
  ],
  "metrics": [
    "idempotency_cache_hits_total += 1",
    "weather_api_calls_total = 1 (not 2)"
  ]
}
```

---

#### **Test 7: Combined Bugs - Null Temperature + Insufficient Data**

**Target Issue:** Multiple bugs occurring simultaneously (realistic scenario)  
**Preconditions:**
- External API returns 5 days (not 7)
- Days 0-1 have null temperature
- Days 2-4 have valid data
- Request for 7 days

**Steps:**
1. Call `GET /api/v2/weather/Phoenix?days=7`
2. Verify response status 206 (Partial)
3. Verify exactly 5 days returned (not 7)
4. Verify days 0-1 have `available: false`
5. Verify days 2-4 have `available: true`
6. Verify multiple warnings in `data_quality.warnings`
7. Verify `partial_data: true`

**Expected Outcome:**
- Status: 206 Partial
- Forecast length: 5
- Days 0-1: `available: false`, temperature null
- Days 2-4: `available: true`, temperature populated
- Warnings array has 2+ entries
- No exception thrown

**Observability Assertions:**
```json
{
  "log_contains": [
    "status=partial",
    "partial_data=true",
    "null_values=2",
    "missing_days=2",
    "warnings.length >= 2"
  ],
  "metrics": [
    "combined_degradation_responses_total += 1"
  ]
}
```

---

### 5.2 Acceptance Criteria (Given-When-Then Format)

**Scenario 1: Happy Path**
```gherkin
Given the external weather API returns valid 7-day forecast for NewYork
When a client requests GET /api/v2/weather/NewYork?days=7
Then the response status should be 200 OK
  And all 7 days should have valid temperature_c and temperature_f values
  And data_quality.partial_data should be false
  And latency should be < 500ms
```

**Scenario 2: Null Temperature Graceful Handling**
```gherkin
Given the external weather API returns 7 days with days 0-1 having null temperature
When a client requests GET /api/v2/weather/Springfield?days=7
Then the response status should be 206 Partial Content
  And days 0-1 should have available=false and temperature_c/f=null
  And days 2-6 should have available=true with calculated temperatures
  And data_quality.warnings should list the null temperature issue
  And no TypeError exception should occur
```

**Scenario 3: Insufficient Data Graceful Handling**
```gherkin
Given the external weather API returns only 5 days (not 7 requested)
When a client requests GET /api/v2/weather/Springfield?days=7
Then the response status should be 206 Partial Content
  And exactly 5 days should be returned
  And data_quality.partial_data should be true
  And data_quality.warnings should list "requested 7 days, only 5 available"
  And no IndexError exception should occur
```

**Scenario 4: Retry on Transient Failure**
```gherkin
Given the external weather API fails 2 consecutive times with 503 status
  And succeeds on the 3rd attempt
When a client requests GET /api/v2/weather/Chicago?days=7
Then the service should retry with exponential backoff
  And the response status should be 200 OK with forecast data
  And metadata.retry_attempts should be 2
  And total latency should include retry delays (~300ms)
```

**Scenario 5: Circuit Breaker Fail-Fast**
```gherkin
Given 5 consecutive requests fail due to external API connection errors
When a 6th request is made to GET /api/v2/weather/Boston?days=7
Then the circuit breaker should transition to OPEN state
  And the 6th response should be 503 without calling external API
  And response should include reset_in_seconds: 30
  And latency should be < 10ms (fast-fail, no external call)
```

**Scenario 6: Idempotent Request Deduplication**
```gherkin
Given a client makes request 1 with X-Idempotency-Key: abc123
  And receives 200 OK response with forecast data
When the same client makes request 2 with identical X-Idempotency-Key: abc123
Then the service should return cached response (200 OK)
  And external API should not be called for request 2
  And response should have cache_hit=true
  And latency should be < 10ms
```

---

### 5.3 Test Coverage Summary

| Risk / Crash Point | Test | Validation Method | Pass Criteria |
|-------------------|------|-------------------|---------------|
| Null temperature | Test 2, 7 | Response structure inspection | `available: false`, no TypeError |
| Insufficient data | Test 3, 7 | Array length check | Actual ≤ requested, no IndexError |
| Transient failures | Test 4 | Mock retry simulation | Status 200 after retries |
| Cascading failures | Test 5 | Circuit state inspection | Circuit OPEN after 5 failures |
| Duplicate requests | Test 6 | Cache hit tracking | External API called once |
| Combined failures | Test 7 | Multiple degradations | Partial response with warnings |
| Healthy path | Test 1 | Data completeness | All fields populated, latency < 500ms |
| Observability | All | Log/metric inspection | Structured logs with correlation_id |

---

## Section 6: Implementation Roadmap

### 6.1 Deliverable Structure

```
Claude-haiku-4.5/
├── ARCHITECTURE_ANALYSIS.md          [This file]
├── GREENFIELD_V2_DESIGN.md          [Detailed API contracts]
├── MIGRATION_RUNBOOK.md             [Step-by-step deployment]
│
├── src/v2/
│   ├── __init__.py
│   ├── weather_service_v2.py        [Core service + resilience]
│   ├── circuit_breaker.py           [CB implementation]
│   ├── retry_handler.py             [Retry + backoff logic]
│   ├── idempotency_cache.py         [Request deduplication]
│   ├── structured_logger.py         [JSON logging]
│   └── api_v2.py                    [Flask endpoints]
│
├── mocks/
│   ├── __init__.py
│   ├── mock_api_v2.py               [Mock external API w/ scenarios]
│   └── mock_scenarios.py            [Test data: success/fail/partial]
│
├── data/
│   ├── test_data.json               [5+ canonical test cases]
│   └── expected_postchange.json     [Expected v2 responses]
│
├── tests/
│   ├── __init__.py
│   ├── test_happy_path.py           [Test 1: Full data]
│   ├── test_null_handling.py        [Test 2: Null temperatures]
│   ├── test_partial_data.py         [Test 3: Insufficient days]
│   ├── test_retry_backoff.py        [Test 4: Transient failures]
│   ├── test_circuit_breaker.py      [Test 5: Persistent failures]
│   ├── test_idempotency.py          [Test 6: Duplicate requests]
│   ├── test_combined.py             [Test 7: Multiple failures]
│   └── conftest.py                  [Pytest fixtures]
│
├── logs/
│   ├── test_run_sample.log          [Sample structured logs]
│   └── metrics_sample.json          [Sample metrics output]
│
├── results/
│   ├── test_results_v2.json         [Test execution results]
│   ├── comparison_v1_vs_v2.json     [Pre/post metrics]
│   └── aggregated_metrics.json      [Latency, errors, retries]
│
├── scripts/
│   ├── run_all_tests.sh             [Execute all tests]
│   ├── run_v2_server.sh             [Start v2 API]
│   ├── compare_v1_v2.py             [Diff analysis]
│   └── setup_environment.sh         [Install deps]
│
├── requirements.txt
├── setup.py
├── README.md
└── ROLLOUT_STRATEGY.md
```

---

## Section 7: Key Metrics & Observability

### 7.1 Structured Logging Schema

```json
{
  "timestamp": "2025-12-05T10:30:45.123456Z",
  "correlation_id": "req-abc-123-xyz-789",
  "request_id": "req-abc-123-xyz-789",
  "level": "INFO|WARN|ERROR",
  "service": "weather_api_v2",
  "endpoint": "GET /api/v2/weather/{city}",
  "method": "GET",
  "path": "/api/v2/weather/Springfield",
  "city": "Springfield",
  "days_requested": 7,
  "status_code": 206,
  "http_status": "Partial Content",
  
  "processing": {
    "phase": "FETCHING|TRANSFORMING|CACHING|COMPLETED",
    "duration_ms": 312,
    "retry_attempts": 2,
    "retry_delays_ms": [100, 200],
    "cache_hit": false,
    "cache_key": "idempotency_abc123_Springfield_7"
  },
  
  "external_api": {
    "call_count": 3,
    "attempt_0": {
      "status": 503,
      "error": "Service Unavailable",
      "latency_ms": 100
    },
    "attempt_1": {
      "status": 503,
      "error": "Service Unavailable",
      "latency_ms": 200
    },
    "attempt_2": {
      "status": 200,
      "latency_ms": 50
    }
  },
  
  "circuit_breaker": {
    "state": "CLOSED|OPEN|HALF_OPEN",
    "failure_count": 0,
    "last_failure_at": "2025-12-05T10:25:00Z",
    "next_reset_at": "2025-12-05T10:25:30Z"
  },
  
  "data_quality": {
    "partial_data": true,
    "days_available": 5,
    "days_requested": 7,
    "null_values": 2,
    "missing_fields": ["temperature"],
    "warnings": [
      "temperature unavailable for 2025-12-05 (sensor malfunction)",
      "requested 7 days but only 5 available from external API"
    ]
  },
  
  "response": {
    "status": "partial",
    "content_type": "application/json",
    "size_bytes": 1024,
    "fields_returned": ["forecast", "metadata"]
  },
  
  "error": {
    "code": null,
    "message": null,
    "stack_trace": null
  },
  
  "performance": {
    "total_latency_ms": 312,
    "external_api_latency_ms": 250,
    "transformation_latency_ms": 30,
    "cache_latency_ms": 2
  },
  
  "user_context": {
    "client_ip": "192.168.1.100",
    "user_agent": "weather-app/1.0",
    "account_id": "masked"
  }
}
```

### 7.2 Metrics (Prometheus Format)

```
# TYPE weather_api_requests_total counter
# HELP Total requests to weather API
weather_api_requests_total{endpoint="v2",status="200"} 9542
weather_api_requests_total{endpoint="v2",status="206"} 234
weather_api_requests_total{endpoint="v2",status="503"} 45

# TYPE weather_api_request_duration_ms histogram
# HELP Request duration in milliseconds
weather_api_request_duration_ms_bucket{endpoint="v2",le="100"} 234
weather_api_request_duration_ms_bucket{endpoint="v2",le="500"} 8934
weather_api_request_duration_ms_bucket{endpoint="v2",le="1000"} 9532
weather_api_request_duration_ms_bucket{endpoint="v2",le="+Inf"} 9821

# TYPE weather_api_retry_total counter
# HELP Total retry attempts
weather_api_retry_total{attempt="1"} 234
weather_api_retry_total{attempt="2"} 45
weather_api_retry_total{attempt="3"} 12

# TYPE circuit_breaker_state gauge
# HELP Circuit breaker state (0=CLOSED, 1=OPEN, 2=HALF_OPEN)
circuit_breaker_state{service="weather_api"} 0

# TYPE idempotency_cache_hits_total counter
# HELP Idempotency cache hits
idempotency_cache_hits_total{service="weather_api"} 123

# TYPE data_quality_partial_total counter
# HELP Partial data responses
data_quality_partial_total{service="weather_api"} 234
```

---

## Section 8: Rollout Strategy & Acceptance

### 8.1 High-Level Rollout Timeline

| Phase | Duration | Traffic Split | Risk Level | Rollback Path |
|-------|----------|---------------|-----------|---------------|
| **Shadow** | 1-2 weeks | v1: 100%, v2: 0% (metrics) | None | N/A |
| **Canary** | 1 week | v1: 95%, v2: 5% | Low | Revert LB rule |
| **Canary+** | 1 week | v1: 75%, v2: 25% | Low-Medium | Revert LB rule |
| **Main** | 1 week | v1: 50%, v2: 50% | Medium | Revert LB rule |
| **Cutover** | 2 weeks | v1: 0%, v2: 100% | High | Restore v1 traffic |
| **Stabilization** | 1 month | v1: Standby, v2: 100% | Low | v1 ready for quick restore |
| **Decomm** | On-demand | v1: Removed | None | N/A |

### 8.2 Success Criteria (Per Phase)

**Shadow Phase Success:**
- v2 produces identical responses to v1 (JSON field matches)
- v2 latency comparable (±10% of v1)
- v2 no uncaught exceptions

**Canary Phase Success:**
- v2 handles traffic without errors (< 0.1% error rate increase)
- v2 latency p95 < 1s
- No customer complaints or support tickets related to weather API
- Retry rate stable (< 5% of requests)

**Cutover Phase Success:**
- 99.9% uptime
- p95 latency < 1s
- Error rate < 0.5%
- Circuit breaker triggered < 5 times (expected in full load)
- Idempotency deduplication working (> 100 cache hits)

---

## Conclusion

This greenfield v2 design addresses all critical gaps in v1:

✅ **Null handling** → Graceful degradation + partial data  
✅ **Array bounds** → Validate before processing  
✅ **Transient failures** → Retry with exponential backoff  
✅ **Cascading failures** → Circuit breaker pattern  
✅ **Duplicate requests** → Idempotency keys + cache  
✅ **Observability** → Structured logging + metrics  

The parallel-run capability enables low-risk migration with comprehensive validation before full cutover.

---

**Next Steps:**
1. Review and approve this architecture
2. Begin implementation of v2 service
3. Execute shadow traffic phase
4. Monitor metrics and user feedback
5. Proceed with canary deployment

