@echo off
cd /d "%~dp0"

set "PYTHON_EXE=..\..\.venv\Scripts\python.exe"

if exist "%PYTHON_EXE%" (
    "%PYTHON_EXE%" "count_diary_stats_auto.py"
) else (
    echo ERROR: Python virtual environment not found.
    pause
)
