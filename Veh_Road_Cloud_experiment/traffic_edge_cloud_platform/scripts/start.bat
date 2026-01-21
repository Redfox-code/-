@echo off
chcp 65001 >nul
title 车路云一体化交通仿真平台

echo.
echo ========================================
echo   车路云一体化交通仿真平台启动脚本
echo ========================================
echo.

REM 获取脚本所在目录，然后切换到src目录
set SCRIPT_DIR=%~dp0
set PROJECT_DIR=%SCRIPT_DIR%..
set SRC_DIR=%PROJECT_DIR%\src

REM 检查src目录是否存在
if not exist "%SRC_DIR%" (
    echo [ERROR] 未找到src目录: %SRC_DIR%
    pause
    exit /b 1
)

REM 切换到src目录
cd /d "%SRC_DIR%"
echo [INFO] 工作目录: %CD%
echo.

REM 检查Python是否安装
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] 未找到Python，请先安装Python 3.8+
    pause
    exit /b 1
)

REM 检查Python版本
echo [INFO] Python版本:
python --version
echo.

REM 检查main.py是否存在
if not exist "main.py" (
    echo [ERROR] 未找到main.py文件
    pause
    exit /b 1
)

REM 检查依赖
echo [INFO] 检查Python依赖...
python -c "import fastapi, uvicorn, pymysql, websockets" 2>nul
if %errorlevel% neq 0 (
    echo [WARN] 缺少依赖，正在安装...
    pip install fastapi uvicorn pymysql websockets pyyaml traci
)
echo.

echo 请选择启动模式:
echo   1. 同时启动仿真和云端服务 (推荐)
echo   2. 只启动仿真
echo   3. 只启动云端服务
echo   4. 退出
echo.

set /p choice="请输入选项 (1-4): "

if "%choice%"=="1" (
    echo.
    echo [INFO] 同时启动仿真和云端服务...
    python main.py --mode all --open-browser
) else if "%choice%"=="2" (
    echo.
    echo [INFO] 只启动仿真...
    python main.py --mode simulation
) else if "%choice%"=="3" (
    echo.
    echo [INFO] 只启动云端服务...
    python main.py --mode cloud --open-browser
) else if "%choice%"=="4" (
    echo.
    echo 再见!
    timeout /t 2 >nul
    exit /b 0
) else (
    echo.
    echo [ERROR] 无效选择
    pause
    exit /b 1
)

echo.
echo 按任意键退出...
pause >nul