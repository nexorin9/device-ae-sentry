"""Device self-test log data adapter."""

from datetime import datetime
from typing import List, Optional, Dict
from pathlib import Path

import pandas as pd

from ..models import DeviceLogEntry, AlarmLevel


class DeviceSelfTestAdapter:
    """Adapter for loading and processing device self-test / alarm log data."""

    def __init__(self):
        self._entries: List[DeviceLogEntry] = []
        self._df: Optional[pd.DataFrame] = None

    def load_csv(
        self,
        path: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[DeviceLogEntry]:
        """Load device log entries from CSV file.

        Args:
            path: Path to CSV file
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            List of DeviceLogEntry objects
        """
        df = pd.read_csv(path)
        df.columns = df.columns.str.strip()

        col_map = {
            "设备编号": "device_id",
            "设备名称": "device_name",
            "自检时间": "log_time",
            "报警代码": "alarm_code",
            "报警级别": "alarm_level",
        }
        df = df.rename(columns=col_map)

        df["log_time"] = pd.to_datetime(df["log_time"], errors="coerce")

        if start_date:
            df = df[df["log_time"] >= start_date]
        if end_date:
            df = df[df["log_time"] <= end_date]

        df = df.dropna(subset=["device_id", "log_time", "alarm_code", "alarm_level"])

        self._df = df
        self._entries = []
        for _, row in df.iterrows():
            alarm_level = self._parse_alarm_level(row["alarm_level"])
            entry = DeviceLogEntry(
                device_id=str(row["device_id"]).strip(),
                device_name=str(row["device_name"]).strip() if pd.notna(row["device_name"]) else "",
                log_time=row["log_time"].to_pydatetime(),
                alarm_code=str(row["alarm_code"]).strip(),
                alarm_level=alarm_level,
            )
            self._entries.append(entry)

        return self._entries

    def _parse_alarm_level(self, alarm_level_value) -> AlarmLevel:
        """Parse alarm level from string value.

        Args:
            alarm_level_value: Raw alarm level string from CSV

        Returns:
            AlarmLevel enum value
        """
        level_str = str(alarm_level_value).strip().upper()
        if level_str == "CRITICAL":
            return AlarmLevel.CRITICAL
        elif level_str == "WARNING":
            return AlarmLevel.WARNING
        else:
            return AlarmLevel.NORMAL

    def _aggregate_by_device(
        self,
        time_window_hours: int = 24,
    ) -> Dict[str, List[DeviceLogEntry]]:
        """Aggregate alarm events by device within time windows.

        Args:
            time_window_hours: Time window size in hours

        Returns:
            Dictionary mapping device_id to list of aggregated entries
        """
        if not self._entries:
            return {}

        aggregated: Dict[str, List[DeviceLogEntry]] = {}
        for entry in self._entries:
            if entry.device_id not in aggregated:
                aggregated[entry.device_id] = []
            aggregated[entry.device_id].append(entry)

        for device_id in aggregated:
            aggregated[device_id] = sorted(
                aggregated[device_id], key=lambda e: e.log_time
            )

        return aggregated

    def get_alarm_sequence(
        self, device_id: str, hours_window: int = 24
    ) -> List[DeviceLogEntry]:
        """Get alarm sequence for a device within a time window.

        Args:
            device_id: Device identifier
            hours_window: Time window in hours

        Returns:
            List of DeviceLogEntry sorted by time within the window
        """
        if not self._entries:
            return []

        device_entries = [
            e for e in self._entries if e.device_id == device_id
        ]
        return sorted(device_entries, key=lambda e: e.log_time)

    def get_all_device_ids(self) -> List[str]:
        """Get list of all unique device IDs in loaded data."""
        if not self._entries:
            return []
        return list(set(e.device_id for e in self._entries))

    def get_entries_by_device(self, device_id: str) -> List[DeviceLogEntry]:
        """Get all log entries for a specific device."""
        return [e for e in self._entries if e.device_id == device_id]

    def get_entries_by_level(
        self, level: AlarmLevel
    ) -> List[DeviceLogEntry]:
        """Get all log entries matching a specific alarm level."""
        return [e for e in self._entries if e.alarm_level == level]

    def get_critical_count(self, device_id: Optional[str] = None) -> int:
        """Get count of CRITICAL alarms, optionally filtered by device."""
        entries = self._entries if device_id is None else [
            e for e in self._entries if e.device_id == device_id
        ]
        return sum(1 for e in entries if e.alarm_level == AlarmLevel.CRITICAL)

    def get_warning_count(self, device_id: Optional[str] = None) -> int:
        """Get count of WARNING alarms, optionally filtered by device."""
        entries = self._entries if device_id is None else [
            e for e in self._entries if e.device_id == device_id
        ]
        return sum(1 for e in entries if e.alarm_level == AlarmLevel.WARNING)
