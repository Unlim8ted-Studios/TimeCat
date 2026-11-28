@echo off
setlocal
cd /d "%~dp0.."
if exist ".venv-preview\Scripts\pythonw.exe" (
    start "" ".venv-preview\Scripts\pythonw.exe" -m editor.server %*
) else (
    python -m editor.server %*
)
