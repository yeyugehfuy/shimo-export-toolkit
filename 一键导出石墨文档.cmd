@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "SCRIPT=shimo_export\export_shimo_documents.py"
set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"

set /p "FOLDER_URL=请输入石墨文件夹链接："
if "%FOLDER_URL%"=="" (
    echo 文件夹链接不能为空。
    exit /b 1
)

echo.
echo [1] Word
echo [2] PDF
echo [3] Markdown
echo [4] 图片
echo [5] 全部格式
set /p "FORMAT_CHOICE=请选择导出格式："

if "%FORMAT_CHOICE%"=="1" set "EXPORT_FORMAT=word"
if "%FORMAT_CHOICE%"=="2" set "EXPORT_FORMAT=pdf"
if "%FORMAT_CHOICE%"=="3" set "EXPORT_FORMAT=markdown"
if "%FORMAT_CHOICE%"=="4" set "EXPORT_FORMAT=image"
if "%FORMAT_CHOICE%"=="5" set "EXPORT_FORMAT=all"
if not defined EXPORT_FORMAT (
    echo 无效的导出格式选项。
    exit /b 1
)

echo.
echo [1] 只同步新增文档
echo [2] 同步到指定日期，已下载的自动跳过
echo [3] 同步指定日期范围，已下载的自动跳过
echo [4] 强制重新同步全部文档（会重新下载已有内容）
echo [5] 只扫描，不下载
echo [0] 退出
set /p "SYNC_CHOICE=请选择同步方式："

if "%SYNC_CHOICE%"=="0" exit /b 0

if "%SYNC_CHOICE%"=="1" (
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --format "%EXPORT_FORMAT%" --mode new --headed %*
    exit /b !ERRORLEVEL!
)

if "%SYNC_CHOICE%"=="2" (
    set /p "END_DATE=请输入截止日期（例如 2026-07-19）："
    if "!END_DATE!"=="" exit /b 1
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --format "%EXPORT_FORMAT%" --mode range --end "!END_DATE!" --headed %*
    exit /b !ERRORLEVEL!
)

if "%SYNC_CHOICE%"=="3" (
    set /p "START_DATE=请输入开始日期（例如 2026-07-01）："
    set /p "END_DATE=请输入结束日期（例如 2026-07-19）："
    if "!START_DATE!"=="" exit /b 1
    if "!END_DATE!"=="" exit /b 1
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --format "%EXPORT_FORMAT%" --mode range --start "!START_DATE!" --end "!END_DATE!" --headed %*
    exit /b !ERRORLEVEL!
)

if "%SYNC_CHOICE%"=="4" (
    echo.
    echo 警告：此操作会强制重新下载所选格式的全部文档！
    set /p "FORCE_CONFIRM=请输入 FORCE 确认继续："
    if not "!FORCE_CONFIRM!"=="FORCE" (
        echo 已取消强制重新下载。
        exit /b 0
    )
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --format "%EXPORT_FORMAT%" --mode force --headed %*
    exit /b !ERRORLEVEL!
)

if "%SYNC_CHOICE%"=="5" (
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --format "%EXPORT_FORMAT%" --discover-only --headed %*
    exit /b !ERRORLEVEL!
)

echo 无效的同步方式选项。
exit /b 1
