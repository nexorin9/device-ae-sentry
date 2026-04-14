"""Pydantic data models for Device AE Sentry."""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class AlarmLevel(str, Enum):
    """Device alarm level classification."""

    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class Severity(str, Enum):
    """Adverse event severity classification."""

    MILD = "MILD"
    MODERATE = "MODERATE"
    SEVERE = "SEVERE"
    DEATH = "DEATH"


class DeviceLogEntry(BaseModel):
    """Single device self-test / alarm log entry."""

    device_id: str = Field(..., description="Device identifier")
    device_name: str = Field(..., description="Device name")
    log_time: datetime = Field(..., description="Log timestamp")
    alarm_code: str = Field(..., description="Alarm code")
    alarm_level: AlarmLevel = Field(..., description="Alarm severity level")
    message: Optional[str] = Field(None, description="Optional message")


class AdverseEventEntry(BaseModel):
    """Single adverse event report entry."""

    event_id: str = Field(..., description="Event identifier")
    event_time: datetime = Field(..., description="Event occurrence time")
    device_id: Optional[str] = Field(None, description="Involved device ID")
    device_name: Optional[str] = Field(None, description="Device name")
    event_type: str = Field(..., description="Event type")
    severity: Severity = Field(..., description="Event severity")
    description: Optional[str] = Field(None, description="Event description")


class AlertRecord(BaseModel):
    """Generated alert record combining device logs and adverse events."""

    alert_id: str = Field(..., description="Unique alert identifier")
    device_id: str = Field(..., description="Device identifier")
    device_name: str = Field(..., description="Device name")
    alert_level: AlarmLevel = Field(..., description="Alert severity level")
    event_type: str = Field(..., description="Related event type")
    correlation_score: float = Field(..., ge=0.0, le=1.0, description="Correlation strength")
    spc_anomaly: bool = Field(False, description="Whether SPC detected anomaly")
    leading_hours: Optional[int] = Field(None, description="Hours between alarm and event")
    description: str = Field(..., description="Alert description")
    recommendation: Optional[str] = Field(None, description="Recommended action")


class AnalysisSummary(BaseModel):
    """Summary statistics from an analysis run."""

    total_devices: int = Field(0, description="Total devices analyzed")
    total_alerts: int = Field(0, description="Total alerts generated")
    critical_alerts: int = Field(0, description="Critical-level alerts")
    warning_alerts: int = Field(0, description="Warning-level alerts")
    info_alerts: int = Field(0, description="Info-level alerts")
    devices_with_correlation: int = Field(0, description="Devices with significant correlation")
