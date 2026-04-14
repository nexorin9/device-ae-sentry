"""DTW-based event sequence alignment engine for device alarm and adverse event correlation."""

from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional, Any

import numpy as np

from ..models import DeviceLogEntry, AdverseEventEntry, AlarmLevel


class SequenceAlignmentResult:
    """Result of aligning device alarm sequence to adverse events."""

    def __init__(
        self,
        device_id: str,
        device_name: str,
        dtw_distance: float,
        alarm_count_before_event: int,
        leading_hours: Optional[int],
        event_type: str,
        normalized_score: float,
    ):
        self.device_id = device_id
        self.device_name = device_name
        self.dtw_distance = dtw_distance
        self.alarm_count_before_event = alarm_count_before_event
        self.leading_hours = leading_hours
        self.event_type = event_type
        self.normalized_score = normalized_score

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "dtw_distance": self.dtw_distance,
            "alarm_count_before_event": self.alarm_count_before_event,
            "leading_hours": self.leading_hours,
            "event_type": self.event_type,
            "normalized_score": self.normalized_score,
        }


class LeadingPattern:
    """Represents a leading pattern: alarm continues N hours before event."""

    def __init__(
        self,
        device_id: str,
        device_name: str,
        event_type: str,
        leading_hours: int,
        occurrences: int,
        confidence: float,
    ):
        self.device_id = device_id
        self.device_name = device_name
        self.event_type = event_type
        self.leading_hours = leading_hours
        self.occurrences = occurrences
        self.confidence = confidence

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "event_type": self.event_type,
            "leading_hours": self.leading_hours,
            "occurrences": self.occurrences,
            "confidence": self.confidence,
        }


class EventSequenceAligner:
    """Aligns device alarm sequences with adverse events using DTW.

    Detects "leading patterns" where device alarms precede adverse events
    by a certain time window, indicating potential causal relationship.
    """

    def __init__(
        self,
        device_entries: List[DeviceLogEntry],
        event_entries: List[AdverseEventEntry],
    ):
        """Initialize aligner with device logs and adverse events.

        Args:
            device_entries: List of device log entries
            event_entries: List of adverse event entries
        """
        self._device_entries = device_entries
        self._event_entries = event_entries
        self._alignment_results: List[SequenceAlignmentResult] = []
        self._leading_patterns: List[LeadingPattern] = []

    def _alarm_level_to_value(self, level: AlarmLevel) -> float:
        """Convert alarm level to numeric value for sequence alignment.

        Args:
            level: Alarm level enum

        Returns:
            Numeric value (NORMAL=0, WARNING=1, CRITICAL=2)
        """
        if level == AlarmLevel.CRITICAL:
            return 2.0
        elif level == AlarmLevel.WARNING:
            return 1.0
        return 0.0

    def _build_alarm_sequence(
        self,
        device_id: str,
        start_time: datetime,
        end_time: datetime,
    ) -> List[float]:
        """Build alarm level sequence for a device in a time window.

        Args:
            device_id: Device identifier
            start_time: Window start time
            end_time: Window end time

        Returns:
            List of alarm level values sorted by time
        """
        device_logs = [
            e for e in self._device_entries
            if e.device_id == device_id
            and start_time <= e.log_time <= end_time
        ]
        device_logs = sorted(device_logs, key=lambda e: e.log_time)
        return [self._alarm_level_to_value(e.alarm_level) for e in device_logs]

    def _count_alarms_before_event(
        self,
        event_time: datetime,
        device_id: str,
        hours: int,
    ) -> int:
        """Count device alarms before an adverse event.

        Args:
            event_time: Time of the adverse event
            device_id: Device identifier
            hours: Lookback window in hours

        Returns:
            Number of alarms in the window
        """
        cutoff = event_time - timedelta(hours=hours)
        alarms = [
            e for e in self._device_entries
            if e.device_id == device_id
            and cutoff <= e.log_time < event_time
        ]
        return len(alarms)

    def _dtw_distance(self, seq1: List[float], seq2: List[float]) -> float:
        """Compute DTW distance between two sequences.

        Uses custom DTW implementation. If sequences are too short,
        returns fallback values.

        Args:
            seq1: First sequence (alarm levels)
            seq2: Second sequence (event severity levels)

        Returns:
            DTW distance score (lower = more similar)
        """
        if not seq1 and not seq2:
            return 0.0
        if not seq1 or not seq2:
            return float(max(len(seq1), len(seq2))) * 2.0

        n, m = len(seq1), len(seq2)
        if n == 1 and m == 1:
            return abs(seq1[0] - seq2[0])

        # Build DTW cost matrix
        dtw_matrix = np.full((n + 1, m + 1), np.inf)
        dtw_matrix[0, 0] = 0.0

        # Fill DTW matrix
        for i in range(1, n + 1):
            for j in range(1, m + 1):
                cost = abs(seq1[i - 1] - seq2[j - 1])
                dtw_matrix[i, j] = cost + min(
                    dtw_matrix[i - 1, j],      # insertion
                    dtw_matrix[i, j - 1],      # deletion
                    dtw_matrix[i - 1, j - 1],  # match
                )

        # Normalized DTW distance
        dtw_dist = dtw_matrix[n, m]
        normalized = dtw_dist / (n + m) if (n + m) > 0 else 0.0
        return float(normalized)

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

    def align_device_to_events(
        self,
        device_id: str,
        hours_window: int = 24,
    ) -> List[SequenceAlignmentResult]:
        """Align alarm sequence for a device to all its adverse events.

        Args:
            device_id: Device identifier
            hours_window: Time window in hours to look back before each event

        Returns:
            List of alignment results for each event
        """
        device_events = [
            e for e in self._event_entries if e.device_id == device_id
        ]
        if not device_events:
            return []

        device_name = self._get_device_name(device_id)
        results: List[SequenceAlignmentResult] = []

        for event in device_events:
            alarm_seq = self._build_alarm_sequence(
                device_id,
                event.event_time - timedelta(hours=hours_window),
                event.event_time,
            )

            # Build event severity sequence (single event = one entry)
            event_seq = [1.0]  # Event occurred marker

            # Count alarms before event
            alarm_count = self._count_alarms_before_event(
                event.event_time, device_id, hours_window
            )

            # Compute DTW distance
            dtw_dist = self._dtw_distance(alarm_seq, event_seq)

            # Compute leading hours (time from first alarm to event)
            alarms_before = [
                e for e in self._device_entries
                if e.device_id == device_id
                and e.log_time < event.event_time
            ]
            leading_hours: Optional[int] = None
            if alarms_before:
                first_alarm = min(alarms_before, key=lambda e: e.log_time)
                delta = event.event_time - first_alarm.log_time
                leading_hours = int(delta.total_seconds() / 3600)

            # Normalized score: more alarms + shorter leading time = higher risk
            normalized_score = 0.0
            if alarm_count > 0:
                # Score based on alarm count weighted by recency
                alarm_score = min(alarm_count / 10.0, 1.0)
                recency_bonus = 1.0 if leading_hours is not None and leading_hours <= 6 else 0.5
                normalized_score = alarm_score * recency_bonus

            result = SequenceAlignmentResult(
                device_id=device_id,
                device_name=device_name,
                dtw_distance=dtw_dist,
                alarm_count_before_event=alarm_count,
                leading_hours=leading_hours,
                event_type=event.event_type,
                normalized_score=normalized_score,
            )
            results.append(result)

        return results

    def find_leading_patterns(
        self,
        hours_windows: List[int] = None,
        min_occurrences: int = 2,
    ) -> List[LeadingPattern]:
        """Find leading patterns: alarms precede events by specific time windows.

        Args:
            hours_windows: List of hour windows to test (e.g., [6, 12, 24, 48])
            min_occurrences: Minimum occurrences to report a pattern

        Returns:
            List of detected leading patterns
        """
        if hours_windows is None:
            hours_windows = [6, 12, 24, 48, 72]

        device_ids = list(set(e.device_id for e in self._device_entries))
        patterns: List[LeadingPattern] = []

        for device_id in device_ids:
            device_events = [
                e for e in self._event_entries if e.device_id == device_id
            ]
            if not device_events:
                continue

            device_name = self._get_device_name(device_id)

            for hours in hours_windows:
                pattern_occurrences = 0
                for event in device_events:
                    alarm_count = self._count_alarms_before_event(
                        event.event_time, device_id, hours
                    )
                    if alarm_count >= 2:  # At least 2 alarms in window
                        pattern_occurrences += 1

                if pattern_occurrences >= min_occurrences:
                    confidence = min(pattern_occurrences / 10.0, 1.0)
                    pattern = LeadingPattern(
                        device_id=device_id,
                        device_name=device_name,
                        event_type="MULTI_TYPE",
                        leading_hours=hours,
                        occurrences=pattern_occurrences,
                        confidence=confidence,
                    )
                    patterns.append(pattern)

        # Sort by confidence descending
        patterns.sort(key=lambda p: p.confidence, reverse=True)
        self._leading_patterns = patterns
        return patterns

    def compute_all_alignments(
        self,
        hours_window: int = 24,
    ) -> List[SequenceAlignmentResult]:
        """Compute alignments for all devices that have events.

        Args:
            hours_window: Time window in hours

        Returns:
            All alignment results
        """
        device_ids = list(set(e.device_id for e in self._event_entries if e.device_id))
        all_results: List[SequenceAlignmentResult] = []

        for device_id in device_ids:
            results = self.align_device_to_events(device_id, hours_window)
            all_results.extend(results)

        # Sort by normalized score descending
        all_results.sort(key=lambda r: r.normalized_score, reverse=True)
        self._alignment_results = all_results
        return all_results

    def get_top_risk_devices(
        self,
        top_n: int = 10,
    ) -> List[Dict[str, Any]]:
        """Get top risk devices based on alignment scores.

        Args:
            top_n: Number of top devices to return

        Returns:
            List of device risk dictionaries
        """
        if not self._alignment_results:
            self.compute_all_alignments()

        device_scores: Dict[str, Dict[str, Any]] = {}
        for result in self._alignment_results:
            if result.device_id not in device_scores:
                device_scores[result.device_id] = {
                    "device_id": result.device_id,
                    "device_name": result.device_name,
                    "max_score": 0.0,
                    "total_alarms": 0,
                    "event_count": 0,
                }
            entry = device_scores[result.device_id]
            entry["max_score"] = max(entry["max_score"], result.normalized_score)
            entry["total_alarms"] += result.alarm_count_before_event
            entry["event_count"] += 1

        sorted_devices = sorted(
            device_scores.values(),
            key=lambda d: d["max_score"],
            reverse=True,
        )
        return sorted_devices[:top_n]

    def get_alignment_results(self) -> List[SequenceAlignmentResult]:
        """Get all alignment results computed so far."""
        return self._alignment_results

    def get_leading_patterns(self) -> List[LeadingPattern]:
        """Get all leading patterns computed so far."""
        return self._leading_patterns
