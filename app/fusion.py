"""Fusion policy: combine roles, handle conflict, set confidence, rank and respect crew limits."""

from datetime import datetime

from . import POLICY_VERSION
from .config import (ASSIGN_MIN_PRIORITY, METRIC_LATE_HOURS, PRIORITY_WEIGHTS, REVIEW_CONFIDENCE, ROLE_WEIGHTS,
                     STALE_CAP)
from .util import parse_ts

ACTION_CREW = {"acoustic_survey": "acoustic_survey", "field_verification": "acoustic_survey",
               "meter_audit": "meter_audit", "pressure_survey": "pressure_survey"}

ACTION_TEXT = {
    "acoustic_survey": "Acoustic survey to verify before any excavation",
    "field_verification": "Field verification first; do not treat reports as proof of a leak",
    "meter_audit": "Meter / billing data audit; unusual pattern looks like a data artifact",
    "dma_review": "DMA demand review; rise is consistent with higher demand",
    "monitor": "Keep monitoring",
    "manual_review": "Manual review: automated ranking is unavailable",
}


def fuse(dma: dict, roles: dict, quality: dict | None = None) -> dict:
    """Return the fused decision for one DMA from its role outputs."""
    temporal, hydraulic, reports, impact = (roles[k] for k in ("temporal", "hydraulic", "reports", "impact"))
    available = {name: roles[name] for name in ROLE_WEIGHTS if roles[name]["available"]}
    total = sum(ROLE_WEIGHTS[n] for n in available) or 1.0
    risk = sum(ROLE_WEIGHTS[n] * r["score"] for n, r in available.items()) / total

    confidence, steps, conflicts = 0.90, ["start 0.90"], []

    def lower(factor: float, why: str, cap: float | None = None):
        nonlocal confidence
        confidence *= factor
        if cap is not None:
            confidence = min(confidence, cap)
        steps.append(f"x{factor:.2f}{f', cap {cap:.2f}' if cap is not None else ''}: {why}")

    patterns = list(temporal.get("patterns", []))
    if reports["available"] and reports["score"] >= 40:
        patterns.append("report_cluster")
    if hydraulic["available"] and hydraulic.get("evidence", {}).get("pressure_event"):
        patterns.append("pressure_stress")

    leak_signal = any(p.startswith("night_flow") for p in patterns)
    artifact = "billing_artifact" in patterns or "recent_billing_artifact" in patterns
    metrics_flat = temporal["available"] and temporal["score"] < 25
    report_led = reports["available"] and reports["score"] >= 50 and metrics_flat

    for name in ROLE_WEIGHTS:
        if not roles[name]["available"]:
            lower(0.70, f"{name} role unavailable")
            conflicts.append(f"Gap: {name} role unavailable; decision uses the remaining roles")

    stale = hydraulic["available"] and hydraulic.get("stale", False)
    if stale:
        lower(0.55, f"pressure feed {hydraulic['feed_status']}", STALE_CAP)
        conflicts.append(
            f"Pressure feed {hydraulic['feed_status']} since {hydraulic['evidence']['last_live_at']}; "
            "current hydraulic condition is unknown"
        )
    elif hydraulic["available"] and hydraulic["feed_status"] == "no_sensor":
        lower(0.75, "no pressure sensor")

    quality = quality or {}
    age = quality.get("age_hours")
    late = age is not None and age > METRIC_LATE_HOURS
    flagged = sorted(set(quality.get("flags", [])) & {"stale", "estimated", "interpolated"})
    if late:
        lower(0.60, f"latest metrics are {age} h old", STALE_CAP)
        conflicts.append(f"DMA metrics are late: latest reading is {age} h old and stale")
    elif flagged and not stale:
        lower(0.70, f"metrics flagged {', '.join(flagged)}", STALE_CAP)
        conflicts.append(f"Latest DMA metrics are flagged {', '.join(flagged)}; treat as stale")

    if report_led:
        lower(0.65, "reports high but DMA metrics flat")
        conflicts.append("Citizen reports are high but inflow and night flow are stable")
    if leak_signal and reports["available"] and reports["score"] == 0:
        lower(0.85, "metric rise without any citizen report")
        conflicts.append("Metrics show a rise but there are no citizen reports")
    if artifact:
        lower(0.60, "billing batch affects consumption readings")
        conflicts.append("A billing batch distorted consumption; apparent loss is not reliable for those readings")
    if "demand_surge" in patterns and leak_signal:
        lower(0.90, "demand surge overlaps the loss signal")
        conflicts.append("Two causes overlap: higher demand and a continuing night-flow rise")
    if temporal["available"] and temporal["evidence"].get("observed_rows", 0) < 3:
        lower(0.80, "baseline is almost entirely generated")

    risk_value, priority_roles = round(risk), PRIORITY_WEIGHTS
    priority = (priority_roles["risk"] * risk
                + priority_roles["impact"] * (impact["score"] if impact["available"] else 0)
                + priority_roles["sla"] * (impact.get("sla_score", 0) if impact["available"] else 0))

    if report_led:
        action = "field_verification"
    elif leak_signal:
        action = "acoustic_survey"
    elif artifact and (not temporal["available"] or temporal["score"] < 25):
        action = "meter_audit"
    elif "demand_surge" in patterns:
        action = "dma_review"
    elif risk >= 30:
        action = "field_verification"
    else:
        action = "monitor"

    confidence = round(max(0.05, min(0.95, confidence)), 2)
    review = bool(confidence < REVIEW_CONFIDENCE or stale or late or flagged or report_led or artifact
                  or any(not roles[n]["available"] for n in ROLE_WEIGHTS))

    alternatives = []
    if leak_signal:
        alternatives.append("Higher night-time demand or a DMA boundary/valve change could produce the same rise")
    if report_led:
        alternatives.append("Local supply interruption, a single building problem or repeated social posts")
    if artifact:
        alternatives.append("Real consumption change; confirm with the billing batch record")
    if not alternatives:
        alternatives.append("Normal variation")

    caveats = [c for c in conflicts if "stale" in c or "offline" in c or "Gap" in c or "billing" in c]
    if stale:
        evidence = hydraulic["evidence"]
        caveats.insert(0, f"Pressure feed delayed {evidence['feed_age_minutes']} min; "
                          f"hydraulic reading frozen at {evidence['last_live_at'][11:16]}Z")
    return {
        "dma_id": dma["dma_id"],
        "name": dma["name"],
        "risk": risk_value,
        "priority": round(priority),
        "confidence": confidence,
        "confidence_steps": steps,
        "review_required": review,
        "patterns": patterns,
        "conflicts": conflicts,
        "alternatives": alternatives,
        "human_decides": "Whether to send a crew, whether to excavate, and when to close the case",
        "recommended_action": action,
        "action_text": ACTION_TEXT[action],
        "caveat": caveats[0] if caveats else "",
        "roles": roles,
        "policy_version": POLICY_VERSION,
        "ranker": "fusion",
    }


def fallback(dma: dict, orders: list[dict], roles: dict) -> dict:
    """Used when the fusion service is down: work-order urgency only, always manual review."""
    hint = {"high": 80, "medium": 55, "low": 30}
    live = [o for o in orders if o["status"] != "closed"]
    score = max((hint.get(o.get("priority_hint"), 20) for o in live), default=0)
    return {
        "dma_id": dma["dma_id"], "name": dma["name"], "risk": None, "priority": score, "confidence": 0.20,
        "confidence_steps": ["fallback ranker: fixed 0.20"], "review_required": True, "patterns": [],
        "conflicts": ["Fusion unavailable: ranked by open work-order priority only"], "alternatives": [],
        "human_decides": "Everything: verify each item before acting", "recommended_action": "manual_review",
        "action_text": ACTION_TEXT["manual_review"], "caveat": "Fallback ranking", "roles": roles,
        "policy_version": POLICY_VERSION, "ranker": "fallback",
    }


def _on_shift(crew: dict, as_of: datetime) -> bool:
    """Shifts repeat daily; compare time of day (documented assumption)."""
    start, end, now = (parse_ts(crew["shift_start"]).time(), parse_ts(crew["shift_end"]).time(), as_of.time())
    return start <= now < end if start < end else now >= start or now < end


def rank(items: list[dict], crews: list[dict], as_of: datetime) -> list[dict]:
    """Sort by priority and suggest crews. Suggestions never dispatch anything."""
    ordered = sorted(items, key=lambda i: (-i["priority"], -i["confidence"], i["dma_id"]))
    free = {c["crew_id"]: int(c["max_jobs_per_shift"]) for c in crews
            if c["status"] == "available" or (c["status"] == "off_shift" and _on_shift(c, as_of))}
    free = {cid: n for cid, n in free.items() if _on_shift(next(c for c in crews if c["crew_id"] == cid), as_of)}

    for position, item in enumerate(ordered, start=1):
        item["rank"] = position
        needed = ACTION_CREW.get(item["recommended_action"])
        assignment = {"crew_id": None, "crew_name": None, "auto_dispatch": False, "status": "not_needed", "reason": ""}
        wants = needed and (item["priority"] >= ASSIGN_MIN_PRIORITY or item["recommended_action"] != "acoustic_survey")
        if item["recommended_action"] == "manual_review":
            assignment.update(status="manual", reason="Fallback ranking: a person must choose")
        elif wants:
            matching = [c for c in crews if c["crew_type"] == needed]
            chosen = next((c for c in matching if free.get(c["crew_id"], 0) > 0), None)
            if chosen:
                free[chosen["crew_id"]] -= 1
                assignment.update(crew_id=chosen["crew_id"], crew_name=chosen["crew_name"], status="suggested",
                                  reason="Needs human approval")
            else:
                busy = any(c["crew_id"] in free for c in matching)
                assignment.update(status="waiting",
                                  reason="Crew capacity used by higher priorities" if busy
                                  else f"No {needed.replace('_', ' ')} crew on shift")
        item["assignment"] = assignment
    return ordered
