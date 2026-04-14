#!/bin/bash
# 医疗器械不良事件先行预警系统 - 启动脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "============================================"
echo "医疗器械不良事件先行预警系统"
echo "============================================"
echo ""

# 检查 Python 环境
if ! command -v python &> /dev/null; then
    echo "错误: 未找到 Python，请先安装 Python 3.8+"
    exit 1
fi

# 检查 Node.js 环境
if ! command -v node &> /dev/null; then
    echo "错误: 未找到 Node.js，请先安装 Node.js 18+"
    exit 1
fi

# 安装 Python 依赖（如果需要）
if [ ! -d "venv" ] && [ -f "requirements.txt" ]; then
    echo "[1/4] 检查 Python 依赖..."
    pip install -r requirements.txt
fi

# 安装 Node.js 依赖（如果需要）
if [ ! -d "node_modules" ] && [ -f "package.json" ]; then
    echo "[1/4] 安装 Node.js 依赖..."
    npm install
fi

# 构建 TypeScript
echo "[2/4] 构建 TypeScript..."
npm run build

# 运行 Python 分析
echo "[3/4] 运行分析引擎..."
python -m src.cli --config config.yaml

# 启动 Dashboard 服务
echo "[4/4] 启动 Dashboard 服务..."
echo "访问 http://localhost:3000 查看分析结果"
npm run start -- serve