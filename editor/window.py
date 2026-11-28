"""Launch the workshop in a standalone desktop app window using an installed engine."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def find_engine():
    candidates = []
    for name in ("msedge", "chrome", "chromium", "chromium-browser"):
        executable = shutil.which(name)
        if executable:
            candidates.append(Path(executable))
    if os.name == "nt":
        for key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            root = Path(os.environ.get(key, ""))
            candidates.extend(
                (
                    root / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                    root / "Google" / "Chrome" / "Application" / "chrome.exe",
                )
            )
    return next((path for path in candidates if path.is_file()), None)


def window_command(engine, url, profile):
    return [
        str(engine),
        "--app=" + url,
        "--user-data-dir=" + str(profile),
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-mode",
        "--window-size=1500,950",
    ]


def run_window(url):
    engine = find_engine()
    if engine is None:
        raise RuntimeError(
            "Install Microsoft Edge or Chrome, or launch with --browser."
        )
    profile = Path(tempfile.mkdtemp(prefix="asciicat-editor-window-")).resolve()
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        process = subprocess.Popen(
            window_command(engine, url, profile), creationflags=flags
        )
        return process.wait()
    finally:
        # Remove only this invocation's disposable browser profile.
        if profile.parent == Path(
            tempfile.gettempdir()
        ).resolve() and profile.name.startswith("asciicat-editor-window-"):
            shutil.rmtree(profile, ignore_errors=True)
