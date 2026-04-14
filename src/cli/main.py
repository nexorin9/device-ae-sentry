"""CLI entry point for Device AE Sentry analysis tool."""

import sys
import os
import yaml
import argparse
import importlib
from pathlib import Path

# Add src to path for module import
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.adapters.factory import DataAdapterFactory
from src.engine.orchestrator import AnalysisOrchestrator
from src.cli.report_formatter import ReportFormatter
from src.reporting.notifier import NotificationManager


# Required Python packages for the application
REQUIRED_PACKAGES = [
    "pandas",
    "numpy",
    "scipy",
    "yaml",
    "jinja2",
    "openpyxl",
]

# Minimum Python version
MIN_PYTHON_VERSION = (3, 9)


def _check_python_version() -> tuple:
    """Check if Python version meets minimum requirement.

    Returns:
        Tuple of (is_valid, version_string)
    """
    version = sys.version_info[:2]
    is_valid = version >= MIN_PYTHON_VERSION
    return is_valid, f"{version[0]}.{version[1]}"


def _check_dependencies() -> list:
    """Check if all required Python packages are installed.

    Returns:
        List of missing package names (empty if all installed)
    """
    missing = []
    for package in REQUIRED_PACKAGES:
        try:
            if package == "yaml":
                importlib.import_module("yaml")
            elif package == "openpyxl":
                importlib.import_module("openpyxl")
            else:
                importlib.import_module(package)
        except ImportError:
            missing.append(package)
    return missing


def _check_data_files(config: dict, base_path: Path) -> list:
    """Check if configured data files exist and are readable.

    Args:
        config: Parsed configuration dictionary
        base_path: Base directory for relative paths

    Returns:
        List of missing file paths (empty if all exist)
    """
    missing = []
    data_sources = config.get("data_sources", {})

    for source_name, source_config in data_sources.items():
        if not source_config.get("enabled", True):
            continue
        file_path = source_config.get("path")
        if not file_path:
            continue

        # Handle relative paths - resolve from base_path
        path = Path(file_path)
        if not path.is_absolute():
            path = base_path / path

        if not path.exists():
            missing.append(f"{source_name}: {file_path}")
        elif not path.is_file():
            missing.append(f"{source_name}: {file_path} (not a file)")
        else:
            # Check read permission
            try:
                with open(path, "r", encoding="utf-8") as f:
                    f.read(1)
            except PermissionError:
                missing.append(f"{source_name}: {file_path} (permission denied)")
            except Exception as e:
                missing.append(f"{source_name}: {file_path} ({e})")

    return missing


def _validate_config(config: dict, base_path: Path) -> list:
    """Validate configuration values and ranges.

    Args:
        config: Parsed configuration dictionary
        base_path: Base directory for relative paths

    Returns:
        List of validation error messages (empty if valid)
    """
    errors = []

    # Validate alarm thresholds
    alarm_thresholds = config.get("alarm_thresholds", {})
    critical_threshold = alarm_thresholds.get("critical_count_threshold")
    warning_threshold = alarm_thresholds.get("warning_count_threshold")

    if critical_threshold is not None and (not isinstance(critical_threshold, int) or critical_threshold < 1):
        errors.append("alarm_thresholds.critical_count_threshold must be a positive integer")
    if warning_threshold is not None and (not isinstance(warning_threshold, int) or warning_threshold < 1):
        errors.append("alarm_thresholds.warning_count_threshold must be a positive integer")
    if (critical_threshold is not None and warning_threshold is not None and
            critical_threshold > warning_threshold):
        errors.append("alarm_thresholds.critical_count_threshold should be <= warning_count_threshold")

    # Validate analysis parameters
    analysis = config.get("analysis", {})
    time_window = analysis.get("time_window_hours")
    correlation = analysis.get("correlation_threshold")
    min_leading = analysis.get("min_leading_hours")
    max_leading = analysis.get("max_leading_hours")

    if time_window is not None and (not isinstance(time_window, int) or time_window < 1):
        errors.append("analysis.time_window_hours must be a positive integer")
    if correlation is not None and (not isinstance(correlation, (int, float)) or not (0 <= correlation <= 1)):
        errors.append("analysis.correlation_threshold must be between 0 and 1")
    if min_leading is not None and (not isinstance(min_leading, int) or min_leading < 0):
        errors.append("analysis.min_leading_hours must be a non-negative integer")
    if max_leading is not None and (not isinstance(max_leading, int) or max_leading < 1):
        errors.append("analysis.max_leading_hours must be a positive integer")
    if (min_leading is not None and max_leading is not None and min_leading > max_leading):
        errors.append("analysis.min_leading_hours should be <= max_leading_hours")

    # Validate EWMA parameters
    ewma = config.get("ewma", {})
    lambda_ = ewma.get("lambda_")
    sigma = ewma.get("sigma_multiplier")

    if lambda_ is not None and (not isinstance(lambda_, (int, float)) or not (0 < lambda_ < 1)):
        errors.append("ewma.lambda_ must be between 0 and 1 (exclusive)")
    if sigma is not None and (not isinstance(sigma, (int, float)) or sigma < 0):
        errors.append("ewma.sigma_multiplier must be non-negative")

    # Validate alert rules
    alert_rules = config.get("alert_rules", {})
    critical_corr = alert_rules.get("critical_correlation")
    warning_corr = alert_rules.get("warning_correlation")

    if critical_corr is not None and (not isinstance(critical_corr, (int, float)) or not (0 <= critical_corr <= 1)):
        errors.append("alert_rules.critical_correlation must be between 0 and 1")
    if warning_corr is not None and (not isinstance(warning_corr, (int, float)) or not (0 <= warning_corr <= 1)):
        errors.append("alert_rules.warning_correlation must be between 0 and 1")
    if (critical_corr is not None and warning_corr is not None and critical_corr < warning_corr):
        errors.append("alert_rules.critical_correlation should be >= warning_correlation")

    # Validate LLM config
    llm = config.get("llm", {})
    llm_enabled = llm.get("enabled", False)
    api_key = llm.get("api_key", "").strip()

    if llm_enabled and not api_key:
        # Check if environment variable is set
        env_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not env_key:
            errors.append("llm.enabled is true but llm.api_key is empty and OPENAI_API_KEY environment variable is not set")

    return errors


def parse_args():
    """Parse command line arguments.

    Returns:
        Namespace object with parsed arguments
    """
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="医疗器械不良事件先行预警系统 - 医疗器械不良事件先行预警分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--config",
        type=str,
        default="config.yaml",
        help="Path to configuration YAML file (default: config.yaml)",
    )

    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Path to output JSON file for analysis results",
    )

    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colored terminal output",
    )

    parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="Number of top alerts to display (default: 20)",
    )

    parser.add_argument(
        "--export-json",
        type=str,
        default=None,
        help="Export analysis results to specified JSON file path",
    )

    parser.add_argument(
        "--export-csv",
        type=str,
        default=None,
        help="Export alerts to specified CSV file path",
    )

    parser.add_argument(
        "--time-window",
        type=int,
        default=None,
        help="Override analysis time window in hours",
    )

    parser.add_argument(
        "--correlation-threshold",
        type=float,
        default=None,
        help="Override correlation threshold (0-1)",
    )

    parser.add_argument(
        "--notify",
        action="store_true",
        help="Send alert notifications via email and/or Lark webhook",
    )

    return parser.parse_args()


def run_analysis(config_path: str, args) -> AnalysisOrchestrator:
    """Run analysis pipeline with given configuration.

    Args:
        config_path: Path to configuration YAML file
        args: Parsed command line arguments

    Returns:
        AnalysisOrchestrator instance with completed analysis

    Raises:
        FileNotFoundError: If config or data files not found
        ValueError: If data loading fails
    """
    config = Path(config_path)
    if not config.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    # Get base path for relative path resolution
    base_path = config.parent

    # Check Python version
    print("[*] Checking Python environment...")
    is_valid_py, py_version = _check_python_version()
    if not is_valid_py:
        raise SystemExit(f"[!] Python {py_version} detected. This tool requires Python {'.'.join(map(str, MIN_PYTHON_VERSION))} or higher.")

    # Check required packages
    missing_pkgs = _check_dependencies()
    if missing_pkgs:
        print(f"[!] Missing required packages: {', '.join(missing_pkgs)}")
        print(f"    Install with: pip install -r requirements.txt")
        raise SystemExit(1)

    # Load configuration
    print(f"[*] Loading configuration from {config_path}...")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config_data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise SystemExit(f"[!] Invalid YAML in config file: {e}")
    except PermissionError:
        raise SystemExit(f"[!] Permission denied reading config file: {config_path}")

    # Validate configuration values
    print("[*] Validating configuration...")
    config_errors = _validate_config(config_data, base_path)
    if config_errors:
        print("[!] Configuration validation failed:")
        for err in config_errors:
            print(f"    - {err}")
        raise SystemExit(1)

    # Check data files exist
    print("[*] Checking data files...")
    missing_files = _check_data_files(config_data, base_path)
    if missing_files:
        print(f"[!] Data file(s) not found or not readable:")
        for f in missing_files:
            print(f"    - {f}")
        print(f"    Please check the paths in config.yaml or ensure data files exist.")
        raise SystemExit(1)

    # Load configuration and data
    factory = DataAdapterFactory.from_config(config_path)
    factory.load_all()

    # Create and run orchestrator
    orchestrator = AnalysisOrchestrator(
        device_adapter=factory,
        event_adapter=factory,
    )

    print("[*] Running analysis pipeline...")

    try:
        orchestrator.run_analysis(
            time_window_hours=args.time_window,
            correlation_threshold=args.correlation_threshold,
        )
    except ValueError as e:
        print(f"[!] Analysis error: {e}")
        raise

    print("[*] Analysis complete.")

    # Export results if requested
    if args.export_json:
        output_path = Path(args.export_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        orchestrator.export_results(str(output_path))
        print(f"[*] Results exported to {args.export_json}")

    return orchestrator


def main():
    """Main CLI entry point."""
    args = parse_args()

    try:
        orchestrator = run_analysis(args.config, args)

        # Get analysis results
        summary = orchestrator.get_summary_stats()
        alerts = orchestrator.get_alerts()
        top_devices = orchestrator.get_top_risk_devices(top_n=20)

        # Format and display report
        formatter = ReportFormatter(use_color=not args.no_color)
        report = formatter.format_full_report(
            summary=summary,
            alerts=alerts,
            top_devices=top_devices,
        )
        print(report)

        # Export to CSV if requested
        if args.export_csv:
            import csv

            output_path = Path(args.export_csv)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Alert ID", "Device ID", "Device Name", "Level",
                    "Event Type", "Correlation Score", "SPC Anomaly",
                    "Leading Hours", "Description", "Recommendation"
                ])
                for alert in alerts:
                    writer.writerow([
                        alert.alert_id,
                        alert.device_id,
                        alert.device_name,
                        alert.alert_level.value,
                        alert.event_type,
                        f"{alert.correlation_score:.4f}",
                        "Yes" if alert.spc_anomaly else "No",
                        alert.leading_hours or "",
                        alert.description,
                        alert.recommendation or "",
                    ])
            print(f"[*] Alerts exported to CSV: {args.export_csv}")

        # Save JSON output if requested via --output
        if args.output:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            orchestrator.export_results(str(output_path))
            print(f"[*] JSON output saved to {args.output}")

        # Send notifications if requested
        if args.notify:
            print("[*] Sending notifications...")
            notifier = NotificationManager(args.config)
            if notifier.has_enabled_notifiers():
                # Convert alerts to dicts for notifier
                alerts_dict = [alert.model_dump() for alert in alerts]
                summary_dict = summary.model_dump()
                results = notifier.send_all(alerts_dict, summary_dict)
                for channel, result in results.items():
                    status = "✅" if result["success"] else "❌"
                    print(f"[*] {channel.upper()} notification: {status} {result['message']}")

    except FileNotFoundError as e:
        print(f"[!] Error: {e}")
        sys.exit(1)
    except ValueError as e:
        print(f"[!] Error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"[!] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()