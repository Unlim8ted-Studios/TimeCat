"""Editor asset catalogue and promotion of selected artwork into entities.py."""

import ast
from datetime import datetime
from functools import lru_cache
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "unused_entities.py"


@lru_cache(maxsize=4)
def _read(path, stamp, size):
    text = Path(path).read_text(encoding="utf-8")
    entries = {}
    for node in ast.parse(text).body:
        if not isinstance(node, ast.ClassDef):
            continue
        for field in node.body:
            if isinstance(field, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "_asset_entry" for target in field.targets):
                entries[node.name] = (ast.literal_eval(field.value), node, text)
    return entries


def entries(path=LIBRARY):
    path = Path(path)
    if not path.exists():
        return {}
    stat = path.stat()
    return _read(str(path), stat.st_mtime_ns, stat.st_size)


def active_assets():
    import engine.entities as entities
    return {name: cls._asset_entry for name, cls in vars(entities).items() if isinstance(cls, type) and hasattr(cls, "_asset_entry")}


def asset_catalog():
    from editor.entity_catalog import ACTORS
    metadata = {name: entry[0] for name, entry in entries().items()}
    metadata.update(active_assets())
    return [
        {"kind": "actor", "entity_class": name, "class": name,
         "label": "Art / " + data["label"] + (" (animated)" if data["animated"] else ""),
         "color": "#cba5db", "asset": True, "frames": data["frames"],
         "defaults": {"width": round(data["aspect"] * 16, 3), "height": 16, "fps": 6, "loop": True, "frame": 0, "layer": 3}}
        for name, data in metadata.items() if name not in ACTORS
    ]


def known_actor(name):
    from editor.entity_catalog import ACTORS
    import engine.entities as entities
    return name in ACTORS or name in active_assets() or name in entries() or any(getattr(getattr(entities,name,None),flag,False) for flag in ("__timecat_graph_entity__","__timecat_custom__","_editor_art"))


def load_class(name, path=LIBRARY):
    import engine.entities as entities
    cls = getattr(entities, name, None)
    if cls is not None and getattr(cls, "_asset_entry", None):
        return cls
    entry = entries(path).get(name)
    if entry is None:
        raise ValueError("Unknown artwork entity: " + str(name))
    namespace = {"Entity": entities.Entity, "ArtworkEntity": entities.ArtworkEntity}
    exec(compile(ast.Module(body=[entry[1]], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[name]


def preview(name, frame=0, path=LIBRARY, animate=True):
    from editor.python_artwork import DrawingPreview
    cls = load_class(name, path)
    data = cls._asset_entry
    canvas = DrawingPreview(data["aspect"])
    actor = cls(0, 0, width=data["aspect"], height=1, fps=0, frame=frame)
    actor.draw(None, canvas)
    result = {"aspect": data["aspect"], "shapes": canvas.shapes, "frames": data["frames"], "animated": data["animated"]}
    if animate and data["animated"]:
        result["animation"] = [preview(name, index, path, animate=False)["shapes"] for index in range(data["frames"])]
    return result


def atomic_write(path, text):
    descriptor, temporary = tempfile.mkstemp(prefix=".art-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def promote(names, entity_path=ROOT / "entities.py", library_path=LIBRARY):
    """Move only referenced classes. Keep backups and roll back failed writes."""
    import engine.entities as entities
    entity_path, library_path = Path(entity_path), Path(library_path)
    available = entries(library_path)
    names = sorted(set(names) & set(available))
    if not names:
        return []
    if not entity_path.is_file() or entity_path.is_dir():
        from editor.project import store_class
        for name in names:
            store_class(available[name][1],entity_path.parent if entity_path.is_dir() else None)
            exec(compile(ast.Module(body=[available[name][1]],type_ignores=[]),str(library_path),"exec"),entities.__dict__)
        return names
    original = entity_path.read_text(encoding="utf-8")
    library_original = library_path.read_text(encoding="utf-8")
    existing = {n.name for n in ast.parse(original).body if isinstance(n, ast.ClassDef)}
    definitions = []
    lines = library_original.splitlines(keepends=True)
    spans = []
    for name in names:
        metadata, node, text = available[name]
        definition = "".join(lines[node.lineno - 1:node.end_lineno])
        if name not in existing:
            definitions.append(definition)
        spans.append((node.lineno - 1, node.end_lineno))
    for start, end in sorted(spans, reverse=True):
        del lines[start:end]
    updated = original + "\n\n" + "\n\n".join(definitions)
    library_updated = "".join(lines)
    compile(updated, str(entity_path), "exec")
    compile(library_updated, str(library_path), "exec")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for path in (entity_path, library_path):
        backups = path.parent / ".backups"
        backups.mkdir(exist_ok=True)
        shutil.copy2(path, backups / (path.stem + "." + stamp + ".py"))
    try:
        atomic_write(entity_path, updated)
        atomic_write(library_path, library_updated)
    except Exception:
        atomic_write(entity_path, original)
        atomic_write(library_path, library_original)
        raise
    for definition in definitions:
        exec(compile(definition, str(entity_path), "exec"), entities.__dict__)
    return names
