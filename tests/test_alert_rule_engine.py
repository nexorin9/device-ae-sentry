"""Tests for AlertRuleEngine."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from src.models import AlertRecord, AlarmLevel, DeviceLogEntry, AdverseEventEntry
from src.engine.alert_rule_engine import AlertRuleEngine
from src.engine.sequence_aligner import EventSequenceAligner, SequenceAlignmentResult
from src.engine.correlation_engine import EventCorrelationEngine, CorrelationResult
from src.spc.ewma_engine import EWMABaselineEngine, LeadingSignal


def _make_device_log(device_id: str, device_name: str, alarm_level: str, hours_ago: int) -> DeviceLogEntry:
    """Helper to create a device log entry."""
    return DeviceLogEntry(
        device_id=device_id,
        device_name=device_name,
        log_time=datetime.now() - timedelta(hours=hours_ago),
        alarm_code="A001",
        alarm_level=AlarmLevel(alarm_level),
    )


def _make_event(device_id: str, event_type: str, hours_ago: int) -> AdverseEventEntry:
    """Helper to create an adverse event entry."""
    return AdverseEventEntry(
        event_id=f"EVT-{hours_ago}",
        event_time=datetime.now() - timedelta(hours=hours_ago),
        device_id=device_id,
        device_name="Test Device",
        event_type=event_type,
        severity="MILD",
    )


class TestAlertRuleEngine:
    """Test suite for AlertRuleEngine."""

    def test_classify_severity_critical(self):
        """Test that strong correlation + SPC anomaly yields CRITICAL."""
        engine = _make_dummy_engine()
        # Strong correlation + SPC anomaly
        level = engine._classify_severity(
            correlation_score=0.7,
            spc_anomaly=True,
            alignment_score=0.8,
            event_count=5,
        )
        assert level == AlarmLevel.CRITICAL

    def test_classify_severity_warning(self):
        """Test moderate signals yield WARNING."""
        engine = _make_dummy_engine()
        level = engine._classify_severity(
            correlation_score=0.4,
            spc_anomaly=False,
            alignment_score=0.5,
            event_count=3,
        )
        assert level == AlarmLevel.WARNING

    def test_classify_severity_info(self):
        """Test weak signals yield NORMAL."""
        engine = _make_dummy_engine()
        level = engine._classify_severity(
            correlation_score=0.1,
            spc_anomaly=False,
            alignment_score=0.1,
            event_count=1,
        )
        assert level == AlarmLevel.NORMAL

    def test_generate_alerts_creates_records(self):
        """Test that generate_alerts produces AlertRecord objects."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult(
                device_id="DEV001",
                device_name="输液泵",
                dtw_distance=0.3,
                alarm_count_before_event=5,
                leading_hours=8,
                event_type="PUMP_FAILURE",
                normalized_score=0.6,
            ),
        ]

        alerts = engine.generate_alerts(align_results=align_results)
        assert len(alerts) >= 1
        assert all(isinstance(a, AlertRecord) for a in alerts)

    def test_generate_alerts_populates_fields(self):
        """Test that generated alerts have all required fields."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult(
                device_id="DEV001",
                device_name="输液泵",
                dtw_distance=0.3,
                alarm_count_before_event=5,
                leading_hours=8,
                event_type="PUMP_FAILURE",
                normalized_score=0.6,
            ),
        ]

        alerts = engine.generate_alerts(align_results=align_results)
        alert = alerts[0]

        assert alert.alert_id.startswith("ALT-")
        assert alert.device_id == "DEV001"
        assert alert.device_name == "输液泵"
        assert alert.event_type == "PUMP_FAILURE"
        assert alert.leading_hours == 8
        assert alert.description is not None
        assert len(alert.description) > 0

    def test_filter_by_device(self):
        """Test filtering alerts by device ID."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult("DEV001", "设备A", 0.2, 3, 6, "TYPE_A", 0.5),
            SequenceAlignmentResult("DEV002", "设备B", 0.3, 4, 10, "TYPE_B", 0.6),
        ]

        engine.generate_alerts(align_results=align_results)
        dev1_alerts = engine.filter_by_device("DEV001")
        dev2_alerts = engine.filter_by_device("DEV002")

        assert all(a.device_id == "DEV001" for a in dev1_alerts)
        assert all(a.device_id == "DEV002" for a in dev2_alerts)

    def test_filter_by_severity(self):
        """Test filtering alerts by severity level."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult("DEV001", "设备A", 0.2, 3, 6, "TYPE_A", 0.9),  # high score -> may be CRITICAL
            SequenceAlignmentResult("DEV002", "设备B", 0.1, 1, 12, "TYPE_B", 0.2),  # low score -> INFO
        ]

        engine.generate_alerts(align_results=align_results)

        critical = engine.filter_by_severity(AlarmLevel.CRITICAL)
        info = engine.filter_by_severity(AlarmLevel.NORMAL)

        assert all(a.alert_level == AlarmLevel.CRITICAL for a in critical)
        assert all(a.alert_level == AlarmLevel.NORMAL for a in info)

    def test_rank_alerts_order(self):
        """Test that rank_alerts sorts CRITICAL before WARNING before NORMAL."""
        engine = _make_dummy_engine()

        # DEV_NORM: low combined score -> NORMAL
        # DEV_WARN: moderate combined score -> WARNING
        # DEV_CRIT: SPC path creates CRITICAL alert directly (no alignment path alert exists)
        align_results = [
            SequenceAlignmentResult("DEV_NORM", "Normal设备", 0.1, 1, 12, "TYPE", 0.1),
            SequenceAlignmentResult("DEV_WARN", "Warn设备", 0.5, 3, 8, "TYPE", 0.6),
        ]

        spc_signals = {
            "DEV_CRIT": [
                LeadingSignal(
                    device_id="DEV_CRIT",
                    device_name="Critical设备",
                    signal_time=datetime.now(),
                    severity="CRITICAL",
                    alarm_frequency=5.0,
                    deviation_from_baseline=2.0,
                    sustained_hours=4,
                    recommendation="立即检查",
                )
            ]
        }

        engine.generate_alerts(align_results=align_results, spc_signals=spc_signals)
        ranked = engine.rank_alerts()

        levels = [a.alert_level for a in ranked]
        assert levels[0] == AlarmLevel.CRITICAL

    def test_rank_alerts_top_n(self):
        """Test top_n parameter limits results."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult(f"DEV{i:03d}", f"设备{i}", 0.1, 1, 12, "TYPE", 0.1)
            for i in range(10)
        ]

        engine.generate_alerts(align_results=align_results)
        ranked = engine.rank_alerts(top_n=5)
        assert len(ranked) == 5

    def test_summary_stats(self):
        """Test that summary stats are computed correctly."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult("DEV001", "设备A", 0.2, 3, 6, "TYPE_A", 0.9),
            SequenceAlignmentResult("DEV002", "设备B", 0.1, 1, 12, "TYPE_B", 0.2),
        ]

        engine.generate_alerts(align_results=align_results)
        stats = engine.get_summary_stats()

        assert stats.total_alerts == 2
        assert stats.total_devices == 2
        assert stats.critical_alerts + stats.warning_alerts + stats.info_alerts == stats.total_alerts

    def test_to_dict_list(self):
        """Test JSON export format."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult("DEV001", "设备A", 0.2, 3, 6, "TYPE_A", 0.6),
        ]

        engine.generate_alerts(align_results=align_results)
        dicts = engine.to_dict_list()

        assert len(dicts) >= 1
        d = dicts[0]
        assert "alert_id" in d
        assert "device_id" in d
        assert "alert_level" in d
        assert d["alert_level"] in ["CRITICAL", "WARNING", "INFO", "NORMAL"]

    def test_description_contains_device_info(self):
        """Test that description includes device and event info."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult("DEV001", "输液泵", 0.3, 5, 8, "PUMP_OVERFLOW", 0.6),
        ]

        alerts = engine.generate_alerts(align_results=align_results)
        assert "输液泵" in alerts[0].description
        assert "DEV001" in alerts[0].description
        assert "PUMP_OVERFLOW" in alerts[0].description

    def test_recommendation_not_empty(self):
        """Test that all alerts have non-empty recommendations."""
        engine = _make_dummy_engine()

        align_results = [
            SequenceAlignmentResult(f"DEV{i:03d}", f"设备{i}", 0.1 + i * 0.05, 1, 12, "TYPE", 0.2)
            for i in range(5)
        ]

        alerts = engine.generate_alerts(align_results=align_results)
        for alert in alerts:
            assert alert.recommendation is not None
            assert len(alert.recommendation) > 0


def _make_dummy_engine() -> AlertRuleEngine:
    """Create an AlertRuleEngine with minimal mock dependencies."""
    device_entries = [
        _make_device_log("DEV001", "输液泵", "WARNING", 10),
        _make_device_log("DEV001", "输液泵", "CRITICAL", 8),
        _make_device_log("DEV002", "心电监护", "NORMAL", 20),
    ]
    event_entries = [
        _make_event("DEV001", "PUMP_FAILURE", 6),
        _make_event("DEV001", "PUMP_OVERFLOW", 12),
        _make_event("DEV002", "LEAD_OFF", 18),
    ]

    aligner = EventSequenceAligner(device_entries, event_entries)
    aligner.compute_all_alignments(hours_window=24)

    correlation_engine = EventCorrelationEngine(device_entries, event_entries)
    correlation_engine.compute_all_correlations()

    spc_engine = EWMABaselineEngine(device_entries, lambda_=0.3, sigma_multiplier=3.0)

    return AlertRuleEngine(aligner, correlation_engine, spc_engine)
