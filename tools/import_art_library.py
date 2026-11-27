"""Convert source SVGs to compact entity draw methods and catalogue unused art."""

import argparse
import ast
import copy
from pathlib import Path
import re
import shutil
import textwrap
import xml.etree.ElementTree as ET

from tools.convert_svg import convert

ROOT = Path(__file__).resolve().parents[1]
NS = "{http://www.w3.org/2000/svg}"
SOURCE = Path(r"E:\projects\code\unity\horror game\TimeCat\python-svg\assets\svg\Art")


def frames(path):
    """Read explicit nested frame viewports and clipped atlas frames in source order."""
    root = ET.parse(path).getroot()
    definitions = [copy.deepcopy(node) for node in root if node.tag == NS + "defs"]
    cells = [node for node in root if node.tag == NS + "svg"]
    # Updated sheets wrap their current objects inside one nested SVG; the masked
    # archive is an editing backup and must not be imported as visible artwork.
    if len(cells) == 1:
        current = cells[0]
        inner = [node for node in current if node.tag == NS + "svg"]
        if inner:
            cells = inner
        elif any(node.get("mask") == "url(#archiveOutsideCurrent)" for node in root):
            cells = [current]
    if not cells:
        clips = {node.get("id"): node for node in root.iter(NS + "clipPath")}
        for node in root:
            reference = node.get("clip-path", "")
            if reference.startswith("url(#"):
                clip = clips.get(reference[5:-1])
                rect = next(iter(clip), None) if clip is not None else None
                if rect is not None and rect.tag == NS + "rect":
                    frame = ET.Element(NS + "svg", {"viewBox": " ".join(rect.get(k, "0") for k in ("x", "y", "width", "height"))})
                    frame.append(copy.deepcopy(node))
                    cells.append(frame)
    if not cells:
        cells = [root]
    result = []
    for cell in cells:
        frame = copy.deepcopy(cell)
        for attr in ("x", "y", "overflow"):
            frame.attrib.pop(attr, None)
        for definition in reversed(definitions):
            frame.insert(0, copy.deepcopy(definition))
        result.append(ET.tostring(frame, encoding="unicode"))
    return result


def operations(svg):
    code = convert(svg, "draw_frame")["code"]
    return textwrap.dedent("\n".join(code.splitlines()[1:]))


def replace_methods(source, replacements):
    lines = source.splitlines(keepends=True)
    edits = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.ClassDef) and node.name in replacements:
            method = next(item for item in node.body if isinstance(item, ast.FunctionDef) and item.name == "draw")
            edits.append((method.lineno - 1, method.end_lineno, replacements[node.name]))
    for start, end, replacement in sorted(edits, reverse=True):
        lines[start:end] = [replacement + "\n"]
    return "".join(lines)


def reconvert_existing(source_root):
    path = ROOT / "entities.py"
    source = path.read_text(encoding="utf-8")
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "Rat")
    draw = next(n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "draw")
    lines = source.splitlines()
    # Keep visibility, anchors and Z animation; replace only expanded frame commands.
    first = next(n for n in draw.body if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp))
    prefix = "\n".join(lines[draw.lineno - 1:first.lineno - 1]) + "\n"
    suffix_start = next(n for n in draw.body if n.lineno > first.lineno and isinstance(n, ast.If))
    suffix = "\n".join(lines[suffix_start.lineno - 1:draw.end_lineno])
    code = prefix
    first_branch = True
    for name, filename in (("sleep", "rat sleeing.png.svg"), ("wake", "wakeup.png.svg"), ("lever", "use button.png.svg"), ("avatar", "avatar.png.svg")):
        sheet = frames(source_root / "rat" / filename)
        for index, svg in enumerate(sheet):
            code += f'        {"if" if first_branch else "elif"} name == {name!r} and index % {len(sheet)} == {index}:\n'
            code += textwrap.indent(operations(svg), "            ") + "\n"
            first_branch = False
    code += suffix + "\n"
    # The custom cat portrait stays custom; reconvert both portrait branches from
    # their source SVGs where available, without importing cat animation sheets.
    player = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "Player")
    method = next(n for n in player.body if isinstance(n, ast.FunctionDef) and n.name == "draw")
    guard = method.body[0]
    old_custom = ROOT / ".backups/artwork-before-python/assets/player/custom_avatar.svg"
    portraits = {"player_avatar_original": source_root / "Player Sprites/avatar.png.svg"}
    if old_custom.exists():
        portraits["player_avatar"] = old_custom
    player_code = "    def draw(self, game, canvas, frame=None, bounds=None):\n        if frame is not None:\n            name, index = frame\n            x, y, width, height = bounds\n"
    for index, (name, file) in enumerate(portraits.items()):
        player_code += f'            {"if" if index == 0 else "elif"} name == {name!r}:\n'
        player_code += textwrap.indent(operations(frames(file)[0]), "                ") + "\n"
    player_code += "            return\n" + "\n".join(lines[guard.end_lineno:method.end_lineno]) + "\n"
    updated = replace_methods(source, {"Rat": code, "Player": player_code})
    compile(updated, str(path), "exec")
    backup = ROOT / ".backups" / "entities.before-compact-vectors.py"
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_text(updated, encoding="utf-8")
    return len(source.encode()), len(updated.encode())


def class_source(name, label, relative, drawings, animated):
    first = convert(drawings[0], "draw_frame")
    aspect = first["aspect"]
    width, height = round(16 * aspect, 3), 16
    metadata = {"label": label, "source": relative, "frames": len(drawings), "animated": animated, "aspect": aspect}
    code = f'\n\nclass {name}(Entity):\n    _asset_entry = {metadata!r}\n'
    code += f'''    def __init__(self, x, y, width={width!r}, height=16, fps=6, loop=True, frame=0, layer=3):
        super().__init__(x, y, width, height, layer)
        self.fps, self.loop, self.frame = fps, loop, frame
        self.animation_time = 0

    def update(self, game, delta_time):
        self.animation_time += delta_time

    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
'''
    if len(drawings) > 1:
        code += f'        index = int(self.animation_time * self.fps) + self.frame\n        index = index % {len(drawings)} if self.loop else min({len(drawings)-1}, max(0, index))\n'
    for i, svg in enumerate(drawings):
        if len(drawings) > 1:
            code += f'        {"if" if i == 0 else "elif"} index == {i}:\n'
        code += textwrap.indent(operations(svg), "            " if len(drawings) > 1 else "        ") + "\n"
    return code


def import_library(source_root=SOURCE):
    before, after = reconvert_existing(source_root)
    used = set()
    import entities
    used.update(name for name in vars(entities) if getattr(getattr(entities, name), "_asset_entry", None))
    output = ['"""Converted asset library. Editor selection promotes used classes into entities.py.\n\nGenerated by python -m tools.import_art_library; SVG files are not loaded at runtime.\n"""\nfrom entities import Entity\n']
    report = []
    # The numbered files are one authored animation, rather than five unrelated props.
    deaths = sorted((source_root / "Cutscenes/Deaths/Staglamite from above").glob("*.svg"))
    skip = set(deaths)
    if deaths:
        name = "ArtStalactiteDeath"
        if name not in used:
            output.append(class_source(name, "Stalactite death animation", "Cutscenes/Deaths/Staglamite from above", [frames(file)[0] for file in deaths], True))
        report.append((name, len(deaths), "animation"))
    for file in sorted(source_root.rglob("*.svg")):
        relative = file.relative_to(source_root)
        if file in skip or relative.parts[0] in ("Player Sprites", "rat"):
            continue
        sheets = frames(file)
        base = "Art" + "".join(word[:1].upper() + word[1:] for word in re.findall(r"[a-zA-Z0-9]+", str(relative.with_suffix("")).replace(".png", "")))
        animation = any(word in file.stem.lower() for word in ("opening sprit", "steam", "goo drip"))
        # Explicit frame cells of atlases become individual selectable objects;
        # a named animation keeps its ordered frames in one animated entity.
        groups = [sheets] if animation else [[frame] for frame in sheets]
        for index, drawing in enumerate(groups):
            name = base + (f"Part{index+1:02}" if len(groups) > 1 else "")
            label = str(relative.with_suffix("")).replace(".png", "") + (f" / {index+1}" if len(groups) > 1 else "")
            if name not in used:
                output.append(class_source(name, label, relative.as_posix(), drawing, animation))
            report.append((name, len(drawing), "animation" if animation else "prop"))
    text = "".join(output)
    compile(text, "unused_entities.py", "exec")
    target = ROOT / "unused_entities.py"
    if target.exists():
        shutil.copy2(target, ROOT / ".backups/unused_entities.before-import.py")
    target.write_text(text, encoding="utf-8")
    print(f"entities.py: {before:,} -> {after:,} bytes")
    print(f"Unused library: {len(report)} entities, {sum(item[2]=='animation' for item in report)} animations")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    import_library(parser.parse_args().source)
