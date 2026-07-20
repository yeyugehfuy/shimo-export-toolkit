@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "SCRIPT=shimo_export\export_shimo_documents.py"
set "VENV_PYTHON=.venv\Scripts\python.exe"

if not exist "%SCRIPT%" (
    echo [错误] 找不到导出程序：%CD%\%SCRIPT%
    echo 请确认项目文件完整后重试。
    echo.
    pause
    exit /b 1
)

if not exist "%VENV_PYTHON%" (
    echo [错误] 当前项目尚未安装运行环境。
    echo 请先双击运行“安装运行环境_Windows.cmd”，安装完成后再运行本工具。
    echo.
    pause
    exit /b 1
)

"%VENV_PYTHON%" "%SCRIPT%"
set "EXIT_CODE=%ERRORLEVEL%"

echo.
echo 程序已结束，退出代码：%EXIT_CODE%
pause
exit /b %EXIT_CODE%
