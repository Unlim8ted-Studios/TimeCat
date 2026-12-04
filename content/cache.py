"""External development caches; authoritative content remains JSON graphs."""
import hashlib
import importlib.util
import marshal
import os
from pathlib import Path
import sys
import tempfile

from content.files import ENGINE_ROOT, user_root


def compiled(paths, factory, filename, attempts=3):
    digest = hashlib.sha256(importlib.util.MAGIC_NUMBER)
    for path in [ENGINE_ROOT / file for file in ("compiler/generate.py","compiler/blueprints.py","content/cache.py","content/ir.py","content/program.py","content/graph.py","content/operations.py","content/timeline.py")]:
        if path.exists():digest.update(path.read_bytes())
    from content.native import release_manifest
    manifest=release_manifest()
    if manifest:digest.update(manifest.get("compiler_sha256",str(manifest["version"])).encode())
    stamps={}
    for path in paths:
        path = Path(path)
        raw=path.read_bytes();stamps[path]=hashlib.sha256(raw).digest()
        digest.update(path.name.encode());digest.update(raw)
    path = user_root() / "cache" / (digest.hexdigest() + ".code")
    if path.exists():
        try:
            with path.open("rb") as stream:
                if stream.read(4) == importlib.util.MAGIC_NUMBER:
                    return marshal.load(stream)
        except (EOFError, ValueError, OSError): pass
    code = compile(factory(), str(filename), "exec")
    if any(hashlib.sha256(source.read_bytes()).digest()!=stamp for source,stamp in stamps.items()):
        if attempts<=1:raise FileExistsError("Content changed repeatedly during compilation; retry loading")
        return compiled(paths,factory,filename,attempts-1)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor,temporary=tempfile.mkstemp(prefix=".code-",dir=path.parent)
    try:
        with os.fdopen(descriptor,"wb") as stream:
            stream.write(importlib.util.MAGIC_NUMBER)
            marshal.dump(code, stream)
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)
    return code
