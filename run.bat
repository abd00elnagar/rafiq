@echo off
rem One command: starts the server + HTTPS tunnel, prints the URL and API key. Ctrl+C stops it.
rem   run.bat          start
rem   run.bat --stop   stop
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe") else (set "PY=python")
"%PY%" bridge\launch.py %*
