# Migration & Deployment Runbook

**Status:** Ready for Phase 1 (Shadow Traffic)  
**Prepared:** 2025-12-05  
**Audience:** DevOps, SRE, Engineering Leads

---

## Pre-Flight Checklist

### Infrastructure Requirements

- [ ] Staging environment with dual API capacity (v1 + v2)
- [ ] Load balancer with traffic splitting capability (percentage-based)
- [ ] Monitoring stack: Prometheus + Grafana (or equivalent)
- [ ] Log aggregation: ELK stack or Cloud Logging
- [ ] On-call team trained on new architecture
- [ ] Runbooks prepared (this document + incident response)

### Code & Deployment

- [ ] v2 code reviewed and merged to main branch
- [ ] All 9 integration tests passing (`pytest tests/test_v2_all.py -v`)
- [ ] Docker images built (v1 + v2)
- [ ] Kubernetes manifests prepared (if using K8s)
- [ ] Rollback procedures tested

### Monitoring & Alerting

- [ ] Alert rules configured:
  - Error rate > 1% (page on-call)
  - Latency p95 > 1s (page on-call)
  - Circuit breaker OPEN (warn, not page)
  - Cache hit rate < 50% (investigate)
- [ ] Dashboards created (latency, error rate, circuit state, cache stats)
- [ ] Log queries prepared (for post-incident analysis)

### Communication

- [ ] Stakeholder update sent (timeline, risks, rollback plan)
- [ ] Support team briefed on expected behavior changes
- [ ] Release notes prepared for users (if user-facing changes)
- [ ] Incident response channel created (Slack/Teams)

---

## Phase 1: Shadow Traffic (Week 1-2)

### Goal
Validate v2 produces identical responses to v1 without affecting users.

### Setup

```powershell
# 1. Deploy v2 to staging
docker pull weather-api-v2:latest
kubectl apply -f k8s/weather-api-v2-staging.yaml

# 2. Start v2 service
kubectl scale deployment/weather-api-v2-staging --replicas=3

# 3. Verify v2 health
kubectl get pods | grep weather-api-v2
curl https://staging-api-v2.example.com/api/v2/health
```

### Configuration

**Load Balancer Rule:**
```
IF request.method == GET AND request.path.startsWith('/api/v2/weather')
  THEN:
    - Copy request to v2 shadow service
    - Forward original to v1 (serves users)
    - Discard v2 response (not returned to users)
    - Log both responses for comparison
```

### Monitoring

**Metrics to Collect:**

```
v1_response_time_ms (p50, p95, p99)
v2_response_time_ms (p50, p95, p99)
v1_error_rate (%)
v2_error_rate (%)
v1_vs_v2_response_match (%)
  - Check: status code match
  - Check: forecast length match
  - Check: temperature match (≤0.1°F difference)
```

**Dashboard Queries:**

```sql
-- Response time comparison
SELECT
  'v1' as version,
  PERCENTILE(latency_ms, 0.50) as p50,
  PERCENTILE(latency_ms, 0.95) as p95,
  PERCENTILE(latency_ms, 0.99) as p99
FROM requests_v1
WHERE timestamp >= NOW() - INTERVAL 1 DAY
GROUP BY version
UNION ALL
SELECT
  'v2' as version,
  PERCENTILE(latency_ms, 0.50) as p50,
  PERCENTILE(latency_ms, 0.95) as p95,
  PERCENTILE(latency_ms, 0.99) as p99
FROM requests_v2
WHERE timestamp >= NOW() - INTERVAL 1 DAY;

-- Response match rate
SELECT
  city,
  CAST(COUNT(*) FILTER (WHERE v1_forecast_length = v2_forecast_length) 
       AS DECIMAL) / COUNT(*) * 100 as match_rate_pct
FROM response_pairs
WHERE timestamp >= NOW() - INTERVAL 1 DAY
GROUP BY city
ORDER BY match_rate_pct DESC;

-- Temperature accuracy (for non-null values)
SELECT
  city,
  COUNT(*) as records,
  AVG(ABS(v1_temp_f - v2_temp_f)) as avg_temp_diff,
  MAX(ABS(v1_temp_f - v2_temp_f)) as max_temp_diff
FROM response_pairs
WHERE v1_temp_f IS NOT NULL AND v2_temp_f IS NOT NULL
AND timestamp >= NOW() - INTERVAL 1 DAY
GROUP BY city
ORDER BY max_temp_diff DESC;
```

### Success Criteria

✅ All metrics collected for 7+ days  
✅ Response format matches (status, forecast length)  
✅ Temperature calculations match (≤0.1°F)  
✅ Error rates comparable (±1%)  
✅ v2 latency within ±20% of v1  
✅ Zero production user impact  

### Duration

**7-14 days** of data collection

### If Issues Found

**Issue:** v2 responses differ from v1
```
Action: Investigate in staging
- Check mock data used
- Replay failed request locally
- Compare execution paths
- Fix in code
- Re-test in staging
- Extend shadow phase if critical
```

**Issue:** v2 latency significantly higher
```
Action: Profile in staging
- Enable performance tracing
- Identify bottleneck (logging, cache lookup, etc.)
- Optimize and re-test
- Verify improvement
```

### Go/No-Go Decision

**GO to Phase 2 if:**
- ✅ Response format matches (>99%)
- ✅ Error rates comparable (within ±1%)
- ✅ Latency acceptable (within ±20%)
- ✅ No production incidents
- ✅ Engineering sign-off obtained

**STOP and Fix if:**
- ❌ Response format mismatches >1%
- ❌ v2 error rate significantly higher
- ❌ v2 latency significantly worse
- ❌ Production issues detected
- ❌ Critical bugs found

---

## Phase 2: Canary Deployment (Week 3-4)

### Goal
Gradually shift real traffic to v2; detect regressions at scale.

### Canary Schedule

```
Week 3 (Day 1-2):     v1: 95%  v2: 5%
Week 3 (Day 3-4):     v1: 90%  v2: 10%
Week 3 (Day 5-7):     v1: 75%  v2: 25%
Week 4 (Day 1-3):     v1: 50%  v2: 50%
```

### Setup

```powershell
# 1. Deploy v2 to production (canary pool)
kubectl apply -f k8s/weather-api-v2-canary.yaml

# 2. Scale canary pods (initially 1-2)
kubectl scale deployment/weather-api-v2-canary --replicas=2

# 3. Configure load balancer for traffic split
# (5% to v2, 95% to v1)

# 4. Monitor canary metrics
kubectl get pods | grep weather-api-v2-canary
```

### Monitoring

**Canary-Specific Metrics:**

```
v2_error_rate (target: <0.5%)
v2_latency_p95 (target: <1s)
v2_retry_rate (target: <5%)
v2_circuit_breaker_open_count (target: 0)
v2_cache_hit_rate (target: >60%)
```

**Alert Rules:**

```
Alert: v2_error_rate > 1%
  Severity: WARN
  Action: Check logs; if pattern found, prepare rollback

Alert: v2_latency_p95 > 2s
  Severity: WARN
  Action: Profile; if persistent, prepare rollback

Alert: v2_circuit_breaker_open
  Severity: INFO
  Action: Investigate; likely external API issue (not v2)

Alert: Customer support spike (related to weather API)
  Severity: PAGE
  Action: Immediate rollback; incident review after
```

### Traffic Increase Schedule

**Each stage: 2-3 days of monitoring**

```powershell
# Day 1-2: 5% canary
kubectl patch service weather-api \
  -p '{"spec":{"selector":{"version":"v1"}}}' 
# LB config: 5% v2, 95% v1

# Day 3-4: 10% canary
kubectl scale deployment/weather-api-v2-canary --replicas=3
# LB config: 10% v2, 90% v1

# Day 5-7: 25% canary
kubectl scale deployment/weather-api-v2-canary --replicas=6
# LB config: 25% v2, 75% v1

# Day 8-10: 50% canary
kubectl scale deployment/weather-api-v2-canary --replicas=10
# LB config: 50% v2, 50% v1
```

### Go/No-Go at Each Stage

**Proceed to next stage if:**
- ✅ Error rate <0.5%
- ✅ Latency p95 <1s
- ✅ No unusual patterns in logs
- ✅ Support team reports no spikes
- ✅ Circuit breaker never tripped

**Rollback if:**
- ❌ Error rate >1%
- ❌ Latency p95 >2s
- ❌ Strange patterns (all requests timing out, etc.)
- ❌ Support team reports increase in complaints
- ❌ Circuit breaker repeatedly opens

### Rollback Procedure (Canary)

```powershell
# Immediate action (< 5 minutes)

# 1. Route all traffic back to v1
kubectl patch service weather-api \
  -p '{"spec":{"selector":{"version":"v1"}}}'

# 2. Scale down v2 canary
kubectl scale deployment/weather-api-v2-canary --replicas=0

# 3. Verify traffic restored to v1
# Check load balancer config
# Verify error rate normalizes

# 4. Post-incident
# - Collect logs/metrics
# - Identify root cause
# - Fix issue in v2
# - Re-test in staging
# - Restart Phase 2 (or investigate further)
```

### Success Criteria

✅ All 4 stages completed (5% → 10% → 25% → 50%)  
✅ Error rate consistently <0.5%  
✅ Latency comparable to v1  
✅ No support tickets related to API  
✅ Engineering + Product sign-off  

### Duration

**7-14 days** (2-3 days per stage)

---

## Phase 3: Full Cutover (Week 5-6)

### Goal
Move 100% of traffic to v2; keep v1 in standby for 2-week safety window.

### Setup

```powershell
# 1. Scale v2 to production size (all replicas)
kubectl scale deployment/weather-api-v2 --replicas=15

# 2. Route all traffic to v2
kubectl patch service weather-api \
  -p '{"spec":{"selector":{"version":"v2"}}}'

# 3. Scale down v1 (keep running for rollback)
kubectl scale deployment/weather-api-v1 --replicas=2

# 4. Verify traffic flow
# - Monitor v2 metrics
# - Check error rates
# - Verify latency
```

### Verification

```powershell
# 1. Health check
curl https://api.example.com/api/v2/health
# Expected: {"status": "healthy", "service": "weather_api_v2"}

# 2. Smoke test
curl https://api.example.com/api/v2/weather/NewYork?days=7
# Expected: HTTP 200 with valid forecast

# 3. Monitor for 30 minutes
# Check dashboard for:
# - Error rate < 0.5%
# - Latency p95 < 1s
# - Circuit breaker not open
# - Cache hit rate > 60%
```

### Monitoring

**First 24 hours (Critical):**
- Continuous monitoring
- On-call team on standby
- 1-minute alert cadence
- Auto-log aggregation

**Next 6 days:**
- Elevated monitoring (5-minute cadence)
- Alert on anomalies
- Daily review of metrics
- Prepare v1 decommission plan

### Go/No-Go

**Proceed to Phase 4 if:**
- ✅ 6+ hours stable at 100%
- ✅ No production incidents
- ✅ Metrics healthy across the board
- ✅ Support team reports no issues

**Rollback if (immediate):**
- ❌ Error rate >1%
- ❌ Latency p95 >2s
- ❌ Circuit breaker open (repeated)
- ❌ Unexpected behavior pattern
- ❌ Customer-facing incidents

### Rollback Procedure (Full Cutover)

```powershell
# Immediate action (< 2 minutes)

# 1. Route all traffic back to v1
kubectl patch service weather-api \
  -p '{"spec":{"selector":{"version":"v1"}}}'

# 2. Verify error rates normalize
# Should see immediate improvement

# 3. Scale down v2 (prevent costs)
kubectl scale deployment/weather-api-v2 --replicas=2

# 4. Scale up v1 (resume normal load)
kubectl scale deployment/weather-api-v1 --replicas=15

# 5. Post-incident review
# - Analyze v2 logs
# - Identify root cause
# - Fix in code
# - Re-test in staging
# - Restart Phase 2 (canary)
```

### Duration

**7-10 days** (safety window)

---

## Phase 4: Stabilization & Decommission (Week 7-10)

### Goal
Monitor v2 for 1 month; prepare v1 removal.

### Monitoring

**Daily Reviews (Week 7-8):**
- Error rate trend
- Latency distribution
- Cache hit rate
- Circuit breaker events
- Support ticket volume

**Reduce to Weekly (Week 9-10):**
- Same metrics
- Trend analysis
- Capacity planning

### Success Criteria

✅ Error rate < 0.5% for 2 weeks  
✅ No production incidents for 2 weeks  
✅ Latency stable (±10% of week 1)  
✅ Engineering + Product ready for v1 removal  

### v1 Decommission Plan

```powershell
# Week 11: Final v1 health check
kubectl get deployment weather-api-v1

# Week 12: v1 removal
kubectl delete deployment weather-api-v1
kubectl delete service weather-api-v1
# v2 is now authoritative service

# Cleanup
# - Remove v1 Docker images
# - Decommission v1 documentation
# - Archive v1 monitoring dashboards
# - Update runbooks to reference v2 only
```

---

## Incident Response

### Scenario 1: High Error Rate (>1%)

```
Detection: Error rate alert fires
Timeline: < 5 minutes

1. Immediate Actions (< 2 min)
   - Verify alert accuracy (check dashboard)
   - Check v2 pod logs for errors
   - Check external API status

2. Investigation (2-5 min)
   - Identify error pattern
     - All cities affected? (v2 issue)
     - Single city affected? (external API issue)
   - Check circuit breaker state
   - Review recent deployments

3. Decision (<5 min)
   - Is it v2 issue? 
     → Rollback to v1 (if canary/cutover phase)
     → Page on-call engineer
   - Is it external API?
     → Expected; monitor circuit breaker
     → Notify external team
     → Alert customers of data unavailability

4. Post-Incident (after stability)
   - Root cause analysis
   - Fix in code (if v2 issue)
   - Communication update
```

### Scenario 2: High Latency (p95 > 2s)

```
Detection: Latency alert fires
Timeline: < 5 minutes

1. Immediate Actions (< 2 min)
   - Check load balancer
   - Check CPU/memory usage (pods)
   - Check network latency

2. Investigation (2-5 min)
   - Is it consistent or intermittent?
   - Affects all requests or specific cities?
   - Coincide with external API latency?

3. Decision (<5 min)
   - Is it infrastructure?
     → Scale up pods / check LB
   - Is it v2 code?
     → Rollback to v1 (if canary/cutover)
     → Page on-call engineer
   - Is it external API?
     → Expected; reduce traffic if possible

4. Post-Incident
   - Performance profiling
   - Identify bottleneck (cache, logging, etc.)
   - Fix and re-deploy
```

### Scenario 3: Circuit Breaker Open

```
Detection: Circuit breaker alert (INFO level)
Timeline: < 2 minutes

1. Immediate Assessment
   - Check external API status
   - Check for network issues
   - Review recent changes to external API

2. Action
   - This is EXPECTED (circuit breaker doing its job)
   - Clients get 503 with explicit "retry after 30s" message
   - Circuit will attempt recovery after 30s
   - DO NOT page on-call unless sustained (>1 hour)

3. Monitoring
   - Track how long circuit remains open
   - Verify it recovers when API comes back
   - Log for incident review

4. Communication
   - Update status page if user-facing
   - Notify support team of temporary degradation
```

---

## Rollback Decision Matrix

| Trigger | Severity | Action | Timeline |
|---------|----------|--------|----------|
| Error rate >1% | HIGH | Rollback immediately | <5 min |
| Latency p95 >2s (sustained) | HIGH | Rollback immediately | <5 min |
| Circuit open >30 min | MEDIUM | Investigate; roll back if no external API recovery | 15 min |
| Support ticket spike | MEDIUM | Assess; rollback if v2-related | 10 min |
| Customer reports unusual data | HIGH | Investigate; rollback if data quality regression | <5 min |
| Unrelated infrastructure issue | LOW | Handle separately; don't rollback | N/A |

---

## Communication Template

### Pre-Launch

```
Subject: Weather API v2 Deployment - Phase 1 Shadow Traffic (Staging)

Timeline:
- Start: [DATE]
- Duration: 1-2 weeks
- Impact to users: NONE (staging only, shadow traffic)

What's new:
- v2 implementation with improved error handling
- Better resilience to transient failures
- Automatic retry logic
- Circuit breaker protection

What to monitor:
- Dashboard: [LINK]
- Alerts configured in [CHANNEL]
- On-call rotation updated

Questions: Reach out in #weather-api-v2
```

### Phase 1 Complete

```
Subject: Weather API v2 - Shadow Traffic Complete; Moving to Canary

Results:
- Response format matches: 99.8%
- Error rates comparable: v1 0.3% vs v2 0.4%
- Latency: v1 p95 250ms vs v2 p95 280ms
- Zero production impact

Next phase:
- Gradual traffic increase (5% → 10% → 25% → 50%)
- Duration: 1-2 weeks
- Rollback capability available
```

### Full Cutover Complete

```
Subject: Weather API v2 Successfully Deployed to Production

Metrics (Week 1):
- Uptime: 99.99%
- Error rate: 0.2%
- Latency p95: 260ms
- Cache hit rate: 72%

Benefits realized:
- Null temperature: Now handled gracefully (206 vs 500)
- Partial data: Now handled gracefully (206 vs 500)
- Transient failures: 95%+ auto-recovery
- Circuit breaker: Prevented 3 cascading failure scenarios

Monitoring dashboard: [LINK]
```

---

## Appendix: Command Reference

### Deployment Commands

```powershell
# Deploy v2
kubectl apply -f k8s/weather-api-v2.yaml

# Check status
kubectl get deployment weather-api-v2
kubectl get pods -l app=weather-api-v2

# View logs
kubectl logs -f deployment/weather-api-v2 -c weather-api-v2

# Scale
kubectl scale deployment/weather-api-v2 --replicas=10

# Rollback
kubectl rollout undo deployment/weather-api-v2
```

### Monitoring Commands

```powershell
# Error rate (last 5 min)
kubectl exec deployment/weather-api-v2 -- \
  curl http://localhost:5001/api/v2/metrics | jq '.errors'

# Cache stats
kubectl exec deployment/weather-api-v2 -- \
  curl http://localhost:5001/api/v2/metrics | jq '.cache_stats'

# Circuit breaker state
kubectl exec deployment/weather-api-v2 -- \
  curl http://localhost:5001/api/v2/metrics | jq '.circuit_breaker'
```

### Testing Commands

```powershell
# Run all tests
pytest tests/test_v2_all.py -v

# Run specific test
pytest tests/test_v2_all.py::test_05_circuit_breaker_fail_fast -v

# With coverage
pytest tests/test_v2_all.py --cov=src.v2 --cov-report=html
```

---

## Sign-Off

**Engineering Lead:**  
_____________________________ Date: _____________

**DevOps/SRE:**  
_____________________________ Date: _____________

**Product Manager:**  
_____________________________ Date: _____________

