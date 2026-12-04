# Requirement checklist

Mapped to the problem statement (sections 6, 11, 13 and 14).

| Requirement | Status | Evidence |
|---|---|---|
| 2 or more source types ingested | Done | Metrics, reports, work orders, pressure, sites, crews |
| 2 or more risk patterns with evidence | Done | Night-flow and loss rise, report cluster, pressure stress, billing artifact, demand surge |
| 3 or more intelligence roles | Done (4) | `app/roles/`, AI model card |
| Fusion with conflict handling and confidence | Done | `app/fusion.py`, Scenario B and C |
| Ranked queue with visible factors | Done | Priority Queue page |
| Lower confidence on missing, late or conflicting data | Done | Scenario C |
| Case workflow with owner, status, audit | Done | Cases page, `app/cases.py` |
| Operator application | Done | `app/static/` |
| Map and Bangla alert (recommended) | Done | Network Map, area panel |
| Reproducible deploy | Done | `docker compose up --build`; clean copy built with no cache on the development laptop |
| Health, logs, metrics | Done | `docs/evidence/` |
| Resilience demonstration | Done | Role or fusion failure, stale feed, invalid ingest |
| Load test with latency and errors | Done | `docs/LOAD_TEST.md` |
| No hard-coded secrets, input validation, log redaction | Done | `app/ingest.py`, `app/schemas.py`, `app/util.py` |
| Extended history, labelled, with data note | Done | `app/history.py`, `docs/DATA_NOTE.md` |
| Architecture diagram | Done | `docs/ARCHITECTURE.md` |
| Responsible-design note | Done | `docs/RESPONSIBLE_DESIGN.md` |
| Automated tests, policy version, audit export (recommended) | Done | `tests/`, API |
| CI (recommended) | Written, not yet run | `.github/workflows/ci.yml`; runs after the first push |
| Prometheus / Grafana (recommended) | Partial | Plain-text `/metrics`; no dashboard |
| Build on a second machine | Not done | Needs another computer |
| Login and access control | Not built | Not required; listed as a limitation |
