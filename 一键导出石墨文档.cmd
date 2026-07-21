@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

if not exist ".venv\Scripts\python.exe" (
    echo Python environment is not installed.
    echo Run setup first: install_environment_windows.cmd
    pause
    exit /b 1
)

".venv\Scripts\python.exe" "shimo_export\export_shimo_documents.py" --interactive --headed %*
set "EXIT_CODE=%ERRORLEVEL%"
echo.
pause
exit /b %EXIT_CODE%
