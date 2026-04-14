"""CLI report formatter for colored terminal output."""

from typing import List


class ReportFormatter:
    """Formats analysis results for terminal display."""

    def format_alerts_table(self, alerts: List) -> str:
        """Format alerts as an ASCII table."""
        if not alerts:
            return "No alerts to display."

        header = f"{'Level':<10} {'Device':<15} {'Event':<20} {'Corr':<8} {'SPC':<6} {'Description'}"
        sep = "-" * len(header)
        lines = [header, sep]

        for a in alerts:
            level = getattr(a, "alert_level", "NORMAL")
            dev_id = getattr(a, "device_id", "—")
            event = getattr(a, "event_type", "—")
            corr = getattr(a, "correlation_score", 0.0)
            spc = "YES" if getattr(a, "spc_anomaly", False) else "NO"
            desc = getattr(a, "description", "")[:40]
            lines.append(f"{level:<10} {dev_id:<15} {event:<20} {corr:<8.2f} {spc:<6} {desc}")

        return "\n".join(lines)

    def format_summary(self, summary) -> str:
        """Format analysis summary."""
        total = getattr(summary, "total_alerts", 0)
        critical = getattr(summary, "critical_alerts", 0)
        warning = getattr(summary, "warning_alerts", 0)
        info = getattr(summary, "info_alerts", 0)

        lines = [
            "=" * 50,
            "  Analysis Summary",
            "=" * 50,
            f"  Total Alerts   : {total}",
            f"  Critical       : {critical}",
            f"  Warning        : {warning}",
            f"  Info           : {info}",
            "=" * 50,
        ]
        return "\n".join(lines)
