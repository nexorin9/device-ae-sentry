"""Export analysis results to JSON / CSV / Excel."""

import csv
import json
from pathlib import Path
from typing import List, Any


def export_to_json(alerts: List[Any], output_path: str) -> None:
    """Export alerts to a JSON file.

    Args:
        alerts: List of AlertRecord objects (or dicts).
        output_path: Destination file path.
    """
    records = []
    for a in alerts:
        if hasattr(a, "model_dump"):
            records.append(a.model_dump(mode="json"))
        elif hasattr(a, "dict"):
            records.append(a.dict())
        else:
            records.append(dict(a))

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2, default=str)


def export_to_csv(alerts: List[Any], output_path: str) -> None:
    """Export alerts to a CSV file.

    Args:
        alerts: List of AlertRecord objects (or dicts).
        output_path: Destination file path.
    """
    if not alerts:
        return

    def _flatten(a: Any) -> dict:
        if hasattr(a, "model_dump"):
            d = a.model_dump(mode="json")
        elif hasattr(a, "dict"):
            d = a.dict()
        else:
            d = dict(a)
        # Flatten nested fields
        flat = {}
        for k, v in d.items():
            if isinstance(v, dict):
                for sk, sv in v.items():
                    flat[f"{k}_{sk}"] = sv
            else:
                flat[k] = v
        return flat

    rows = [_flatten(a) for a in alerts]
    keys = list(rows[0].keys()) if rows else []

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def export_to_excel(alerts: List[Any], output_path: str) -> None:
    """Export alerts to a multi-sheet Excel file.

    Creates two sheets: '告警摘要' and '设备详情'.

    Args:
        alerts: List of AlertRecord objects (or dicts).
        output_path: Destination file path.
    """
    try:
        import openpyxl
    except ImportError:
        raise ImportError("openpyxl is required for Excel export. Install with: pip install openpyxl")

    wb = openpyxl.Workbook()
    ws_summary = wb.active
    ws_summary.title = "告警摘要"

    if not alerts:
        ws_summary.append(["无告警数据"])
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        return

    # Flatten helper
    def _flatten(a: Any) -> dict:
        if hasattr(a, "model_dump"):
            d = a.model_dump(mode="json")
        elif hasattr(a, "dict"):
            d = a.dict()
        else:
            d = dict(a)
        flat = {}
        for k, v in d.items():
            if isinstance(v, dict):
                for sk, sv in v.items():
                    flat[f"{k}_{sk}"] = sv
            else:
                flat[k] = v
        return flat

    rows = [_flatten(a) for a in alerts]
    keys = list(rows[0].keys())

    # Write header
    ws_summary.append(keys)
    for row in rows:
        ws_summary.append([row.get(k, "") for k in keys])

    #设备详情 sheet
    ws_detail = wb.create_sheet("设备详情")
    devices = {}
    for a in alerts:
        d = _flatten(a)
        dev_id = d.get("device_id", "unknown")
        if dev_id not in devices:
            devices[dev_id] = {
                "device_id": dev_id,
                "device_name": d.get("device_name", ""),
                "alert_count": 0,
                "critical_count": 0,
                "warning_count": 0,
            }
        devices[dev_id]["alert_count"] += 1
        lvl = d.get("alert_level", "")
        if lvl == "CRITICAL":
            devices[dev_id]["critical_count"] += 1
        elif lvl == "WARNING":
            devices[dev_id]["warning_count"] += 1

    ws_detail.append(["设备编号", "设备名称", "告警总数", "严重告警", "警告告警"])
    for dev in devices.values():
        ws_detail.append([
            dev["device_id"],
            dev["device_name"],
            dev["alert_count"],
            dev["critical_count"],
            dev["warning_count"],
        ])

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
