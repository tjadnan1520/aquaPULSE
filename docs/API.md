# API reference

Interactive schema: `http://localhost:8000/docs`. Every queue response carries `policy_version`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Component status (`ok` / `degraded`) |
| GET | `/metrics` | Counters in plain text |
| GET | `/api/state` | Replay clock, feeds, crews, counts |
| GET | `/api/queue` | Ranked queue with roles, confidence, evidence |
| GET | `/api/dmas/{id}` | Evidence, 21-day series, reports, work orders, open case |
| GET | `/api/map` | Boundaries, sites, area scores |
| GET | `/api/reports/unmapped` | Reports needing a location check |
| GET | `/api/cases` | All cases |
| POST | `/api/cases` | `{dma_id, owner, actor, crew_id?, next_step?}` |
| POST | `/api/cases/{id}/transition` | `{to_status, actor, note?, owner?, next_step?, outcome?}`; `outcome` (`loss_verified`, `false_positive`, `inconclusive`) only when resolving |
| GET | `/api/cases/{id}/audit` | Case history |
| GET | `/api/audit/export` | Full audit as JSON |
| GET | `/api/scenarios` | Scenario list |
| POST | `/api/scenarios/{a-e}` | Replay |
| POST | `/api/reset` | Baseline; clears cases |
| POST | `/api/ingest/metrics`, `/api/ingest/reports` | CSV body |
| GET | `/api/ingest/rejections` | Rejected rows with reasons |
| POST | `/api/admin/roles/{name}` | `{enabled}`: simulate failure of a role or `fusion` |
| GET | `/api/events` | Recent log events |
| GET | `/api/evaluation` | Measured model and load results |

## Case states

`assigned → acknowledged → in_progress → resolved`. Any open state can go to `escalated`; `escalated → assigned` or `resolved`. Invalid moves return 409. One open case per DMA.

Extension to the supplied schemas: work orders and metrics are as given; added fields are `source` (observed/generated), `flags_applied_at`, and the case and audit tables.
