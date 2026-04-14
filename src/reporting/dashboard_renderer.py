"""Dashboard renderer: reads analysis JSON and renders Jinja2 HTML template."""

from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape


class DashboardRenderer:
    """Renders an HTML dashboard from analysis results JSON."""

    def __init__(self, template_dir: Optional[str] = None):
        """Initialize the renderer.

        Args:
            template_dir: Path to the templates directory.
                          Defaults to <project_root>/templates/.
        """
        if template_dir is None:
            # Default to project_root/templates
            template_dir = Path(__file__).parent.parent.parent / "templates"
        else:
            template_dir = Path(template_dir)

        self._env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )
        self._template = self._env.get_template("dashboard.html")

    def _compute_safety_score(self, summary: Dict[str, Any]) -> int:
        """Compute overall device safety score (0-100).

        Score logic: base 100, deduct points for critical/warning alerts
        and devices with significant correlation.
        """
        score = 100
        total_alerts = summary.get("total_alerts", 0)
        critical = summary.get("critical_alerts", 0)
        warning = summary.get("warning_alerts", 0)
        devices_with_corr = summary.get("devices_with_correlation", 0)
        total_devices = summary.get("total_devices", 1)

        if total_devices > 0:
            corr_ratio = devices_with_corr / total_devices
            score -= int(corr_ratio * 30)

        score -= critical * 5
        score -= min(warning, 20)
        score -= max(0, total_alerts - critical - warning)

        return max(0, min(100, score))

    def _get_score_info(self, score: int) -> tuple:
        """Return (score_class, score_badge_class, score_label) for the given score."""
        if score >= 80:
            return "score-normal", "badge-info", "安全"
        elif score >= 60:
            return "score-warning", "badge-warning", "注意"
        else:
            return "score-critical", "badge-critical", "危险"

    def render(
        self,
        results: Dict[str, Any],
        output_path: Optional[str] = None,
    ) -> str:
        """Render the dashboard HTML from analysis results.

        Args:
            results: Analysis results dictionary (as returned by
                     AnalysisOrchestrator.export_results / get_raw_results).
            output_path: If provided, write the rendered HTML to this path.

        Returns:
            Rendered HTML string.
        """
        summary = results.get("summary", {})
        alerts = results.get("alerts", [])
        top_risk_devices = results.get("top_risk_devices", [])
        device_rankings = results.get("device_rankings", [])
        correlation_summary = results.get("correlation_summary", {})

        # Compute safety score
        safety_score = self._compute_safety_score(summary)
        score_class, score_badge_class, score_label = self._get_score_info(safety_score)

        # If device_rankings already has risk_score/trend_data use it for top_risk_devices too
        if device_rankings:
            top_risk_devices = device_rankings
        else:
            # Build top-risk devices with trend data (placeholder for now)
            for device in top_risk_devices:
                if "trend_data" not in device:
                    device["trend_data"] = {
                        "labels": [],
                        "alarm_counts": [],
                    }
                if "risk_score" not in device:
                    # Normalize max_score to 0-100
                    ms = device.get("max_score", 0.0)
                    device["risk_score"] = int(round(ms * 100))
                if "alarm_count" not in device:
                    device["alarm_count"] = device.get("total_alarms", 0)
                if "correlated_events" not in device:
                    device["correlated_events"] = device.get("event_count", 0)

        context = {
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "safety_score": safety_score,
            "score_class": score_class,
            "score_badge_class": score_badge_class,
            "score_label": score_label,
            "summary": summary,
            "alerts": alerts,
            "top_risk_devices": top_risk_devices,
            "device_rankings": top_risk_devices,
            "correlation_summary": correlation_summary,
        }

        html = self._template.render(**context)

        if output_path is not None:
            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(html, encoding="utf-8")

        return html

    def render_from_json(self, json_path: str, output_path: Optional[str] = None) -> str:
        """Load results from a JSON file and render the dashboard.

        Args:
            json_path: Path to the analysis results JSON file.
            output_path: If provided, write the rendered HTML to this path.

        Returns:
            Rendered HTML string.
        """
        import json

        with open(json_path, encoding="utf-8") as f:
            results = json.load(f)

        return self.render(results, output_path=output_path)
