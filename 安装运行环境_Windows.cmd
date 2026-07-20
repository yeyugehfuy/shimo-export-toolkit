@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "VENV_PYTHON=.venv\Scripts\python.exe"
set "BASE_PYTHON="

echo ============================================================
echo Shimo Export Toolkit - Windows 环境安装
echo ============================================================
echo.

if exist "%VENV_PYTHON%" (
    echo 已找到当前项目的 Python 虚拟环境，将继续检查并安装依赖。
    goto INSTALL_DEPENDENCIES
)

echo 正在查找可用的 Python 3...
py -3 --version >nul 2>&1
if not errorlevel 1 (
    set "BASE_PYTHON=py -3"
    echo 已找到 Python Launcher：py -3
    goto CREATE_VENV
)

python -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)" >nul 2>&1
if not errorlevel 1 (
    set "BASE_PYTHON=python"
    echo 已找到 Python：python
    goto CREATE_VENV
)

echo.
echo [错误] 没有找到可用的 Python 3。
echo 请安装 Python 3，并重新运行安装脚本。
echo Python 官方下载地址：https://www.python.org/downloads/windows/
echo.
pause
exit /b 1

:CREATE_VENV
echo.
echo 正在创建当前项目的 Python 虚拟环境...
%BASE_PYTHON% -m venv .venv
if errorlevel 1 goto FAILED

if not exist "%VENV_PYTHON%" (
    echo [错误] 虚拟环境创建后仍找不到：%VENV_PYTHON%
    goto FAILED
)

:INSTALL_DEPENDENCIES
if not exist "requirements.txt" (
    echo [错误] 找不到 requirements.txt，请确认项目文件完整。
    goto FAILED
)

echo.
echo 正在安装 Python 依赖...
"%VENV_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto FAILED

"%VENV_PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto FAILED

echo 正在安装 Playwright Chromium 浏览器...
"%VENV_PYTHON%" -m playwright install chromium
if errorlevel 1 goto FAILED

echo.
echo ============================================================
echo 安装完成。
echo 现在可以双击“一键导出石墨文档.cmd”开始使用。
echo ============================================================
pause
exit /b 0

:FAILED
echo.
echo [错误] 安装失败，请查看上方错误信息后重试。
pause
exit /b 1
