@echo off
REM 医疗器械不良事件先行预警系统 - 启动脚本

setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ============================================
echo 医疗器械不良事件先行预警系统
echo ============================================
echo.

REM 检查 Python 环境
python --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到 Python，请先安装 Python 3.8+
    exit /b 1
)

REM 检查 Node.js 环境
node --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到 Node.js，请先安装 Node.js 18+
    exit /b 1
)

REM 安装 Python 依赖
echo [1/4] 检查 Python 依赖...
pip install -r requirements.txt >nul 2>&1 || echo   (使用现有依赖)

REM 安装 Node.js 依赖
echo [1/4] 安装 Node.js 依赖...
if not exist "node_modules" (
    call npm install
)

REM 构建 TypeScript
echo [2/4] 构建 TypeScript...
call npm run build
if errorlevel 1 (
    echo 错误: TypeScript 编译失败
    exit /b 1
)

REM 运行 Python 分析
echo [3/4] 运行分析引擎...
python -m src.cli --config config.yaml
if errorlevel 1 (
    echo 警告: 分析流程有警告或部分失败，继续启动服务...
)

REM 启动 Dashboard 服务
echo [4/4] 启动 Dashboard 服务...
echo 访问 http://localhost:3000 查看分析结果
echo.
call npm run start -- serve