# Architecture

## The operational problem

A utility loses water before it is billed. Crews are limited, and signals overlap, arrive late or disagree. The control room needs a ranked list it can question, and a system that says when it does not know.

## Flow: ingest → roles → fusion → app → monitoring

```mermaid
flowchart TD
  subgraph Ingest
    A[CSV / JSON: metrics, reports, work orders, pressure, sites, crews, gazetteer] --> V[Schema validation]
    V -->|bad row| X[Reject + log reason]
    H[28-day generated baseline, labelled] --> S
    V --> S[(Operational state)]
  end
  subgraph Roles
    S --> R1[R1 Temporal / NRW anomaly]
    S --> R2[R2 Hydraulic stress]
    S --> R3[R3 Citizen reports NLP]
    S --> R4[R4 Impact ranker]
  end
  R1 & R2 & R3 & R4 --> F[Fusion policy: conflict, confidence, review_required]
  F -->|fusion down| FB[Fallback ranker: manual review]
  F & FB --> Q[Ranked queue + crew suggestions]
  Q --> API[FastAPI]
  API --> UI[Operator dashboard]
  UI --> C[Case workflow] --> DB[(SQLite: cases, audit)]
  API --> M[/health, /metrics, JSON logs/]
```

## Components

| Component | Responsibility |
|---|---|
| `ingest.py` | Parse, validate, reject with reasons. `ground_truth_tag` is not part of the model, so it cannot reach a role |
| `history.py` | Deterministic generated baseline, marked `source=generated` |
| `platform_state.py` | Holds the picture, replays scenarios, runs roles in isolation, publishes the queue |
| `fusion.py` | Policy, ranking, crew limits, fallback |
| `explain.py` | Template explanations and Bangla alert from stored numbers |
| `cases.py` | Status rules and append-only audit |
| `main.py` | API, observability, static UI |

## Design choices and trade-offs

| Choice | Why | Cost |
|---|---|---|
| One service (modular monolith) | Simple to run and observe | Roles cannot scale or fail as separate processes |
| Operational data in memory, cases in SQLite | Fast queue, repeatable replays | After a restart, data is reloaded from the Data_Pack and applied scenarios are lost; cases and audit remain |
| Queue computed on data change | Reads are cheap | Not designed for high-rate streaming |
| Replay clock (`as_of`) | Staleness is measured against the scenario time, not the wall clock | Must be explained to operators |
| Statistics and rules for detection | Little data; every step is explainable | Thresholds are hand-set |

## Fusion formulas

- `risk = 0.40·temporal + 0.35·hydraulic + 0.25·reports`, renormalised over available roles
- `priority = 0.75·risk + 0.15·impact + 0.10·SLA urgency`
- Confidence starts at 0.90 and is multiplied down:

| Condition | Factor |
|---|---|
| A signal role unavailable | ×0.70 each |
| Latest metrics older than 36 h | ×0.60, capped at 0.50 |
| Latest observed metrics flagged stale, estimated or interpolated | ×0.70, capped at 0.50 |
| Pressure feed stale or offline | ×0.55, capped at 0.50 |
| No pressure sensor in the area | ×0.75 |
| Reports high but metrics flat | ×0.65 |
| Metric rise with no reports | ×0.85 |
| Billing artifact | ×0.60 |
| Demand surge overlapping a loss signal | ×0.90 |
| Fewer than 3 observed rows | ×0.80 |

`review_required` is set when confidence is below 0.60, a feed or metric reading is stale or late, reports conflict with metrics, there is a billing artifact, or a role is missing.

## Crew limits

Suggestions go in priority order to crews of the matching type that are on shift and not busy, up to `max_jobs_per_shift`. Others show "waiting" with the reason. `auto_dispatch` is always false.
