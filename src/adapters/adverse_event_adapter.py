"""Adverse event data adapter."""

from datetime import datetime
from typing import List, Optional, Dict

import pandas as pd

from ..models import AdverseEventEntry, Severity


class AdverseEventAdapter:
    """Adapter for loading and processing adverse event report data."""

    def __init__(self):
        self._entries: List[AdverseEventEntry] = []
        self._df: Optional[pd.DataFrame] = None

    def load_csv(
        self,
        path: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[AdverseEventEntry]:
        """Load adverse event entries from CSV file.

        Args:
            path: Path to CSV file
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            List of AdverseEventEntry objects
        """
        df = pd.read_csv(path)
        df.columns = df.columns.str.strip()

        col_map = {
            "事件编号": "event_id",
            "发生时间": "event_time",
            "涉及设备编号": "device_id",
            "事件类型": "event_type",
            "严重程度": "severity",
        }
        df = df.rename(columns=col_map)

        df["event_time"] = pd.to_datetime(df["event_time"], errors="coerce")

        if start_date:
            df = df[df["event_time"] >= start_date]
        if end_date:
            df = df[df["event_time"] <= end_date]

        df = df.dropna(subset=["event_id", "event_time", "event_type", "severity"])

        self._df = df
        self._entries = []
        for _, row in df.iterrows():
            severity = self._parse_severity(row["severity"])
            device_name_val = row.get("device_name", None)
            desc_val = row.get("description", None)
            entry = AdverseEventEntry(
                event_id=str(row["event_id"]).strip(),
                event_time=row["event_time"].to_pydatetime(),
                device_id=str(row["device_id"]).strip() if pd.notna(row["device_id"]) else None,
                device_name=str(device_name_val).strip() if pd.notna(device_name_val) and str(device_name_val).strip() else None,
                event_type=str(row["event_type"]).strip(),
                severity=severity,
                description=str(desc_val).strip() if pd.notna(desc_val) and str(desc_val).strip() else None,
            )
            self._entries.append(entry)

        return self._entries

    def _parse_severity(self, severity_value) -> Severity:
        """Parse severity from string value.

        Args:
            severity_value: Raw severity string from CSV

        Returns:
            Severity enum value
        """
        level_str = str(severity_value).strip().upper()
        if "危急" in level_str or "CRITICAL" in level_str or "SEVERE" in level_str:
            return Severity.SEVERE
        elif "严重" in level_str:
            return Severity.MODERATE
        elif "一般" in level_str or "MILD" in level_str:
            return Severity.MILD
        else:
            return Severity.MILD

    def get_events_by_severity(self) -> Dict[str, List[AdverseEventEntry]]:
        """Get events grouped by severity level.

        Returns:
            Dictionary mapping severity string to list of events
        """
        result: Dict[str, List[AdverseEventEntry]] = {}
        for entry in self._entries:
            key = entry.severity.value
            if key not in result:
                result[key] = []
            result[key].append(entry)
        return result

    def get_events_by_device(self, device_id: str) -> List[AdverseEventEntry]:
        """Get all events for a specific device.

        Args:
            device_id: Device identifier

        Returns:
            List of events for the device
        """
        return [e for e in self._entries if e.device_id == device_id]

    def get_event_sequence_before(
        self,
        device_id: str,
        event_time: datetime,
        hours: int = 24,
    ) -> List[AdverseEventEntry]:
        """Get events for a device before a given time point.

        Args:
            device_id: Device identifier
            event_time: Reference event time
            hours: Lookback window in hours

        Returns:
            List of events within the lookback window
        """
        from datetime import timedelta

        cutoff = event_time - timedelta(hours=hours)
        device_events = [
            e for e in self._entries
            if e.device_id == device_id and cutoff <= e.event_time <= event_time
        ]
        return sorted(device_events, key=lambda e: e.event_time)

    def get_all_event_ids(self) -> List[str]:
        """Get list of all unique event IDs in loaded data."""
        if not self._entries:
            return []
        return list(set(e.event_id for e in self._entries))

    def get_all_device_ids(self) -> List[str]:
        """Get list of all unique device IDs in loaded data."""
        if not self._entries:
            return []
        return list(set(e.device_id for e in self._entries if e.device_id))

    def get_entries_by_level(self, severity: Severity) -> List[AdverseEventEntry]:
        """Get all events matching a specific severity level."""
        return [e for e in self._entries if e.severity == severity]

    def get_severe_count(self, device_id: Optional[str] = None) -> int:
        """Get count of SEVERE events, optionally filtered by device."""
        entries = self._entries if device_id is None else [
            e for e in self._entries if e.device_id == device_id
        ]
        return sum(1 for e in entries if e.severity == Severity.SEVERE)

    def get_moderate_count(self, device_id: Optional[str] = None) -> int:
        """Get count of MODERATE events, optionally filtered by device."""
        entries = self._entries if device_id is None else [
            e for e in self._entries if e.device_id == device_id
        ]
        return sum(1 for e in entries if e.severity == Severity.MODERATE)

    def get_total_count(self) -> int:
        """Get total count of loaded events."""
        return len(self._entries)
