"""Authenticate official content before importing renamed native extensions."""
import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys

from engine.content.files import install_root


def release_manifest():
    try:
        import _release_manifest
    except ImportError:
        return None
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    payload = json.dumps(_release_manifest.MANIFEST, sort_keys=True, separators=(",", ":")).encode()
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(_release_manifest.PUBLIC_KEY)).verify(
        bytes.fromhex(_release_manifest.SIGNATURE), payload)
    return _release_manifest.MANIFEST


def verified_path(relative):
    manifest = release_manifest()
    if manifest is None: raise ImportError("Official content requires an authenticated release manifest")
    entry = manifest["files"].get(relative.replace("\\", "/"))
    if entry is None: raise ImportError("Unlisted official content: " + relative)
    root = install_root()
    path = (root / relative).resolve()
    if root not in path.parents: raise ImportError("Official content path escapes installation")
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ImportError("Official content failed authentication: " + relative)
    return path


def official_spec(fullname):
    manifest = release_manifest()
    if manifest is None: return None
    relative = manifest.get("modules", {}).get(fullname)
    if relative is None: return None
    path = verified_path(relative)
    loader = importlib.machinery.ExtensionFileLoader(fullname, str(path))
    return importlib.util.spec_from_file_location(fullname, path, loader=loader)


def load_official(name, relative):
    if name in sys.modules: return sys.modules[name]
    path = verified_path(relative)
    loader = importlib.machinery.ExtensionFileLoader(name, str(path))
    spec = importlib.util.spec_from_file_location(name, path, loader=loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try: loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module
