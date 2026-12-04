"""Load and validate data. Bad rows are rejected with a reason and logged."""

import csv
import io
import json
import math
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .util import log_event, parse_ts

Flag = Literal["ok", "estimated", "stale", "interpolated", "billing_batch"]


class MetricRow(BaseModel):
    # ground_truth_tag is deliberately not a field, so it can never reach a role.
    model_config = ConfigDict(extra="ignore")

    dma_id: str = Field(min_length=1)
    ts: str
    metered_consumption_kl: float = Field(ge=0, allow_inf_nan=False)
    night_flow_kl_h: float = Field(ge=0, allow_inf_nan=False)
    inflow_kl: float = Field(ge=0, allow_inf_nan=False)
    data_quality_flags: list[Flag]

    @field_validator("ts")
    @classmethod
    def valid_ts(cls, value: str) -> str:
        parse_ts(value)
        return value

    @field_validator("data_quality_flags", mode="before")
    @classmethod
    def split_flags(cls, value):
        if isinstance(value, str):
            return [part.strip() for part in value.split("|") if part.strip()]
        return value


class ReportRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    report_id: str = Field(min_length=1, max_length=64)
    ts: str
    channel: Literal["app", "call_center", "social", "ward_booth"]
    text: str = Field(min_length=1, max_length=2000)
    language: Literal["bn", "en", "mixed"]
    landmark: Optional[str] = None
    dma_id_hint: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    duplicate_of: Optional[str] = None

    @field_validator("ts")
    @classmethod
    def valid_ts(cls, value: str) -> str:
        parse_ts(value)
        return value


def blank_to_none(row: dict) -> dict:
    return {k: (None if v is None or v.strip() in ("", "null") else v.strip()) for k, v in row.items() if k}


def read_csv_text(text: str) -> list[dict]:
    return [blank_to_none(row) for row in csv.DictReader(io.StringIO(text.lstrip("﻿")))]


def read_csv(path: Path) -> list[dict]:
    return read_csv_text(path.read_text(encoding="utf-8-sig"))


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _reason(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())


def validate_rows(rows: list[dict], model, known_dmas: set, source: str) -> tuple[list, list]:
    """Return (accepted dicts, rejections). Unknown DMA IDs are rejected."""
    accepted, rejected = [], []
    dma_field = "dma_id_hint" if model is ReportRow else "dma_id"
    for number, raw in enumerate(rows, start=2):
        try:
            item = model.model_validate({k: v for k, v in raw.items() if v is not None}).model_dump()
            dma = item.get(dma_field)
            if known_dmas is not None and dma is not None and dma not in known_dmas:
                raise ValueError(f"{dma_field}: unknown DMA '{dma}'")
            accepted.append(item)
        except ValidationError as error:
            rejected.append({"source": source, "line": number, "reason": _reason(error)})
        except ValueError as error:
            rejected.append({"source": source, "line": number, "reason": str(error)})
    for entry in rejected:
        log_event("ingest_rejected", level="warning", **entry)
    log_event("ingest_completed", source=source, accepted=len(accepted), rejected=len(rejected))
    return accepted, rejected


def number(value, default=0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default
