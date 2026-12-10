@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\manage.ps1" start
set EXITCODE=%ERRORLEVEL%
if not "%EXITCODE%"=="0" (
  echo.
  echo InsightHub 启动失败。请查看 logs\runtime 与 data\run 下的日志。
  pause
)
exit /b %EXITCODE%
