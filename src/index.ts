import { Command } from 'commander';
import { analyzeCommand } from './commands/analyze';
import { dashboardCommand } from './commands/dashboard';
import { serveCommand } from './commands/serve';

const program = new Command();

program
  .name('device-ae-sentry')
  .description('医疗器械不良事件先行预警系统 CLI')
  .version('1.0.0');

program
  .command('analyze')
  .description('运行分析流程')
  .requiredOption('-c, --config <path>', '配置文件路径')
  .option('-o, --output <path>', '输出文件路径', 'output/results.json')
  .action(analyzeCommand);

program
  .command('dashboard')
  .description('生成 HTML dashboard')
  .requiredOption('-i, --input <path>', '输入 JSON 文件路径')
  .option('-o, --output <path>', '输出 HTML 路径', 'output/dashboard.html')
  .action(dashboardCommand);

program
  .command('serve')
  .description('启动 HTTP 服务器查看 dashboard')
  .option('-p, --port <port>', '端口号', '3000')
  .option('-d, --dir <path>', '静态文件目录', 'output')
  .action(serveCommand);

program.parse(process.argv);