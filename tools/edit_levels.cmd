@echo off
setlocal
cd /d "%~dp0.."
if exist ".venv-preview\Scripts\pythonw.exe" (
    start "" ".venv-preview\Scripts\pythonw.exe" -m tools.level_editor %*
) else (
    python -m tools.level_editor %*
)
