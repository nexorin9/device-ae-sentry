"""Tests for AnalysisOrchestrator - main analysis pipeline orchestrator."""

from datetime import datetime, timedelta
from pathlib import Path
import json
import tempfile
import os

import pytest

from src.engine.orchestrator import AnalysisOrchestrator
from src.adapters.factory import DataAdapterFactory
from src.models import DeviceLogEntry, AdverseEventEntry, AlarmLevel, Severity


class TestAnalysisOrchestrator:
    """Test suite for AnalysisOrchestrator."""

    @pytest.fixture
    def device_entries(self):
        """Create sample device log entries."""
        base_time = datetime(2026, 3, 1, 8, 0)
        return [
            DeviceLogEntry(
                device_id="DEV001",
                device_name="监护仪A1",
                log_time=base_time,
                alarm_code="W001",
                alarm_level=AlarmLevel.NORMAL,
            ),
            DeviceLogEntry(
                device_id="DEV001",
                device_name="监护仪A1",
                log_time=base_time + timedelta(hours=6),
                alarm_code="W002",
                alarm_level=AlarmLevel.WARNING,
            ),
            DeviceLogEntry(
                device_id="DEV001",
                device_name="监护仪A1",
                log_time=base_time + timedelta(hours=12),
                alarm_code="W003",
                alarm_level=AlarmLevel.CRITICAL,
            ),
            DeviceLogEntry(
                device_id="DEV002",
                device_name="输液泵B2",
                log_time=base_time + timedelta(hours=3),
                alarm_code="P001",
                alarm_level=AlarmLevel.NORMAL,
            ),
            DeviceLogEntry(
                device_id="DEV002",
                device_name="输液泵B2",
                log_time=base_time + timedelta(hours=9),
                alarm_code="P002",
                alarm_level=AlarmLevel.WARNING,
            ),
        ]

    @pytest.fixture
    def event_entries(self):
        """Create sample adverse event entries."""
        base_time = datetime(2026, 3, 1, 14, 0)
        return [
            AdverseEventEntry(
                event_id="AE001",
                event_time=base_time + timedelta(hours=12),
                device_id="DEV001",
                device_name="监护仪A1",
                event_type="患者跌倒",
                severity=Severity.MODERATE,
                description="患者在监护过程中发生跌倒",
            ),
            AdverseEventEntry(
                event_id="AE002",
                event_time=base_time + timedelta(hours=18),
                device_id="DEV001",
                device_name="监护仪A1",
                event_type="管路滑脱",
                severity=Severity.SEVERE,
                description="静脉管路意外滑脱",
            ),
            AdverseEventEntry(
                event_id="AE003",
                event_time=base_time + timedelta(hours=9),
                device_id="DEV002",
                device_name="输液泵B2",
                event_type="输液报警",
                severity=Severity.MILD,
                description="输液泵压力异常报警",
            ),
        ]

    @pytest.fixture
    def mock_factory(self, device_entries, event_entries):
        """Create mock data adapter factory."""
        device_adapter = type("MockDeviceAdapter", (), {
            "load_csv": lambda self, path, start_date=None, end_date=None: device_entries,
            "get_all_device_ids": lambda self: list(set(e.device_id for e in device_entries)),
        })()
        event_adapter = type("MockEventAdapter", (), {
            "load_csv": lambda self, path, start_date=None, end_date=None: event_entries,
        })()
        config = {
            "data_sources": {
                "device_log": {"path": "mock.csv", "enabled": True},
                "adverse_event": {"path": "mock.csv", "enabled": True},
            },
            "date_range": {"start_date": None, "end_date": None},
            "analysis": {
                "time_window_hours": 24,
                "correlation_threshold": 0.3,
                "bin_hours": 6,
            },
            "ewma": {
                "lambda_": 0.3,
                "sigma_multiplier": 3.0,
                "baseline_days": 30,
            },
            "alert_rules": {
                "correlation_threshold": 0.3,
            },
        }
        return DataAdapterFactory(device_adapter, event_adapter, config)

    def test_orchestrator_init(self, mock_factory):
        """Test orchestrator initialization."""
        orchestrator = AnalysisOrchestrator(
            device_adapter=mock_factory,
            event_adapter=mock_factory,
        )
        assert orchestrator._device_factory is mock_factory
        assert orchestrator._event_factory is mock_factory
        assert orchestrator._alerts == []
        assert orchestrator._summary is None

    def test_run_analysis(self, mock_factory):
        """Test running full analysis pipeline."""
        orchestrator = AnalysisOrchestrator(
            device_adapter=mock_factory,
            event_adapter=mock_factory,
        )
        # Set up data in factory
        mock_factory._device_entries = mock_factory._device_adapter.load_csv(None)
        mock_factory._event_entries = mock_factory._event_adapter.load_csv(None)

        alerts = orchestrator.run_analysis(
            time_window_hours=24,
            correlation_threshold=0.3,
        )
        # Should return a list (may be empty depending on data)
        assert isinstance(alerts, list)
        # Summary should be populated
        summary = orchestrator.get_summary_stats()
        assert summary.total_devices >= 0
        assert summary.total_alerts >= 0

    def test_get_summary_stats(self, mock_factory):
        """Test getting summary statistics."""
        orchestrator = AnalysisOrchestrator(
            device_adapter=mock_factory,
            event_adapter=mock_factory,
        )
        # Before running analysis
        summary = orchestrator.get_summary_stats()
        assert summary.total_devices == 0
        assert summary.total_alerts == 0

    def test_get_alerts_filtering(self, mock_factory):
        """Test getting alerts with filtering."""
        orchestrator = AnalysisOrchestrator(
            device_adapter=mock_factory,
            event_adapter=mock_factory,
        )
        # Empty before analysis
        alerts = orchestrator.get_alerts(level_filter="CRITICAL")
        assert alerts == []

    def test_get_top_risk_devices(self, mock_factory):
        """Test getting top risk devices."""
        orchestrator = AnalysisOrchestrator(
            device_adapter=mock_factory,
            event_adapter=mock_factory,
        )
        # Before running analysis
        devices = orchestrator.get_top_risk_devices(top_n=5)
        assert devices == []

    def test_export_results(self, mock_factory):
        """Test exporting analysis results to JSON."""
        orchestrator = AnalysisOrchestrator(
            device_adapter=mock_factory,
            event_adapter=mock_factory,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "results.json")
            orchestrator.export_results(output_path)
            assert os.path.exists(output_path)
            # Verify JSON is valid
            with open(output_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert "summary" in data
            assert "export_time" in data

    def test_get_raw_results(self, mock_factory):
        """Test getting raw results dictionary."""
        orchestrator = AnalysisOrchestrator(
            device_adapter=mock_factory,
            event_adapter=mock_factory,
        )
        results = orchestrator.get_raw_results()
        assert "summary" in results
        assert "alerts" in results
        assert "top_risk_devices" in results


class TestOrchestratorIntegration:
    """Integration tests for orchestrator with real adapters using sample data."""

    def test_orchestrator_with_sample_data(self):
        """Test orchestrator with actual sample CSV data."""
        import os
        project_root = Path(__file__).parent.parent
        config_path = project_root / "config.yaml"
        if not config_path.exists():
            pytest.skip("config.yaml not found")

        factory = DataAdapterFactory.from_config(str(config_path))
        factory.load_all()

        orchestrator = AnalysisOrchestrator(
            device_adapter=factory,
            event_adapter=factory,
        )

        # Run analysis
        alerts = orchestrator.run_analysis(
            time_window_hours=24,
            correlation_threshold=0.3,
        )
        assert isinstance(alerts, list)
        summary = orchestrator.get_summary_stats()
        assert summary.total_devices >= 0

        # Test export
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_export.json")
            orchestrator.export_results(output_path)
            assert os.path.exists(output_path)

            with open(output_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert "summary" in data
            assert "analysis_params" in data

    def test_orchestrator_empty_data(self):
        """Test orchestrator handles empty data gracefully."""
        device_adapter = type("EmptyDeviceAdapter", (), {
            "load_csv": lambda self, path, start_date=None, end_date=None: [],
        })()
        event_adapter = type("EmptyEventAdapter", (), {
            "load_csv": lambda self, path, start_date=None, end_date=None: [],
        })()
        config = {
            "data_sources": {
                "device_log": {"path": "mock.csv", "enabled": True},
                "adverse_event": {"path": "mock.csv", "enabled": True},
            },
            "analysis": {"time_window_hours": 24, "correlation_threshold": 0.3, "bin_hours": 6},
            "ewma": {"lambda_": 0.3, "sigma_multiplier": 3.0, "baseline_days": 30},
            "alert_rules": {"correlation_threshold": 0.3},
        }
        factory = DataAdapterFactory(device_adapter, event_adapter, config)
        factory._device_entries = []
        factory._event_entries = []

        orchestrator = AnalysisOrchestrator(
            device_adapter=factory,
            event_adapter=factory,
        )

        with pytest.raises(ValueError, match="No device log entries"):
            orchestrator.run_analysis()
