# 医疗器械不良事件先行预警系统

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.9%2B-blue)](https://www.python.org/)
[![Node.js](https://img.shields.io/badge/Node.js-18%2B-green)](https://nodejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.x-blue)](https://www.typescriptlang.org/)

## 项目简介

医疗器械不良事件先行预警系统（Device AE Sentry）是一款面向医院信息科、医工科和医疗质量管理的智能分析工具。系统对接医疗设备自检日志与医院患者不良事件报告，通过时间序列对齐、统计过程控制（SPC/EWMA）和相关性分析，检测「设备持续报警后患者受损」的先行模式，输出设备安全评估报告和维修优先级建议。

> **核心价值**：帮助医工科在患者受损事件发生前，通过设备报警数据的统计规律提前感知风险，将被动应急维修转变为主动预防性干预。

## 核心功能

- **设备自检日志分析**：读取设备自检日志，按设备编号聚合报警事件
- **不良事件关联分析**：将设备报警序列与患者不良事件时间序列对齐
- **DTW 序列对齐**：使用动态时间规整（Dynamic Time Warping）算法识别先行模式
- **EWMA 控制图**：建立设备报警频率基线，检测超出控制限的异常点
- **告警分级**：按严重程度分级（CRITICAL/WARNING/INFO），生成可操作建议
- **可视化看板**：HTML 仪表盘展示设备安全评分、告警排名和趋势图
- **CLI 工具**：Python CLI（彩色终端输出）+ TypeScript/Node.js CLI（管理和服务）
- **导出功能**：支持导出 JSON / CSV / Excel 格式报告
- **推送通知**：支持 SMTP 邮件和飞书 Webhook 推送告警摘要
- **LLM 归因说明**：可选集成 LLM 对告警生成自然语言归因解释

## 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| 核心引擎 | Python 3.9+ | 数据适配、序列对齐、SPC/EWMA |
| 依赖库 | pandas、numpy、scipy、pyyaml、jinja2、openpyxl | 数据处理与模板渲染 |
| CLI 管理 | TypeScript / Node.js 18+ | Commander CLI、HTTP 服务 |
| 前端可视化 | HTML + Chart.js + Bootstrap 5 | 设备看板 |
| 模板渲染 | Jinja2 | HTML 报告生成 |

## 目录结构

```
device-ae-sentry/
├── .gitignore
├── README.md
├── buymeacoffee.png
├── requirements.txt           # Python 依赖
├── package.json               # Node.js 依赖
├── tsconfig.json
├── config.yaml                # 主配置文件
├── .env.example               # 环境变量模板
├── data/
│   ├── device_self_test_sample.csv    # 模拟设备自检日志（10台×30天）
│   └── adverse_event_sample.csv       # 模拟不良事件报告
├── templates/
│   └── dashboard.html                 # 可视化看板模板
├── scripts/
│   └── generate_mock_data.py         # 模拟数据生成器
├── tests/                             # 单元测试
└── src/
    ├── models.py                      # Pydantic 数据模型
    ├── adapters/                     # 数据适配层
    │   ├── device_log_adapter.py     # 设备自检日志读取
    │   ├── adverse_event_adapter.py  # 不良事件数据读取
    │   └── factory.py               # 数据适配工厂
    ├── engine/                       # 分析引擎
    │   ├── sequence_aligner.py       # DTW 序列对齐
    │   ├── correlation_engine.py     # 事件关联分析
    │   ├── alert_rule_engine.py      # 告警规则引擎
    │   └── orchestrator.py          # 流程编排器
    ├── spc/                         # 统计过程控制
    │   └── ewma_engine.py           # EWMA 控制图
    ├── reporting/                   # 报告与通知层
    │   ├── report_formatter.py      # CLI 彩色格式化
    │   ├── dashboard_renderer.py    # HTML 看板渲染
    │   ├── exporters.py             # JSON/CSV/Excel 导出
    │   ├── notifier.py              # 邮件/飞书推送
    │   └── llm_explainer.py         # LLM 归因说明（可选）
    └── cli/
        ├── __main__.py
        └── main.py                  # Python CLI 入口
```

## 快速开始

### 环境要求

- Python 3.9+
- Node.js 18+
- npm 8+

### 安装依赖

```bash
# 进入项目目录
cd device-ae-sentry

# 安装 Python 依赖
pip install -r requirements.txt

# 安装 Node.js 依赖并编译 TypeScript
npm install
npm run build
```

### 生成模拟数据（可选）

项目已内置 10 台设备 × 30 天的示例数据（`data/` 目录），可直接运行。

如需生成更丰富的模拟数据（50 台设备 × 180 天，包含已知先行模式），运行：

```bash
python scripts/generate_mock_data.py
```

生成的 `data/mock_device_logs.csv` 和 `data/mock_adverse_events.csv` 包含已注入的高风险设备、低风险设备和随机共现三类对照组，便于验证算法效果。

### 运行分析

```bash
# Python CLI：读取 config.yaml，运行全量分析，输出彩色告警报告
python -m src.cli --config config.yaml

# 导出报告为 JSON
python -m src.cli --config config.yaml --export-json output/alerts.json

# 导出报告为 CSV
python -m src.cli --config config.yaml --export-csv output/alerts.csv

# 发送通知（需在 config.yaml 中配置 email 或 lark）
python -m src.cli --config config.yaml --notify
```

### TypeScript CLI（管理工具）

```bash
# 运行分析并展示彩色摘要
npm run start -- analyze --config ../config.yaml

# 生成 HTML 看板到 output/
npm run start -- dashboard

# 启动 HTTP 服务查看看板（默认 http://localhost:3000）
npm run start -- serve
```

---

## 配置说明（config.yaml 参数详解）

### 数据源配置 `data_sources`

```yaml
data_sources:
  device_log:
    path: "data/device_self_test_sample.csv"  # 设备自检日志 CSV 文件路径
    enabled: true                              # 是否启用此数据源
  adverse_event:
    path: "data/adverse_event_sample.csv"     # 患者不良事件报告 CSV 文件路径
    enabled: true
```

**设备日志 CSV 必需字段**：`device_id`（设备编号）、`device_name`（设备名称）、`check_time`（自检时间）、`alarm_code`（报警代码）、`alarm_level`（报警级别：CRITICAL/WARNING/NORMAL）

**不良事件 CSV 必需字段**：`event_id`（事件编号）、`event_time`（发生时间）、`device_id`（涉及设备编号）、`event_type`（事件类型）、`severity`（严重程度）

### 日期范围过滤 `date_range`

```yaml
date_range:
  start_date: "2024-01-01"   # 分析起始日期（留 null 表示不限）
  end_date: "2024-12-31"     # 分析截止日期（留 null 表示不限）
```

### 报警阈值 `alarm_thresholds`

```yaml
alarm_thresholds:
  critical_count_threshold: 5    # 时间窗口内 CRITICAL 报警超过此数即触发高风险评估
  warning_count_threshold: 20    # 时间窗口内 WARNING 报警超过此数即触发中风险评估
  correlation_hours: 24          # 关联时间窗口（小时）：统计事件前多少小时内的报警
```

### 分析参数 `analysis`

```yaml
analysis:
  time_window_hours: 24        # 主分析时间窗口（小时），越大越能发现慢速先行模式
  correlation_threshold: 0.6   # 相关性阈值（0-1），超过此值才认定设备-事件存在显著关联
  min_leading_hours: 1         # 先行时间范围下限（小时）：报警早于事件至少 1 小时
  max_leading_hours: 72        # 先行时间范围上限（小时）：报警早于事件最多 72 小时
```

> **调参建议**：`correlation_threshold` 默认 0.6，可适当降低（如 0.4）以发现更多潜在关联，但需人工复核假阳性。

### EWMA 控制图参数 `ewma`

```yaml
ewma:
  lambda_: 0.3          # 平滑系数（0-1），越小对历史数据权重越大，越大对近期变化越敏感
  sigma_multiplier: 3.0 # 控制限倍数，3.0 即为 3σ 控制限（99.73% 概率内为正常）
  target: 0.0           # 目标值（相对偏差），通常保持 0
```

### 告警规则 `alert_rules`

```yaml
alert_rules:
  critical_correlation: 0.7   # 相关性超过此阈值 → CRITICAL 告警
  warning_correlation: 0.5    # 相关性超过此阈值 → WARNING 告警（低于 critical_correlation）
  spc_anomaly_bonus: 0.1      # 若 EWMA 同时检测到异常，告警得分额外加此值
```

### 推送通知 `notifications`（可选）

```yaml
notifications:
  email:
    enabled: true
    smtp_host: "smtp.example.com"
    smtp_port: 587
    from_addr: "alerts@hospital.com"
    to_addrs:
      - "biomedical@hospital.com"
      - "infosec@hospital.com"
  lark:
    enabled: false
    webhook_url: "https://open.feishu.cn/open-apis/bot/v2/hook/..."
```

### LLM 归因说明 `llm`（可选）

```yaml
llm:
  enabled: false         # 设为 true 后，需在 .env 中配置 OPENAI_API_KEY
  model: "gpt-4"
  max_tokens: 500
  temperature: 0.3       # 建议保持较低温度，以确保输出稳定可复现
```

设置 `OPENAI_API_KEY` 环境变量（参考 `.env.example`）后，LLM 将为每条 CRITICAL/WARNING 告警生成自然语言归因说明，格式为：

> 设备 [名称] 在 [时间段] 内发出 [N] 次 [报警类型]，与同期 [事件类型] 的相关性为 [R]，建议 [操作建议]。

---

## 输出解读

### Python CLI 彩色终端输出

运行 `python -m src.cli --config config.yaml` 后终端将显示：

```
╔══════════════════════════════════════════════════════╗
║   医疗器械不良事件先行预警系统 - 分析报告            ║
╚══════════════════════════════════════════════════════╝

分析摘要：
  检查设备数: 10
  发现关联数: 3
  告警记录数: 5

─────────────────── 告警列表（按严重程度排序）───────────────────
[CRITICAL] 设备 ICU呼吸机-01 | 关联度: 0.82 | ...  ← 红色
[WARNING]  设备 监护仪-03    | 关联度: 0.65 | ...  ← 黄色
[INFO]     设备 输液泵-07    | 关联度: 0.41 | ...  ← 绿色
```

**颜色含义**：
- 🔴 **红色（CRITICAL）**：立即关注，设备报警与不良事件高度相关
- 🟡 **黄色（WARNING）**：建议 24-48 小时内跟进
- 🟢 **绿色（INFO）**：记录在案，无需立即处置

### HTML 可视化看板（`output/dashboard.html`）

看板分为四个区域：

| 区域 | 内容 | 说明 |
|------|------|------|
| 顶部仪表盘 | 设备安全评分、告警总数、本周新增 | 全局风险概览 |
| 饼图区域 | 告警类型分布（CRITICAL/WARNING/INFO 占比） | 快速评估当前风险结构 |
| 告警列表 | 可搜索、可排序的完整告警表格 | 支持按设备、级别、时间过滤 |
| 设备排名 | 风险评分最高的设备 Top N 及近 30 天趋势折线图 | 便于医工科制定检修优先级 |

---

## 报警级别说明

| 级别 | 颜色 | 含义 | 响应指南 |
|------|------|------|----------|
| CRITICAL | 🔴 红色 | 设备持续报警与不良事件高度相关（相关性 ≥ 0.7），存在明显先行模式 | 立即通知医工科和临床科室，优先安排停机检修，上报医疗器械不良事件管理系统 |
| WARNING | 🟡 黄色 | 设备报警频率超出 EWMA 控制限或相关性 ≥ 0.5，存在潜在风险 | 建议在 24-48 小时内安排检查，增加巡检频率，记录于设备台账 |
| INFO | 🟢 绿色 | 设备运行正常，相关性低于阈值，无明显异常信号 | 常规记录，按原定周期维护，持续监控 |

---

## 示例数据说明

`data/device_self_test_sample.csv` — 10 台设备 × 30 天历史模拟数据：

```
device_id,device_name,check_time,alarm_code,alarm_level
D001,ICU呼吸机-01,2024-01-01 08:00:00,A001,CRITICAL
D002,监护仪-02,2024-01-01 09:00:00,B002,WARNING
...
```

`data/adverse_event_sample.csv` — 对应期间的患者不良事件：

```
event_id,event_time,device_id,event_type,severity
E001,2024-01-02 10:00:00,D001,设备故障导致报警,high
E002,2024-01-03 14:00:00,D002,参数偏移,medium
...
```

运行 `python scripts/generate_mock_data.py` 可生成 **50 台设备 × 180 天**的大规模模拟数据，其中注入了三类对照场景：
- **高风险设备**：高报警频率 + 高不良事件率（用于验证算法召回）
- **低风险设备**：无报警 + 无不良事件（验证无假阳性）
- **随机共现设备**：报警与事件随机共现但无因果（验证算法区分能力）

---

## 常见问题（FAQ）

**Q: 设备自检日志格式有什么要求？**
A: CSV 文件需包含以下列（列名可在 `config.yaml` 中自定义映射）：`device_id`（设备编号）、`device_name`（设备名称）、`check_time`（自检时间，格式 `YYYY-MM-DD HH:MM:SS`）、`alarm_code`（报警代码）、`alarm_level`（报警级别：`CRITICAL`/`WARNING`/`NORMAL`）。

**Q: 系统支持对接 HIS 或医疗设备管理系统的数据库吗？**
A: 当前版本支持 CSV 文件导入。如需直接对接 HIS 数据库，在 `src/adapters/` 下实现新的数据适配器（继承相同接口），并在 `factory.py` 中注册即可，无需修改分析引擎。

**Q: 如何添加新的数据源格式（如 Excel 或 HL7）？**
A: 在 `src/adapters/` 下创建新的适配器类（如 `ExcelDeviceLogAdapter`），实现 `load()` 方法返回 `List[DeviceLogEntry]`，并在 `factory.py` 中按配置类型路由即可。

**Q: EWMA 参数如何调优？**
A: `lambda_`（平滑系数）推荐范围 0.1–0.4：值越小越平滑，对短期波动不敏感；值越大越灵敏，适合检测快速变化。`sigma_multiplier` 推荐保持 3.0（3σ）；若误报过多可适当调高至 3.5。

**Q: LLM 归因说明是否会产生幻觉？**
A: LLM 说明仅作辅助参考，不作为临床决策依据。系统在使用低温度（`temperature: 0.3`）和结构化 prompt 情况下，输出相对稳定。所有 LLM 说明会在看板中标注「AI 辅助生成，仅供参考」，最终判断由医工科人员负责。

**Q: 是否支持实时监控？**
A: 当前版本为批处理模式（对历史数据进行回溯分析）。实时监控可通过设置 `cron` 任务定期运行分析脚本实现，例如每小时刷新一次分析结果并推送告警。

---

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
