"""External development caches; authoritative content remains JSON graphs."""
import hashlib
import importlib.util
import marshal
import os
from pathlib import Path
import sys
import tempfile
import shutil

from engine.content.files import ENGINE_ROOT, user_root


def cache_directory():
    override=os.environ.get('TIMECAT_CACHE_ROOT')
    if override:return Path(override)
    directory=user_root()/'cache'
    probe=directory
    while not probe.exists() and probe!=probe.parent:probe=probe.parent
    try:
        if shutil.disk_usage(probe).free<64*1024*1024 and (ENGINE_ROOT/'.git').exists():
            return ENGINE_ROOT/'.cache/timecat'
    except OSError:pass
    return directory


def compiled(paths, factory, filename, attempts=3):
    digest = hashlib.sha256(importlib.util.MAGIC_NUMBER)
    digest.update(str(filename).encode())
    for path in [ENGINE_ROOT / file for file in ("compiler/generate.py","compiler/blueprints.py","compiler/pure_graphs.py","compiler/library_graphs.py","engine/content/modules.py","engine/content/cache.py","engine/content/vector_artwork.py","engine/content/ir.py","engine/content/program.py","engine/content/graph.py","engine/content/operations.py","engine/content/timeline.py")]:
        if path.exists():digest.update(path.read_bytes())
    from engine.content.native import release_manifest
    manifest=release_manifest()
    if manifest:digest.update(manifest.get("compiler_sha256",str(manifest["version"])).encode())
    stamps={}
    for path in paths:
        path = Path(path)
        raw=path.read_bytes();stamps[path]=hashlib.sha256(raw).digest()
        digest.update(path.name.encode());digest.update(raw)
    path = cache_directory() / (digest.hexdigest() + ".code")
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
    temporary=None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor,temporary=tempfile.mkstemp(prefix=".code-",dir=path.parent)
        with os.fdopen(descriptor,"wb") as stream:
            stream.write(importlib.util.MAGIC_NUMBER)
            marshal.dump(code, stream)
        os.replace(temporary,path)
    except OSError:
        # A disposable cache must never prevent the game from starting.
        return code
    finally:
        if temporary and os.path.exists(temporary):
            try:os.unlink(temporary)
            except OSError:pass
    return code
