@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "SCRIPT=shimo_export\export_shimo_documents.py"
set "PYTHON_EXE=.venv\Scripts\python.exe"

if not exist "%SCRIPT%" (
    echo [错误] 找不到程序：%CD%\%SCRIPT%
    pause
    exit /b 1
)

if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"
"%PYTHON_EXE%" "%SCRIPT%"
set "EXIT_CODE=%ERRORLEVEL%"

echo.
echo 程序已结束，退出代码：%EXIT_CODE%
pause
exit /b %EXIT_CODE%
