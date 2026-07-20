@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "SCRIPT=shimo_export\export_shimo_documents.py"
set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"

set /p "FOLDER_URL=请输入石墨文件夹链接："
if "%FOLDER_URL%"=="" exit /b 1

echo [1] Word
echo [2] PDF
echo [3] Markdown
echo [4] 图片
echo [5] 全部格式
set /p "FORMAT_CHOICE=请选择导出格式："
set "EXPORT_FORMAT=word"
if "%FORMAT_CHOICE%"=="2" set "EXPORT_FORMAT=pdf"
if "%FORMAT_CHOICE%"=="3" set "EXPORT_FORMAT=markdown"
if "%FORMAT_CHOICE%"=="4" set "EXPORT_FORMAT=image"
if "%FORMAT_CHOICE%"=="5" set "EXPORT_FORMAT=all"

rem 透传附加参数，例如：--limit 1 --debug
"%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --format "%EXPORT_FORMAT%" --headed %*
exit /b %ERRORLEVEL%
