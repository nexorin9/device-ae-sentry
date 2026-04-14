"""EWMA Control Chart baseline engine for device alarm anomaly detection.

Uses Exponentially Weighted Moving Average (EWMA) control charts to establish
baseline behavior for device alarm frequencies and detect anomalies that may
precede adverse events.
"""

from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass

import numpy as np

from ..models import DeviceLogEntry, AlarmLevel


@dataclass
class EWMAPoint:
    """Single EWMA chart data point."""

    timestamp: datetime
    ewma_value: float
    observed_value: float
    ucl: float
    lcl: float
    is_anomaly: bool
    alarm_level: str


@dataclass
class LeadingSignal:
    """Leading warning signal detected by EWMA control chart."""

    device_id: str
    device_name: str
    signal_time: datetime
    severity: str  # "INFO", "WARNING", "CRITICAL"
    alarm_frequency: float
    deviation_from_baseline: float
    sustained_hours: int
    recommendation: str


class EWMABaseline:
    """Fitted EWMA baseline parameters for a device."""

    def __init__(
        self,
        device_id: str,
        target: float,
        sigma: float,
        lambda_: float,
        sigma_multiplier: float,
        ucl: float,
        lcl: float,
        baseline_points: int,
    ):
        self.device_id = device_id
        self.target = target
        self.sigma = sigma
        self.lambda_ = lambda_
        self.sigma_multiplier = sigma_multiplier
        self.ucl = ucl
        self.lcl = lcl
        self.baseline_points = baseline_points

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "target": round(self.target, 4),
            "sigma": round(self.sigma, 4),
            "lambda": self.lambda_,
            "sigma_multiplier": self.sigma_multiplier,
            "ucl": round(self.ucl, 4),
            "lcl": round(self.lcl, 4),
            "baseline_points": self.baseline_points,
        }


class EWMABaselineEngine:
    """EWMA Control Chart engine for device alarm anomaly detection.

    Builds EWMA baselines from historical alarm data, computes control limits,
    and detects anomalies as leading indicators of potential adverse events.
    """

    def __init__(
        self,
        device_entries: List[DeviceLogEntry],
        lambda_: float = 0.3,
        sigma_multiplier: float = 3.0,
    ):
        """Initialize EWMA baseline engine.

        Args:
            device_entries: List of device log entries for baseline fitting
            lambda_: EWMA smoothing parameter (0 < lambda <= 1).
                     Smaller values = more weight on historical data.
            sigma_multiplier: Control limit multiplier (typically 3 for 3-sigma)
        """
        self._device_entries = device_entries
        self._lambda = lambda_
        self._sigma_multiplier = sigma_multiplier
        self._baselines: Dict[str, EWMABaseline] = {}
        self._anomaly_results: Dict[str, List[EWMAPoint]] = {}

    def _alarm_level_weight(self, level: AlarmLevel) -> float:
        """Convert alarm level to numeric weight.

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

    def _aggregate_alarms_by_hour(
        self,
        device_id: str,
        start_time: datetime,
        end_time: datetime,
    ) -> List[Tuple[datetime, float]]:
        """Aggregate alarm weights by hour for a device.

        Args:
            device_id: Device identifier
            start_time: Start of observation period
            end_time: End of observation period

        Returns:
            List of (hour_timestamp, weighted_alarm_count) sorted by time
        """
        device_logs = [
            e for e in self._device_entries
            if e.device_id == device_id
            and start_time <= e.log_time <= end_time
        ]

        # Group by hour
        hourly: Dict[datetime, float] = {}
        for log in device_logs:
            hour_key = log.log_time.replace(minute=0, second=0, microsecond=0)
            hourly[hour_key] = hourly.get(hour_key, 0.0) + self._alarm_level_weight(log.alarm_level)

        return sorted(hourly.items(), key=lambda x: x[0])

    def compute_ewma(
        self,
        series: List[float],
        lambda_: Optional[float] = None,
        target: Optional[float] = None,
    ) -> List[float]:
        """Compute EWMA statistics for a time series.

        Uses the recurrence:
            EWMA_t = lambda * x_t + (1 - lambda) * EWMA_{t-1}

        Args:
            series: Input time series values
            lambda_: Smoothing parameter (uses instance default if None)
            target: Target/center line (uses mean of series if None)

        Returns:
            List of EWMA values (same length as input)
        """
        if lambda_ is None:
            lambda_ = self._lambda
        if not series:
            return []
        if target is None:
            target = np.mean(series)

        ewma_values = [float(target)]
        for i, x in enumerate(series):
            ewma_t = lambda_ * x + (1 - lambda_) * ewma_values[-1]
            ewma_values.append(ewma_t)

        # Return EWMA values excluding the initial target
        return ewma_values[1:]

    def compute_control_limits(
        self,
        ewma_series: List[float],
        sigma: float,
        lambda_: Optional[float] = None,
        sigma_multiplier: Optional[float] = None,
    ) -> Tuple[List[float], List[float]]:
        """Compute EWMA control limits (UCL and LCL).

        Control limits are computed as:
            UCL_t = target + k * sigma * sqrt(lambda / (2 - lambda))
            LCL_t = target - k * sigma * sqrt(lambda / (2 - lambda))

        Note: For EWMA, control limits are constant when lambda and sigma are constant.

        Args:
            ewma_series: EWMA statistics series (used only for length)
            sigma: Process standard deviation
            lambda_: Smoothing parameter (uses instance default if None)
            sigma_multiplier: Control limit multiplier k (uses instance default if None)

        Returns:
            Tuple of (ucl_series, lcl_series), both same length as ewma_series
        """
        if lambda_ is None:
            lambda_ = self._lambda
        if sigma_multiplier is None:
            sigma_multiplier = self._sigma_multiplier

        if not ewma_series:
            return [], []

        # EWMA control limit constant factor
        # sqrt(lambda / (2 - lambda)) is the asymptotic standard deviation multiplier
        try:
            ewma_std_factor = np.sqrt(lambda_ / (2 - lambda_))
        except ZeroDivisionError:
            ewma_std_factor = 1.0

        control_limit_constant = sigma_multiplier * sigma * ewma_std_factor

        # Use mean of EWMA series as target (or target can be set externally)
        target = np.mean(ewma_series) if ewma_series else 0.0

        ucl = [target + control_limit_constant] * len(ewma_series)
        lcl = [target - control_limit_constant] * len(ewma_series)

        return ucl, lcl

    def fit_baseline(
        self,
        device_alarm_series: List[float],
    ) -> EWMABaseline:
        """Fit EWMA baseline parameters using historical alarm data.

        Args:
            device_alarm_series: Time series of device alarm frequencies

        Returns:
            Fitted EWMABaseline with parameters
        """
        if len(device_alarm_series) < 4:
            # Not enough data, use conservative defaults
            target = float(np.mean(device_alarm_series)) if device_alarm_series else 0.0
            sigma = 1.0
        else:
            # Use exponential moving average of variance for sigma estimation
            target = float(np.mean(device_alarm_series))
            variance = np.var(device_alarm_series)
            # Apply Bessel's correction for sample variance
            sigma = float(np.sqrt(variance)) if variance > 0 else 1.0

        # Compute EWMA for control limit calculation
        ewma_series = self.compute_ewma(device_alarm_series)
        ucl, lcl = self.compute_control_limits(ewma_series, sigma)

        device_id = "unknown"  # Will be set by caller

        return EWMABaseline(
            device_id=device_id,
            target=target,
            sigma=sigma,
            lambda_=self._lambda,
            sigma_multiplier=self._sigma_multiplier,
            ucl=ucl[0] if ucl else target + 3 * sigma,
            lcl=lcl[0] if lcl else target - 3 * sigma,
            baseline_points=len(device_alarm_series),
        )

    def fit_device_baseline(
        self,
        device_id: str,
        start_time: datetime,
        end_time: datetime,
    ) -> EWMABaseline:
        """Fit EWMA baseline for a specific device using historical data.

        Args:
            device_id: Device identifier
            start_time: Start of baseline period
            end_time: End of baseline period

        Returns:
            Fitted EWMABaseline for the device
        """
        hourly_data = self._aggregate_alarms_by_hour(device_id, start_time, end_time)
        alarm_series = [count for _, count in hourly_data]

        baseline = self.fit_baseline(alarm_series)
        baseline.device_id = device_id
        self._baselines[device_id] = baseline
        return baseline

    def detect_anomalies(
        self,
        alarm_series: List[float],
        baseline: EWMABaseline,
    ) -> List[EWMAPoint]:
        """Detect anomalies in alarm series using fitted EWMA baseline.

        Args:
            alarm_series: Current alarm frequency series to check
            baseline: Fitted EWMA baseline parameters

        Returns:
            List of EWMAPoint with anomaly flags
        """
        if not alarm_series:
            return []

        # Compute EWMA for the series
        ewma_series = self.compute_ewma(
            alarm_series,
            lambda_=baseline.lambda_,
            target=baseline.target,
        )

        # Compute control limits
        ucl_series, lcl_series = self.compute_control_limits(
            ewma_series,
            baseline.sigma,
            lambda_=baseline.lambda_,
            sigma_multiplier=baseline.sigma_multiplier,
        )

        # Detect anomalies
        points: List[EWMAPoint] = []
        for i, (ewma_val, obs_val) in enumerate(zip(ewma_series, alarm_series)):
            ucl = ucl_series[i] if i < len(ucl_series) else baseline.ucl
            lcl = lcl_series[i] if i < len(lcl_series) else baseline.lcl
            is_anomaly = ewma_val > ucl or ewma_val < lcl

            # Determine alarm level based on how far beyond limits
            if is_anomaly:
                if ewma_val > ucl:
                    deviation = ewma_val - ucl
                    alarm_level = "CRITICAL" if deviation > baseline.sigma else "WARNING"
                else:
                    deviation = lcl - ewma_val
                    alarm_level = "CRITICAL" if deviation > baseline.sigma else "WARNING"
            else:
                alarm_level = "NORMAL"
                deviation = 0.0

            points.append(EWMAPoint(
                timestamp=datetime.now(),  # Placeholder, caller should replace
                ewma_value=ewma_val,
                observed_value=obs_val,
                ucl=ucl,
                lcl=lcl,
                is_anomaly=is_anomaly,
                alarm_level=alarm_level,
            ))

        return points

    def detect_device_anomalies(
        self,
        device_id: str,
        baseline_start: datetime,
        baseline_end: datetime,
        check_start: datetime,
        check_end: datetime,
    ) -> List[EWMAPoint]:
        """Detect anomalies for a specific device using historical baseline.

        Args:
            device_id: Device identifier
            baseline_start: Start of baseline fitting period
            baseline_end: End of baseline fitting period
            check_start: Start of anomaly detection period
            check_end: End of anomaly detection period

        Returns:
            List of EWMAPoint with anomaly flags
        """
        # Fit baseline from historical data
        baseline = self.fit_device_baseline(device_id, baseline_start, baseline_end)

        # Aggregate current period alarms
        hourly_data = self._aggregate_alarms_by_hour(device_id, check_start, check_end)
        alarm_series = [count for _, count in hourly_data]

        if not alarm_series:
            return []

        # Detect anomalies
        anomalies = self.detect_anomalies(alarm_series, baseline)

        # Attach timestamps to points
        timestamps = [ts for ts, _ in hourly_data]
        for i, point in enumerate(anomalies):
            if i < len(timestamps):
                point.timestamp = timestamps[i]

        return anomalies

    def get_leading_signals(
        self,
        device_id: str,
        baseline_start: datetime,
        baseline_end: datetime,
        check_start: datetime,
        check_end: datetime,
    ) -> List[LeadingSignal]:
        """Get leading warning signals for a device.

        Detects sustained anomalies that may precede adverse events.

        Args:
            device_id: Device identifier
            baseline_start: Start of baseline fitting period
            baseline_end: End of baseline fitting period
            check_start: Start of detection period
            check_end: End of detection period

        Returns:
            List of LeadingSignal sorted by severity and time
        """
        anomalies = self.detect_device_anomalies(
            device_id, baseline_start, baseline_end, check_start, check_end
        )

        if not anomalies:
            return []

        # Get device name
        device_name = ""
        for entry in self._device_entries:
            if entry.device_id == device_id:
                device_name = entry.device_name
                break

        # Find sustained anomalies (consecutive anomaly points)
        signals: List[LeadingSignal] = []
        i = 0
        while i < len(anomalies):
            point = anomalies[i]
            if point.is_anomaly:
                # Count sustained anomaly hours
                sustained = 1
                j = i + 1
                while j < len(anomalies) and anomalies[j].is_anomaly:
                    sustained += 1
                    j += 1

                # Determine severity based on deviation and duration
                deviation = abs(point.ewma_value - point.ucl) if point.ewma_value > point.ucl else abs(point.lcl - point.ewma_value)

                if point.alarm_level == "CRITICAL" or sustained >= 3:
                    severity = "CRITICAL"
                elif point.alarm_level == "WARNING" or sustained >= 2:
                    severity = "WARNING"
                else:
                    severity = "INFO"

                # Generate recommendation
                if severity == "CRITICAL":
                    recommendation = f"立即检查设备{device_name}（{device_id}），发现持续{sustained}小时异常报警，建议优先维修"
                elif severity == "WARNING":
                    recommendation = f"关注设备{device_name}（{device_id}），已出现{sustained}小时连续异常，建议48小时内检查"
                else:
                    recommendation = f"设备{device_name}（{device_id}）偶发异常，当前偏离基线不大，持续观察"

                signals.append(LeadingSignal(
                    device_id=device_id,
                    device_name=device_name,
                    signal_time=point.timestamp,
                    severity=severity,
                    alarm_frequency=point.observed_value,
                    deviation_from_baseline=round(deviation, 4),
                    sustained_hours=sustained,
                    recommendation=recommendation,
                ))

                i = j
            else:
                i += 1

        # Sort by severity (CRITICAL first) then by time
        severity_order = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
        signals.sort(key=lambda s: (severity_order.get(s.severity, 2), -s.sustained_hours))

        return signals

    def get_all_leading_signals(
        self,
        baseline_start: datetime,
        baseline_end: datetime,
        check_start: datetime,
        check_end: datetime,
        min_severity: str = "INFO",
    ) -> Dict[str, List[LeadingSignal]]:
        """Get leading signals for all devices.

        Args:
            baseline_start: Start of baseline fitting period
            baseline_end: End of baseline fitting period
            check_start: Start of detection period
            check_end: End of detection period
            min_severity: Minimum severity to include ("INFO", "WARNING", "CRITICAL")

        Returns:
            Dictionary mapping device_id to list of LeadingSignal
        """
        device_ids = list(set(e.device_id for e in self._device_entries))
        all_signals: Dict[str, List[LeadingSignal]] = {}

        severity_rank = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
        min_rank = severity_rank.get(min_severity, 2)

        for device_id in device_ids:
            signals = self.get_leading_signals(
                device_id, baseline_start, baseline_end, check_start, check_end
            )
            # Filter by minimum severity
            filtered = [s for s in signals if severity_rank.get(s.severity, 2) <= min_rank]
            if filtered:
                all_signals[device_id] = filtered

        return all_signals

    def get_baseline(self, device_id: str) -> Optional[EWMABaseline]:
        """Get fitted baseline for a device.

        Args:
            device_id: Device identifier

        Returns:
            EWMABaseline if fitted, None otherwise
        """
        return self._baselines.get(device_id)

    def get_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics of EWMA analysis.

        Returns:
            Dictionary with summary statistics
        """
        total_baselines = len(self._baselines)
        devices_with_anomalies = sum(
            1 for pts in self._anomaly_results.values() if any(p.is_anomaly for p in pts)
        )

        return {
            "total_devices_with_baseline": total_baselines,
            "devices_with_anomalies": devices_with_anomalies,
            "default_lambda": self._lambda,
            "default_sigma_multiplier": self._sigma_multiplier,
        }
