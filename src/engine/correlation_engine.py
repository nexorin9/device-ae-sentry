"""Event correlation engine for computing relationships between device alarms and adverse events."""

from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional, Any
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from scipy import stats

from ..models import DeviceLogEntry, AdverseEventEntry, AlarmLevel


@dataclass
class CorrelationResult:
    """Result of computing correlation between device alarms and adverse events."""

    device_id: str
    device_name: str
    event_type: str
    pearson_r: float
    p_value: float
    alarm_count: int
    event_count: int
    time_series_length: int
    is_significant: bool
    risk_score: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "event_type": self.event_type,
            "pearson_r": round(self.pearson_r, 4),
            "p_value": round(self.p_value, 4),
            "alarm_count": self.alarm_count,
            "event_count": self.event_count,
            "time_series_length": self.time_series_length,
            "is_significant": self.is_significant,
            "risk_score": round(self.risk_score, 4),
        }


class DeviceRiskRanking:
    """Risk ranking for a device across multiple event types."""

    def __init__(
        self,
        device_id: str,
        device_name: str,
        correlations: List[CorrelationResult],
    ):
        self.device_id = device_id
        self.device_name = device_name
        self.correlations = correlations
        # Aggregate risk score: weighted by correlation strength and significance
        self.aggregate_risk = self._compute_aggregate_risk()

    def _compute_aggregate_risk(self) -> float:
        """Compute aggregate risk score across all event type correlations."""
        if not self.correlations:
            return 0.0

        total_score = 0.0
        for corr in self.correlations:
            # Weight by correlation strength and statistical significance
            weight = 1.0 if corr.is_significant else 0.3
            total_score += abs(corr.pearson_r) * weight * corr.risk_score

        return min(total_score / len(self.correlations), 1.0) if self.correlations else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "aggregate_risk": round(self.aggregate_risk, 4),
            "correlation_count": len(self.correlations),
            "significant_correlations": sum(1 for c in self.correlations if c.is_significant),
            "correlations": [c.to_dict() for c in self.correlations],
        }


class EventCorrelationEngine:
    """Computes statistical correlations between device alarm patterns and adverse events.

    Uses time-series binning and Pearson correlation to detect when elevated
    device alarm frequency precedes or coincides with increased adverse event rates.
    """

    def __init__(
        self,
        device_entries: List[DeviceLogEntry],
        event_entries: List[AdverseEventEntry],
        bin_hours: int = 6,
    ):
        """Initialize correlation engine.

        Args:
            device_entries: List of device log entries
            event_entries: List of adverse event entries
            bin_hours: Default time bin size in hours for time-series analysis
        """
        self._device_entries = device_entries
        self._event_entries = event_entries
        self._bin_hours = bin_hours
        self._correlation_results: List[CorrelationResult] = []
        self._device_rankings: List[DeviceRiskRanking] = []

    def _alarm_level_weight(self, level: AlarmLevel) -> float:
        """Convert alarm level to numeric weight for frequency calculation.

        Args:
            level: Alarm level enum

        Returns:
            Numeric weight (NORMAL=0, WARNING=1, CRITICAL=2)
        """
        if level == AlarmLevel.CRITICAL:
            return 2.0
        elif level == AlarmLevel.WARNING:
            return 1.0
        return 0.0

    def _build_time_series(
        self,
        device_id: str,
        event_type: Optional[str],
        bin_hours: int,
    ) -> Tuple[List[float], List[float], int, int]:
        """Build paired time series of alarm frequencies and event counts.

        Bins the observation period into time windows and counts alarms
        and events in each bin.

        Args:
            device_id: Device identifier
            event_type: Event type to filter for (None = all event types)
            bin_hours: Size of each time bin in hours

        Returns:
            Tuple of (alarm_counts, event_counts, total_alarms, total_events)
        """
        if not self._device_entries or not self._event_entries:
            return [], [], 0, 0

        # Get device entries for this device
        device_logs = [e for e in self._device_entries if e.device_id == device_id]
        if not device_logs:
            return [], [], 0, 0

        # Filter events for this device (and optionally by event type)
        device_events = [
            e for e in self._event_entries
            if e.device_id == device_id
        ]
        if event_type:
            device_events = [e for e in device_events if e.event_type == event_type]

        if not device_events:
            return [], [], 0, 0

        # Determine time range
        all_times = [e.log_time for e in device_logs] + [e.event_time for e in device_events]
        min_time = min(all_times)
        max_time = max(all_times)

        # Create time bins
        current = min_time
        alarm_bins: Dict[datetime, float] = defaultdict(float)
        event_bins: Dict[datetime, int] = defaultdict(int)

        while current <= max_time:
            bin_start = current
            bin_end = current + timedelta(hours=bin_hours)

            # Count alarms in this bin (weighted by severity)
            for log in device_logs:
                if bin_start <= log.log_time < bin_end:
                    alarm_bins[bin_start] += self._alarm_level_weight(log.alarm_level)

            # Count events in this bin
            for event in device_events:
                if bin_start <= event.event_time < bin_end:
                    event_bins[bin_start] += 1

            current = bin_end

        # Get sorted bin starts
        all_bins = sorted(set(alarm_bins.keys()) | set(event_bins.keys()))

        alarm_series = [alarm_bins[b] for b in all_bins]
        event_series = [event_bins[b] for b in all_bins]

        total_alarms = int(sum(alarm_series))
        total_events = len(device_events)

        return alarm_series, event_series, total_alarms, total_events

    def _get_device_name(self, device_id: str) -> str:
        """Get device name from device entries.

        Args:
            device_id: Device identifier

        Returns:
            Device name or empty string
        """
        for entry in self._device_entries:
            if entry.device_id == device_id:
                return entry.device_name
        return ""

    def _get_all_event_types(self) -> List[str]:
        """Get list of all unique event types in the data.

        Returns:
            List of unique event type strings
        """
        return list(set(e.event_type for e in self._event_entries if e.event_type))

    def compute_correlation(
        self,
        device_id: str,
        event_type: Optional[str] = None,
        bin_hours: Optional[int] = None,
    ) -> Optional[CorrelationResult]:
        """Compute correlation between device alarm frequency and adverse event rate.

        Args:
            device_id: Device identifier
            event_type: Specific event type to analyze (None = all types)
            bin_hours: Time bin size (uses default if not specified)

        Returns:
            CorrelationResult or None if insufficient data
        """
        if bin_hours is None:
            bin_hours = self._bin_hours

        alarm_series, event_series, alarm_count, event_count = self._build_time_series(
            device_id, event_type, bin_hours
        )

        # Need minimum data points for meaningful correlation
        min_bins = 4
        if len(alarm_series) < min_bins or len(event_series) < min_bins:
            return None

        # Need variation in both series for correlation
        alarm_arr = np.array(alarm_series)
        event_arr = np.array(event_series)

        if np.std(alarm_arr) == 0 or np.std(event_arr) == 0:
            return None

        # Compute Pearson correlation
        try:
            pearson_r, p_value = stats.pearsonr(alarm_arr, event_arr)
        except (ValueError, RuntimeWarning):
            return None

        # Determine if statistically significant (p < 0.05)
        is_significant = p_value < 0.05

        # Compute risk score: combination of correlation strength and frequency
        abs_r = abs(pearson_r)
        # Scale by relative frequency of events
        event_rate = event_count / max(len(alarm_series), 1)
        risk_score = abs_r * (0.5 + 0.5 * min(event_rate, 1.0))

        device_name = self._get_device_name(device_id)
        event_type_str = event_type or "ALL"

        return CorrelationResult(
            device_id=device_id,
            device_name=device_name,
            event_type=event_type_str,
            pearson_r=pearson_r,
            p_value=p_value,
            alarm_count=alarm_count,
            event_count=event_count,
            time_series_length=len(alarm_series),
            is_significant=is_significant,
            risk_score=risk_score,
        )

    def find_significant_correlations(
        self,
        threshold: float = 0.3,
        min_event_count: int = 2,
    ) -> List[CorrelationResult]:
        """Find all device-event type pairs with significant correlations.

        Args:
            threshold: Minimum absolute correlation coefficient (0-1)
            min_event_count: Minimum number of events required

        Returns:
            List of significant CorrelationResults
        """
        if not self._correlation_results:
            self.compute_all_correlations()

        significant = [
            r for r in self._correlation_results
            if r.is_significant
            and abs(r.pearson_r) >= threshold
            and r.event_count >= min_event_count
        ]

        # Sort by risk score descending
        significant.sort(key=lambda r: r.risk_score, reverse=True)
        return significant

    def compute_all_correlations(
        self,
        bin_hours: Optional[int] = None,
    ) -> List[CorrelationResult]:
        """Compute correlations for all device-event type combinations.

        Args:
            bin_hours: Time bin size (uses default if not specified)

        Returns:
            All correlation results
        """
        if bin_hours is None:
            bin_hours = self._bin_hours

        # Get all device IDs that have both alarms and events
        device_ids = set(e.device_id for e in self._device_entries)
        event_device_ids = set(e.device_id for e in self._event_entries if e.device_id)
        relevant_devices = device_ids & event_device_ids

        event_types = self._get_all_event_types()

        results: List[CorrelationResult] = []

        for device_id in relevant_devices:
            # Compute correlation for all event types combined
            result_all = self.compute_correlation(device_id, None, bin_hours)
            if result_all:
                results.append(result_all)

            # Compute correlation for each specific event type
            for event_type in event_types:
                result = self.compute_correlation(device_id, event_type, bin_hours)
                if result:
                    results.append(result)

        # Sort by risk score descending
        results.sort(key=lambda r: r.risk_score, reverse=True)
        self._correlation_results = results
        return results

    def rank_devices_by_risk(
        self,
        min_correlations: int = 1,
    ) -> List[DeviceRiskRanking]:
        """Rank devices by aggregate risk across all event type correlations.

        Args:
            min_correlations: Minimum number of correlations required

        Returns:
            List of DeviceRiskRanking sorted by aggregate risk
        """
        if not self._correlation_results:
            self.compute_all_correlations()

        # Group by device
        device_correlations: Dict[str, List[CorrelationResult]] = defaultdict(list)
        for result in self._correlation_results:
            device_correlations[result.device_id].append(result)

        rankings: List[DeviceRiskRanking] = []
        for device_id, correlations in device_correlations.items():
            if len(correlations) >= min_correlations:
                device_name = correlations[0].device_name
                ranking = DeviceRiskRanking(device_id, device_name, correlations)
                rankings.append(ranking)

        # Sort by aggregate risk descending
        rankings.sort(key=lambda r: r.aggregate_risk, reverse=True)
        self._device_rankings = rankings
        return rankings

    def get_top_risk_devices(
        self,
        top_n: int = 10,
        min_correlations: int = 1,
    ) -> List[Dict[str, Any]]:
        """Get top N devices by risk ranking.

        Args:
            top_n: Number of top devices to return
            min_correlations: Minimum correlations required

        Returns:
            List of device risk dictionaries
        """
        if not self._device_rankings:
            self.rank_devices_by_risk(min_correlations)

        return [r.to_dict() for r in self._device_rankings[:top_n]]

    def get_correlation_results(self) -> List[CorrelationResult]:
        """Get all computed correlation results."""
        return self._correlation_results

    def get_device_rankings(self) -> List[DeviceRiskRanking]:
        """Get all device risk rankings."""
        return self._device_rankings

    def get_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics of correlation analysis.

        Returns:
            Dictionary with summary statistics
        """
        if not self._correlation_results:
            self.compute_all_correlations()

        total = len(self._correlation_results)
        significant = sum(1 for r in self._correlation_results if r.is_significant)
        strong = sum(1 for r in self._correlation_results if abs(r.pearson_r) >= 0.5)

        return {
            "total_correlations": total,
            "significant_correlations": significant,
            "strong_correlations": strong,
            "devices_analyzed": len(set(r.device_id for r in self._correlation_results)),
            "event_types_analyzed": len(set(r.event_type for r in self._correlation_results)),
        }