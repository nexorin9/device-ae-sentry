"""Tests for device log adapter."""

import pytest
from datetime import datetime
from pathlib import Path

from src.adapters.device_log_adapter import DeviceSelfTestAdapter
from src.models import AlarmLevel


@pytest.fixture
def sample_csv_path():
    """Path to sample device log CSV."""
    return str(Path(__file__).parent.parent / "data" / "device_self_test_sample.csv")


def test_load_csv_basic(sample_csv_path):
    """Test basic CSV loading."""
    adapter = DeviceSelfTestAdapter()
    entries = adapter.load_csv(sample_csv_path)
    assert len(entries) > 0
    assert all(e.device_id.startswith("DEV") for e in entries)


def test_load_csv_with_date_filter(sample_csv_path):
    """Test loading with date range filter."""
    adapter = DeviceSelfTestAdapter()
    start = datetime(2026, 3, 2)
    end = datetime(2026, 3, 3)
    entries = adapter.load_csv(sample_csv_path, start_date=start, end_date=end)
    for e in entries:
        assert start <= e.log_time <= end


def test_parse_alarm_level():
    """Test alarm level parsing."""
    adapter = DeviceSelfTestAdapter()
    assert adapter._parse_alarm_level("CRITICAL") == AlarmLevel.CRITICAL
    assert adapter._parse_alarm_level("WARNING") == AlarmLevel.WARNING
    assert adapter._parse_alarm_level("NORMAL") == AlarmLevel.NORMAL
    assert adapter._parse_alarm_level("invalid") == AlarmLevel.NORMAL


def test_get_all_device_ids(sample_csv_path):
    """Test getting unique device IDs."""
    adapter = DeviceSelfTestAdapter()
    adapter.load_csv(sample_csv_path)
    device_ids = adapter.get_all_device_ids()
    assert len(device_ids) == 10
    assert "DEV001" in device_ids


def test_get_entries_by_device(sample_csv_path):
    """Test filtering entries by device."""
    adapter = DeviceSelfTestAdapter()
    adapter.load_csv(sample_csv_path)
    entries = adapter.get_entries_by_device("DEV001")
    assert len(entries) == 5
    assert all(e.device_id == "DEV001" for e in entries)


def test_get_entries_by_level(sample_csv_path):
    """Test filtering entries by alarm level."""
    adapter = DeviceSelfTestAdapter()
    adapter.load_csv(sample_csv_path)
    critical_entries = adapter.get_entries_by_level(AlarmLevel.CRITICAL)
    assert len(critical_entries) > 0
    assert all(e.alarm_level == AlarmLevel.CRITICAL for e in critical_entries)


def test_get_critical_count(sample_csv_path):
    """Test critical alarm count."""
    adapter = DeviceSelfTestAdapter()
    adapter.load_csv(sample_csv_path)
    total = adapter.get_critical_count()
    dev001 = adapter.get_critical_count("DEV001")
    assert total >= dev001
    assert dev001 == 2  # DEV001 has 2 CRITICAL alarms


def test_get_warning_count(sample_csv_path):
    """Test warning alarm count."""
    adapter = DeviceSelfTestAdapter()
    adapter.load_csv(sample_csv_path)
    total = adapter.get_warning_count()
    dev001 = adapter.get_warning_count("DEV001")
    assert total >= dev001
    assert dev001 == 2  # DEV001 has 2 WARNING alarms


def test_get_alarm_sequence(sample_csv_path):
    """Test getting alarm sequence for a device."""
    adapter = DeviceSelfTestAdapter()
    adapter.load_csv(sample_csv_path)
    sequence = adapter.get_alarm_sequence("DEV001")
    assert len(sequence) == 5
    # Verify chronological order
    for i in range(len(sequence) - 1):
        assert sequence[i].log_time <= sequence[i + 1].log_time


def test_empty_adapter():
    """Test adapter with no data loaded."""
    adapter = DeviceSelfTestAdapter()
    assert adapter.get_all_device_ids() == []
    assert adapter.get_alarm_sequence("DEV001") == []
    assert adapter.get_critical_count() == 0
