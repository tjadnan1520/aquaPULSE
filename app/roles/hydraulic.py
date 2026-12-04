"""Role 2: hydraulic / operational stress from pressure events, work orders and feed freshness."""

from datetime import datetime

from ..util import parse_ts

SEVERITY = {"low": 0.35, "medium": 0.65, "high": 1.0}
WORK_TYPE = {"suspected_leak": 1.0, "pressure_survey": 0.7, "illegal_connection_review": 0.3, "meter_audit": 0.2}


def analyse(events: list[dict], orders: list[dict], feed: dict | None, as_of: datetime, cleared_at=None) -> dict:
    pressure, pressure_evidence = 0.0, None
    for event in events:
        start = parse_ts(event["ts_start"])
        if start > as_of or (cleared_at and start <= cleared_at):
            continue
        weight = SEVERITY.get(event.get("severity"), 0.35)
        if event.get("ts_end"):
            hours = (as_of - parse_ts(event["ts_end"])).total_seconds() / 3600
            if hours > 48:
                continue
            weight *= 0.6
        if weight > pressure:
            pressure, pressure_evidence = weight, {
                "event_id": event["event_id"],
                "severity": event.get("severity"),
                "pressure_kpa": event.get("pressure_kpa"),
                "ongoing": not event.get("ts_end"),
                "started": event["ts_start"],
            }

    work, work_evidence = 0.0, []
    for order in orders:
        if order["status"] == "closed":
            continue
        age = max(0, (as_of - parse_ts(order["opened_at"])).days)
        weight = WORK_TYPE.get(order["type"], 0.3) * min(1.0, age / 14)
        work = max(work, weight)
        work_evidence.append({"wo_id": order["wo_id"], "type": order["type"], "status": order["status"], "age_days": age})

    status = feed["feed_status"] if feed else "no_sensor"
    age_minutes = None
    if feed and feed.get("last_live_at"):
        age_minutes = max(0, int((as_of - parse_ts(feed["last_live_at"])).total_seconds() // 60))

    return {
        "available": True,
        "score": round(100 * min(1.0, 0.65 * pressure + 0.35 * work)),
        "feed_status": status,
        "stale": status in ("stale", "offline"),
        "evidence": {
            "pressure_event": pressure_evidence,
            "work_orders": work_evidence,
            "feed_status": status,
            "last_live_at": feed.get("last_live_at") if feed else None,
            "feed_age_minutes": age_minutes if status != "live" else 0,
        },
        "note": "no pressure sensor in this DMA" if status == "no_sensor" else "",
    }
