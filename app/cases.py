"""Human-owned case workflow with an append-only audit trail in SQLite."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from .util import log_event, now_iso

TRANSITIONS = {
    "assigned": {"acknowledged", "escalated", "assigned"},
    "acknowledged": {"in_progress", "escalated"},
    "in_progress": {"resolved", "escalated"},
    "escalated": {"assigned", "resolved"},
    "resolved": set(),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, dma_id TEXT NOT NULL, wo_id TEXT, owner TEXT NOT NULL,
  crew_id TEXT, status TEXT NOT NULL, next_step TEXT, snapshot TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL,
  action TEXT NOT NULL, from_status TEXT, to_status TEXT, details TEXT);
"""


class CaseError(ValueError):
    pass


class CaseStore:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _audit(db, case_id, actor, action, before, after, details):
        db.execute(
            "INSERT INTO audit (case_id, at, actor, action, from_status, to_status, details) VALUES (?,?,?,?,?,?,?)",
            (case_id, now_iso(), actor, action, before, after, json.dumps(details, ensure_ascii=False)),
        )

    @staticmethod
    def _as_dict(row) -> dict:
        case = dict(row)
        case["snapshot"] = json.loads(case["snapshot"] or "{}")
        return case

    def list(self) -> list[dict]:
        with self._db() as db:
            return [self._as_dict(r) for r in db.execute("SELECT * FROM cases ORDER BY id DESC")]

    def get(self, case_id: int) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        return self._as_dict(row) if row else None

    def open_for(self, dma_id: str) -> dict | None:
        return next((c for c in self.list() if c["dma_id"] == dma_id and c["status"] != "resolved"), None)

    def audit_for(self, case_id: int | None = None) -> list[dict]:
        query, args = "SELECT * FROM audit", ()
        if case_id is not None:
            query, args = query + " WHERE case_id=?", (case_id,)
        with self._db() as db:
            return [{**dict(r), "details": json.loads(r["details"] or "{}")} for r in db.execute(query + " ORDER BY id", args)]

    def create(self, dma_id, owner, actor, crew_id=None, wo_id=None, next_step="", snapshot=None) -> dict:
        with self.lock:
            if self.open_for(dma_id):
                raise CaseError(f"{dma_id} already has an open case")
            stamp = now_iso()
            with self._db() as db:
                cursor = db.execute(
                    "INSERT INTO cases (dma_id, wo_id, owner, crew_id, status, next_step, snapshot, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (dma_id, wo_id, owner, crew_id, "assigned", next_step,
                     json.dumps(snapshot or {}, ensure_ascii=False), stamp, stamp),
                )
                case_id = cursor.lastrowid
                self._audit(db, case_id, actor, "created_and_assigned", None, "assigned",
                            {"owner": owner, "crew_id": crew_id, "wo_id": wo_id, "evidence_snapshot": snapshot or {}})
        log_event("case_created", case_id=case_id, dma_id=dma_id)
        return self.get(case_id)

    def transition(self, case_id, to_status, actor, note="", owner=None, crew_id=None, next_step=None,
                   outcome=None) -> dict:
        with self.lock:
            case = self.get(case_id)
            if not case:
                raise CaseError("case not found")
            if to_status not in TRANSITIONS.get(case["status"], set()):
                raise CaseError(f"cannot move from {case['status']} to {to_status}")
            if outcome and to_status != "resolved":
                raise CaseError("an outcome can only be recorded when resolving")
            with self._db() as db:
                db.execute(
                    "UPDATE cases SET status=?, owner=?, crew_id=?, next_step=?, updated_at=? WHERE id=?",
                    (to_status, owner or case["owner"], crew_id or case["crew_id"],
                     case["next_step"] if next_step is None else next_step, now_iso(), case_id),
                )
                self._audit(db, case_id, actor, "status_change", case["status"], to_status,
                            {"note": note, "owner": owner or case["owner"],
                             **({"outcome": outcome} if outcome else {})})
        log_event("case_transition", case_id=case_id, from_status=case["status"], to_status=to_status)
        return self.get(case_id)

    def close_from_work_order(self, dma_id: str, update: dict, owner: str) -> dict:
        """Scenario E: keep the existing owner and record closure details in the audit."""
        case = self.open_for(dma_id) or self.create(dma_id, owner, "work_order_import", wo_id=update["wo_id"])
        with self.lock, self._db() as db:
            db.execute("UPDATE cases SET status='resolved', wo_id=?, next_step=?, updated_at=? WHERE id=?",
                       (update["wo_id"], "Verify metrics stay normal", now_iso(), case["id"]))
            self._audit(db, case["id"], "work_order_import", "work_order_closed", case["status"], "resolved",
                        {**update, "owner": case["owner"]})
        log_event("case_closed_by_work_order", case_id=case["id"], wo_id=update["wo_id"])
        return self.get(case["id"])

    def reset(self) -> None:
        with self.lock, self._db() as db:
            db.execute("DELETE FROM audit")
            db.execute("DELETE FROM cases")
            db.execute("DELETE FROM sqlite_sequence")
