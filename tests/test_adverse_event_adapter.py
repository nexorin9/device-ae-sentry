"""Tests for adverse event adapter."""

import pytest
from datetime import datetime
from pathlib import Path

from src.adapters.adverse_event_adapter import AdverseEventAdapter
from src.models import Severity


@pytest.fixture
def sample_csv_path():
    """Path to sample adverse event CSV."""
    return str(Path(__file__).parent.parent / "data" / "adverse_event_sample.csv")


def test_load_csv_basic(sample_csv_path):
    """Test basic CSV loading."""
    adapter = AdverseEventAdapter()
    entries = adapter.load_csv(sample_csv_path)
    assert len(entries) > 0
    assert all(e.event_id.startswith("AE") for e in entries)


def test_load_csv_with_date_filter(sample_csv_path):
    """Test loading with date range filter."""
    adapter = AdverseEventAdapter()
    start = datetime(2026, 3, 2)
    end = datetime(2026, 3, 3, 23, 59)
    entries = adapter.load_csv(sample_csv_path, start_date=start, end_date=end)
    for e in entries:
        assert start <= e.event_time <= end


def test_parse_severity():
    """Test severity parsing."""
    adapter = AdverseEventAdapter()
    assert adapter._parse_severity("危急") == Severity.SEVERE
    assert adapter._parse_severity("严重") == Severity.MODERATE
    assert adapter._parse_severity("一般") == Severity.MILD
    assert adapter._parse_severity("invalid") == Severity.MILD


def test_get_all_event_ids(sample_csv_path):
    """Test getting unique event IDs."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    event_ids = adapter.get_all_event_ids()
    assert len(event_ids) == 8
    assert "AE001" in event_ids


def test_get_events_by_device(sample_csv_path):
    """Test filtering events by device."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    events = adapter.get_events_by_device("DEV003")
    assert len(events) == 2
    assert all(e.device_id == "DEV003" for e in events)


def test_get_events_by_severity(sample_csv_path):
    """Test getting events grouped by severity."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    by_severity = adapter.get_events_by_severity()
    assert "SEVERE" in by_severity
    assert "MODERATE" in by_severity
    assert "MILD" in by_severity


def test_get_entries_by_level(sample_csv_path):
    """Test filtering entries by severity level."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    severe_entries = adapter.get_entries_by_level(Severity.SEVERE)
    assert len(severe_entries) > 0
    assert all(e.severity == Severity.SEVERE for e in severe_entries)


def test_get_severe_count(sample_csv_path):
    """Test severe event count."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    total = adapter.get_severe_count()
    dev003 = adapter.get_severe_count("DEV003")
    assert total >= dev003


def test_get_moderate_count(sample_csv_path):
    """Test moderate event count."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    total = adapter.get_moderate_count()
    assert total > 0


def test_get_total_count(sample_csv_path):
    """Test total event count."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    assert adapter.get_total_count() == 8


def test_get_event_sequence_before(sample_csv_path):
    """Test getting event sequence before a given time."""
    adapter = AdverseEventAdapter()
    adapter.load_csv(sample_csv_path)
    # DEV003 had events on 2026-03-02 13:00 and 2026-03-03 15:00
    ref_time = datetime(2026, 3, 3, 16, 0)
    sequence = adapter.get_event_sequence_before("DEV003", ref_time, hours=48)
    assert len(sequence) >= 1
    # Verify chronological order
    for i in range(len(sequence) - 1):
        assert sequence[i].event_time <= sequence[i + 1].event_time


def test_empty_adapter():
    """Test adapter with no data loaded."""
    adapter = AdverseEventAdapter()
    assert adapter.get_all_event_ids() == []
    assert adapter.get_events_by_device("DEV001") == []
    assert adapter.get_severe_count() == 0
