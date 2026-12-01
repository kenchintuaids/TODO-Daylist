@echo off
rem Double-click to start the notes model. Keep this window open while you use the Notes page.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo The .venv folder is missing. Follow the setup steps in README.md first.
  pause
  exit /b 1
)
rem Fully offline: never contact the Hugging Face website while running.
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
.venv\Scripts\python.exe server.py
pause
