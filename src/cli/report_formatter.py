"""Colored CLI report formatter for terminal output."""

from typing import List, Optional
from ..models import AlertRecord, AlarmLevel, AnalysisSummary


class ReportFormatter:
    """Formats analysis results as colored terminal output."""

    # ANSI color codes
    COLOR_RESET = "\033[0m"
    COLOR_RED = "\033[91m"
    COLOR_YELLOW = "\033[93m"
    COLOR_GREEN = "\033[92m"
    COLOR_CYAN = "\033[96m"
    COLOR_BOLD = "\033[1m"
    COLOR_DIM = "\033[2m"

    def __init__(self, use_color: bool = True):
        """Initialize formatter.

        Args:
            use_color: Whether to use ANSI color codes (disable for CI/non-terminal)
        """
        self._use_color = use_color

    def _color_by_severity(self, level: AlarmLevel) -> str:
        """Get ANSI color code for severity level.

        Args:
            level: Alarm severity level

        Returns:
            ANSI color code string
        """
        if not self._use_color:
            return ""
        mapping = {
            AlarmLevel.CRITICAL: self.COLOR_RED,
            AlarmLevel.WARNING: self.COLOR_YELLOW,
            AlarmLevel.NORMAL: self.COLOR_GREEN,
        }
        return mapping.get(level, self.COLOR_RESET)

    def _colored(self, text: str, color: str) -> str:
        """Apply color to text.

        Args:
            text: Text to color
            color: ANSI color code

        Returns:
            Colored text string
        """
        if not self._use_color:
            return text
        return f"{color}{text}{self.COLOR_RESET}"

    def _bold(self, text: str) -> str:
        """Apply bold to text."""
        if not self._use_color:
            return text
        return f"{self.COLOR_BOLD}{text}{self.COLOR_RESET}"

    def format_header(self, title: str) -> str:
        """Format section header.

        Args:
            title: Header title

        Returns:
            Formatted header string
        """
        line = "=" * 60
        return f"\n{self._colored(line, self.COLOR_CYAN)}\n{self._bold(self._colored(title, self.COLOR_CYAN))}\n{self._colored(line, self.COLOR_CYAN)}\n"

    def format_summary(self, summary: AnalysisSummary) -> str:
        """Format analysis summary statistics.

        Args:
            summary: Analysis summary to format

        Returns:
            Formatted summary string
        """
        lines = [
            self._bold("  分析摘要 / Analysis Summary"),
            "",
            f"  设备总数:     {self._colored(str(summary.total_devices), self.COLOR_CYAN)}",
            f"  告警总数:     {self._colored(str(summary.total_alerts), self.COLOR_CYAN)}",
            "",
            f"  {self._colored('● CRITICAL', self.COLOR_RED)}  严重告警: {self._colored(str(summary.critical_alerts), self.COLOR_RED)}",
            f"  {self._colored('● WARNING', self.COLOR_YELLOW)}   警告告警: {self._colored(str(summary.warning_alerts), self.COLOR_YELLOW)}",
            f"  {self._colored('● INFO', self.COLOR_GREEN)}     提示告警: {self._colored(str(summary.info_alerts), self.COLOR_GREEN)}",
            "",
            f"  关联设备数:   {self._colored(str(summary.devices_with_correlation), self.COLOR_CYAN)}",
        ]
        return "\n".join(lines)

    def format_alerts_table(self, alerts: List[AlertRecord], top_n: Optional[int] = None) -> str:
        """Format alerts as ASCII table.

        Args:
            alerts: List of alert records
            top_n: Optional limit on number of alerts to show

        Returns:
            Formatted ASCII table string
        """
        if top_n is not None:
            alerts = alerts[:top_n]

        if not alerts:
            return self._colored("  未发现告警 / No alerts found", self.COLOR_GREEN)

        # Table header
        header = (
            f"{self._bold('ID'):<12} "
            f"{self._bold('设备'):<18} "
            f"{self._bold('级别'):<10} "
            f"{self._bold('事件类型'):<18} "
            f"{self._bold('相关系数'):<10}"
        )
        separator = "-" * 80

        rows = []
        for alert in alerts:
            color = self._color_by_severity(alert.alert_level)
            level_display = f"[{alert.alert_level.value}]"

            # Truncate long fields
            device_display = (alert.device_name or alert.device_id)[:16]
            event_type_display = alert.event_type[:16]

            row = (
                f"{self._colored(alert.alert_id, color):<12} "
                f"{self._colored(device_display, color):<18} "
                f"{self._colored(level_display, color):<10} "
                f"{self._colored(event_type_display, color):<18} "
                f"{self._colored(f'{alert.correlation_score:.3f}', color):<10}"
            )
            rows.append(row)

        return "\n".join([
            self._bold("\n  告警列表 / Alert List"),
            "",
            header,
            separator,
            *rows,
            "",
            f"  共 {len(alerts)} 条告警",
        ])

    def format_device_ranking(self, devices: List[dict]) -> str:
        """Format device risk ranking.

        Args:
            devices: List of device risk dictionaries

        Returns:
            Formatted ranking string
        """
        if not devices:
            return ""

        lines = [
            self._bold("\n  风险设备排名 / Device Risk Ranking"),
            "",
            f"{self._bold('排名'):<6} {self._bold('设备名称'):<20} {self._bold('设备ID'):<12} {self._bold('风险评分'):<10} {self._bold('报警次数'):<10}",
            "-" * 70,
        ]

        for i, dev in enumerate(devices[:10], 1):
            name = (dev.get("device_name") or dev.get("device_id", ""))[:18]
            dev_id = dev.get("device_id", "")[:10]
            score = dev.get("risk_score", dev.get("correlation_score", 0.0))
            alarm_count = dev.get("alarm_count", dev.get("total_alarms", 0))

            lines.append(
                f"{self._colored(f'{i}', self.COLOR_CYAN):<6} "
                f"{self._colored(name, self.COLOR_YELLOW):<20} "
                f"{self._colored(dev_id, self.COLOR_DIM):<12} "
                f"{self._colored(f'{score:.3f}', self.COLOR_RED if score > 0.5 else self.COLOR_YELLOW):<10} "
                f"{self._colored(str(alarm_count), self.COLOR_CYAN):<10}"
            )

        return "\n".join(lines)

    def format_full_report(
        self,
        summary: AnalysisSummary,
        alerts: List[AlertRecord],
        top_devices: List[dict],
    ) -> str:
        """Format complete analysis report.

        Args:
            summary: Analysis summary statistics
            alerts: List of alert records
            top_devices: List of top risk devices

        Returns:
            Complete formatted report string
        """
        sections = [
            self.format_header("医疗器械不良事件先行预警系统"),
            self.format_summary(summary),
            self.format_alerts_table(alerts, top_n=20),
            self.format_device_ranking(top_devices),
            self._colored("\n  报告生成完毕 / Report complete", self.COLOR_DIM),
        ]
        return "\n".join(sections)