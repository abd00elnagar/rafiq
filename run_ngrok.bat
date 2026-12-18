@echo off
rem Same as run.bat (kept for old shortcuts): server + ngrok static domain (the URL never changes). Ctrl+C stops it.
rem   run_ngrok.bat          start
rem   run_ngrok.bat --stop   stop
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe") else (set "PY=python")
"%PY%" bridge\launch_ngrok.py %*
