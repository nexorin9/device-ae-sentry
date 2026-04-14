import { spawn } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';
import chalk from 'chalk';
import figlet from 'figlet';

interface AlertRecord {
  device_id: string;
  device_name: string;
  alert_type?: string;
  event_type?: string;
  severity?: string;
  alert_level?: string;
  correlation_score: number;
  description?: string;
  timestamp?: string;
}

interface AnalysisResult {
  alerts: AlertRecord[];
  summary: {
    // 支持 Python 输出的两种字段命名
    total_alerts: number;
    critical_count?: number;
    critical_alerts?: number;
    warning_count?: number;
    warning_alerts?: number;
    info_count?: number;
    info_alerts?: number;
    devices_checked?: number;
    total_devices?: number;
    correlations_found?: number;
    devices_with_correlation?: number;
  };
  device_rankings?: DeviceRanking[];
  top_risk_devices?: DeviceRanking[];
}

export async function analyzeCommand(options: { config: string; output?: string }) {
  console.log(chalk.blue('🚀 启动医疗器械不良事件先行预警分析...'));
  console.log(chalk.gray(`📄 配置文件: ${options.config}`));

  // 调用 Python 分析引擎
  const pythonScript = path.join(__dirname, '..', '..', 'src', 'cli', 'main.py');
  const outputPath = options.output || 'output/results.json';

  // 确保 output 目录存在
  const outputDir = path.dirname(outputPath);
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  return new Promise<void>((resolve, reject) => {
    const process = spawn('python', ['-m', 'src.cli', '--config', options.config, '--export-json', outputPath], {
      cwd: path.join(__dirname, '../..'),
      shell: true
    });

    let stdout = '';
    let stderr = '';

    process.stdout.on('data', (data) => {
      stdout += data.toString();
    });

    process.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    process.on('close', (code) => {
      if (code === 0) {
        console.log(chalk.green('✅ 分析完成!'));

        // 读取并显示结果
        if (fs.existsSync(outputPath)) {
          try {
            const result: AnalysisResult = JSON.parse(fs.readFileSync(outputPath, 'utf-8'));
            displayResults(result);
          } catch (e) {
            console.log(chalk.yellow('⚠️  无法解析输出文件，但仍显示 CLI 输出:'));
            console.log(stdout);
          }
        } else {
          console.log(stdout);
        }
        resolve();
      } else {
        console.error(chalk.red('❌ 分析失败!'));
        console.error(stderr || stdout);
        reject(new Error(`分析失败，退出码: ${code}`));
      }
    });
  });
}

function displayResults(result: AnalysisResult) {
  // 使用 figlet 显示统计摘要
  displaySummaryStats(result.summary);

  // 设备排名（兼容两种字段名）
  const rankings = result.device_rankings || result.top_risk_devices;
  if (rankings && rankings.length > 0) {
    displayDeviceRanking(rankings);
  }

  // 告警列表
  if (result.alerts && result.alerts.length > 0) {
    console.log(chalk.white.bold('  🔔 告警详情\n'));
    displayAlertTable(result.alerts);
  } else {
    console.log(chalk.gray('  📭 暂无告警记录\n'));
  }
}

function displayAlertTable(alerts: AlertRecord[]) {
  // 表头
  const header = [
    chalk.white('设备'),
    chalk.white('告警类型'),
    chalk.white('级别'),
    chalk.white('相关度'),
    chalk.white('描述')
  ];

  console.log(header.join(' | '));
  console.log(chalk.gray('-'.repeat(120)));

  alerts.forEach((alert) => {
    const severity = alert.severity ?? alert.alert_level ?? 'INFO';
    const alertType = alert.alert_type ?? alert.event_type ?? '-';
    const desc = alert.description ?? '';
    const severityColor = severity === 'CRITICAL' ? chalk.red :
                         severity === 'WARNING' ? chalk.yellow :
                         chalk.green;
    const row = [
      chalk.cyan((alert.device_name ?? '').substring(0, 12)),
      chalk.white(alertType.substring(0, 12)),
      severityColor(severity),
      chalk.magenta((alert.correlation_score * 100).toFixed(1) + '%'),
      chalk.gray(desc.substring(0, 50))
    ];
    console.log(row.join(' | '));
  });
  console.log('');
}

function displaySummaryStats(summary: AnalysisResult['summary']) {
  console.log('\n' + chalk.bold.cyan(figlet.textSync('AE Sentry', { font: 'Small' })));
  console.log(chalk.gray('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'));
  console.log(chalk.white.bold('  医疗器械不良事件先行预警系统'));
  console.log(chalk.gray('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n'));

  const devicesChecked = summary.devices_checked ?? summary.total_devices ?? 0;
  const correlationsFound = summary.correlations_found ?? summary.devices_with_correlation ?? 0;
  const totalAlerts = summary.total_alerts ?? 0;
  const criticalCount = summary.critical_count ?? summary.critical_alerts ?? 0;
  const warningCount = summary.warning_count ?? summary.warning_alerts ?? 0;
  const infoCount = summary.info_count ?? summary.info_alerts ?? 0;

  console.log(chalk.white('  📋 统计摘要\n'));
  console.log(chalk.cyan('    ├─ ') + chalk.white('检查设备:   ') + chalk.green(devicesChecked.toString()));
  console.log(chalk.cyan('    ├─ ') + chalk.white('发现关联:   ') + chalk.green(correlationsFound.toString()));
  console.log(chalk.cyan('    └─ ') + chalk.white('告警总数:   ') + chalk.green(totalAlerts.toString()));

  console.log(chalk.white('\n  📊 告警级别分布\n'));
  console.log(chalk.red('    ● CRITICAL:  ') + chalk.red.bold(criticalCount.toString()));
  console.log(chalk.yellow('    ● WARNING:   ') + chalk.yellow.bold(warningCount.toString()));
  console.log(chalk.green('    ● INFO:      ') + chalk.green.bold(infoCount.toString()));
  console.log(chalk.gray('\n'));
}

interface DeviceRanking {
  device_id: string;
  device_name: string;
  risk_score?: number;
  max_score?: number;
  alarm_count?: number;
  total_alarms?: number;
  event_count: number;
}

function displayDeviceRanking(devices: DeviceRanking[]) {
  if (!devices || devices.length === 0) {
    console.log(chalk.gray('\n  📌 设备排名: 暂无数据\n'));
    return;
  }

  console.log(chalk.white.bold('\n  📌 设备风险排名 (Top 10)\n'));

  // 表头
  const header = [
    chalk.white('排名'),
    chalk.white('设备名称'),
    chalk.white('风险评分'),
    chalk.white('报警次数'),
    chalk.white('事件次数')
  ];
  console.log(header.join(' | '));
  console.log(chalk.gray('-'.repeat(90)));

  devices.slice(0, 10).forEach((device, index) => {
    const rankColor = index === 0 ? chalk.red.bold :
                      index === 1 ? chalk.yellow.bold :
                      index === 2 ? chalk.cyan.bold :
                      chalk.white;
    const riskScore = device.risk_score ?? device.max_score ?? 0;
    const alarmCount = device.alarm_count ?? device.total_alarms ?? 0;
    const riskColor = riskScore >= 0.8 ? chalk.red :
                      riskScore >= 0.5 ? chalk.yellow :
                      chalk.green;
    const row = [
      rankColor(`#${(index + 1).toString().padStart(2, ' ')}`),
      chalk.cyan(device.device_name.substring(0, 15).padEnd(15)),
      riskColor(riskScore.toFixed(3).padStart(7)),
      chalk.magenta(alarmCount.toString().padStart(6)),
      chalk.magenta(device.event_count.toString().padStart(6))
    ];
    console.log(row.join(' | '));
  });
  console.log(chalk.gray('\n'));
}