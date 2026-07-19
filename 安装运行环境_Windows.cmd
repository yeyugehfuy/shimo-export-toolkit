@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo Shimo Export Toolkit - Windows 环境安装
echo ============================================================
echo.

python --version >nul 2>nul
if errorlevel 1 (
    echo 错误：没有找到 Python。
    echo 请先安装 Python 3，并在安装时勾选 Add Python to PATH。
    echo.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo 正在创建 Python 虚拟环境...
    python -m venv .venv
    if errorlevel 1 goto FAILED
)

echo 正在安装 Python 依赖...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto FAILED

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto FAILED

echo 正在安装 Playwright Chromium 浏览器...
".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto FAILED

echo.
echo ============================================================
echo 安装完成。
echo 现在可以双击“一键批量导出石墨Word_稳定版.cmd”。
echo ============================================================
pause
exit /b 0

:FAILED
echo.
echo 安装失败，请查看上方错误信息。
pause
exit /b 1
