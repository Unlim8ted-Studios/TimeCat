@echo off
setlocal
cd /d "%~dp0..\.."
if exist ".venv-preview\Scripts\python.exe" (
    ".venv-preview\Scripts\python.exe" main.py --pygame %*
) else (
    python main.py --pygame %*
)
