# AquaPulse: Water Loss & Leak Prioritization Command Platform

NSUCEC NeuraHack 2026 Final. Decision support for a water utility control room: which area to investigate first, why, how sure we are, and what a person should do next.

All data is synthetic. The platform never dispatches crews, changes billing, controls valves or judges theft.

## Run it

**Prerequisite:** Docker with Compose.

```bash
docker compose up --build
```

Open http://localhost:8000. Use `AQUA_PORT=8080 docker compose up` if port 8000 is taken.

Without Docker (Python 3.11 or newer):

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

### Confirm health

```bash
curl http://localhost:8000/health     # components and status
curl http://localhost:8000/metrics    # counters
docker compose logs -f                # structured JSON logs
```

No API keys or secrets are required. The map background comes from OpenStreetMap and needs internet; everything else works offline.

## Load the Data_Pack

`Data_Pack/samples` is loaded automatically at start-up, including `invalid_ingest.csv`, whose six rows are rejected and logged.

| Scenario | UI: Scenario Replay | API |
|---|---|---|
| A billing spike | Replay A | `curl -X POST localhost:8000/api/scenarios/a` |
| B report flood | Replay B | `curl -X POST localhost:8000/api/scenarios/b` |
| C stale pressure | Replay C | `curl -X POST localhost:8000/api/scenarios/c` |
| D combined stress | Replay D | `curl -X POST localhost:8000/api/scenarios/d` |
| E case closure | Replay E | `curl -X POST localhost:8000/api/scenarios/e` |
| Back to baseline | Reset demo | `curl -X POST localhost:8000/api/reset` |

Your own CSV: `curl --data-binary @file.csv localhost:8000/api/ingest/metrics` (or `/reports`), or System Health → Upload CSV.

To load a different pack, set `AQUA_DATA_DIR`.

## What is inside

| Requirement | Where |
|---|---|
| Intelligence roles (4) | `app/roles/` temporal, hydraulic, reports, impact |
| Fusion, confidence, ranking, crew limits, fallback | `app/fusion.py` |
| Ingest and validation | `app/ingest.py` |
| Case workflow and audit | `app/cases.py` (SQLite) |
| Operator dashboard | `app/static/` |
| Trained classifier and evaluation | `app/roles/classifier.py`, `ml/` |

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python ml/evaluate.py
python scripts/load_test.py --url http://localhost:8000
```

## Documents

- [Architecture](docs/ARCHITECTURE.md)
- [AI model card: methods, training, accuracy](docs/AI_MODEL_CARD.md)
- [Data note](docs/DATA_NOTE.md)
- [Responsible design](docs/RESPONSIBLE_DESIGN.md)
- [API reference](docs/API.md)
- [Observability and resilience](docs/OPERATIONS.md)
- [Load test](docs/LOAD_TEST.md)
- [Demo script](docs/DEMO_SCRIPT.md)
- [Requirement checklist with evidence](docs/REQUIREMENTS_CHECKLIST.md)

Third party: Leaflet 1.9.4 (BSD-2-Clause, in `app/static/vendor/leaflet`), Inter font (OFL-1.1, in `app/static/vendor/inter`), map tiles © OpenStreetMap contributors.
