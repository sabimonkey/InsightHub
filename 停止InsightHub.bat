@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\manage.ps1" stop -IncludeBgeOnStop -StopComposeOnStop
set EXITCODE=%ERRORLEVEL%
if not "%EXITCODE%"=="0" (
  echo.
  echo InsightHub 停止失败。请查看 logs\runtime 与 data\run 下的日志。
  pause
)
exit /b %EXITCODE%
