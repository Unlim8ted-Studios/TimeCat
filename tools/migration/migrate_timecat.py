"""One-time lossless conversion of authored Python to typed .timecat nodes.

No code strings are embedded. Every class, method, expression and drawing call
is represented by syntax nodes; literal geometry is retained separately.
Use --verify to compare the decoded graphs with their original syntax trees.
"""
import argparse
import ast
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from engine.content.files import write
from engine.content.ir import decode, unpack_literal
from engine.content.program import encode


def check(tree, graph):
    expected = ast.dump(tree, include_attributes=False)
    actual = ast.dump(decode(graph), include_attributes=False)
    if expected != actual:
        raise ValueError("Node conversion changed executable syntax")


def public_definition(node):
    constructor = next((method for method in node.body if isinstance(method, ast.FunctionDef) and method.name == "__init__"), None)
    properties = {}
    if constructor:
        args = constructor.args.args[1:]
        defaults = [None] * (len(args) - len(constructor.args.defaults)) + list(constructor.args.defaults)
        for argument, default in zip(args, defaults):
            try: value = ast.literal_eval(default) if default is not None else None
            except (ValueError, TypeError): value = None
            properties[argument.arg] = {"default": value, "type": "boolean" if isinstance(value, bool) else "number" if isinstance(value, (int, float)) else "any"}
    return {"name": node.name, "properties": properties, "entry_points": [method.name for method in node.body if isinstance(method, ast.FunctionDef)]}


def migrate(verify=True):
    if not (ROOT/"entities.py").is_file():
        raise SystemExit("Migration already complete. Edit the .timecat files directly; run this tool only in an unconverted checkout.")
    from editor.level_source import builder_document
    aliases = {"Player": "cat", "MechanicalSpider": "spider", "ButtonPedestal": "button"}
    source = ast.parse((ROOT / "entities.py").read_text(encoding="utf-8-sig"))
    prelude = ast.Module(body=[node for node in source.body if not isinstance(node, ast.ClassDef)], type_ignores=[])
    index = {"format": "timecat", "version": 1, "kind": "entity_index", "definitions": [], "logic": encode(prelude)}
    if verify: check(prelude, index["logic"])
    for node in source.body:
        if not isinstance(node, ast.ClassDef): continue
        filename = aliases.get(node.name, re.sub(r"(?<!^)(?=[A-Z])", "_", node.name).lower()) + ".timecat"
        graph = encode(node)
        if verify: check(node, graph)
        data = {"format": "timecat", "version": 1, "kind": "entity", "id": node.name,
                "official": True, "public": public_definition(node), "logic": graph, "editor": {"groups": graph["groups"]}}
        write(ROOT / 'content/entities' / filename, data)
        index["definitions"].append(filename)
    write(ROOT / 'content/entities' / "_index.timecat", index)
    count = 0
    from engine.content.levels import placement_graph
    for file in sorted((ROOT / 'content/levels').glob("level*.py")):
        if not re.fullmatch(r"level\d+\.py", file.name): continue
        text = file.read_text(encoding="utf-8-sig")
        level = builder_document(text)["levels"][0]
        tree = ast.parse(text)
        tree.body = [node for node in tree.body if not (isinstance(node, ast.FunctionDef) and node.name.startswith("build_"))]
        graph = encode(tree)
        if verify: check(tree, graph)
        write(file.with_suffix(".timecat"), {"format": "timecat", "version": 1, "kind": "level",
              "module": "levels." + file.stem, "level": level, "logic": graph,
              "graph": placement_graph(level), "editor": {"active_group": "build"}})
        count += 1
    libraries = {"story_chase": "levels", "story_distrust": "levels", "story_finale": "levels", "story_art": "levels",
                 "rat_poses": "entities", "vents": "entities", "timelapse": "entities"}
    for name, directory in libraries.items():
        tree = ast.parse((ROOT / (name + ".py")).read_text(encoding="utf-8-sig"))
        graph = encode(tree)
        if verify: check(tree, graph)
        write(ROOT / directory / ("_" + name + ".timecat"),
              {"format": "timecat", "version": 1, "kind": "library", "module": name, "logic": graph,
               "editor": {"groups": graph["groups"]}})
    return len(index["definitions"]), count, len(libraries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Compare every round-tripped syntax tree")
    options = parser.parse_args()
    entities, levels, libraries = migrate(verify=True)
    print(f"Converted and verified {entities} entities, {levels} levels, {libraries} node libraries")


if __name__ == "__main__": main()
