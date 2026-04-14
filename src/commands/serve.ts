import * as http from 'http';
import * as fs from 'fs';
import * as path from 'path';
import chalk from 'chalk';

const MIME_TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.gif': 'image/gif',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon'
};

export async function serveCommand(options: { port?: string; dir?: string }) {
  const port = parseInt(options.port || '3000', 10);
  const staticDir = options.dir || 'output';

  if (!fs.existsSync(staticDir)) {
    console.error(chalk.red(`❌ 静态文件目录不存在: ${staticDir}`));
    console.log(chalk.yellow('💡 请先运行 "device-ae-sentry dashboard" 生成 dashboard 文件'));
    process.exit(1);
  }

  const server = http.createServer((req, res) => {
    const urlPath = req.url || '/';
    let filePath = path.join(staticDir, urlPath === '/' ? 'dashboard.html' : urlPath);

    if (!filePath.startsWith(path.resolve(staticDir))) {
      res.writeHead(403);
      res.end('Forbidden');
      return;
    }

    const ext = path.extname(filePath).toLowerCase();
    const contentType = MIME_TYPES[ext] || 'application/octet-stream';

    fs.readFile(filePath, (err, content) => {
      if (err) {
        const nodeErr = err as NodeJS.ErrnoException;
        if (nodeErr.code === 'ENOENT') {
          res.writeHead(404);
          res.end('Not Found');
        } else {
          res.writeHead(500);
          res.end('Server Error');
        }
        return;
      }
      res.writeHead(200, { 'Content-Type': contentType });
      res.end(content);
    });
  });

  server.listen(port, () => {
    console.log(chalk.green('✅ 服务器已启动!'));
    console.log(chalk.blue(`🌐 访问地址: http://localhost:${port}`));
    console.log(chalk.gray(`📁 静态目录: ${path.resolve(staticDir)}`));
    console.log(chalk.yellow('\n按 Ctrl+C 停止服务器'));
  });

  server.on('error', (err) => {
    const nodeErr = err as NodeJS.ErrnoException;
    if (nodeErr.code === 'EADDRINUSE') {
      console.error(chalk.red(`❌ 端口 ${port} 已被占用`));
      console.log(chalk.yellow(`💡 请使用 --port 参数指定其他端口`));
    } else {
      console.error(chalk.red('❌ 服务器错误:'), err.message);
    }
    process.exit(1);
  });
}