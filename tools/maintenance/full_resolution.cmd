@echo off
setlocal
cd /d "%~dp0..\.."
if exist ".venv-preview\Scripts\python.exe" (
    ".venv-preview\Scripts\python.exe" -m tools.maintenance.pygame_full %*
) else (
    python -m tools.maintenance.pygame_full %*
)
