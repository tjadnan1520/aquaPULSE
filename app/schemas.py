"""Validation models for the remaining Data_Pack entities (mirrors Data_Pack/schemas)."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .util import parse_ts

Lat = Field(ge=-90, le=90)
Lon = Field(ge=-180, le=180)


def _check_ts(value):
    if value is not None:
        parse_ts(value)
    return value


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class DmaRow(Base):
    dma_id: str = Field(min_length=1)
    name: str
    zone_code: str
    centroid_lat: float = Lat
    centroid_lon: float = Lon
    population_est: int = Field(default=0, ge=0)
    pipe_km_est: float = Field(default=0, ge=0)
    parent_dma_id: Optional[str] = None


class WorkOrderRow(Base):
    wo_id: str = Field(min_length=1)
    dma_id: str
    opened_at: str
    type: Literal["suspected_leak", "meter_audit", "pressure_survey", "illegal_connection_review"]
    status: Literal["open", "assigned", "in_progress", "closed", "escalated"]
    priority_hint: Optional[Literal["low", "medium", "high"]] = None
    sla_hours_remaining: Optional[float] = None
    assignee_role: Optional[str] = None
    closed_at: Optional[str] = None
    resolution_code: Optional[str] = None
    notes: Optional[str] = None
    _ts = field_validator("opened_at", "closed_at")(_check_ts)


class PressureEventRow(Base):
    event_id: str
    dma_id: str
    ts_start: str
    ts_end: Optional[str] = None
    severity: Literal["low", "medium", "high"]
    pressure_kpa: float = Field(ge=0)
    sensor_id: Optional[str] = None
    feed_status: Optional[Literal["live", "stale", "offline"]] = None
    _ts = field_validator("ts_start", "ts_end")(_check_ts)


class SiteRow(Base):
    site_id: str
    name: str
    site_type: Literal["school", "clinic", "hospital", "other"]
    dma_id: str
    lat: float = Lat
    lon: float = Lon


class CrewRow(Base):
    crew_id: str
    crew_name: str
    crew_type: Literal["acoustic_survey", "excavation_repair", "pressure_survey", "meter_audit"]
    assignee_role: Optional[str] = None
    shift: Literal["day", "night"]
    shift_start: str
    shift_end: str
    status: Literal["available", "busy", "off_shift"]
    base_zone_code: Optional[str] = None
    max_jobs_per_shift: int = Field(default=1, ge=1)
    _ts = field_validator("shift_start", "shift_end")(_check_ts)


class LandmarkRow(Base):
    landmark_id: str
    landmark: str
    aliases: str
    dma_id: str
    lat: float = Lat
    lon: float = Lon


class SensorStatus(Base):
    sensor_id: str
    dma_id: str
    feed_status: Literal["live", "stale", "offline"]
    last_live_at: str
    _ts = field_validator("last_live_at")(_check_ts)


class FlagOverlay(Base):
    dma_id: str
    ts: str
    data_quality_flags: list[Literal["ok", "estimated", "stale", "interpolated", "billing_batch"]]
    _ts = field_validator("ts")(_check_ts)


class FeedStatusFile(Base):
    global_ingest_status: Literal["ok", "degraded", "down"]
    sensors: list[SensorStatus]
    dma_metric_overlay: list[FlagOverlay]


class WorkOrderUpdate(Base):
    wo_id: str
    status: Literal["open", "assigned", "in_progress", "closed", "escalated"]
    closed_at: Optional[str] = None
    resolution_code: Optional[str] = None
    notes: Optional[str] = None
    _ts = field_validator("closed_at")(_check_ts)
