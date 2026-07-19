@echo off
cd /d "%~dp0"

set "PYTHON_EXE=..\..\.venv\Scripts\python.exe"

if exist "%PYTHON_EXE%" (
    "%PYTHON_EXE%" "prepare_diary_analysis_batches.py"
) else (
    echo ERROR: Python virtual environment not found.
    echo Expected: %CD%\..\..\.venv\Scripts\python.exe
    pause
)
