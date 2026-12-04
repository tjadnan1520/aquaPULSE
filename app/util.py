"""Time helpers and structured logging with PII redaction."""

import json
import logging
import re
from collections import deque
from datetime import datetime, timezone

EVENTS: deque = deque(maxlen=500)
COUNTERS: dict = {}

_PHONE = re.compile(r"(?<![\w-])(\+?88)?01[3-9]\d{8}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

logger = logging.getLogger("aquapulse")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def parse_ts(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp has no timezone")
    return parsed.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_iso() -> str:
    return iso(datetime.now(timezone.utc))


def redact(text: str) -> str:
    return _EMAIL.sub("[email]", _PHONE.sub("[phone]", text))


def count(name: str, amount: int = 1) -> None:
    COUNTERS[name] = COUNTERS.get(name, 0) + amount


def log_event(kind: str, level: str = "info", **fields) -> None:
    record = {"at": now_iso(), "level": level, "event": kind}
    for key, value in fields.items():
        record[key] = redact(value) if isinstance(value, str) else value
    EVENTS.append(record)
    count(f"event_{kind}")
    logger.log(getattr(logging, level.upper(), logging.INFO), json.dumps(record, ensure_ascii=False))
