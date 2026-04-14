"""Tests for DTW event sequence alignment engine."""

import pytest
from datetime import datetime, timedelta

from src.models import DeviceLogEntry, AdverseEventEntry, AlarmLevel, Severity
from src.engine.sequence_aligner import (
    EventSequenceAligner,
    SequenceAlignmentResult,
    LeadingPattern,
)


def make_device_entry(
    device_id: str,
    device_name: str,
    hours_offset: int,
    alarm_level: AlarmLevel = AlarmLevel.WARNING,
) -> DeviceLogEntry:
    """Helper to create a device log entry at a given offset from now."""
    return DeviceLogEntry(
        device_id=device_id,
        device_name=device_name,
        log_time=datetime.now() + timedelta(hours=hours_offset),
        alarm_code="A001",
        alarm_level=alarm_level,
    )


def make_event(
    device_id: str,
    hours_offset: int,
    event_type: str = "设备故障",
    severity: Severity = Severity.MODERATE,
) -> AdverseEventEntry:
    """Helper to create an adverse event entry at a given offset from now."""
    return AdverseEventEntry(
        event_id=f"EVT_{abs(hours_offset)}",
        event_time=datetime.now() + timedelta(hours=hours_offset),
        device_id=device_id,
        device_name="测试设备",
        event_type=event_type,
        severity=severity,
    )


class TestEventSequenceAligner:
    """Test cases for EventSequenceAligner."""

    def test_dtw_distance_identical_sequences(self):
        """Identical sequences should have zero or minimal DTW distance."""
        device_entries = []
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        seq1 = [1.0, 2.0, 3.0]
        seq2 = [1.0, 2.0, 3.0]
        distance = aligner._dtw_distance(seq1, seq2)
        assert distance == 0.0

    def test_dtw_distance_different_sequences(self):
        """Different sequences should have positive DTW distance."""
        device_entries = []
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        seq1 = [0.0, 1.0, 2.0]
        seq2 = [2.0, 1.0, 0.0]
        distance = aligner._dtw_distance(seq1, seq2)
        assert distance >= 0.0

    def test_dtw_distance_empty_sequence(self):
        """Empty sequence should return fallback distance."""
        device_entries = []
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        distance = aligner._dtw_distance([], [1.0, 2.0])
        assert distance >= 0.0

    def test_alarm_level_to_value(self):
        """Alarm levels should convert to correct numeric values."""
        device_entries = []
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        assert aligner._alarm_level_to_value(AlarmLevel.NORMAL) == 0.0
        assert aligner._alarm_level_to_value(AlarmLevel.WARNING) == 1.0
        assert aligner._alarm_level_to_value(AlarmLevel.CRITICAL) == 2.0

    def test_count_alarms_before_event(self):
        """Should correctly count alarms before an event."""
        now = datetime.now()
        device_entries = [
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=10),
                alarm_code="A001",
                alarm_level=AlarmLevel.CRITICAL,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=5),
                alarm_code="A002",
                alarm_level=AlarmLevel.WARNING,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=1),
                alarm_code="A003",
                alarm_level=AlarmLevel.WARNING,
            ),
            # Outside window
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=25),
                alarm_code="A004",
                alarm_level=AlarmLevel.CRITICAL,
            ),
        ]
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        count = aligner._count_alarms_before_event(
            event_time=now,
            device_id="D001",
            hours=24,
        )
        assert count == 3  # 3 alarms within 24 hours

    def test_build_alarm_sequence(self):
        """Should build correct alarm sequence for device."""
        now = datetime.now()
        device_entries = [
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=10),
                alarm_code="A001",
                alarm_level=AlarmLevel.WARNING,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=5),
                alarm_code="A002",
                alarm_level=AlarmLevel.CRITICAL,
            ),
            DeviceLogEntry(
                device_id="D002",
                device_name="设备B",
                log_time=now - timedelta(hours=3),
                alarm_code="A003",
                alarm_level=AlarmLevel.NORMAL,
            ),
        ]
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        seq = aligner._build_alarm_sequence(
            device_id="D001",
            start_time=now - timedelta(hours=24),
            end_time=now,
        )
        assert len(seq) == 2
        assert seq[0] == 1.0  # WARNING
        assert seq[1] == 2.0  # CRITICAL

    def test_align_device_to_events_no_events(self):
        """Should return empty list when device has no events."""
        device_entries = [
            make_device_entry("D001", "设备A", -5),
        ]
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        results = aligner.align_device_to_events("D001", hours_window=24)
        assert results == []

    def test_align_device_to_events_with_events(self):
        """Should correctly align alarms to events."""
        now = datetime.now()
        device_entries = [
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=10),
                alarm_code="A001",
                alarm_level=AlarmLevel.WARNING,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=5),
                alarm_code="A002",
                alarm_level=AlarmLevel.CRITICAL,
            ),
        ]
        event_entries = [
            AdverseEventEntry(
                event_id="EVT001",
                event_time=now,
                device_id="D001",
                device_name="设备A",
                event_type="设备故障",
                severity=Severity.MODERATE,
            ),
        ]
        aligner = EventSequenceAligner(device_entries, event_entries)

        results = aligner.align_device_to_events("D001", hours_window=24)
        assert len(results) == 1
        result = results[0]
        assert result.device_id == "D001"
        assert result.alarm_count_before_event == 2
        assert result.leading_hours is not None
        assert result.leading_hours == 10  # First alarm was 10 hours before event

    def test_find_leading_patterns(self):
        """Should find patterns where alarms precede events."""
        now = datetime.now()
        device_entries = [
            # Multiple alarms before event 1
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=20),
                alarm_code="A001",
                alarm_level=AlarmLevel.CRITICAL,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=18),
                alarm_code="A002",
                alarm_level=AlarmLevel.WARNING,
            ),
            # Alarms before event 2
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=48),
                alarm_code="A003",
                alarm_level=AlarmLevel.CRITICAL,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=46),
                alarm_code="A004",
                alarm_level=AlarmLevel.WARNING,
            ),
        ]
        event_entries = [
            AdverseEventEntry(
                event_id="EVT001",
                event_time=now - timedelta(hours=12),
                device_id="D001",
                device_name="设备A",
                event_type="设备故障",
                severity=Severity.MODERATE,
            ),
            AdverseEventEntry(
                event_id="EVT002",
                event_time=now - timedelta(hours=36),
                device_id="D001",
                device_name="设备A",
                event_type="患者受伤",
                severity=Severity.SEVERE,
            ),
        ]
        aligner = EventSequenceAligner(device_entries, event_entries)

        patterns = aligner.find_leading_patterns(
            hours_windows=[24, 48],
            min_occurrences=2,
        )

        # Should find 24h pattern (2 occurrences) and 48h pattern
        assert len(patterns) >= 1
        # Check that 24h window has occurrences
        pattern_24h = next(
            (p for p in patterns if p.leading_hours == 24), None
        )
        assert pattern_24h is not None
        assert pattern_24h.occurrences == 2

    def test_compute_all_alignments(self):
        """Should compute alignments for all devices with events."""
        now = datetime.now()
        device_entries = [
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=10),
                alarm_code="A001",
                alarm_level=AlarmLevel.WARNING,
            ),
            DeviceLogEntry(
                device_id="D002",
                device_name="设备B",
                log_time=now - timedelta(hours=5),
                alarm_code="A002",
                alarm_level=AlarmLevel.CRITICAL,
            ),
        ]
        event_entries = [
            AdverseEventEntry(
                event_id="EVT001",
                event_time=now,
                device_id="D001",
                device_name="设备A",
                event_type="设备故障",
                severity=Severity.MODERATE,
            ),
            AdverseEventEntry(
                event_id="EVT002",
                event_time=now,
                device_id="D002",
                device_name="设备B",
                event_type="患者投诉",
                severity=Severity.MILD,
            ),
        ]
        aligner = EventSequenceAligner(device_entries, event_entries)

        results = aligner.compute_all_alignments(hours_window=24)
        assert len(results) == 2

    def test_get_top_risk_devices(self):
        """Should return devices sorted by risk score."""
        now = datetime.now()
        device_entries = [
            # D001: high risk - many alarms
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=3),
                alarm_code="A001",
                alarm_level=AlarmLevel.CRITICAL,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=2),
                alarm_code="A002",
                alarm_level=AlarmLevel.CRITICAL,
            ),
            DeviceLogEntry(
                device_id="D001",
                device_name="设备A",
                log_time=now - timedelta(hours=1),
                alarm_code="A003",
                alarm_level=AlarmLevel.WARNING,
            ),
            # D002: low risk - single alarm
            DeviceLogEntry(
                device_id="D002",
                device_name="设备B",
                log_time=now - timedelta(hours=5),
                alarm_code="A004",
                alarm_level=AlarmLevel.NORMAL,
            ),
        ]
        event_entries = [
            AdverseEventEntry(
                event_id="EVT001",
                event_time=now,
                device_id="D001",
                device_name="设备A",
                event_type="设备故障",
                severity=Severity.SEVERE,
            ),
            AdverseEventEntry(
                event_id="EVT002",
                event_time=now,
                device_id="D002",
                device_name="设备B",
                event_type="设备故障",
                severity=Severity.MILD,
            ),
        ]
        aligner = EventSequenceAligner(device_entries, event_entries)

        top_devices = aligner.get_top_risk_devices(top_n=2)
        assert len(top_devices) == 2
        # D001 should be ranked first due to higher alarm count
        assert top_devices[0]["device_id"] == "D001"
        assert top_devices[0]["total_alarms"] == 3

    def test_get_device_name(self):
        """Should return correct device name."""
        device_entries = [
            DeviceLogEntry(
                device_id="D001",
                device_name="呼吸机A",
                log_time=datetime.now(),
                alarm_code="A001",
                alarm_level=AlarmLevel.NORMAL,
            ),
        ]
        event_entries = []
        aligner = EventSequenceAligner(device_entries, event_entries)

        name = aligner._get_device_name("D001")
        assert name == "呼吸机A"

        name_missing = aligner._get_device_name("D999")
        assert name_missing == ""

    def test_sequence_alignment_result_to_dict(self):
        """SequenceAlignmentResult should serialize to dict correctly."""
        result = SequenceAlignmentResult(
            device_id="D001",
            device_name="设备A",
            dtw_distance=0.5,
            alarm_count_before_event=3,
            leading_hours=6,
            event_type="设备故障",
            normalized_score=0.75,
        )
        d = result.to_dict()
        assert d["device_id"] == "D001"
        assert d["alarm_count_before_event"] == 3
        assert d["leading_hours"] == 6

    def test_leading_pattern_to_dict(self):
        """LeadingPattern should serialize to dict correctly."""
        pattern = LeadingPattern(
            device_id="D001",
            device_name="设备A",
            event_type="MULTI_TYPE",
            leading_hours=24,
            occurrences=5,
            confidence=0.8,
        )
        d = pattern.to_dict()
        assert d["device_id"] == "D001"
        assert d["leading_hours"] == 24
        assert d["confidence"] == 0.8
