"""Analysis orchestrator - chains data loading, alignment, SPC, and alert generation."""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional

from ..adapters.factory import DataAdapterFactory
from ..models import AlertRecord, AnalysisSummary, DeviceLogEntry, AdverseEventEntry
from ..engine.sequence_aligner import EventSequenceAligner
from ..engine.correlation_engine import EventCorrelationEngine
from ..spc.ewma_engine import EWMABaselineEngine
from ..engine.alert_rule_engine import AlertRuleEngine
from ..reporting.llm_explainer import LLMExplanationGenerator, load_llm_explainer_from_config


class AnalysisOrchestrator:
    """Orchestrates the full analysis pipeline.

    Chains: data loading → sequence alignment → correlation analysis
            → EWMA SPC → alert rule engine → output
    """

    def __init__(
        self,
        device_adapter,  # DataAdapterFactory
        event_adapter,  # DataAdapterFactory
    ):
        """Initialize orchestrator with data adapters.

        Args:
            device_adapter: DataAdapterFactory instance with loaded data
            event_adapter: DataAdapterFactory instance with loaded data
        """
        self._device_factory = device_adapter
        self._event_factory = event_adapter

        # Data entries (set during run_analysis)
        self._device_entries: List[DeviceLogEntry] = []
        self._event_entries: List[AdverseEventEntry] = []

        # Engine instances (created during run_analysis)
        self._aligner: Optional[EventSequenceAligner] = None
        self._correlation_engine: Optional[EventCorrelationEngine] = None
        self._spc_engine: Optional[EWMABaselineEngine] = None
        self._alert_engine: Optional[AlertRuleEngine] = None

        # Results
        self._alerts: List[AlertRecord] = []
        self._summary: Optional[AnalysisSummary] = None
        self._analysis_params: Dict[str, Any] = {}

    def _get_date_range(self) -> tuple:
        """Get date range from config for SPC baseline fitting.

        Returns:
            Tuple of (baseline_start, baseline_end, check_start, check_end)
        """
        config = self._device_factory.get_config()
        date_range = config.get("date_range", {})
        ewma_config = config.get("ewma", {})

        # Parse dates or use defaults
        if date_range.get("start_date"):
            check_start = datetime.strptime(date_range["start_date"], "%Y-%m-%d")
        else:
            check_start = datetime.now() - timedelta(days=30)

        if date_range.get("end_date"):
            check_end = datetime.strptime(date_range["end_date"], "%Y-%m-%d")
        else:
            check_end = datetime.now()

        # Baseline is the period before check_start (use ewma baseline_days or default 60 days)
        baseline_days = ewma_config.get("baseline_days", 60)
        baseline_start = check_start - timedelta(days=baseline_days)
        baseline_end = check_start

        return baseline_start, baseline_end, check_start, check_end

    def run_analysis(
        self,
        time_window_hours: Optional[int] = None,
        correlation_threshold: Optional[float] = None,
    ) -> List[AlertRecord]:
        """Run the full analysis pipeline.

        Args:
            time_window_hours: Hours to look back for alarm-event alignment
                              (uses config default if None)
            correlation_threshold: Minimum correlation to flag (uses config default if None)

        Returns:
            List of generated AlertRecord objects
        """
        # Get analysis parameters from config
        analysis_params = self._device_factory.get_analysis_params()
        ewma_params = self._device_factory.get_ewma_params()
        alert_rules = self._device_factory.get_alert_rules()

        if time_window_hours is None:
            time_window_hours = analysis_params.get("time_window_hours", 24)
        if correlation_threshold is None:
            correlation_threshold = alert_rules.get("correlation_threshold", 0.3)

        self._analysis_params = {
            "time_window_hours": time_window_hours,
            "correlation_threshold": correlation_threshold,
        }

        # Step 1: Get loaded data
        self._device_entries = self._device_factory.get_device_entries()
        self._event_entries = self._event_factory.get_event_entries()

        if not self._device_entries:
            raise ValueError("No device log entries loaded. Check data source configuration.")
        if not self._event_entries:
            raise ValueError("No adverse event entries loaded. Check data source configuration.")

        # Step 2: Initialize engines
        self._aligner = EventSequenceAligner(
            device_entries=self._device_entries,
            event_entries=self._event_entries,
        )
        self._correlation_engine = EventCorrelationEngine(
            device_entries=self._device_entries,
            event_entries=self._event_entries,
            bin_hours=analysis_params.get("bin_hours", 6),
        )
        self._spc_engine = EWMABaselineEngine(
            device_entries=self._device_entries,
            lambda_=ewma_params.get("lambda", 0.3),
            sigma_multiplier=ewma_params.get("sigma_multiplier", 3.0),
        )

        # Step 3: Compute sequence alignments
        self._aligner.compute_all_alignments(hours_window=time_window_hours)

        # Step 4: Compute correlations
        self._correlation_engine.compute_all_correlations()

        # Step 5: Get date range for SPC
        baseline_start, baseline_end, check_start, check_end = self._get_date_range()

        # Step 6: Get SPC leading signals
        spc_signals = self._spc_engine.get_all_leading_signals(
            baseline_start=baseline_start,
            baseline_end=baseline_end,
            check_start=check_start,
            check_end=check_end,
            min_severity="INFO",
        )

        # Step 7: Initialize alert engine and generate alerts
        self._alert_engine = AlertRuleEngine(
            aligner=self._aligner,
            correlation_engine=self._correlation_engine,
            spc_engine=self._spc_engine,
        )

        align_results = self._aligner.get_alignment_results()
        self._alerts = self._alert_engine.generate_alerts(
            align_results=align_results,
            spc_signals=spc_signals,
        )

        # Step 8: Compute summary stats
        self._summary = self._alert_engine.get_summary_stats()

        return self._alerts

    def get_summary_stats(self) -> AnalysisSummary:
        """Get analysis summary statistics.

        Returns:
            AnalysisSummary with counts of devices, alerts, etc.
        """
        if self._summary is None:
            # Run analysis if not already run
            if self._alerts:
                self._summary = self._alert_engine.get_summary_stats()
            else:
                # Return empty summary
                return AnalysisSummary(
                    total_devices=0,
                    total_alerts=0,
                    critical_alerts=0,
                    warning_alerts=0,
                    info_alerts=0,
                    devices_with_correlation=0,
                )
        return self._summary

    def get_alerts(
        self,
        level_filter: Optional[str] = None,
        top_n: Optional[int] = None,
    ) -> List[AlertRecord]:
        """Get generated alerts with optional filtering.

        Args:
            level_filter: Filter by alert level ("CRITICAL", "WARNING", "INFO", "NORMAL")
            top_n: Return only top N ranked alerts

        Returns:
            List of AlertRecord objects
        """
        if self._alert_engine is None:
            return []

        alerts = self._alerts

        if level_filter:
            alerts = self._alert_engine.filter_by_severity(level_filter)

        if top_n is not None:
            alerts = alerts[:top_n]

        return alerts

    def get_top_risk_devices(self, top_n: int = 10) -> List[Dict[str, Any]]:
        """Get top risk devices based on alignment and correlation analysis.

        Args:
            top_n: Number of top devices to return

        Returns:
            List of device risk dictionaries
        """
        if self._aligner is None:
            return []

        return self._aligner.get_top_risk_devices(top_n=top_n)

    def rank_devices(self, top_n: int = 20) -> List[Dict[str, Any]]:
        """Get device safety ranking with normalized risk scores (0-100) and trend data.

        Enriches the alignment-based device list with:
        - risk_score: int 0-100 (normalized from max_score)
        - alarm_count: total alarms before associated events
        - correlated_events: number of associated adverse events
        - trend_data: 30-day daily alarm frequency for sparkline charts

        Args:
            top_n: Number of devices to return

        Returns:
            List of enriched device dictionaries sorted by risk_score desc
        """
        raw = self.get_top_risk_devices(top_n=top_n)
        if not raw:
            return []

        # Normalize max_score to 0-100 risk_score
        max_s = max(d.get("max_score", 0.0) for d in raw) or 1.0
        for device in raw:
            score_norm = int(round(device.get("max_score", 0.0) / max_s * 100))
            device["risk_score"] = score_norm
            device["alarm_count"] = device.get("total_alarms", 0)
            device["correlated_events"] = device.get("event_count", 0)
            # Populate 30-day trend data
            device["trend_data"] = self._compute_device_trend(
                device["device_id"], days=30
            )

        return raw

    def _compute_device_trend(self, device_id: str, days: int = 30) -> Dict[str, Any]:
        """Compute daily alarm counts for a device over the past N days.

        Args:
            device_id: Device identifier
            days: Number of days to compute

        Returns:
            Dict with 'labels' (date strings) and 'alarm_counts' (list of ints)
        """
        if not self._device_entries:
            return {"labels": [], "alarm_counts": []}

        from collections import defaultdict

        # Determine reference end date from device entries or now
        all_times = [e.log_time for e in self._device_entries if e.device_id == device_id]
        if all_times:
            end_date = max(all_times).replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            end_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        start_date = end_date - timedelta(days=days - 1)

        daily_counts: Dict[str, int] = defaultdict(int)
        for entry in self._device_entries:
            if entry.device_id != device_id:
                continue
            day_key = entry.log_time.strftime("%m-%d")
            entry_day = entry.log_time.replace(hour=0, minute=0, second=0, microsecond=0)
            if start_date <= entry_day <= end_date:
                daily_counts[day_key] += 1

        labels = []
        counts = []
        cur = start_date
        for _ in range(days):
            label = cur.strftime("%m-%d")
            labels.append(label)
            counts.append(daily_counts.get(label, 0))
            cur += timedelta(days=1)

        return {"labels": labels, "alarm_counts": counts}

    def get_correlation_summary(self) -> Dict[str, Any]:
        """Get correlation analysis summary.

        Returns:
            Dictionary with correlation statistics
        """
        if self._correlation_engine is None:
            return {}
        return self._correlation_engine.get_summary_stats()

    def get_spc_summary(self) -> Dict[str, Any]:
        """Get SPC/EWMA analysis summary.

        Returns:
            Dictionary with SPC statistics
        """
        if self._spc_engine is None:
            return {}
        return self._spc_engine.get_summary_stats()

    def export_results(self, output_path: str) -> None:
        """Export analysis results to JSON file.

        Args:
            output_path: Path to output JSON file
        """
        results = {
            "analysis_params": self._analysis_params,
            "summary": {
                "total_devices": self._summary.total_devices if self._summary else 0,
                "total_alerts": self._summary.total_alerts if self._summary else 0,
                "critical_alerts": self._summary.critical_alerts if self._summary else 0,
                "warning_alerts": self._summary.warning_alerts if self._summary else 0,
                "info_alerts": self._summary.info_alerts if self._summary else 0,
                "devices_with_correlation": self._summary.devices_with_correlation if self._summary else 0,
            },
            "top_risk_devices": self.get_top_risk_devices(top_n=20),
            "device_rankings": self.rank_devices(top_n=20),
            "correlation_summary": self.get_correlation_summary(),
            "spc_summary": self.get_spc_summary(),
            "alerts": self._alert_engine.to_dict_list() if self._alert_engine else [],
            "export_time": datetime.now().isoformat(),
        }

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2, default=str)

    def get_raw_results(self) -> Dict[str, Any]:
        """Get raw analysis results as a dictionary (for CLI output).

        Returns:
            Dictionary with all analysis results
        """
        return {
            "summary": {
                "total_devices": self._summary.total_devices if self._summary else 0,
                "total_alerts": self._summary.total_alerts if self._summary else 0,
                "critical_alerts": self._summary.critical_alerts if self._summary else 0,
                "warning_alerts": self._summary.warning_alerts if self._summary else 0,
                "info_alerts": self._summary.info_alerts if self._summary else 0,
                "devices_with_correlation": self._summary.devices_with_correlation if self._summary else 0,
            },
            "top_risk_devices": self.get_top_risk_devices(top_n=20),
            "device_rankings": self.rank_devices(top_n=20),
            "alerts": self._alert_engine.to_dict_list() if self._alert_engine else [],
        }

    def generate_llm_explanations(
        self,
        alerts: Optional[List[AlertRecord]] = None,
        api_key: Optional[str] = None,
        model: str = "gpt-4",
        rate_limit_seconds: float = 1.0,
    ) -> List[AlertRecord]:
        """Generate LLM explanations for alerts.

        Args:
            alerts: List of alerts to explain. If None, uses current alerts.
            api_key: OpenAI API key. If None, reads from env or config.
            model: LLM model to use.
            rate_limit_seconds: Delay between API calls.

        Returns:
            List of alerts with recommendation field populated by LLM
        """
        if alerts is None:
            alerts = self._alerts

        if not alerts:
            return alerts

        # Create LLM generator
        generator = LLMExplanationGenerator(api_key=api_key or "", model=model)

        if not generator.is_available:
            # Return alerts with placeholder explanations
            for alert in alerts:
                if not alert.recommendation:
                    alert.recommendation = (
                        f"[LLM说明待生成] 设备{alert.device_name}告警与{alert.event_type}相关，"
                        f"请配置OPENAI_API_KEY环境变量以获取详细归因分析。"
                    )
            return alerts

        # Generate explanations
        results = generator.batch_generate_explain(alerts, rate_limit_seconds)

        # Update alerts with explanations
        result_map = {r.alert_id: r for r in results}
        for alert in alerts:
            result = result_map.get(alert.alert_id)
            if result:
                alert.recommendation = result.explanation

        return alerts

    def enrich_with_llm_explanations(
        self,
        config: Dict[str, Any],
        alerts: Optional[List[AlertRecord]] = None,
    ) -> List[AlertRecord]:
        """Enrich alerts with LLM explanations from config.

        Args:
            config: Configuration dict with 'llm' section
            alerts: List of alerts to explain. If None, uses current alerts.

        Returns:
            List of alerts with LLM explanations
        """
        if alerts is None:
            alerts = self._alerts

        if not alerts:
            return alerts

        llm_config = config.get("llm", {})
        if not llm_config.get("enabled", False):
            return self.generate_llm_explanations(alerts=alerts, api_key="")

        api_key = llm_config.get("api_key", "") or os.environ.get("OPENAI_API_KEY", "")
        model = llm_config.get("model", "gpt-4")
        rate_limit = 1.0

        return self.generate_llm_explanations(
            alerts=alerts,
            api_key=api_key,
            model=model,
            rate_limit_seconds=rate_limit,
        )
