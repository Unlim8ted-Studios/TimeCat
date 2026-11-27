@echo off
setlocal
cd /d "%~dp0.."
if exist ".venv-preview\Scripts\python.exe" (
    ".venv-preview\Scripts\python.exe" -m tools.bundle_game %*
) else (
    python -m tools.bundle_game %*
)
