"""Tests for EventCorrelationEngine."""

from datetime import datetime, timedelta
from typing import List
import pytest

from src.engine.correlation_engine import (
    EventCorrelationEngine,
    CorrelationResult,
    DeviceRiskRanking,
)
from src.models import DeviceLogEntry, AdverseEventEntry, AlarmLevel, Severity


def create_device_log(
    device_id: str,
    device_name: str,
    hours_ago: int,
    alarm_level: AlarmLevel,
) -> DeviceLogEntry:
    """Helper to create device log entry with relative time."""
    return DeviceLogEntry(
        device_id=device_id,
        device_name=device_name,
        log_time=datetime.now() - timedelta(hours=hours_ago),
        alarm_code=f"CODE_{alarm_level.value}",
        alarm_level=alarm_level,
    )


def create_adverse_event(
    event_id: str,
    device_id: str,
    device_name: str,
    hours_ago: int,
    event_type: str = "输液反应",
    severity: Severity = Severity.MODERATE,
) -> AdverseEventEntry:
    """Helper to create adverse event entry with relative time."""
    return AdverseEventEntry(
        event_id=event_id,
        event_time=datetime.now() - timedelta(hours=hours_ago),
        device_id=device_id,
        device_name=device_name,
        event_type=event_type,
        severity=severity,
    )


class TestEventCorrelationEngine:
    """Test cases for EventCorrelationEngine."""

    def test_build_time_series_basic(self):
        """Test basic time series building."""
        # Spread over wider time range to create more bins
        device_logs = [
            create_device_log("D001", "输液泵", 72, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 60, AlarmLevel.CRITICAL),  # weight=2
            create_device_log("D001", "输液泵", 48, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 36, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 12, AlarmLevel.WARNING),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 50, "输液反应"),
            create_adverse_event("E002", "D001", "输液泵", 30, "输液反应"),
            create_adverse_event("E003", "D001", "输液泵", 10, "输液反应"),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=12)
        alarm_series, event_series, alarm_count, event_count = engine._build_time_series(
            "D001", None, 12
        )

        assert len(alarm_series) >= 4  # Need at least 4 bins for correlation
        assert len(event_series) >= 4
        # alarm_count = weighted sum: 5 WARNINGs (1 each) + 1 CRITICAL (2) = 7
        assert alarm_count == 7
        assert event_count == 3

    def test_build_time_series_no_data(self):
        """Test time series with no data for device."""
        device_logs = [
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 5, "输液反应"),
        ]

        engine = EventCorrelationEngine(device_logs, events)
        alarm_series, event_series, alarm_count, event_count = engine._build_time_series(
            "D999", None, 6  # Non-existent device
        )

        assert alarm_series == []
        assert event_series == []
        assert alarm_count == 0
        assert event_count == 0

    def test_compute_correlation_positive(self):
        """Test correlation computation with positive relationship."""
        # Create data spread over wide time range with clear pattern
        device_logs = [
            # High alarm period (hours 72-60)
            create_device_log("D001", "输液泵", 72, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 68, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 64, AlarmLevel.WARNING),
            # Medium alarm period (hours 48-36)
            create_device_log("D001", "输液泵", 48, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 42, AlarmLevel.WARNING),
            # Low alarm period (hours 24-12)
            create_device_log("D001", "输液泵", 24, AlarmLevel.NORMAL),
            create_device_log("D001", "输液泵", 18, AlarmLevel.NORMAL),
            create_device_log("D001", "输液泵", 12, AlarmLevel.NORMAL),
        ]

        events = [
            # High event period (corresponds to high alarms 60-72 hours ago)
            create_adverse_event("E001", "D001", "输液泵", 65, "输液反应"),
            create_adverse_event("E002", "D001", "输液泵", 62, "输液反应"),
            # Medium event period
            create_adverse_event("E003", "D001", "输液泵", 40, "输液反应"),
            # Low event period (corresponds to low alarms)
            create_adverse_event("E004", "D001", "输液泵", 15, "输液反应"),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=12)
        result = engine.compute_correlation("D001")

        assert result is not None
        assert result.device_id == "D001"
        assert result.event_type == "ALL"
        assert result.time_series_length >= 4

    def test_compute_correlation_no_events(self):
        """Test correlation when device has no events."""
        device_logs = [
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 12, AlarmLevel.CRITICAL),
        ]

        # No events for D001
        events = [
            create_adverse_event("E001", "D002", "呼吸机", 10, "设备故障"),
        ]

        engine = EventCorrelationEngine(device_logs, events)
        result = engine.compute_correlation("D001")

        assert result is None

    def test_compute_all_correlations(self):
        """Test computing correlations for all devices."""
        # D001: clear variation in alarms with events in same time range
        device_logs = [
            create_device_log("D001", "输液泵", 96, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 84, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 72, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 60, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 48, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 36, AlarmLevel.WARNING),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 80, "输液反应"),
            create_adverse_event("E002", "D001", "输液泵", 55, "输液反应"),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=12)
        results = engine.compute_all_correlations()

        # At minimum D001 should have one correlation result
        assert len(results) > 0
        device_ids = set(r.device_id for r in results)
        assert "D001" in device_ids

    def test_find_significant_correlations(self):
        """Test finding significant correlations."""
        device_logs = [
            create_device_log("D001", "输液泵", 48, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 47, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 46, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 45, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 44, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 23, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 22, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 12, AlarmLevel.NORMAL),
            create_device_log("D001", "输液泵", 11, AlarmLevel.NORMAL),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 40, "输液反应"),
            create_adverse_event("E002", "D001", "输液泵", 38, "输液反应"),
            create_adverse_event("E003", "D001", "输液泵", 36, "输液反应"),
            create_adverse_event("E004", "D001", "输液泵", 20, "输液反应"),
            create_adverse_event("E005", "D001", "输液泵", 18, "输液反应"),
            create_adverse_event("E006", "D001", "输液泵", 8, "输液反应"),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=6)
        engine.compute_all_correlations()
        significant = engine.find_significant_correlations(threshold=0.1)

        # Check that results have expected structure
        for result in significant:
            assert abs(result.pearson_r) >= 0.1
            assert result.is_significant

    def test_rank_devices_by_risk(self):
        """Test device risk ranking."""
        device_logs = [
            # High risk device D001
            create_device_log("D001", "输液泵", 48, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 47, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 12, AlarmLevel.WARNING),
            # Low risk device D002
            create_device_log("D002", "呼吸机", 48, AlarmLevel.NORMAL),
            create_device_log("D002", "呼吸机", 24, AlarmLevel.NORMAL),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 40, "输液反应"),
            create_adverse_event("E002", "D001", "输液泵", 38, "输液反应"),
            create_adverse_event("E003", "D002", "呼吸机", 10, "呼吸机报警"),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=6)
        engine.compute_all_correlations()
        rankings = engine.rank_devices_by_risk()

        assert len(rankings) >= 1
        # D001 should have higher risk due to more correlations
        d001_ranking = next((r for r in rankings if r.device_id == "D001"), None)
        assert d001_ranking is not None

    def test_get_top_risk_devices(self):
        """Test getting top N risk devices."""
        device_logs = [
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
            create_device_log("D002", "呼吸机", 24, AlarmLevel.WARNING),
            create_device_log("D003", "心电监护", 24, AlarmLevel.CRITICAL),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 10, "输液反应"),
            create_adverse_event("E002", "D002", "呼吸机", 10, "呼吸机报警"),
            create_adverse_event("E003", "D003", "心电监护", 10, "设备故障"),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=6)
        engine.compute_all_correlations()
        top_devices = engine.get_top_risk_devices(top_n=2)

        assert len(top_devices) <= 2
        for device in top_devices:
            assert "device_id" in device
            assert "aggregate_risk" in device

    def test_correlation_result_to_dict(self):
        """Test CorrelationResult serialization."""
        result = CorrelationResult(
            device_id="D001",
            device_name="输液泵",
            event_type="输液反应",
            pearson_r=0.756123456,
            p_value=0.023456789,
            alarm_count=10,
            event_count=5,
            time_series_length=20,
            is_significant=True,
            risk_score=0.6789,
        )

        d = result.to_dict()
        assert d["device_id"] == "D001"
        assert d["pearson_r"] == 0.7561  # Rounded to 4 decimals
        assert d["p_value"] == 0.0235
        assert d["risk_score"] == 0.6789
        assert d["is_significant"] is True

    def test_device_risk_ranking_to_dict(self):
        """Test DeviceRiskRanking serialization."""
        result = CorrelationResult(
            device_id="D001",
            device_name="输液泵",
            event_type="输液反应",
            pearson_r=0.7,
            p_value=0.02,
            alarm_count=10,
            event_count=5,
            time_series_length=20,
            is_significant=True,
            risk_score=0.6,
        )

        ranking = DeviceRiskRanking("D001", "输液泵", [result])
        d = ranking.to_dict()

        assert d["device_id"] == "D001"
        assert d["device_name"] == "输液泵"
        assert "aggregate_risk" in d
        assert d["correlation_count"] == 1
        assert d["significant_correlations"] == 1

    def test_get_summary_stats(self):
        """Test summary statistics."""
        device_logs = [
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 12, AlarmLevel.CRITICAL),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 10, "输液反应"),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=6)
        stats = engine.get_summary_stats()

        assert "total_correlations" in stats
        assert "significant_correlations" in stats
        assert "devices_analyzed" in stats
        assert "event_types_analyzed" in stats

    def test_correlation_with_event_type_filter(self):
        """Test computing correlation for specific event type."""
        # Spread over wider time range
        device_logs = [
            create_device_log("D001", "输液泵", 72, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 60, AlarmLevel.CRITICAL),
            create_device_log("D001", "输液泵", 48, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 36, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 24, AlarmLevel.WARNING),
            create_device_log("D001", "输液泵", 12, AlarmLevel.WARNING),
        ]

        events = [
            create_adverse_event("E001", "D001", "输液泵", 55, "输液反应", Severity.SEVERE),
            create_adverse_event("E002", "D001", "输液泵", 40, "输液反应", Severity.MILD),
            create_adverse_event("E003", "D001", "输液泵", 25, "输液反应", Severity.SEVERE),
            create_adverse_event("E004", "D001", "输液泵", 10, "设备故障", Severity.MODERATE),
        ]

        engine = EventCorrelationEngine(device_logs, events, bin_hours=12)

        # Compute correlation for specific event type
        result = engine.compute_correlation("D001", "输液反应")

        assert result is not None
        assert result.event_type == "输液反应"
        assert result.event_count == 3  # 3 输液反应 events


if __name__ == "__main__":
    pytest.main([__file__, "-v"])