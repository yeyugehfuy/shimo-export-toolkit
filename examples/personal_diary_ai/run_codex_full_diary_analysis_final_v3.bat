@echo off
cd /d "%~dp0"

set "PYTHON_EXE=..\..\.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
    echo ERROR: Python virtual environment not found.
    pause
    exit /b 1
)

where codex >nul 2>nul
if errorlevel 1 (
    echo ERROR: Codex CLI not found.
    pause
    exit /b 1
)

echo ============================================================
echo Codex Plus - Full Diary Analysis FINAL V3
echo ============================================================
echo.
echo FIXED: reasoning effort parameter quoting.
echo Uses your already signed-in Codex account.
echo Resume is supported.
echo.
"%PYTHON_EXE%" "run_codex_full_diary_analysis_final_v3.py"

pause
