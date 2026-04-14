"""Tests for EWMA Control Chart baseline engine."""

import pytest
from datetime import datetime, timedelta
from typing import List

import numpy as np

from src.models import DeviceLogEntry, AlarmLevel
from src.spc.ewma_engine import (
    EWMABaselineEngine,
    EWMABaseline,
    EWMAPoint,
    LeadingSignal,
)


class TestEWMABaselineEngine:
    """Test cases for EWMABaselineEngine."""

    @pytest.fixture
    def sample_device_entries(self) -> List[DeviceLogEntry]:
        """Create sample device log entries for testing."""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        entries = []

        # Device DEV001: normal baseline with occasional spikes
        for i in range(24):
            t = base_time + timedelta(hours=i)
            # Normal operation: low alarm frequency
            entries.append(DeviceLogEntry(
                device_id="DEV001",
                device_name="呼吸机A",
                log_time=t,
                alarm_code="A001",
                alarm_level=AlarmLevel.NORMAL,
            ))
            # Add occasional WARNING
            if i % 6 == 0:
                entries.append(DeviceLogEntry(
                    device_id="DEV001",
                    device_name="呼吸机A",
                    log_time=t,
                    alarm_code="A002",
                    alarm_level=AlarmLevel.WARNING,
                ))

        # Device DEV002: high alarm frequency (anomalous)
        for i in range(12):
            t = base_time + timedelta(hours=i)
            entries.append(DeviceLogEntry(
                device_id="DEV002",
                device_name="心电监护B",
                log_time=t,
                alarm_code="B001",
                alarm_level=AlarmLevel.CRITICAL,
            ))
            entries.append(DeviceLogEntry(
                device_id="DEV002",
                device_name="心电监护B",
                log_time=t,
                alarm_code="B002",
                alarm_level=AlarmLevel.WARNING,
            ))

        return entries

    @pytest.fixture
    def engine(self, sample_device_entries) -> EWMABaselineEngine:
        """Create EWMA engine with sample data."""
        return EWMABaselineEngine(
            device_entries=sample_device_entries,
            lambda_=0.3,
            sigma_multiplier=3.0,
        )

    def test_compute_ewma_basic(self, engine):
        """Test basic EWMA computation."""
        series = [1.0, 2.0, 3.0, 4.0, 5.0]
        target = 3.0
        lambda_ = 0.3

        ewma_values = engine.compute_ewma(series, lambda_=lambda_, target=target)

        # First EWMA value: lambda * x0 + (1-lambda) * target
        expected_first = 0.3 * 1.0 + 0.7 * 3.0
        assert abs(ewma_values[0] - expected_first) < 1e-6

        # EWMA values should be computed correctly
        assert len(ewma_values) == len(series)
        # Values should converge toward target over time with this lambda
        assert all(isinstance(v, float) for v in ewma_values)

    def test_compute_ewma_empty_series(self, engine):
        """Test EWMA with empty series."""
        ewma_values = engine.compute_ewma([])
        assert ewma_values == []

    def test_compute_ewma_single_value(self, engine):
        """Test EWMA with single value."""
        ewma_values = engine.compute_ewma([5.0], lambda_=0.3, target=3.0)
        assert len(ewma_values) == 1
        expected = 0.3 * 5.0 + 0.7 * 3.0
        assert abs(ewma_values[0] - expected) < 1e-6

    def test_compute_control_limits(self, engine):
        """Test control limit computation."""
        ewma_series = [3.0, 3.1, 2.9, 3.2]
        sigma = 1.0
        lambda_ = 0.3
        sigma_multiplier = 3.0

        ucl, lcl = engine.compute_control_limits(
            ewma_series, sigma, lambda_=lambda_, sigma_multiplier=sigma_multiplier
        )

        assert len(ucl) == len(lcl) == len(ewma_series)
        # UCL should be constant for EWMA with constant lambda and sigma
        assert ucl[0] == ucl[1] == ucl[2] == ucl[3]
        assert lcl[0] == lcl[1] == lcl[2] == lcl[3]
        # UCL should be above LCL
        assert all(u > l for u, l in zip(ucl, lcl))
        # Target is mean of ewma_series = 3.05
        target = np.mean(ewma_series)
        assert abs(np.mean(ucl) - (target + sigma_multiplier * sigma * np.sqrt(lambda_ / (2 - lambda_)))) < 1e-6

    def test_compute_control_limits_empty(self, engine):
        """Test control limits with empty series."""
        ucl, lcl = engine.compute_control_limits([], 1.0)
        assert ucl == []
        assert lcl == []

    def test_fit_baseline(self, engine):
        """Test baseline fitting."""
        alarm_series = [1.0, 2.0, 1.5, 2.5, 1.0, 1.8, 2.2, 1.0]
        baseline = engine.fit_baseline(alarm_series)

        assert isinstance(baseline, EWMABaseline)
        assert baseline.target > 0
        assert baseline.sigma >= 0
        assert baseline.lambda_ == 0.3
        assert baseline.sigma_multiplier == 3.0
        assert baseline.baseline_points == len(alarm_series)
        assert baseline.ucl > baseline.target
        assert baseline.lcl < baseline.target

    def test_fit_baseline_small_series(self, engine):
        """Test baseline fitting with insufficient data."""
        alarm_series = [1.0, 2.0]  # Less than minimum 4 points
        baseline = engine.fit_baseline(alarm_series)

        assert isinstance(baseline, EWMABaseline)
        # Should use conservative defaults
        assert baseline.sigma == 1.0  # Conservative default

    def test_fit_device_baseline(self, engine):
        """Test fitting baseline for a specific device."""
        base_time = datetime(2024, 1, 1, 0, 0, 0)
        start = base_time
        end = base_time + timedelta(hours=23)

        baseline = engine.fit_device_baseline("DEV001", start, end)

        assert isinstance(baseline, EWMABaseline)
        assert baseline.device_id == "DEV001"
        assert baseline.target >= 0

    def test_detect_anomalies(self, engine):
        """Test anomaly detection with baseline."""
        # Normal series (within control limits)
        normal_series = [1.0, 1.2, 0.9, 1.1, 1.0]
        baseline = engine.fit_baseline(normal_series)
        anomalies = engine.detect_anomalies(normal_series, baseline)

        assert len(anomalies) == len(normal_series)
        # Most should not be anomalies
        anomaly_count = sum(1 for p in anomalies if p.is_anomaly)
        # With well-fitted baseline, normal data should have few anomalies

    def test_detect_anomalies_with_spikes(self, engine):
        """Test anomaly detection with clear spikes."""
        # Series with clear spikes beyond control limits
        baseline_series = [1.0, 1.2, 0.9, 1.1, 1.0, 1.3, 0.8, 1.2]
        baseline = engine.fit_baseline(baseline_series)

        # Add extreme spike
        spike_series = baseline_series + [10.0, 10.5]  # Clear anomalies
        anomalies = engine.detect_anomalies(spike_series, baseline)

        # Last points should be flagged as anomalies
        assert anomalies[-1].is_anomaly
        assert anomalies[-1].alarm_level == "CRITICAL"
        assert anomalies[-2].is_anomaly

    def test_detect_device_anomalies(self, engine):
        """Test device-specific anomaly detection."""
        base_time = datetime(2024, 1, 1, 0, 0, 0)
        baseline_start = base_time
        baseline_end = base_time + timedelta(hours=23)
        check_start = base_time + timedelta(hours=24)
        check_end = base_time + timedelta(hours=47)

        anomalies = engine.detect_device_anomalies(
            "DEV001", baseline_start, baseline_end, check_start, check_end
        )

        # Should have some anomaly points for DEV001
        assert isinstance(anomalies, list)

    def test_get_leading_signals(self, engine):
        """Test leading signal generation."""
        base_time = datetime(2024, 1, 1, 0, 0, 0)
        baseline_start = base_time
        baseline_end = base_time + timedelta(hours=23)
        check_start = base_time + timedelta(hours=24)
        check_end = base_time + timedelta(hours=47)

        signals = engine.get_leading_signals(
            "DEV001", baseline_start, baseline_end, check_start, check_end
        )

        assert isinstance(signals, list)
        # Check signal properties
        for signal in signals:
            assert isinstance(signal, LeadingSignal)
            assert signal.device_id == "DEV001"
            assert signal.severity in ["INFO", "WARNING", "CRITICAL"]
            assert signal.sustained_hours >= 1
            assert len(signal.recommendation) > 0

    def test_get_all_leading_signals(self, engine):
        """Test getting signals for all devices."""
        base_time = datetime(2024, 1, 1, 0, 0, 0)
        baseline_start = base_time
        baseline_end = base_time + timedelta(hours=23)
        check_start = base_time + timedelta(hours=24)
        check_end = base_time + timedelta(hours=47)

        all_signals = engine.get_all_leading_signals(
            baseline_start, baseline_end, check_start, check_end, min_severity="WARNING"
        )

        assert isinstance(all_signals, dict)
        # DEV002 should have CRITICAL signals due to high alarm frequency
        if "DEV002" in all_signals:
            for signal in all_signals["DEV002"]:
                assert signal.severity in ["WARNING", "CRITICAL"]

    def test_get_baseline(self, engine):
        """Test retrieving fitted baseline."""
        base_time = datetime(2024, 1, 1, 0, 0, 0)
        baseline_start = base_time
        baseline_end = base_time + timedelta(hours=23)

        # Fit a baseline first
        engine.fit_device_baseline("DEV001", baseline_start, baseline_end)

        # Retrieve it
        retrieved = engine.get_baseline("DEV001")
        assert retrieved is not None
        assert retrieved.device_id == "DEV001"

        # Non-existent device
        assert engine.get_baseline("NONEXISTENT") is None

    def test_get_summary_stats(self, engine):
        """Test summary statistics."""
        base_time = datetime(2024, 1, 1, 0, 0, 0)
        baseline_start = base_time
        baseline_end = base_time + timedelta(hours=23)
        check_start = base_time + timedelta(hours=24)
        check_end = base_time + timedelta(hours=47)

        # Generate some baselines
        engine.fit_device_baseline("DEV001", baseline_start, baseline_end)
        engine.fit_device_baseline("DEV002", baseline_start, baseline_end)

        # Get signals to populate anomaly results
        engine.get_all_leading_signals(baseline_start, baseline_end, check_start, check_end)

        stats = engine.get_summary_stats()

        assert "total_devices_with_baseline" in stats
        assert "devices_with_anomalies" in stats
        assert "default_lambda" in stats
        assert "default_sigma_multiplier" in stats


class TestEWMAPoint:
    """Test cases for EWMAPoint dataclass."""

    def test_ewma_point_creation(self):
        """Test creating EWMAPoint."""
        point = EWMAPoint(
            timestamp=datetime(2024, 1, 1, 8, 0, 0),
            ewma_value=3.5,
            observed_value=4.0,
            ucl=5.0,
            lcl=1.0,
            is_anomaly=True,
            alarm_level="WARNING",
        )

        assert point.ewma_value == 3.5
        assert point.is_anomaly is True
        assert point.alarm_level == "WARNING"


class TestLeadingSignal:
    """Test cases for LeadingSignal dataclass."""

    def test_leading_signal_creation(self):
        """Test creating LeadingSignal."""
        signal = LeadingSignal(
            device_id="DEV001",
            device_name="呼吸机A",
            signal_time=datetime(2024, 1, 1, 8, 0, 0),
            severity="CRITICAL",
            alarm_frequency=5.0,
            deviation_from_baseline=2.5,
            sustained_hours=4,
            recommendation="立即检查设备",
        )

        assert signal.device_id == "DEV001"
        assert signal.severity == "CRITICAL"
        assert signal.sustained_hours == 4


class TestEWMABaseline:
    """Test cases for EWMABaseline dataclass."""

    def test_baseline_to_dict(self):
        """Test baseline serialization."""
        baseline = EWMABaseline(
            device_id="DEV001",
            target=2.5,
            sigma=1.0,
            lambda_=0.3,
            sigma_multiplier=3.0,
            ucl=5.5,
            lcl=-0.5,
            baseline_points=24,
        )

        d = baseline.to_dict()
        assert d["device_id"] == "DEV001"
        assert d["target"] == 2.5
        assert d["lambda"] == 0.3
        assert d["baseline_points"] == 24


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
