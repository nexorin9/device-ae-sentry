# Device AE Sentry - Medical Device Adverse Event Early Warning System

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.9%2B-blue)](https://www.python.org/)
[![Node.js](https://img.shields.io/badge/Node.js-18%2B-green)](https://nodejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.x-blue)](https://www.typescriptlang.org/)

## Project Overview

Device AE Sentry (Medical Device Adverse Event Early Warning System) is an intelligent analysis tool designed for hospital IT departments, biomedical engineering departments, and medical quality management. The system integrates medical device self-test logs with hospital patient adverse event reports, detects leading patterns of "patient harm after sustained device alarms" through time series alignment, Statistical Process Control (SPC/EWMA), and correlation analysis, outputting device safety assessment reports and maintenance priority recommendations.

> **Core Value**: Helps biomedical engineering departments perceive risks in advance through statistical patterns in device alarm data before patient harm events occur, transforming reactive emergency repairs into proactive preventive interventions.

## Core Features

- **Device Self-Test Log Analysis**: Reads device self-test logs and aggregates alarm events by device ID
- **Adverse Event Correlation Analysis**: Aligns device alarm sequences with patient adverse event time series
- **DTW Sequence Alignment**: Uses Dynamic Time Warping algorithm to identify leading patterns
- **EWMA Control Chart**: Establishes device alarm frequency baselines and detects anomalies exceeding control limits
- **Alert Classification**: Classifies by severity (CRITICAL/WARNING/INFO) and generates actionable recommendations
- **Visual Dashboard**: HTML dashboard displaying device safety scores, alert rankings, and trend charts
- **CLI Tools**: Python CLI (colored terminal output) + TypeScript/Node.js CLI (management and services)
- **Export Functionality**: Supports JSON / CSV / Excel format reports
- **Push Notifications**: Supports SMTP email and Feishu Webhook for alert summaries
- **LLM Attribution Explanation**: Optional LLM integration for natural language attribution of alerts

## Tech Stack

| Layer | Technology | Description |
|------|------|------|
| Core Engine | Python 3.9+ | Data adapters, sequence alignment, SPC/EWMA |
| Dependencies | pandas, numpy, scipy, pyyaml, jinja2, openpyxl | Data processing and template rendering |
| CLI Management | TypeScript / Node.js 18+ | Commander CLI, HTTP service |
| Frontend Visualization | HTML + Chart.js + Bootstrap 5 | Device dashboard |
| Template Rendering | Jinja2 | HTML report generation |

## Directory Structure

```
device-ae-sentry/
├── .gitignore
├── README.md
├── buymeacoffee.png
├── requirements.txt           # Python dependencies
├── package.json               # Node.js dependencies
├── tsconfig.json
├── config.yaml                # Main configuration file
├── .env.example               # Environment variables template
├── data/
│   ├── device_self_test_sample.csv    # Simulated device self-test logs (10 devices × 30 days)
│   └── adverse_event_sample.csv       # Simulated adverse event reports
├── templates/
│   └── dashboard.html                 # Visualization dashboard template
├── scripts/
│   └── generate_mock_data.py         # Mock data generator
├── tests/                             # Unit tests
└── src/
    ├── models.py                      # Pydantic data models
    ├── adapters/                     # Data adapter layer
    │   ├── device_log_adapter.py     # Device self-test log reader
    │   ├── adverse_event_adapter.py  # Adverse event data reader
    │   └── factory.py               # Data adapter factory
    ├── engine/                       # Analysis engine
    │   ├── sequence_aligner.py       # DTW sequence alignment
    │   ├── correlation_engine.py     # Event correlation analysis
    │   ├── alert_rule_engine.py      # Alert rule engine
    │   └── orchestrator.py          # Process orchestrator
    ├── spc/                         # Statistical Process Control
    │   └── ewma_engine.py           # EWMA control chart
    ├── reporting/                   # Reporting and notification layer
    │   ├── report_formatter.py      # CLI color formatting
    │   ├── dashboard_renderer.py    # HTML dashboard rendering
    │   ├── exporters.py             # JSON/CSV/Excel export
    │   ├── notifier.py              # Email/Feishu push
    │   └── llm_explainer.py         # LLM attribution explanation (optional)
    └── cli/
        ├── __main__.py
        └── main.py                  # Python CLI entry point
```

## Quick Start

### Requirements

- Python 3.9+
- Node.js 18+
- npm 8+

### Install Dependencies

```bash
# Enter project directory
cd device-ae-sentry

# Install Python dependencies
pip install -r requirements.txt

# Install Node.js dependencies and compile TypeScript
npm install
npm run build
```

### Generate Mock Data (Optional)

The project includes built-in sample data for 10 devices × 30 days (in the `data/` directory) and can be run directly.

To generate richer mock data (50 devices × 180 days, with known leading patterns), run:

```bash
python scripts/generate_mock_data.py
```

The generated `data/mock_device_logs.csv` and `data/mock_adverse_events.csv` contain injected high-risk devices, low-risk devices, and random co-occurrence control groups for algorithm validation.

### Run Analysis

```bash
# Python CLI: Read config.yaml, run full analysis, output colored alert report
python -m src.cli --config config.yaml

# Export report as JSON
python -m src.cli --config config.yaml --export-json output/alerts.json

# Export report as CSV
python -m src.cli --config config.yaml --export-csv output/alerts.csv

# Send notifications (requires email or lark configured in config.yaml)
python -m src.cli --config config.yaml --notify
```

### TypeScript CLI (Management Tool)

```bash
# Run analysis and display colored summary
npm run start -- analyze --config ../config.yaml

# Generate HTML dashboard to output/
npm run start -- dashboard

# Start HTTP server to view dashboard (default http://localhost:3000)
npm run start -- serve
```

---

## Configuration Guide (config.yaml Parameters)

### Data Source Configuration `data_sources`

```yaml
data_sources:
  device_log:
    path: "data/device_self_test_sample.csv"  # Device self-test log CSV file path
    enabled: true                              # Whether to enable this data source
  adverse_event:
    path: "data/adverse_event_sample.csv"     # Patient adverse event report CSV file path
    enabled: true
```

**Required fields for Device Log CSV**: `device_id` (device ID), `device_name` (device name), `check_time` (self-test time), `alarm_code` (alarm code), `alarm_level` (alarm level: CRITICAL/WARNING/NORMAL)

**Required fields for Adverse Event CSV**: `event_id` (event ID), `event_time` (occurrence time), `device_id` (involved device ID), `event_type` (event type), `severity` (severity)

### Date Range Filter `date_range`

```yaml
date_range:
  start_date: "2024-01-01"   # Analysis start date (null means no limit)
  end_date: "2024-12-31"     # Analysis end date (null means no limit)
```

### Alarm Thresholds `alarm_thresholds`

```yaml
alarm_thresholds:
  critical_count_threshold: 5    # Exceeding this count of CRITICAL alarms in time window triggers high-risk assessment
  warning_count_threshold: 20    # Exceeding this count of WARNING alarms in time window triggers medium-risk assessment
  correlation_hours: 24          # Correlation time window (hours): count alarms within this many hours before event
```

### Analysis Parameters `analysis`

```yaml
analysis:
  time_window_hours: 24        # Main analysis time window (hours), larger value can detect slower leading patterns
  correlation_threshold: 0.6   # Correlation threshold (0-1), devices-events are considered significantly correlated only when exceeded
  min_leading_hours: 1         # Lower limit of leading time range (hours): alarm must be at least 1 hour before event
  max_leading_hours: 72        # Upper limit of leading time range (hours): alarm must be at most 72 hours before event
```

> **Parameter Tuning Advice**: `correlation_threshold` defaults to 0.6, can be lowered (e.g., 0.4) to discover more potential correlations, but requires manual review of false positives.

### EWMA Control Chart Parameters `ewma`

```yaml
ewma:
  lambda_: 0.3          # Smoothing coefficient (0-1), smaller value gives more weight to historical data, larger value is more sensitive to recent changes
  sigma_multiplier: 3.0 # Control limit multiplier, 3.0 means 3σ control limit (99.73% probability within normal)
  target: 0.0           # Target value (relative deviation), usually keep 0
```

### Alert Rules `alert_rules`

```yaml
alert_rules:
  critical_correlation: 0.7   # Correlation exceeding this threshold → CRITICAL alert
  warning_correlation: 0.5    # Correlation exceeding this threshold → WARNING alert (below critical_correlation)
  spc_anomaly_bonus: 0.1      # If EWMA simultaneously detects anomaly, alert score gets additional bonus
```

### Push Notifications `notifications` (Optional)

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

### LLM Attribution Explanation `llm` (Optional)

```yaml
llm:
  enabled: false         # After setting to true, configure OPENAI_API_KEY in .env
  model: "gpt-4"
  max_tokens: 500
  temperature: 0.3       # Recommended to keep low temperature for stable reproducible output
```

After setting the `OPENAI_API_KEY` environment variable (refer to `.env.example`), LLM will generate natural language attribution for each CRITICAL/WARNING alert in the following format:

> Device [name] emitted [N] [alarm type] alarms during [time period], with a correlation of [R] to同期 [event type], recommending [action].

---

## Output Interpretation

### Python CLI Colored Terminal Output

After running `python -m src.cli --config config.yaml`, the terminal displays:

```
╔══════════════════════════════════════════════════════╗
║   Medical Device Adverse Event Early Warning System - Analysis Report            ║
╚══════════════════════════════════════════════════════╝

Analysis Summary:
  Devices checked: 10
  Correlations found: 3
  Alert records: 5

─────────────────── Alert List (sorted by severity)───────────────────
[CRITICAL] Device ICU Ventilator-01 | Correlation: 0.82 | ...  ← Red
[WARNING]  Device Monitor-03         | Correlation: 0.65 | ...  ← Yellow
[INFO]     Device Infusion Pump-07   | Correlation: 0.41 | ...  ← Green
```

**Color Meaning**:
- 🔴 **Red (CRITICAL)**: Immediate attention, device alarm is highly correlated with adverse event
- 🟡 **Yellow (WARNING)**: Recommended to follow up within 24-48 hours
- 🟢 **Green (INFO)**: Recorded, no immediate action required

### HTML Visualization Dashboard (`output/dashboard.html`)

The dashboard is divided into four areas:

| Area | Content | Description |
|------|------|------|
| Top Dashboard | Device safety score, total alerts, new this week | Global risk overview |
| Pie Chart Area | Alert type distribution (CRITICAL/WARNING/INFO ratio) | Quick assessment of current risk structure |
| Alert List | Searchable, sortable complete alert table | Filter by device, level, time |
| Device Ranking | Top N highest risk score devices and 30-day trend line chart | Helps biomedical engineering department formulate maintenance priorities |

---

## Alert Level Description

| Level | Color | Meaning | Response Guide |
|------|------|------|----------|
| CRITICAL | 🔴 Red | Device sustained alarms are highly correlated with adverse events (correlation ≥ 0.7), with obvious leading pattern | Immediately notify biomedical engineering and clinical departments, prioritize shutdown maintenance, report to medical device adverse event management system |
| WARNING | 🟡 Yellow | Device alarm frequency exceeds EWMA control limit or correlation ≥ 0.5, potential risk exists | Recommend scheduling inspection within 24-48 hours, increase inspection frequency, record in device ledger |
| INFO | 🟢 Green | Device operating normally, correlation below threshold, no obvious abnormal signals | Routine records, maintain original scheduled maintenance, continuous monitoring |

---

## Sample Data Description

`data/device_self_test_sample.csv` — 10 devices × 30 days historical simulated data:

```
device_id,device_name,check_time,alarm_code,alarm_level
D001,ICU Ventilator-01,2024-01-01 08:00:00,A001,CRITICAL
D002,Monitor-02,2024-01-01 09:00:00,B002,WARNING
...
```

`data/adverse_event_sample.csv` — Corresponding period patient adverse events:

```
event_id,event_time,device_id,event_type,severity
E001,2024-01-02 10:00:00,D001,Device fault causing alarm,high
E002,2024-01-03 14:00:00,D002,Parameter deviation,medium
...
```

Running `python scripts/generate_mock_data.py` generates **50 devices × 180 days** large-scale simulated data with three injected control scenarios:
- **High-risk devices**: High alarm frequency + high adverse event rate (for algorithm recall validation)
- **Low-risk devices**: No alarms + no adverse events (for false positive validation)
- **Random co-occurrence devices**: Random co-occurrence of alarms and events without causation (for algorithm discrimination validation)

---

## FAQ

**Q: What are the requirements for device self-test log format?**
A: CSV files need to contain the following columns (column names can be custom-mapped in `config.yaml`): `device_id` (device ID), `device_name` (device name), `check_time` (self-test time, format `YYYY-MM-DD HH:MM:SS`), `alarm_code` (alarm code), `alarm_level` (`CRITICAL`/`WARNING`/`NORMAL`).

**Q: Does the system support connecting to HIS or medical device management system databases?**
A: Current version supports CSV file import. To directly connect to HIS databases, implement a new data adapter under `src/adapters/` (inheriting the same interface), and register it in `factory.py`, without modifying the analysis engine.

**Q: How to add new data source formats (such as Excel or HL7)?**
A: Create a new adapter class under `src/adapters/` (such as `ExcelDeviceLogAdapter`), implement the `load()` method returning `List[DeviceLogEntry]`, and route by configuration type in `factory.py`.

**Q: How to tune EWMA parameters?**
A: `lambda_` (smoothing coefficient) recommended range 0.1–0.4: smaller value is smoother and less sensitive to short-term fluctuations; larger value is more sensitive and suitable for detecting rapid changes. `sigma_multiplier` recommended to keep 3.0 (3σ); can increase to 3.5 if false positives are too high.

**Q: Will LLM attribution explanations produce hallucinations?**
A: LLM explanations are for auxiliary reference only and not for clinical decision-making. The system outputs relatively stable results with low temperature (`temperature: 0.3`) and structured prompts. All LLM explanations are marked with "AI-assisted generation, for reference only" on the dashboard, with final judgment by biomedical engineering personnel.

**Q: Is real-time monitoring supported?**
A: Current version is batch processing mode (retrospective analysis of historical data). Real-time monitoring can be achieved by setting up a `cron` task to periodically run the analysis script, for example, refreshing analysis results and pushing alerts every hour.

---

## License

MIT License
