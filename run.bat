@echo off
rem One command: starts the server + your fixed ngrok link, prints the URL and API key. Ctrl+C stops it.
rem   run.bat               start (ngrok, fixed link)
rem   run.bat --cloudflare  start with a random Cloudflare link instead
rem   run.bat --stop        stop
rem   run.bat --status      is it running?
rem   run.bat --talk        test with this PC's mic and speaker (add --lang en for English)
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe") else (set "PY=python")
if /i "%~1"=="--cloudflare" (
  "%PY%" bridge\launch.py %2 %3 %4 %5 %6 %7 %8 %9
  exit /b %errorlevel%
)
set "LAUNCHER=bridge\launch_ngrok.py"
for %%a in (%*) do if /i "%%~a"=="--talk" set "LAUNCHER=bridge\launch.py"
"%PY%" %LAUNCHER% %*
