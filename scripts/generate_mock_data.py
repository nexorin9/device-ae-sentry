#!/usr/bin/env python3
"""
模拟数据生成器 - 医疗器械不良事件先行预警系统

生成 50 台设备 × 180 天历史数据，包含已知的先行模式用于验证算法正确性。
"""

import csv
import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path


# 设备类型配置
DEVICE_TYPES = [
    {"prefix": "MON", "name": "监护仪", "codes": ["M", "W"], "alarm_probs": {"NORMAL": 0.7, "WARNING": 0.25, "CRITICAL": 0.05}},
    {"prefix": "INF", "name": "输液泵", "codes": ["I", "P"], "alarm_probs": {"NORMAL": 0.6, "WARNING": 0.3, "CRITICAL": 0.1}},
    {"prefix": "VEN", "name": "呼吸机", "codes": ["R", "V"], "alarm_probs": {"NORMAL": 0.5, "WARNING": 0.35, "CRITICAL": 0.15}},
    {"prefix": "ECG", "name": "心电图机", "codes": ["E", "C"], "alarm_probs": {"NORMAL": 0.75, "WARNING": 0.2, "CRITICAL": 0.05}},
    {"prefix": "ANE", "name": "麻醉机", "codes": ["A", "N"], "alarm_probs": {"NORMAL": 0.55, "WARNING": 0.3, "CRITICAL": 0.15}},
    {"prefix": "DIA", "name": "血液透析机", "codes": ["H", "D"], "alarm_probs": {"NORMAL": 0.6, "WARNING": 0.28, "CRITICAL": 0.12}},
    {"prefix": "GLU", "name": "血糖仪", "codes": ["G", "B"], "alarm_probs": {"NORMAL": 0.8, "WARNING": 0.17, "CRITICAL": 0.03}},
    {"prefix": "TMP", "name": "体温计", "codes": ["T", "M"], "alarm_probs": {"NORMAL": 0.9, "WARNING": 0.09, "CRITICAL": 0.01}},
    {"prefix": "INJ", "name": "注射泵", "codes": ["J", "S"], "alarm_probs": {"NORMAL": 0.65, "WARNING": 0.28, "CRITICAL": 0.07}},
    {"prefix": "SUR", "name": "手术床", "codes": ["U", "O"], "alarm_probs": {"NORMAL": 0.85, "WARNING": 0.13, "CRITICAL": 0.02}},
]

# 不良事件类型配置
ADVERSE_EVENT_TYPES = [
    {"type": "患者监护异常", "severity": "严重", "related_prefixes": ["MON", "ECG"]},
    {"type": "输液速度异常", "severity": "严重", "related_prefixes": ["INF", "INJ"]},
    {"type": "呼吸机报警无响应", "severity": "危急", "related_prefixes": ["VEN"]},
    {"type": "患者血氧下降", "severity": "严重", "related_prefixes": ["VEN", "MON"]},
    {"type": "透析并发症", "severity": "危急", "related_prefixes": ["DIA"]},
    {"type": "麻醉深度监测异常", "severity": "严重", "related_prefixes": ["ANE"]},
    {"type": "心电图报告异常", "severity": "一般", "related_prefixes": ["ECG"]},
    {"type": "血糖读数异常", "severity": "一般", "related_prefixes": ["GLU"]},
    {"type": "体温异常", "severity": "一般", "related_prefixes": ["TMP"]},
    {"type": "设备故障导致操作中断", "severity": "严重", "related_prefixes": ["SUR", "VEN", "ANE"]},
    {"type": "注射泵堵管报警", "severity": "一般", "related_prefixes": ["INJ"]},
    {"type": "监护仪数据丢失", "severity": "严重", "related_prefixes": ["MON"]},
]

# 高风险设备配置（会注入更多 CRITICAL 报警和不良事件关联）
HIGH_RISK_DEVICE_IDS = [f"DEV{str(i).zfill(3)}" for i in range(1, 11)]  # DEV001-DEV010

# 低风险设备配置（几乎无报警）
LOW_RISK_DEVICE_IDS = [f"DEV{str(i).zfill(3)}" for i in range(41, 51)]  # DEV041-DEV050


def generate_device_id(index):
    """生成设备编号"""
    return f"DEV{str(index).zfill(3)}"


def get_device_info(device_id):
    """获取设备信息"""
    # 按设备编号决定设备类型
    device_idx = int(device_id.replace("DEV", ""))
    type_idx = (device_idx - 1) % len(DEVICE_TYPES)
    device_type = DEVICE_TYPES[type_idx]
    return {
        "device_id": device_id,
        "device_name": f"{device_type['name']}{device_id[-3:]}",
        "codes": device_type["codes"],
        "alarm_probs": device_type["alarm_probs"],
    }


def generate_alarm_code(codes, level):
    """生成报警代码"""
    code = random.choice(codes)
    if level == "NORMAL":
        suffix = "01"
    elif level == "WARNING":
        suffix = random.choice(["02", "03", "04"])
    else:  # CRITICAL
        suffix = random.choice(["05", "06", "07"])
    return f"{code}{suffix}"


def sample_alarm_level(probs, device_id=None):
    """根据概率采样报警级别"""
    # 高风险设备增加 CRITICAL 概率
    if device_id in HIGH_RISK_DEVICE_IDS:
        probs = probs.copy()
        probs["CRITICAL"] = min(probs.get("CRITICAL", 0) + 0.15, 0.4)
        probs["WARNING"] = min(probs.get("WARNING", 0) + 0.1, 0.4)
        probs["NORMAL"] = max(probs.get("NORMAL", 0) - 0.25, 0.2)

    # 低风险设备降低异常概率
    if device_id in LOW_RISK_DEVICE_IDS:
        probs = probs.copy()
        probs["CRITICAL"] = probs.get("CRITICAL", 0) * 0.2
        probs["WARNING"] = probs.get("WARNING", 0) * 0.3
        probs["NORMAL"] = min(probs.get("NORMAL", 0) + 0.5, 0.95)

    r = random.random()
    cumulative = 0
    for level, prob in probs.items():
        cumulative += prob
        if r < cumulative:
            return level
    return "NORMAL"


def generate_device_logs(output_path, num_devices=50, days=180):
    """
    生成设备自检日志 CSV

    Args:
        output_path: 输出文件路径
        num_devices: 设备数量
        days: 历史数据天数
    """
    start_date = datetime(2025, 10, 1)  # 从半年前开始
    records = []

    for device_idx in range(1, num_devices + 1):
        device_id = generate_device_id(device_idx)
        device_info = get_device_info(device_id)

        # 每个设备每天 1-3 条记录
        records_per_day = random.randint(1, 3)

        for day_offset in range(days):
            current_date = start_date + timedelta(days=day_offset)

            for record_idx in range(records_per_day):
                # 随机时间点
                hour = random.randint(0, 23)
                minute = random.randint(0, 59)
                log_time = current_date.replace(hour=hour, minute=minute)

                # 采样报警级别
                alarm_level = sample_alarm_level(
                    device_info["alarm_probs"], device_id
                )

                # 生成报警代码
                alarm_code = generate_alarm_code(device_info["codes"], alarm_level)

                records.append({
                    "设备编号": device_id,
                    "设备名称": device_info["device_name"],
                    "自检时间": log_time.strftime("%Y-%m-%d %H:%M"),
                    "报警代码": alarm_code,
                    "报警级别": alarm_level,
                })

    # 按时间和设备排序
    records.sort(key=lambda x: (x["自检时间"], x["设备编号"]))

    # 写入 CSV
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["设备编号", "设备名称", "自检时间", "报警代码", "报警级别"])
        writer.writeheader()
        writer.writerows(records)

    print(f"生成设备自检日志: {output_path}")
    print(f"  - 设备数量: {num_devices}")
    print(f"  - 天数: {days}")
    print(f"  - 总记录数: {len(records)}")
    print(f"  - 高风险设备: {len([r for r in records if r['设备编号'] in HIGH_RISK_DEVICE_IDS and r['报警级别'] == 'CRITICAL'])} CRITICAL 报警")

    return records


def generate_adverse_events(output_path, device_logs, injection_rate=0.03):
    """
    生成不良事件报告 CSV

    Args:
        output_path: 输出文件路径
        device_logs: 设备日志记录列表
        injection_rate: 不良事件注入率（与设备报警关联的事件比例）
    """
    # 按设备分组设备日志
    device_log_dict = {}
    for log in device_logs:
        device_id = log["设备编号"]
        if device_id not in device_log_dict:
            device_log_dict[device_id] = []
        device_log_dict[device_id].append(log)

    # 收集所有设备 ID 和类型
    all_device_ids = sorted(device_log_dict.keys())

    records = []
    event_counter = 1

    # 不良事件发生的时间范围（与设备日志一致）
    start_date = datetime(2025, 10, 1)
    end_date = start_date + timedelta(days=180)

    # 按类型分组事件
    events_by_type = {}
    for event_type in ADVERSE_EVENT_TYPES:
        events_by_type[event_type["type"]] = event_type

    # 生成不良事件
    current_date = start_date
    while current_date < end_date:
        # 每天有 0-2 个不良事件
        num_events_today = random.choices([0, 1, 2], weights=[0.6, 0.3, 0.1])[0]

        for _ in range(num_events_today):
            hour = random.randint(0, 23)
            minute = random.randint(0, 59)
            event_time = current_date.replace(hour=hour, minute=minute)

            # 决定是否是与设备相关的事件
            is_device_related = random.random() < injection_rate

            if is_device_related:
                # 选择高风险设备（更容易关联）
                if random.random() < 0.7 and HIGH_RISK_DEVICE_IDS:
                    device_id = random.choice(HIGH_RISK_DEVICE_IDS)
                else:
                    device_id = random.choice(all_device_ids)

                device_info = get_device_info(device_id)

                # 选择与该设备相关的事件类型
                related_events = [
                    et for et in ADVERSE_EVENT_TYPES
                    if device_info["device_name"].startswith(tuple(et["related_prefixes"]))
                ]
                if not related_events:
                    related_events = ADVERSE_EVENT_TYPES

                event_type_info = random.choice(related_events)
                event_type = event_type_info["type"]
                severity = event_type_info["severity"]
            else:
                # 非设备相关事件（随机设备或无设备）
                device_id = random.choice(all_device_ids + [None, None])
                event_type_info = random.choice(ADVERSE_EVENT_TYPES)
                event_type = event_type_info["type"]
                severity = event_type_info["severity"]

            event_id = f"AE{str(event_counter).zfill(5)}"
            event_counter += 1

            device_name = get_device_info(device_id)["device_name"] if device_id else ""

            records.append({
                "事件编号": event_id,
                "发生时间": event_time.strftime("%Y-%m-%d %H:%M"),
                "涉及设备编号": device_id or "",
                "事件类型": event_type,
                "严重程度": severity,
            })

        current_date += timedelta(days=1)

    # 注入已知先行模式：高风险设备在 CRITICAL 报警后 6-24 小时内发生不良事件
    high_risk_logs = [log for log in device_logs if log["设备编号"] in HIGH_RISK_DEVICE_IDS]

    # 在高风险设备的 CRITICAL 报警后注入不良事件
    for log in high_risk_logs:
        if log["报警级别"] == "CRITICAL" and random.random() < 0.4:
            # 在 CRITICAL 报警后 6-24 小时发生不良事件
            log_time = datetime.strptime(log["自检时间"], "%Y-%m-%d %H:%M")
            lead_hours = random.randint(6, 24)
            event_time = log_time + timedelta(hours=lead_hours)

            if event_time < end_date and event_time > start_date:
                device_info = get_device_info(log["设备编号"])

                # 选择与该设备相关的事件类型
                related_events = [
                    et for et in ADVERSE_EVENT_TYPES
                    if device_info["device_name"].startswith(tuple(et["related_prefixes"]))
                ]
                if not related_events:
                    related_events = ADVERSE_EVENT_TYPES

                event_type_info = random.choice(related_events)

                event_id = f"AE{str(event_counter).zfill(5)}"
                event_counter += 1

                records.append({
                    "事件编号": event_id,
                    "发生时间": event_time.strftime("%Y-%m-%d %H:%M"),
                    "涉及设备编号": log["设备编号"],
                    "事件类型": event_type_info["type"],
                    "严重程度": event_type_info["severity"],
                })

    # 按时间排序
    records.sort(key=lambda x: x["发生时间"])

    # 写入 CSV
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["事件编号", "发生时间", "涉及设备编号", "事件类型", "严重程度"])
        writer.writeheader()
        writer.writerows(records)

    print(f"生成不良事件报告: {output_path}")
    print(f"  - 总事件数: {len(records)}")
    print(f"  - 设备相关事件: {len([r for r in records if r['涉及设备编号']])}")
    print(f"  - 高风险设备事件: {len([r for r in records if r['涉及设备编号'] in HIGH_RISK_DEVICE_IDS])}")

    return records


def main():
    """主函数"""
    # 获取项目根目录
    script_dir = Path(__file__).parent
    project_dir = script_dir.parent
    data_dir = project_dir / "data"
    data_dir.mkdir(exist_ok=True)

    # 生成设备日志
    device_log_path = data_dir / "mock_device_logs.csv"
    device_logs = generate_device_logs(device_log_path, num_devices=50, days=180)

    # 生成不良事件
    adverse_event_path = data_dir / "mock_adverse_events.csv"
    generate_adverse_events(adverse_event_path, device_logs, injection_rate=0.03)

    print("\n模拟数据生成完成！")
    print(f"设备日志: {device_log_path}")
    print(f"不良事件: {adverse_event_path}")


if __name__ == "__main__":
    main()