"""FastAPI application: operator API, observability and the static dashboard."""

import csv
import json
import time
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import POLICY_VERSION, __version__
from .cases import CaseError, CaseStore
from .config import DB_PATH, ML_DIR, ROOT, STATIC_DIR
from .ingest import read_csv_text
from .platform_state import SCENARIOS, Platform
from .util import COUNTERS, EVENTS, count, log_event

MAX_BODY = 1_000_000
state: dict = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    cases = CaseStore(DB_PATH)
    state["cases"] = cases
    state["platform"] = Platform(cases)
    state["started"] = time.time()
    yield


app = FastAPI(title="AquaPulse Water Loss Command Platform", version=__version__, lifespan=lifespan)


def platform() -> Platform:
    return state["platform"]


def cases() -> CaseStore:
    return state["cases"]


@app.middleware("http")
async def observe(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = (time.perf_counter() - started) * 1000
    if request.url.path.startswith("/api"):
        count("http_requests")
        count("http_latency_ms_sum", round(elapsed))
        if response.status_code >= 500:
            count("http_errors_5xx")
        elif response.status_code >= 400:
            count("http_errors_4xx")
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path == "/" or request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache"
    return response


class NewCase(BaseModel):
    dma_id: str
    owner: str = Field(min_length=2, max_length=80)
    actor: str = Field(default="control_room", max_length=80)
    crew_id: Optional[str] = Field(default=None, max_length=40)
    next_step: str = Field(default="", max_length=300)


class Transition(BaseModel):
    to_status: Literal["assigned", "acknowledged", "in_progress", "resolved", "escalated"]
    actor: str = Field(min_length=2, max_length=80)
    note: str = Field(default="", max_length=500)
    owner: Optional[str] = Field(default=None, max_length=80)
    next_step: Optional[str] = Field(default=None, max_length=300)
    outcome: Optional[Literal["loss_verified", "false_positive", "inconclusive"]] = None


class RoleSwitch(BaseModel):
    enabled: bool


@app.get("/health")
def health():
    ready = "platform" in state
    current = platform().status() if ready else {}
    return {
        "status": "degraded" if current.get("degraded") else "ok" if ready else "starting",
        "version": __version__, "policy_version": POLICY_VERSION,
        "uptime_s": round(time.time() - state.get("started", time.time())),
        "components": {
            "api": "ok", "database": "ok" if DB_PATH.exists() else "missing",
            "ingest": current.get("global_ingest_status", "unknown"),
            "roles": {r: ("down" if r in current.get("disabled_roles", []) else "ok")
                      for r in ("temporal", "hydraulic", "reports", "impact", "fusion")},
        },
    }


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    lines = [f"aquapulse_{name} {value}" for name, value in sorted(COUNTERS.items())]
    current = platform()
    lines.append(f"aquapulse_review_required_items {sum(i['review_required'] for i in current.queue)}")
    lines.append(f"aquapulse_roles_down {len(current.disabled)}")
    return "\n".join(lines) + "\n"


@app.get("/api/state")
def get_state():
    return platform().status()


@app.get("/api/queue")
async def get_queue():
    return Response(platform().queue_json, media_type="application/json")


@app.get("/api/dmas/{dma_id}")
def get_dma(dma_id: str):
    current = platform()
    with current.lock:
        return _dma_view(current, dma_id)


def _dma_view(current: Platform, dma_id: str) -> dict:
    item = current.item(dma_id)
    if not item:
        raise HTTPException(404, "unknown DMA")
    return {
        "item": item,
        "dma": current.dmas[dma_id],
        "series": current.metrics[dma_id][-21:],
        "reports": [r for r in current.prepared_reports if r["dma_id"] == dma_id],
        "work_orders": [o for o in current.orders.values() if o["dma_id"] == dma_id],
        "case": cases().open_for(dma_id),
    }


@app.get("/api/reports/unmapped")
def unmapped_reports():
    return [r for r in platform().prepared_reports if not r["dma_id"]]


@app.get("/api/map")
def get_map():
    current = platform()
    return {"boundaries": current.boundaries, "sites": current.sites, "dmas": [
        {**current.dmas[i["dma_id"]], **{k: i[k] for k in ("rank", "priority", "risk", "confidence", "review_required",
                                                           "recommended_action", "feed_status")}}
        for i in current.queue]}


@app.get("/api/cases")
def list_cases():
    return cases().list()


@app.post("/api/cases", status_code=201)
def create_case(body: NewCase):
    current = platform()
    item = current.item(body.dma_id)
    if not item:
        raise HTTPException(404, "unknown DMA")
    if body.crew_id and body.crew_id not in {c["crew_id"] for c in current.crews}:
        raise HTTPException(422, "unknown crew")
    snapshot = {k: item[k] for k in ("rank", "priority", "risk", "confidence", "review_required",
                                     "recommended_action", "as_of", "evidence_lines")}
    try:
        return cases().create(body.dma_id, body.owner, body.actor, body.crew_id,
                              (item["wo_ids"] or [None])[0], body.next_step or item["action_text"], snapshot)
    except CaseError as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/cases/{case_id}/transition")
def move_case(case_id: int, body: Transition):
    if not cases().get(case_id):
        raise HTTPException(404, "case not found")
    try:
        return cases().transition(case_id, body.to_status, body.actor, body.note, body.owner, None, body.next_step, body.outcome)
    except CaseError as error:
        raise HTTPException(409, str(error)) from error


@app.get("/api/cases/{case_id}/audit")
def case_audit(case_id: int):
    return cases().audit_for(case_id)


@app.get("/api/audit/export")
def export_audit():
    return cases().audit_for()


@app.get("/api/scenarios")
def list_scenarios():
    applied = platform().scenarios
    return [{"id": k, "title": v, "applied": k in applied} for k, v in SCENARIOS.items()]


@app.post("/api/scenarios/{key}")
def replay(key: str):
    try:
        return platform().run_scenario(key.lower())
    except KeyError as error:
        raise HTTPException(404, "unknown scenario") from error
    except ValueError as error:
        raise HTTPException(422, "scenario file failed validation; see rejected rows") from error


@app.post("/api/reset")
def reset():
    platform().reset()
    return {"status": "reset"}


async def _csv_body(request: Request) -> list[dict]:
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(413, "file too large")
    try:
        rows = read_csv_text(body.decode("utf-8"))
    except csv.Error as error:
        log_event("ingest_rejected", level="warning", source="api", reason="malformed CSV")
        raise HTTPException(422, "malformed CSV") from error
    except UnicodeDecodeError as error:
        log_event("ingest_rejected", level="warning", source="api", reason="not UTF-8")
        raise HTTPException(422, "body must be UTF-8 CSV") from error
    if not rows:
        raise HTTPException(422, "no CSV rows")
    return rows


@app.post("/api/ingest/metrics")
async def ingest_metrics(request: Request):
    return platform().add_metrics(await _csv_body(request), "api_metrics")


@app.post("/api/ingest/reports")
async def ingest_reports(request: Request):
    return platform().add_reports(await _csv_body(request), "api_reports")


@app.get("/api/ingest/rejections")
def rejections():
    return platform().rejections


@app.post("/api/admin/roles/{name}")
def switch_role(name: str, body: RoleSwitch):
    """Resilience demo control: simulate a role or the fusion service being unavailable."""
    try:
        platform().set_role(name, body.enabled)
    except KeyError as error:
        raise HTTPException(404, "unknown role") from error
    return {"disabled_roles": sorted(platform().disabled)}


@app.get("/api/events")
def events(limit: int = 100):
    return list(EVENTS)[-max(1, min(limit, 500)):][::-1]


def _optional_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@app.get("/api/evaluation")
def evaluation():
    """Measured results written by ml/evaluate.py and scripts/load_test.py."""
    return {"model": _optional_json(ML_DIR / "evaluation.json"),
            "load_test": _optional_json(ROOT / "docs" / "load_test_results.json")}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")
