# Observability and resilience

## Observe

| Signal | Where |
|---|---|
| Health per component (API, database, ingest, each role) | `/health`, System Health page |
| Counters: requests, latency sum, 4xx/5xx, accepted/rejected rows, events, roles down | `/metrics` |
| Structured JSON logs: ingest, rejection, fusion, case, scenario, role failure | `docker compose logs`, `/api/events` |
| Container health check | `docker compose ps` |

## Saved evidence (`docs/evidence/`)

| File | Shows |
|---|---|
| `overview.png` | Dashboard |
| `scenario-b-report-flood.png` | De-duplication, verification first |
| `scenario-c-stale-feed.png` | Degraded mode and caveat |
| `scenario-e-case-audit.png` | Closure and audit |
| `resilience-fallback-ranker.png` | Fallback ranker |
| `system-health-rejections.png` | Rejected rows and events |
| `log-sample.txt`, `metrics-sample.txt` | Logs and counters |
| `health-ok.json`, `health-degraded.json` | Health output |

## Resilience demonstrations

| Condition | How to show | Behaviour |
|---|---|---|
| Stale or offline feed | Replay C | Last values and timestamps kept, confidence ≤ 50%, review required, banner |
| One role down | Intelligence → Simulate failure (hydraulic) | Remaining roles fused, gap shown, confidence reduced |
| Fusion / model service down | Intelligence → Simulate failure (fusion) | Fallback ranker by work-order priority, manual review, no crew suggestion |
| Invalid ingest | System Health → rejected rows | Rejected with reason and logged |
| Low confidence | Any flagged item | Review required, never auto-dispatch |

A real exception inside any role is caught the same way and logged as `role_failed`.

**Limit:** roles run inside one process, so the switch simulates a failure. A crash of the whole container is handled only by Docker's restart policy. There is no cached read-only mode for a database failure.

## Hosted demo on Render

`render.yaml` describes a free Docker web service with `/health` as the health check. The container listens on `PORT` when the platform sets it.

Limits of the free plan: it sleeps after 15 minutes without traffic and takes about a minute to wake; the filesystem is not persistent, so cases and audit history are lost on restart; 0.1 CPU and 512 MB, so the load-test figures in this repository do not apply to it.

The hosted copy has no login. Anyone with the address can reset the demo or switch roles off.
