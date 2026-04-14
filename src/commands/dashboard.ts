import * as fs from 'fs';
import * as path from 'path';
import chalk from 'chalk';

interface DashboardData {
  alerts: Array<{
    device_id: string;
    device_name: string;
    alert_type: string;
    severity: string;
    correlation_score: number;
    description: string;
    timestamp: string;
  }>;
  summary: {
    total_alerts: number;
    critical_count: number;
    warning_count: number;
    info_count: number;
    devices_checked: number;
    correlations_found: number;
  };
  device_rankings?: Array<{
    device_id: string;
    device_name: string;
    risk_score: number;
    alarm_count: number;
    event_count: number;
  }>;
}

export async function dashboardCommand(options: { input: string; output?: string }) {
  console.log(chalk.blue('📊 生成 HTML Dashboard...'));

  const inputPath = options.input;
  const outputPath = options.output || 'output/dashboard.html';

  if (!fs.existsSync(inputPath)) {
    console.error(chalk.red(`❌ 输入文件不存在: ${inputPath}`));
    process.exit(1);
  }

  let data: DashboardData;
  try {
    data = JSON.parse(fs.readFileSync(inputPath, 'utf-8'));
  } catch (e) {
    console.error(chalk.red('❌ 无法解析输入 JSON 文件'));
    process.exit(1);
  }

  const html = generateDashboardHTML(data);

  const outputDir = path.dirname(outputPath);
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  fs.writeFileSync(outputPath, html, 'utf-8');
  console.log(chalk.green(`✅ Dashboard 已生成: ${outputPath}`));
}

function generateDashboardHTML(data: DashboardData): string {
  const alertsJSON = JSON.stringify(data.alerts || []);
  const summary = data.summary || {};
  const rankings = data.device_rankings || [];

  const rankingsHTML = rankings.length > 0 ? rankings.map((d, i) => `
    <div class="d-flex justify-content-between align-items-center p-2 mb-2 bg-light rounded">
      <span class="badge bg-${i === 0 ? 'danger' : i === 1 ? 'warning' : 'secondary'}">#${i + 1}</span>
      <span class="flex-grow-1 mx-2">${d.device_name}</span>
      <span class="text-muted">风险: ${d.risk_score.toFixed(2)}</span>
    </div>
  `).join('') : '<p class="text-muted">暂无排名数据</p>';

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>医疗器械不良事件先行预警系统 - Dashboard</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
  <style>
    body { background-color: #f5f7fa; }
    .card { border: none; border-radius: 12px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }
    .stat-card { transition: transform 0.2s; }
    .stat-card:hover { transform: translateY(-2px); }
    .severity-critical { color: #dc3545; }
    .severity-warning { color: #ffc107; }
    .severity-info { color: #198754; }
    .table-responsive { border-radius: 8px; overflow: hidden; }
    .alert-critical { background-color: #fff5f5; }
    .alert-warning { background-color: #fffdf0; }
    .alert-info { background-color: #f0fff4; }
  </style>
</head>
<body>
  <div class="container-fluid py-4">
    <h2 class="mb-4">🏥 医疗器械不良事件先行预警系统</h2>

    <div class="row mb-4">
      <div class="col-md-2">
        <div class="card stat-card p-3 text-center">
          <h5 class="text-muted mb-2">检查设备</h5>
          <h3 class="mb-0">${summary.devices_checked || 0}</h3>
        </div>
      </div>
      <div class="col-md-2">
        <div class="card stat-card p-3 text-center">
          <h5 class="text-muted mb-2">发现关联</h5>
          <h3 class="mb-0">${summary.correlations_found || 0}</h3>
        </div>
      </div>
      <div class="col-md-2">
        <div class="card stat-card p-3 text-center">
          <h5 class="text-muted mb-2">告警总数</h5>
          <h3 class="mb-0">${summary.total_alerts || 0}</h3>
        </div>
      </div>
      <div class="col-md-2">
        <div class="card stat-card p-3 text-center alert-critical">
          <h5 class="text-muted mb-2">CRITICAL</h5>
          <h3 class="mb-0 severity-critical">${summary.critical_count || 0}</h3>
        </div>
      </div>
      <div class="col-md-2">
        <div class="card stat-card p-3 text-center alert-warning">
          <h5 class="text-muted mb-2">WARNING</h5>
          <h3 class="mb-0 severity-warning">${summary.warning_count || 0}</h3>
        </div>
      </div>
      <div class="col-md-2">
        <div class="card stat-card p-3 text-center alert-info">
          <h5 class="text-muted mb-2">INFO</h5>
          <h3 class="mb-0 severity-info">${summary.info_count || 0}</h3>
        </div>
      </div>
    </div>

    <div class="row">
      <div class="col-md-8">
        <div class="card p-4">
          <h5 class="card-title mb-3">🔔 告警详情</h5>
          <div class="table-responsive">
            <table class="table table-hover" id="alertTable">
              <thead>
                <tr>
                  <th>设备名称</th>
                  <th>告警类型</th>
                  <th>级别</th>
                  <th>相关度</th>
                  <th>时间</th>
                  <th>描述</th>
                </tr>
              </thead>
              <tbody id="alertTableBody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="col-md-4">
        <div class="card p-4">
          <h5 class="card-title mb-3">🏆 设备风险排名</h5>
          <div id="deviceRanking">${rankingsHTML}</div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const alerts = ${alertsJSON};

    function getSeverityClass(severity) {
      switch(severity) {
        case 'CRITICAL': return 'alert-critical';
        case 'WARNING': return 'alert-warning';
        default: return 'alert-info';
      }
    }

    function renderAlerts() {
      const tbody = document.getElementById('alertTableBody');
      if (!alerts || alerts.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="text-center text-muted">暂无告警</td></tr>';
        return;
      }
      tbody.innerHTML = alerts.map(function(alert) {
        var severityClass = getSeverityClass(alert.severity);
        var badgeClass = alert.severity === 'CRITICAL' ? 'danger' : alert.severity === 'WARNING' ? 'warning' : 'success';
        return '<tr class="' + severityClass + '">' +
          '<td>' + (alert.device_name || alert.device_id) + '</td>' +
          '<td>' + alert.alert_type + '</td>' +
          '<td><span class="badge bg-' + badgeClass + '">' + alert.severity + '</span></td>' +
          '<td>' + (alert.correlation_score * 100).toFixed(1) + '%</td>' +
          '<td>' + (alert.timestamp || '-') + '</td>' +
          '<td>' + (alert.description || '') + '</td></tr>';
      }).join('');
    }

    renderAlerts();
  </script>
</body>
</html>`;
}