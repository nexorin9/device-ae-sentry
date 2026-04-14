"""Notification system for alert delivery via email and Lark (飞书) webhook."""

import json
import smtplib
import socket
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional

import yaml


class BaseNotifier:
    """Base class for notifiers."""

    def __init__(self, config: dict):
        """Initialize notifier with configuration.

        Args:
            config: Notification configuration dict from config.yaml
        """
        self.config = config
        self.enabled = config.get("enabled", False)

    def is_enabled(self) -> bool:
        """Check if notifier is enabled."""
        return self.enabled

    def format_alerts_message(self, alerts: list, summary: dict) -> str:
        """Format alerts into a readable message.

        Args:
            alerts: List of AlertRecord dicts
            summary: AnalysisSummary dict

        Returns:
            Formatted message string
        """
        if not alerts:
            return "无告警信息。"

        lines = [
            f"📊 医疗器械不良事件先行预警报告",
            f"",
            f"总设备数: {summary.get('total_devices', 0)}",
            f"总告警数: {summary.get('total_alerts', 0)}",
            f"  🔴 严重告警: {summary.get('critical_alerts', 0)}",
            f"  🟡 警告告警: {summary.get('warning_alerts', 0)}",
            f"  🟢 提示告警: {summary.get('info_alerts', 0)}",
            f"关联设备数: {summary.get('devices_with_correlation', 0)}",
            f"",
            f"--- 告警详情 ---",
        ]

        for alert in alerts[:50]:  # Limit to 50 alerts for message size
            level_emoji = {
                "CRITICAL": "🔴",
                "WARNING": "🟡",
                "INFO": "🟢",
            }.get(alert.get("alert_level", "INFO"), "⚪")

            lines.append(
                f"{level_emoji} [{alert.get('alert_level', 'N/A')}] "
                f"{alert.get('device_name', 'Unknown')} - {alert.get('event_type', 'N/A')}"
            )
            lines.append(f"   设备ID: {alert.get('device_id', 'N/A')}")
            lines.append(f"   相关性: {alert.get('correlation_score', 0):.2f}")
            if alert.get("leading_hours"):
                lines.append(f"   先行时间: {alert.get('leading_hours')}小时")
            if alert.get("recommendation"):
                lines.append(f"   建议: {alert.get('recommendation')}")
            lines.append("")

        if len(alerts) > 50:
            lines.append(f"... 还有 {len(alerts) - 50} 条告警")

        return "\n".join(lines)


class EmailNotifier(BaseNotifier):
    """Email notifier using SMTP."""

    def __init__(self, config: dict):
        """Initialize email notifier.

        Args:
            config: Email configuration dict from config.yaml
                Required keys: smtp_host, smtp_port, from_addr, to_addrs
                Optional keys: use_tls, username, password
        """
        super().__init__(config)
        self.smtp_host = config.get("smtp_host", "localhost")
        self.smtp_port = config.get("smtp_port", 587)
        self.from_addr = config.get("from_addr", "")
        self.to_addrs = config.get("to_addrs", [])
        self.use_tls = config.get("use_tls", True)
        self.username = config.get("username", "")
        self.password = config.get("password", "")

    def send(self, alerts: list, summary: dict) -> tuple[bool, str]:
        """Send alert email.

        Args:
            alerts: List of AlertRecord dicts
            summary: AnalysisSummary dict

        Returns:
            Tuple of (success: bool, message: str)
        """
        if not self.is_enabled():
            return False, "Email notifications disabled"

        if not self.to_addrs:
            return False, "No recipient email addresses configured"

        # Check if SMTP is available (for testing without real server)
        if not self._check_smtp_available():
            return False, f"SMTP server {self.smtp_host}:{self.smtp_port} not available"

        try:
            message = self._build_message(summary, alerts)
            self._send_email(message)
            return True, f"Email sent to {', '.join(self.to_addrs)}"
        except Exception as e:
            return False, f"Failed to send email: {e}"

    def _check_smtp_available(self) -> bool:
        """Check if SMTP server is reachable."""
        try:
            sock = socket.create_connection(
                (self.smtp_host, self.smtp_port), timeout=5
            )
            sock.close()
            return True
        except (socket.timeout, socket.error, OSError):
            return False

    def _build_message(self, summary: dict, alerts: list) -> MIMEMultipart:
        """Build MIME multipart email message.

        Args:
            summary: AnalysisSummary dict
            alerts: List of AlertRecord dicts

        Returns:
            MIMEMultipart message object
        """
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"【预警报告】医疗器械不良事件先行预警 - {summary.get('total_alerts', 0)}条告警"
        msg["From"] = self.from_addr
        msg["To"] = ", ".join(self.to_addrs)

        # Plain text version
        text_content = self.format_alerts_message(alerts, summary)
        text_part = MIMEText(text_content, "plain", "utf-8")
        msg.attach(text_part)

        # HTML version
        html_content = self._build_html_content(summary, alerts)
        html_part = MIMEText(html_content, "html", "utf-8")
        msg.attach(html_part)

        return msg

    def _build_html_content(self, summary: dict, alerts: list) -> str:
        """Build HTML email content.

        Args:
            summary: AnalysisSummary dict
            alerts: List of AlertRecord dicts

        Returns:
            HTML string
        """
        alert_rows = ""
        level_colors = {
            "CRITICAL": "#dc3545",
            "WARNING": "#ffc107",
            "INFO": "#28a745",
        }

        for alert in alerts[:50]:
            level = alert.get("alert_level", "INFO")
            color = level_colors.get(level, "#6c757d")
            alert_rows += f"""
            <tr style="background-color: {color}20;">
                <td style="padding: 8px; border: 1px solid #ddd;">{alert.get('device_name', 'N/A')}</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{alert.get('event_type', 'N/A')}</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{level}</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{alert.get('correlation_score', 0):.2f}</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{alert.get('leading_hours', '-')}h</td>
            </tr>
            """

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .header {{ background-color: #0d6efd; color: white; padding: 15px; border-radius: 5px; }}
                .stats {{ margin: 20px 0; }}
                .stat-box {{ display: inline-block; padding: 10px 20px; margin: 5px; background: #f8f9fa; border-radius: 5px; }}
                table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
                th {{ background-color: #343a40; color: white; padding: 10px; text-align: left; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h2>📊 医疗器械不良事件先行预警报告</h2>
            </div>
            <div class="stats">
                <div class="stat-box">总设备数: <strong>{summary.get('total_devices', 0)}</strong></div>
                <div class="stat-box">总告警: <strong>{summary.get('total_alerts', 0)}</strong></div>
                <div class="stat-box">严重: <strong>{summary.get('critical_alerts', 0)}</strong></div>
                <div class="stat-box">警告: <strong>{summary.get('warning_alerts', 0)}</strong></div>
            </div>
            <table>
                <thead>
                    <tr>
                        <th>设备名称</th>
                        <th>事件类型</th>
                        <th>级别</th>
                        <th>相关性</th>
                        <th>先行时间</th>
                    </tr>
                </thead>
                <tbody>
                    {alert_rows}
                </tbody>
            </table>
            <p style="margin-top: 20px; color: #666;">
                此邮件由医疗器械不良事件先行预警系统自动发送。
            </p>
        </body>
        </html>
        """
        return html

    def _send_email(self, msg: MIMEMultipart):
        """Send email via SMTP.

        Args:
            msg: MIMEMultipart message to send
        """
        with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=30) as server:
            if self.use_tls:
                server.starttls()
            if self.username and self.password:
                server.login(self.username, self.password)
            server.send_message(msg)


class LarkWebhookNotifier(BaseNotifier):
    """Lark (飞书) webhook notifier for custom bot alerts."""

    def __init__(self, config: dict):
        """Initialize Lark webhook notifier.

        Args:
            config: Lark configuration dict from config.yaml
                Required keys: webhook_url
        """
        super().__init__(config)
        self.webhook_url = config.get("webhook_url", "")

    def send(self, alerts: list, summary: dict) -> tuple[bool, str]:
        """Send alert to Lark webhook.

        Args:
            alerts: List of AlertRecord dicts
            summary: AnalysisSummary dict

        Returns:
            Tuple of (success: bool, message: str)
        """
        if not self.is_enabled():
            return False, "Lark notifications disabled"

        if not self.webhook_url:
            return False, "Lark webhook URL not configured"

        try:
            payload = self._build_lark_payload(summary, alerts)
            self._send_webhook(payload)
            return True, "Lark notification sent successfully"
        except Exception as e:
            return False, f"Failed to send Lark notification: {e}"

    def _build_lark_payload(self, summary: dict, alerts: list) -> dict:
        """Build Lark webhook payload.

        Args:
            summary: AnalysisSummary dict
            alerts: List of AlertRecord dicts

        Returns:
            Lark webhook payload dict
        """
        # Build alert cards for high-priority alerts
        alert_cards = []
        for alert in alerts[:10]:  # Limit to 10 for Lark message size
            level_text = {
                "CRITICAL": "🔴 严重",
                "WARNING": "🟡 警告",
                "INFO": "🟢 提示",
            }.get(alert.get("alert_level", "INFO"), "⚪ 未知")

            card = {
                "tag": "div",
                "text": {
                    "content": (
                        f"{level_text} | {alert.get('device_name', 'N/A')} | "
                        f"相关性: {alert.get('correlation_score', 0):.2f} | "
                        f"先行: {alert.get('leading_hours', 0)}小时"
                    ),
                    "tag": "lark_md",
                },
            }
            alert_cards.append(card)
            if alert.get("recommendation"):
                alert_cards.append({
                    "tag": "div",
                    "text": {
                        "content": f"💡 建议: {alert.get('recommendation')}",
                        "tag": "lark_md",
                    },
                })

        # Build Lark interactive card payload
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {
                        "tag": "plain_text",
                        "content": f"📊 医疗器械预警 - {summary.get('total_alerts', 0)}条告警",
                    },
                    "template": "red" if summary.get("critical_alerts", 0) > 0 else "orange",
                },
                "elements": [
                    {
                        "tag": "div",
                        "text": {
                            "content": (
                                f"**统计摘要**\n"
                                f"总设备: {summary.get('total_devices', 0)} | "
                                f"关联设备: {summary.get('devices_with_correlation', 0)}\n"
                                f"🔴 严重: {summary.get('critical_alerts', 0)} | "
                                f"🟡 警告: {summary.get('warning_alerts', 0)} | "
                                f"🟢 提示: {summary.get('info_alerts', 0)}"
                            ),
                            "tag": "lark_md",
                        },
                    },
                    {"tag": "hr"},
                    {
                        "tag": "div",
                        "text": {
                            "content": "**🔔 告警详情**",
                            "tag": "lark_md",
                        },
                    },
                    *alert_cards,
                    {"tag": "hr"},
                    {
                        "tag": "note",
                        "elements": [
                            {
                                "tag": "plain_text",
                                "content": "由医疗器械不良事件先行预警系统自动发送",
                            }
                        ],
                    },
                ],
            },
        }

        return payload

    def _send_webhook(self, payload: dict):
        """Send POST request to Lark webhook.

        Args:
            payload: Lark webhook payload dict

        Raises:
            Exception: If webhook request fails
        """
        import urllib.request

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.webhook_url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=30) as response:
            result = response.read().decode("utf-8")
            result_obj = json.loads(result)
            if result_obj.get("code") != 0:
                raise Exception(f"Lark API error: {result_obj.get('msg', 'Unknown error')}")


class NotificationManager:
    """Manages all notification channels."""

    def __init__(self, config_path: str):
        """Initialize notification manager from config file.

        Args:
            config_path: Path to config.yaml
        """
        self.config_path = config_path
        self.email_notifier: Optional[EmailNotifier] = None
        self.lark_notifier: Optional[LarkWebhookNotifier] = None
        self._load_config()

    def _load_config(self):
        """Load notification configuration from config.yaml."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)

            notifications = config.get("notifications", {})

            email_config = notifications.get("email", {})
            if email_config:
                self.email_notifier = EmailNotifier(email_config)

            lark_config = notifications.get("lark", {})
            if lark_config:
                self.lark_notifier = LarkWebhookNotifier(lark_config)

        except Exception:
            # If config loading fails, notifiers remain disabled
            pass

    def send_all(self, alerts: list, summary: dict) -> dict:
        """Send notifications via all enabled channels.

        Args:
            alerts: List of AlertRecord dicts
            summary: AnalysisSummary dict

        Returns:
            Dict with results for each channel
        """
        results = {}

        if self.email_notifier and self.email_notifier.is_enabled():
            success, message = self.email_notifier.send(alerts, summary)
            results["email"] = {"success": success, "message": message}

        if self.lark_notifier and self.lark_notifier.is_enabled():
            success, message = self.lark_notifier.send(alerts, summary)
            results["lark"] = {"success": success, "message": message}

        return results

    def has_enabled_notifiers(self) -> bool:
        """Check if any notifier is enabled."""
        return (self.email_notifier and self.email_notifier.is_enabled()) or (
            self.lark_notifier and self.lark_notifier.is_enabled()
        )