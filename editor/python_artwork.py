"""Editor-only helpers for converting and previewing Python artwork."""

import importlib
import math
import os
from pathlib import Path
import shutil
import tempfile
from datetime import datetime
import engine.entities as entities
from engine.render import artwork_metadata, draw_artwork

ROOT = Path(__file__).resolve().parents[1]


def authoring_root(path):
    from engine.content.files import project_root
    found=project_root(path)
    if found:return found
    if path.name=='entities':return path.parent.parent if path.parent.name in ('assets','content') else path.parent
    return path.parent if path.suffix=='.py' else path


from engine.render.vector import VectorCommands


class DrawingPreview(VectorCommands):
    def __init__(self, aspect):
        self.aspect = aspect
        self.shapes = []

    def polygon(self, points, color, alpha=1):
        self.shapes.append(
            {
                "kind": "polygon",
                "points": [(x / self.aspect, 1 - y) for x, y in points],
                "color": list(color),
                "opacity": alpha,
            }
        )

    def rectangle(self, x, y, w, h, color, alpha=1):
        self.polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], color, alpha)

    def line(self, x, y, end_x, end_y, color, alpha=1):
        self.shapes.append(
            {
                "kind": "line",
                "points": [(x / self.aspect, 1 - y), (end_x / self.aspect, 1 - end_y)],
                "color": list(color),
                "opacity": alpha,
            }
        )

    def circle(self, x, y, radius, color, alpha=1):
        self.polygon(
            [
                (
                    x + math.cos(i * math.tau / 32) * radius,
                    y + math.sin(i * math.tau / 32) * radius,
                )
                for i in range(32)
            ],
            color,
            alpha,
        )


def preview(name, index=0):
    data = artwork_metadata(name)
    recorder = DrawingPreview(data["aspect"])
    draw_artwork(recorder, name, index, 0, 0, data["aspect"], 1)
    return dict(data, shapes=recorder.shapes)


def save_artwork(pending, path=ROOT / "content/entities/_index.timecat"):
    if not pending:
        return
    import ast

    path = Path(path)
    node_storage = path.resolve()==(ROOT/'content/entities/_index.timecat').resolve() or not path.is_file() or path.is_dir()
    if node_storage:
        from editor.vector_resources import save
        from engine.content.modules import load_entities
        root=authoring_root(path)
        save(pending,root);load_entities(vars(entities));return
    text = path.read_text(encoding="utf-8")
    definitions = []
    for name, result in pending.items():
        if hasattr(entities, name):
            continue
        function = ast.parse(result["code"]).body[0]
        body = result["code"].splitlines()[function.body[0].lineno - 1:function.end_lineno]
        import textwrap
        operations = textwrap.indent(textwrap.dedent("\n".join(body)), "        ")
        definition = ("\n\nclass " + name + "(Decoration):\n"
            "    _editor_art = True\n"
            "    _editor_aspect = " + repr(result.get("aspect",1)) + "\n"
            "    def draw(self, game, canvas):\n"
            "        x, y = self.x, self.y\n"
            "        width = self.art_width\n"
            "        height = self.art_height\n" + operations + "\n")
        definitions.append(definition)
        text += definition
    ast.parse(text)
    backups = path.parent / ".backups"
    backups.mkdir(exist_ok=True)
    shutil.copy2(
        path, backups / ("entities." + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".py")
    )
    descriptor, temporary = tempfile.mkstemp(
        prefix=".art-", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    if path.resolve() == (ROOT / "content/entities/_index.timecat").resolve():
        for definition in definitions:
            exec(compile(definition, str(path), "exec"), entities.__dict__)


def replace_class_artwork(pending, path=ROOT / "content/entities/_index.timecat"):
    """Replace only an entity's drawing, preserving its constructor and mechanics."""
    if not pending:return
    import ast, textwrap
    path=Path(path)
    node_storage=path.resolve()==(ROOT/'content/entities/_index.timecat').resolve() or not path.is_file() or path.is_dir()
    if node_storage:
        from editor.vector_resources import replace_imported
        from engine.content.modules import load_entities
        root=authoring_root(path)
        if replace_imported(pending,root):load_entities(vars(entities));return
    if node_storage:
        from compiler.generate import generated_source
        source=generated_source("entities")
    else:source=path.read_text(encoding="utf-8")
    functions=[]
    for result in pending.values():
        name=result["replace_class"]
        tree=ast.parse(source)
        cls=next((node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==name),None)
        if cls is None:raise ValueError("Unknown original entity class: "+str(name))
        old=next((node for node in cls.body if isinstance(node,ast.FunctionDef) and node.name=="draw"),None)
        if old is None:raise ValueError("The original class must have a draw method")
        generated=ast.parse(result["code"]).body[0]
        generated_lines=result["code"].splitlines()
        operations=textwrap.dedent("\n".join(generated_lines[generated.body[0].lineno-1:generated.end_lineno]))
        old_lines=source.splitlines(keepends=True)
        fallback=textwrap.dedent("".join(old_lines[old.body[0].lineno-1:old.end_lineno]))
        timeline=result.get("timeline")
        if timeline not in ("lab","moss"):raise ValueError("Choose a timeline before replacing class artwork")
        method=("    def draw(self, game, canvas):\n"
            "        timeline=getattr(getattr(self, 'world', None), 'timeline', getattr(getattr(game, 'dungeon', None), 'timeline', 'moss'))\n"
            "        if timeline == "+repr(timeline)+":\n"
            "            x, y, width, height = self.x, self.y, self.width, self.height\n"
            +textwrap.indent(operations,"            ")+"\n        else:\n"
            +textwrap.indent(fallback,"            ")+"\n")
        old_lines[old.lineno-1:old.end_lineno]=[method]
        source="".join(old_lines)
        functions.append((name,textwrap.dedent(method)))
    compile(source,str(path),"exec")
    if node_storage:
        from editor.project import store_class
        names={name for name,_ in functions}
        for cls in ast.parse(source).body:
            if isinstance(cls,ast.ClassDef) and cls.name in names:store_class(cls,path.parent if path.is_dir() else None)
        for name,method in functions:
            namespace=dict(vars(entities));exec(compile(method,str(path),"exec"),namespace)
            getattr(entities,name).draw=namespace["draw"]
        return
    backups=path.parent/".backups";backups.mkdir(exist_ok=True)
    shutil.copy2(path,backups/("entities.class-art."+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".py"))
    from editor.art_library import atomic_write
    atomic_write(path,source)
    if path.resolve()==(ROOT/"content/entities/_index.timecat").resolve():
        for name,method in functions:
            namespace=dict(vars(entities));exec(compile(method,str(path),"exec"),namespace)
            getattr(entities,name).draw=namespace["draw"]
