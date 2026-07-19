@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "SCRIPT=shimo_export\export_shimo_diary_to_word_folder_sync_v5.py"
set "PYTHON_EXE=.venv\Scripts\python.exe"

echo ============================================================
echo Shimo Export Toolkit - Word 稳定版
echo 石墨文档批量导出与增量同步
echo ============================================================
echo.

if not exist "%SCRIPT%" (
    echo 错误：找不到核心程序：
    echo %CD%\%SCRIPT%
    echo.
    pause
    exit /b 1
)

if not exist "%PYTHON_EXE%" (
    set "PYTHON_EXE=python"
)

set /p "FOLDER_URL=请输入石墨文件夹链接："
if "%FOLDER_URL%"=="" (
    echo.
    echo 错误：文件夹链接不能为空。
    pause
    exit /b 1
)

echo.
echo [1] 只同步新增文档
echo [2] 只同步到指定日期，已下载的自动跳过
echo [3] 同步指定日期范围，已下载的自动跳过
echo [4] 强制重新同步全部文档
echo [5] 只扫描，不下载
echo [0] 退出
echo.

set /p "CHOICE=请输入选项："

if "%CHOICE%"=="0" exit /b 0

if "%CHOICE%"=="1" (
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --mode new --headed
    goto END
)

if "%CHOICE%"=="2" (
    echo.
    set /p "END_DATE=请输入截止日期，例如 2026-07-11："
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --mode range --end "!END_DATE!" --headed
    goto END
)

if "%CHOICE%"=="3" (
    echo.
    set /p "START_DATE=请输入开始日期，例如 2026-07-01："
    set /p "END_DATE=请输入结束日期，例如 2026-07-11："
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --mode range --start "!START_DATE!" --end "!END_DATE!" --headed
    goto END
)

if "%CHOICE%"=="4" (
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --mode all --headed
    goto END
)

if "%CHOICE%"=="5" (
    "%PYTHON_EXE%" "%SCRIPT%" --folder-url "%FOLDER_URL%" --discover-only --headed
    goto END
)

echo.
echo 输入无效，请重新运行并选择 0 到 5。

:END
set "EXIT_CODE=%ERRORLEVEL%"
echo.
echo ============================================================
echo 运行结束，退出代码：%EXIT_CODE%
echo ============================================================
pause
exit /b %EXIT_CODE%
