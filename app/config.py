"""Paths and tunable thresholds. No secrets are needed by this application."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("AQUA_DATA_DIR", str(ROOT / "Data_Pack")))
DB_PATH = Path(os.getenv("AQUA_DB_PATH", str(ROOT / "var" / "aquapulse.db")))
STATIC_DIR = Path(__file__).resolve().parent / "static"
ML_DIR = ROOT / "ml"

BASE_AS_OF = "2025-12-01T18:00:00Z"
HISTORY_DAYS = 28
HISTORY_SEED = 2026

# Fusion policy
ROLE_WEIGHTS = {"temporal": 0.40, "hydraulic": 0.35, "reports": 0.25}
PRIORITY_WEIGHTS = {"risk": 0.75, "impact": 0.15, "sla": 0.10}
REVIEW_CONFIDENCE = 0.60
STALE_CAP = 0.50
METRIC_LATE_HOURS = 36  # a daily row is late once the next day's row is overdue
ASSIGN_MIN_PRIORITY = 35

# Citizen reports
REPORT_WINDOW_HOURS = 48
DUPLICATE_SIMILARITY = 0.55
DUPLICATE_WINDOW_MINUTES = 60
CHANNEL_WEIGHT = {"call_center": 1.0, "ward_booth": 1.0, "app": 0.8, "social": 0.4}
