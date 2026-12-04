"""In-memory operational picture: data, scenarios, role switches and the computed queue."""

import copy
import json
import threading
from datetime import timedelta

from . import POLICY_VERSION, fusion
from .config import BASE_AS_OF, DATA_DIR
from .explain import bangla_alert, evidence_lines
from . import schemas
from .history import generate_history
from .ingest import MetricRow, ReportRow, read_csv, read_json, validate_rows
from .roles import hydraulic, impact, reports, temporal
from .util import count, iso, log_event, parse_ts

ROLE_NAMES = ("temporal", "hydraulic", "reports", "impact", "fusion")
SCENARIOS = {"a": "Billing-cycle spike", "b": "Report flood, stable metrics", "c": "Stale pressure feed",
             "d": "Heat demand and real leak", "e": "Work order closed"}


class Platform:
    def __init__(self, cases):
        self.cases = cases
        self.lock = threading.RLock()
        self.reset(clear_cases=False)

    # ---------- loading ----------
    def reset(self, clear_cases: bool = True) -> None:
        with self.lock:
            samples = DATA_DIR / "samples"
            self.rejections: list = []
            self.dmas = {}
            self.dmas = {r["dma_id"]: r for r in self._ingest_rows(
                read_csv(samples / "dma_master.csv"), schemas.DmaRow, "dma_master.csv", check_dma=False)}
            observed = self._ingest_rows(read_csv(samples / "dma_metrics.csv"), MetricRow, "dma_metrics.csv")
            for row in observed:
                row["source"] = "observed"
            self.metrics: dict = {dma: [] for dma in self.dmas}
            for row in generate_history(observed) + observed:
                self.metrics[row["dma_id"]].append(row)
            for rows in self.metrics.values():
                rows.sort(key=lambda r: r["ts"])
            self.reports = self._ingest_rows(read_csv(samples / "citizen_reports.csv"), ReportRow, "citizen_reports.csv")
            def load(name, model, check_dma=True):
                return self._ingest_rows(read_csv(samples / name), model, name, check_dma)

            self.orders = {r["wo_id"]: r for r in load("work_orders.csv", schemas.WorkOrderRow)}
            self.events = load("pressure_events.csv", schemas.PressureEventRow)
            self.sites = load("critical_sites.csv", schemas.SiteRow)
            self.crews = load("crews.csv", schemas.CrewRow, check_dma=False)
            self.gazetteer = load("landmark_gazetteer.csv", schemas.LandmarkRow)
            self.boundaries = read_json(samples / "dma_boundaries.geojson")
            self.feeds = {e["dma_id"]: {"sensor_id": e["sensor_id"], "feed_status": "live",
                                        "last_live_at": BASE_AS_OF} for e in self.events}
            self.cleared: dict = {}
            self.as_of = parse_ts(BASE_AS_OF)
            self.scenarios: list = []
            self.global_ingest = "ok"
            self.disabled: set = set()
            # Always exercise the invalid-row file so rejection evidence is visible.
            self._ingest_rows(read_csv(samples / "invalid_ingest.csv"), MetricRow, "invalid_ingest.csv")
            if clear_cases:
                self.cases.reset()
            self._recompute()
            log_event("platform_loaded", dmas=len(self.dmas), as_of=iso(self.as_of))

    def _ingest_rows(self, rows, model, source, check_dma=True):
        accepted, rejected = validate_rows(rows, model, set(self.dmas) if check_dma else None, source)
        self.rejections.extend(rejected)
        count("ingest_accepted", len(accepted))
        count("ingest_rejected", len(rejected))
        return accepted

    def add_metrics(self, rows: list[dict], source: str) -> dict:
        with self.lock:
            before = len(self.rejections)
            accepted = self._ingest_rows(rows, MetricRow, source)
            for row in accepted:
                row["source"] = "observed"
                series = [r for r in self.metrics[row["dma_id"]] if r["ts"] != row["ts"]]
                self.metrics[row["dma_id"]] = sorted(series + [row], key=lambda r: r["ts"])
                # A daily row describes its day; evaluate it at 18:00Z on that day or later.
                moment = parse_ts(row["ts"])
                if moment.hour == 0:
                    moment += timedelta(hours=18)
                self._advance(moment)
            self._recompute()
            return {"accepted": len(accepted), "rejected": self.rejections[before:]}

    def add_reports(self, rows: list[dict], source: str) -> dict:
        with self.lock:
            before = len(self.rejections)
            accepted = self._ingest_rows(rows, ReportRow, source)
            known = {r["report_id"] for r in self.reports}
            fresh = []
            for report in accepted:
                if report["report_id"] not in known:
                    known.add(report["report_id"])
                    fresh.append(report)
            self.reports.extend(fresh)
            for report in fresh:
                self._advance(parse_ts(report["ts"]))
            self._recompute()
            return {"accepted": len(fresh), "rejected": self.rejections[before:]}

    def _advance(self, moment) -> None:
        if moment > self.as_of:
            self.as_of = moment
            for feed in self.feeds.values():
                if feed["feed_status"] == "live":
                    feed["last_live_at"] = iso(moment)

    # ---------- scenarios ----------
    def run_scenario(self, key: str) -> dict:
        with self.lock:
            if key not in SCENARIOS:
                raise KeyError(key)
            before = {i["dma_id"]: self._brief(i) for i in self.queue}
            folder = next((DATA_DIR / "scenarios").glob(f"scenario_{key}_*"))
            results = []
            if key in ("a", "d"):
                results.append(self.add_metrics(read_csv(folder / "dma_metrics_overlay.csv"), f"scenario_{key}"))
            elif key == "b":
                results.append(self.add_reports(read_csv(folder / "citizen_reports_burst.csv"), "scenario_b"))
                results.append(self.add_metrics(read_csv(folder / "dma_metrics_overlay.csv"), "scenario_b"))
            elif key == "c":
                self._apply_feed_status(read_json(folder / "pressure_feed_status.json"))
            else:
                self._close_work_order(read_json(folder / "work_order_update.json"))
                results.append(self.add_metrics(read_csv(folder / "dma_metrics_normalize.csv"), "scenario_e"))
            if key not in self.scenarios:
                self.scenarios.append(key)
            self._recompute()
            changes = [
                {"dma_id": i["dma_id"], "before": before.get(i["dma_id"]), "after": self._brief(i)}
                for i in self.queue if before.get(i["dma_id"]) != self._brief(i)
            ]
            log_event("scenario_replayed", scenario=key, changed=len(changes))
            return {"scenario": key, "title": SCENARIOS[key], "changes": changes, "ingest": results}

    def _validated(self, model, payload: dict, source: str) -> dict:
        try:
            return model.model_validate(payload).model_dump()
        except ValueError as error:
            self.rejections.append({"source": source, "line": 1, "reason": str(error)})
            log_event("ingest_rejected", level="warning", source=source, reason=str(error))
            raise

    def _apply_feed_status(self, payload: dict) -> None:
        payload = self._validated(schemas.FeedStatusFile, payload, "pressure_feed_status.json")
        self.global_ingest = payload["global_ingest_status"]
        for sensor in payload["sensors"]:
            if sensor["dma_id"] not in self.dmas:
                log_event("ingest_rejected", level="warning", source="scenario_c", reason="unknown DMA")
                continue
            self.feeds[sensor["dma_id"]] = {k: sensor[k] for k in ("sensor_id", "feed_status", "last_live_at")}
            self._advance_clock_only(parse_ts(sensor["last_live_at"]))
        for overlay in payload["dma_metric_overlay"]:
            rows = self.metrics.get(overlay["dma_id"])
            if rows:  # flags only: values and observation timestamp stay as they were
                latest = copy.deepcopy(rows[-1])
                latest["data_quality_flags"] = sorted(set(latest["data_quality_flags"]) | set(overlay["data_quality_flags"]) - {"ok"})
                latest["flags_applied_at"] = overlay["ts"]
                rows[-1] = latest

    def _advance_clock_only(self, moment) -> None:
        if moment > self.as_of:
            self.as_of = moment

    def _close_work_order(self, update: dict) -> None:
        update = self._validated(schemas.WorkOrderUpdate, update, "work_order_update.json")
        order = self.orders.get(update["wo_id"])
        if not order:
            raise KeyError(update["wo_id"])
        if order["status"] == "closed":
            log_event("work_order_already_closed", wo_id=update["wo_id"])
            return  # replaying twice must not add a second case or audit entry
        owner = order.get("assignee_role") or "unassigned"
        order.update({k: v for k, v in update.items() if k != "wo_id" and v is not None})
        self.cleared[order["dma_id"]] = parse_ts(update["closed_at"])
        self.cases.close_from_work_order(order["dma_id"], update, owner)

    def set_role(self, name: str, enabled: bool) -> None:
        with self.lock:
            if name not in ROLE_NAMES:
                raise KeyError(name)
            self.disabled.discard(name) if enabled else self.disabled.add(name)
            log_event("role_switched", level="info" if enabled else "warning", role=name, enabled=enabled)
            self._recompute()

    # ---------- computation ----------
    def _run_role(self, name: str, function) -> dict:
        """One failing role must not take the queue down."""
        if name not in self.disabled:
            try:
                return function()
            except Exception as error:  # noqa: BLE001 - isolate roles, always log
                log_event("role_failed", level="error", role=name, error=f"{type(error).__name__}: {error}")
        return {"available": False, "score": 0, "patterns": [], "evidence": {}, "note": f"{name} unavailable"}

    def _recompute(self) -> None:
        try:
            prepared = reports.prepare(self.reports, self.gazetteer)
        except Exception as error:  # noqa: BLE001
            log_event("role_failed", level="error", role="reports", error=str(error))
            prepared = None
        self.prepared_reports = prepared or []
        max_population = max(float(d["population_est"]) for d in self.dmas.values())
        items = []
        for dma_id, dma in self.dmas.items():
            orders = [o for o in self.orders.values() if o["dma_id"] == dma_id]
            cleared = self.cleared.get(dma_id)
            roles = {
                "temporal": self._run_role("temporal", lambda: temporal.analyse(self.metrics[dma_id])),
                "hydraulic": self._run_role("hydraulic", lambda: hydraulic.analyse(
                    [e for e in self.events if e["dma_id"] == dma_id], orders, self.feeds.get(dma_id), self.as_of, cleared)),
                "reports": self._run_role("reports", lambda: reports.analyse(prepared, dma_id, self.as_of, cleared)),
                "impact": self._run_role("impact", lambda: impact.analyse(dma, self.sites, orders, max_population)),
            }
            newest = self.metrics[dma_id][-1] if self.metrics[dma_id] else None
            quality = {
                "age_hours": round((self.as_of - parse_ts(newest["ts"])).total_seconds() / 3600) if newest else None,
                "flags": newest["data_quality_flags"] if newest and newest.get("source") == "observed" else [],
            }
            if "fusion" in self.disabled:
                item = fusion.fallback(dma, orders, roles)
            else:
                try:
                    item = fusion.fuse(dma, roles, quality)
                except Exception as error:  # noqa: BLE001
                    log_event("fusion_failed", level="error", dma_id=dma_id, error=str(error))
                    item = fusion.fallback(dma, orders, roles)
            latest = self.metrics[dma_id][-1] if self.metrics[dma_id] else None
            item["data_flags"] = latest["data_quality_flags"] if latest else []
            item["feed_status"] = self.feeds.get(dma_id, {}).get("feed_status", "no_sensor")
            item["wo_ids"] = [o["wo_id"] for o in orders if o["status"] != "closed"]
            items.append(item)

        ranked = fusion.rank(items, self.crews, self.as_of)
        for item in ranked:
            item["as_of"] = iso(self.as_of)
            item["evidence_lines"] = evidence_lines(item)
            item["bangla_alert"] = bangla_alert(item)
        payload = {"as_of": iso(self.as_of), "policy_version": POLICY_VERSION, "items": ranked}
        # Serialise once per change; the queue is read far more often than it changes.
        self.queue_json = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.queue = ranked  # publish only once every item is complete
        log_event("fusion_completed", items=len(self.queue),
                  review_required=sum(i["review_required"] for i in self.queue),
                  top=self.queue[0]["dma_id"] if self.queue else None)

    # ---------- views ----------
    @staticmethod
    def _brief(item: dict) -> dict:
        return {k: item[k] for k in ("rank", "priority", "risk", "confidence", "review_required", "recommended_action")}

    def item(self, dma_id: str) -> dict | None:
        return next((i for i in self.queue if i["dma_id"] == dma_id), None)

    def status(self) -> dict:
        return {
            "as_of": iso(self.as_of), "mode": "replay", "global_ingest_status": self.global_ingest,
            "scenarios_applied": self.scenarios, "disabled_roles": sorted(self.disabled),
            "degraded": self.global_ingest != "ok" or bool(self.disabled),
            "feeds": [{"dma_id": d, **f} for d, f in self.feeds.items()], "crews": self.crews,
            "counts": {"dmas": len(self.dmas), "reports": len(self.reports),
                       "review_required": sum(i["review_required"] for i in self.queue),
                       "open_work_orders": sum(o["status"] != "closed" for o in self.orders.values()),
                       "rejected_rows": len(self.rejections),
                       "crews_available": sum(c["status"] == "available" for c in self.crews)},
        }
