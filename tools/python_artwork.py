"""Editor-only helpers for converting and previewing Python artwork."""

import importlib
import math
import os
from pathlib import Path
import shutil
import tempfile
from datetime import datetime
import entities
from render import artwork_metadata, draw_artwork

ROOT = Path(__file__).resolve().parents[1]


from vector import VectorCommands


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


def save_artwork(pending, path=ROOT / "entities.py"):
    if not pending:
        return
    import ast

    path = Path(path)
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
    if path.resolve() == (ROOT / "entities.py").resolve():
        for definition in definitions:
            exec(compile(definition, str(path), "exec"), entities.__dict__)
