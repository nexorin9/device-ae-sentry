"""Alert rule engine for converting analysis results into actionable alerts.

Takes sequence alignment results and SPC detection results, classifies them
by severity, filters and ranks alerts for prioritized response.
"""

import uuid
from datetime import datetime
from typing import List, Dict, Optional, Any

from ..models import AlertRecord, AlarmLevel, AnalysisSummary
from .sequence_aligner import EventSequenceAligner, SequenceAlignmentResult
from .correlation_engine import EventCorrelationEngine, CorrelationResult
from ..spc.ewma_engine import EWMABaselineEngine, LeadingSignal


class AlertRuleEngine:
    """Converts analysis results into prioritized alert records.

    Combines DTW sequence alignment, correlation analysis, and EWMA SPC
    results to generate actionable alerts with severity classification.
    """

    def __init__(
        self,
        aligner: EventSequenceAligner,
        correlation_engine: EventCorrelationEngine,
        spc_engine: EWMABaselineEngine,
    ):
        """Initialize alert rule engine.

        Args:
            aligner: Event sequence aligner with alignment results
            correlation_engine: Correlation engine with correlation results
            spc_engine: EWMA SPC engine with leading signals
        """
        self._aligner = aligner
        self._correlation_engine = correlation_engine
        self._spc_engine = spc_engine
        self._alerts: List[AlertRecord] = []

    def _classify_severity(
        self,
        correlation_score: float,
        spc_anomaly: bool,
        alignment_score: float,
        event_count: int,
    ) -> AlarmLevel:
        """Classify alert severity based on multiple signals.

        Args:
            correlation_score: Correlation coefficient (0-1)
            spc_anomaly: Whether SPC detected anomaly
            alignment_score: Sequence alignment normalized score (0-1)
            event_count: Number of related events

        Returns:
            AlarmLevel: CRITICAL, WARNING, or INFO
        """
        # Combined risk score from multiple signals
        combined_score = (
            0.4 * abs(correlation_score) +
            0.3 * (1.0 if spc_anomaly else 0.0) +
            0.3 * alignment_score
        )

        # CRITICAL: strong correlation + SPC anomaly, or very high combined score
        if (spc_anomaly and abs(correlation_score) >= 0.5) or combined_score >= 0.75:
            return AlarmLevel.CRITICAL
        # WARNING: moderate signals
        elif combined_score >= 0.4 or abs(correlation_score) >= 0.3:
            return AlarmLevel.WARNING
        # INFO / NORMAL: low-level signals or rare events
        return AlarmLevel.NORMAL

    def _build_description(
        self,
        device_name: str,
        device_id: str,
        event_type: str,
        correlation_score: float,
        spc_anomaly: bool,
        alignment_score: float,
        leading_hours: Optional[int],
    ) -> str:
        """Build natural language description for an alert.

        Args:
            device_name: Device display name
            device_id: Device identifier
            event_type: Type of adverse event
            correlation_score: Correlation coefficient
            spc_anomaly: Whether SPC anomaly detected
            alignment_score: Alignment score
            leading_hours: Hours between alarm and event

        Returns:
            Human-readable alert description
        """
        corr_str = f"相关系数 {correlation_score:.2f}"
        spc_str = "SPC检测异常" if spc_anomaly else "SPC未异常"
        align_str = f"对齐评分{alignment_score:.2f}"

        if leading_hours is not None:
            time_str = f"设备报警后{leading_hours}小时发生不良事件"
        else:
            time_str = "设备报警与不良事件存在时间相关性"

        description = (
            f"【{device_name}（{device_id}）】"
            f"事件类型：{event_type}；"
            f"{time_str}；"
            f"{corr_str}；{spc_str}；{align_str}"
        )
        return description

    def _build_recommendation(
        self,
        device_name: str,
        device_id: str,
        severity: AlarmLevel,
        spc_anomaly: bool,
    ) -> str:
        """Build recommendation text for an alert.

        Args:
            device_name: Device display name
            device_id: Device identifier
            severity: Alert severity level
            spc_anomaly: Whether SPC anomaly detected

        Returns:
            Recommendation action text
        """
        if severity == AlarmLevel.CRITICAL:
            return (
                f"【紧急】立即对设备{device_name}（{device_id}）进行安全检查。"
                f"{'SPC已检测到控制图异常，建议优先安排维修。' if spc_anomaly else ''}"
                f"检查历史报警记录，评估是否需要停机检修。"
            )
        elif severity == AlarmLevel.WARNING:
            return (
                f"【关注】建议48小时内对设备{device_name}（{device_id}）进行巡检。"
f"{'关注SPC异常信号，若趋势持续则提前安排维护。' if spc_anomaly else '持续监控报警频率变化。'}"
                f"记录本次告警至设备管理档案。"
            )
        else:
            return (
                f"【提示】设备{device_name}（{device_id}）存在低相关性信号，"
                f"建议纳入日常巡检关注。若报警频率升高请上调告警级别。"
            )

    def generate_alerts(
        self,
        align_results: Optional[List[SequenceAlignmentResult]] = None,
        spc_signals: Optional[Dict[str, List[LeadingSignal]]] = None,
    ) -> List[AlertRecord]:
        """Generate alert records from alignment and SPC results.

        Args:
            align_results: Results from sequence aligner (uses stored if None)
            spc_signals: SPC leading signals by device (uses stored if None)

        Returns:
            List of generated AlertRecord objects
        """
        if align_results is None:
            align_results = self._aligner.get_alignment_results()
        if spc_signals is None:
            spc_signals = {}

        # Get correlation results
        corr_results = {
            (r.device_id, r.event_type): r
            for r in self._correlation_engine.get_correlation_results()
        }

        # Build set of devices with SPC anomalies
        spc_anomaly_devices: Dict[str, bool] = {}
        for device_id, signals in spc_signals.items():
            spc_anomaly_devices[device_id] = any(
                s.severity in ("CRITICAL", "WARNING") for s in signals
            )

        alerts: List[AlertRecord] = []

        for align_result in align_results:
            key = (align_result.device_id, align_result.event_type)
            corr_result = corr_results.get(key)

            correlation_score = corr_result.pearson_r if corr_result else 0.0
            event_count = corr_result.event_count if corr_result else align_result.alarm_count_before_event
            is_significant = corr_result.is_significant if corr_result else False
            spc_anomaly = spc_anomaly_devices.get(align_result.device_id, False)

            # Classify severity
            severity = self._classify_severity(
                correlation_score=correlation_score,
                spc_anomaly=spc_anomaly,
                alignment_score=align_result.normalized_score,
                event_count=event_count,
            )

            # Build description and recommendation
            description = self._build_description(
                device_name=align_result.device_name,
                device_id=align_result.device_id,
                event_type=align_result.event_type,
                correlation_score=correlation_score,
                spc_anomaly=spc_anomaly,
                alignment_score=align_result.normalized_score,
                leading_hours=align_result.leading_hours,
            )

            recommendation = self._build_recommendation(
                device_name=align_result.device_name,
                device_id=align_result.device_id,
                severity=severity,
                spc_anomaly=spc_anomaly,
            )

            alert = AlertRecord(
                alert_id=f"ALT-{uuid.uuid4().hex[:8].upper()}",
                device_id=align_result.device_id,
                device_name=align_result.device_name,
                alert_level=severity,
                event_type=align_result.event_type,
                correlation_score=abs(correlation_score),
                spc_anomaly=spc_anomaly,
                leading_hours=align_result.leading_hours,
                description=description,
                recommendation=recommendation,
            )
            alerts.append(alert)

        # Also generate alerts from SPC signals that may not have alignment results
        for device_id, signals in spc_signals.items():
            for signal in signals:
                if signal.severity == "CRITICAL" or signal.severity == "WARNING":
                    # Check if we already have an alert for this device-event combo
                    existing = any(
                        a.device_id == device_id and
                        a.alert_level in (AlarmLevel.CRITICAL, AlarmLevel.WARNING)
                        for a in alerts
                    )
                    if not existing:
                        device_name = signal.device_name or device_id
                        severity = AlarmLevel.CRITICAL if signal.severity == "CRITICAL" else AlarmLevel.WARNING

                        alert = AlertRecord(
                            alert_id=f"ALT-{uuid.uuid4().hex[:8].upper()}",
                            device_id=device_id,
                            device_name=device_name,
                            alert_level=severity,
                            event_type="SPC_ANOMALY",
                            correlation_score=0.0,
                            spc_anomaly=True,
                            leading_hours=None,
                            description=f"【{device_name}（{device_id}）】SPC控制图检测到异常信号：{signal.recommendation}",
                            recommendation=signal.recommendation,
                        )
                        alerts.append(alert)

        self._alerts = alerts
        return alerts

    def filter_by_device(self, device_id: str) -> List[AlertRecord]:
        """Filter alerts by device ID.

        Args:
            device_id: Device identifier to filter for

        Returns:
            Filtered list of alerts for that device
        """
        return [a for a in self._alerts if a.device_id == device_id]

    def filter_by_severity(self, level: AlarmLevel) -> List[AlertRecord]:
        """Filter alerts by severity level.

        Args:
            level: AlarmLevel to filter for

        Returns:
            Filtered list of alerts at that severity
        """
        return [a for a in self._alerts if a.alert_level == level]

    def filter_by_event_type(self, event_type: str) -> List[AlertRecord]:
        """Filter alerts by event type.

        Args:
            event_type: Event type string to filter for

        Returns:
            Filtered list of alerts for that event type
        """
        return [a for a in self._alerts if a.event_type == event_type]

    def rank_alerts(
        self,
        top_n: Optional[int] = None,
    ) -> List[AlertRecord]:
        """Rank alerts by severity and correlation strength.

        Sorting order:
        1. CRITICAL > WARNING > INFO
        2. Higher correlation_score first
        3. SPC anomaly first (True before False)
        4. Shorter leading_hours first (more urgent)

        Args:
            top_n: Return only top N alerts (None = all)

        Returns:
            Sorted list of alerts
        """
        severity_order = {
            AlarmLevel.CRITICAL: 0,
            AlarmLevel.WARNING: 1,
            AlarmLevel.NORMAL: 2,
        }

        ranked = sorted(
            self._alerts,
            key=lambda a: (
                severity_order.get(a.alert_level, 2),
                -(a.correlation_score or 0.0),
                not a.spc_anomaly,  # True (anomaly) comes before False
                a.leading_hours if a.leading_hours is not None else 9999,
            )
        )

        if top_n is not None:
            ranked = ranked[:top_n]

        return ranked

    def get_alerts(self) -> List[AlertRecord]:
        """Get all generated alerts."""
        return self._alerts

    def get_summary_stats(self) -> AnalysisSummary:
        """Get summary statistics of generated alerts.

        Returns:
            AnalysisSummary with alert counts by level
        """
        return AnalysisSummary(
            total_devices=len(set(a.device_id for a in self._alerts)),
            total_alerts=len(self._alerts),
            critical_alerts=sum(1 for a in self._alerts if a.alert_level == AlarmLevel.CRITICAL),
            warning_alerts=sum(1 for a in self._alerts if a.alert_level == AlarmLevel.WARNING),
            info_alerts=sum(1 for a in self._alerts if a.alert_level == AlarmLevel.NORMAL),
            devices_with_correlation=sum(
                1 for a in self._alerts if a.correlation_score > 0
            ),
        )

    def to_dict_list(self) -> List[Dict[str, Any]]:
        """Convert all alerts to list of dictionaries.

        Returns:
            List of alert dictionaries suitable for JSON export
        """
        return [
            {
                "alert_id": a.alert_id,
                "device_id": a.device_id,
                "device_name": a.device_name,
                "alert_level": a.alert_level.value,
                "event_type": a.event_type,
                "correlation_score": round(a.correlation_score, 4),
                "spc_anomaly": a.spc_anomaly,
                "leading_hours": a.leading_hours,
                "description": a.description,
                "recommendation": a.recommendation,
            }
            for a in self._alerts
        ]
