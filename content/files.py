"""Versioned JSON project files and atomic, revision-checked writes."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading

FORMAT = "timecat"
VERSION = 1
ENGINE_ROOT=Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("TIMECAT_PROJECT_ROOT", ENGINE_ROOT)).resolve()
WRITE_LOCK=threading.RLock()


def install_root():
    return Path(os.environ.get("TIMECAT_INSTALL_ROOT", ROOT)).resolve()


def user_root():
    return Path(os.environ.get("TIMECAT_USER_ROOT", Path.home() / ".timecat"))


def read(path):
    return read_with_revision(path)[0]


def read_with_revision(path):
    path = Path(path)
    raw=path.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if data.get("format") != FORMAT or data.get("version") != VERSION:
        raise ValueError("Unsupported .timecat file: " + str(path))
    if data.get("kind") not in ("level", "entity", "library", "entity_index"):
        raise ValueError("Unknown .timecat content kind")
    return data,hashlib.sha256(raw).hexdigest()


def revision(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def formatted(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+"\n"


def write(path, data, expected_revision=None):
    with WRITE_LOCK:return _write(path,data,expected_revision)


def _write(path, data, expected_revision=None):
    path = Path(path)
    if expected_revision is not None and path.exists() and revision(path) != expected_revision:
        raise FileExistsError("Content changed on disk; reload before saving")
    if data.get("format") != FORMAT or data.get("version") != VERSION:
        raise ValueError("Expected version 1 .timecat content")
    text = formatted(data)
    json.loads(text)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".timecat-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream: stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)
    return revision(path)
