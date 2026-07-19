@echo off
cd /d "%~dp0"

set "PYTHON_EXE=..\..\.venv\Scripts\python.exe"

if exist "%PYTHON_EXE%" (
    "%PYTHON_EXE%" "build_personal_diary_kb.py"
) else (
    echo ERROR: Python virtual environment not found.
    echo Expected: %CD%\..\..\.venv\Scripts\python.exe
    pause
)
