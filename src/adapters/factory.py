"""Data adapter factory -统一管理设备日志和不良事件数据的加载."""

from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

import yaml

from ..models import DeviceLogEntry, AdverseEventEntry
from .device_log_adapter import DeviceSelfTestAdapter
from .adverse_event_adapter import AdverseEventAdapter


class DataAdapterFactory:
    """Factory for creating and managing data adapters.

    Provides unified interface for loading device logs and adverse event data
    from configuration file.
    """

    def __init__(
        self,
        device_adapter: DeviceSelfTestAdapter,
        event_adapter: AdverseEventAdapter,
        config: Dict[str, Any],
    ):
        """Initialize factory with adapters and configuration.

        Args:
            device_adapter: Initialized device log adapter
            event_adapter: Initialized adverse event adapter
            config: Configuration dictionary
        """
        self._device_adapter = device_adapter
        self._event_adapter = event_adapter
        self._config = config
        self._device_entries: List[DeviceLogEntry] = []
        self._event_entries: List[AdverseEventEntry] = []
        self._loaded = False

    @classmethod
    def from_config(cls, config_path: str) -> "DataAdapterFactory":
        """Create factory instance from YAML configuration file.

        Args:
            config_path: Path to config.yaml file

        Returns:
            Configured DataAdapterFactory instance
        """
        config = cls._load_config(config_path)

        device_adapter = DeviceSelfTestAdapter()
        event_adapter = AdverseEventAdapter()

        return cls(device_adapter, event_adapter, config)

    @staticmethod
    def _load_config(config_path: str) -> Dict[str, Any]:
        """Load YAML configuration file.

        Args:
            config_path: Path to YAML config file

        Returns:
            Configuration dictionary

        Raises:
            FileNotFoundError: If config file does not exist
            yaml.YAMLError: If config file is invalid YAML
        """
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")

        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _parse_date(self, date_str: Optional[str]) -> Optional[datetime]:
        """Parse date string to datetime.

        Args:
            date_str: Date string in "YYYY-MM-DD" format or None

        Returns:
            datetime object or None
        """
        if not date_str:
            return None
        return datetime.strptime(date_str, "%Y-%m-%d")

    def load_all(self) -> None:
        """Load all enabled data sources.

        Reads date range from config and loads data from configured paths.
        """
        data_sources = self._config.get("data_sources", {})
        date_range = self._config.get("date_range", {})

        start_date = self._parse_date(date_range.get("start_date"))
        end_date = self._parse_date(date_range.get("end_date"))

        device_config = data_sources.get("device_log", {})
        if device_config.get("enabled", True):
            device_path = device_config.get("path")
            if device_path:
                self._device_entries = self._device_adapter.load_csv(
                    device_path, start_date=start_date, end_date=end_date
                )

        event_config = data_sources.get("adverse_event", {})
        if event_config.get("enabled", True):
            event_path = event_config.get("path")
            if event_path:
                self._event_entries = self._event_adapter.load_csv(
                    event_path, start_date=start_date, end_date=end_date
                )

        self._loaded = True

    def get_device_adapter(self) -> DeviceSelfTestAdapter:
        """Get device log adapter instance.

        Returns:
            DeviceSelfTestAdapter instance
        """
        return self._device_adapter

    def get_event_adapter(self) -> AdverseEventAdapter:
        """Get adverse event adapter instance.

        Returns:
            AdverseEventAdapter instance
        """
        return self._event_adapter

    def get_device_entries(self) -> List[DeviceLogEntry]:
        """Get all loaded device log entries.

        Returns:
            List of DeviceLogEntry objects
        """
        return self._device_entries

    def get_event_entries(self) -> List[AdverseEventEntry]:
        """Get all loaded adverse event entries.

        Returns:
            List of AdverseEventEntry objects
        """
        return self._event_entries

    def is_loaded(self) -> bool:
        """Check if data has been loaded.

        Returns:
            True if load_all() has been called
        """
        return self._loaded

    def get_config(self) -> Dict[str, Any]:
        """Get raw configuration dictionary.

        Returns:
            Configuration dictionary
        """
        return self._config

    def get_analysis_params(self) -> Dict[str, Any]:
        """Get analysis parameters from config.

        Returns:
            Analysis parameters dictionary
        """
        return self._config.get("analysis", {})

    def get_ewma_params(self) -> Dict[str, Any]:
        """Get EWMA parameters from config.

        Returns:
            EWMA parameters dictionary
        """
        return self._config.get("ewma", {})

    def get_alert_rules(self) -> Dict[str, Any]:
        """Get alert rule parameters from config.

        Returns:
            Alert rules dictionary
        """
        return self._config.get("alert_rules", {})
