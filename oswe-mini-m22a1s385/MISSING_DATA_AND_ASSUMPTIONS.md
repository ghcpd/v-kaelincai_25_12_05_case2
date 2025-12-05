# Missing Data & Assumptions

## Purpose
List required information we could not find and assumptions we will make to design the greenfield replacement.

## Missing data / artifacts to request
- Production logs (API server + worker) with timestamps and request IDs
- Error rates and alert thresholds for last 90 days
- Traffic patterns (qps, p50/p95 latencies) and peak-hour traffic
- Database schema & snapshots (current tables and sample rows) for last 7 days
- Downstream systems that consume this API and their contracts
- 3rd-party API SLA, error patterns, rate limits, and documentation
- Monitoring/metrics dashboards (Prometheus/Grafana) and their retention
- Deployment pipeline and rollout/rollback automation scripts
- Authentication/authorization requirements and security posture
- Compliance and data retention requirements (PII rules)

## Assumptions
1. The service is a public HTTP API used by internal apps and some 3rd-party clients.
2. There is no transactional distributed database; state changes are small and idempotent keys are available at client side.
3. No strict compliance requirements were found in the repo; treat user identifiers and location as PII and mask them in logs.
4. Traffic is moderate (<= 100 RPS) for baseline design but must be horizontally scalable.
5. Downstream services expect JSON payloads; schema versioning will be needed.
6. A migration window will be available to dual-run v1 and v2 during rollout.

## Checklist to collect before cutover
- [ ] Export recent production logs for 30 days
- [ ] Export DB snapshot and schema
- [ ] Provide examples of 3rd-party failure modes (timeouts, error rates)
- [ ] Provide client list and any SDKs in use
- [ ] Decide SLOs for latency, error rate, and availability
- [ ] Confirm authentication and audit requirements


