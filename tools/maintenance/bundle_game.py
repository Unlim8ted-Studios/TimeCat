"""Append game modules into one readable Python script, with local imports resolved.

Run python -m tools.maintenance.bundle_game or tools\\bundle_game.cmd.
The generated script contains normal Python definitions, not embedded source strings.
"""

import argparse
import ast
from pathlib import Path
import pprint
import symtable
import sys

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

# Dependency order for definitions needed when classes and defaults are evaluated.
FILES = (
    "engine/helpers.py", "engine/render/vector.py", "engine/collisions.py", "render.py", "engine/rig.py", "engine/entities.py",
    "engine/particles.py", "engine/effects.py", "engine/ui/keyboard.py", "engine/ui/GUI.py", "engine/ui/title_screen.py",
    "tools/__init__.py", "editor/__init__.py", "editor/art_library.py", "editor/entity_catalog.py",
    "editor/level_data.py", "timelapse.py", "engine/softlock.py", "engine/mechanics.py", "engine/scenes.py",
    'content/levels/level1.py', 'content/levels/level2.py', 'content/levels/level3.py', 'content/levels/level4.py',
    'content/levels/level5.py', 'content/levels/level6.py', 'content/levels/level7.py', 'content/levels/level8.py',
    "engine/scene_audio.py", "rat_poses.py", "story_chase.py", "vents.py", "story_distrust.py", "story_art.py", "story_finale.py", 'content/levels/level9.py', 'content/levels/level10.py', 'content/levels/level11.py',
    'content/levels/level12.py', 'content/levels/level13.py', 'content/levels/level14.py',
    'content/levels/level15.py',
    'content/levels/level16.py',
    'content/levels/level17.py',
    'content/levels/level18.py',
    'content/levels/level19.py',
    'content/levels/level20.py',
    'content/levels/level21.py',
    'content/levels/level22.py',
    'content/levels/level23.py',
    'content/levels/level24.py',
    'content/levels/level25.py',
    'content/levels/level26.py',
    'content/levels/level27.py',
    'content/levels/level28.py',
    'content/levels/level29.py',
    'content/levels/level30.py',
    'content/levels/level31.py',
    'content/levels/level32.py',
    'content/levels/level33.py',
    'content/levels/level34.py',
    'content/levels/level35.py',
    'content/levels/level36.py',
    'content/levels/level37.py',
    'content/levels/level38.py',
    "engine/game.py", "editor/playtest.py",
    "engine/render/render_pygame.py", "engine/render/render_full.py", "main.py",
)


def module_name(path):
    parts = list(Path(path).with_suffix("").parts)
    if parts[-1] == "__init__": parts.pop()
    return ".".join(parts)


def prefix(module):
    return module.replace(".", "_")


class FlattenModule(ast.NodeTransformer):
    """Keep local scopes intact while making file-level names unambiguous."""

    def __init__(self, module, source, mappings, modules):
        self.module, self.mappings, self.modules = module, mappings, modules
        self.scope = symtable.symtable(source, module, "exec")
        self.used_scopes = set()

    def binding(self, name):
        if self.scope.get_type() == "module":
            return self.mappings[self.module].get(name, name)
        return name

    def visit_Name(self, node):
        if node.id == "__file__":
            return ast.copy_location(ast.Constant("/__asciicat_single__/" + self.module.replace(".", "/") + ".py"), node)
        try:
            symbol = self.scope.lookup(node.id)
        except KeyError:
            symbol = None
        if self.scope.get_type() == "module" or symbol is not None and symbol.is_global():
            node.id = self.mappings[self.module].get(node.id, node.id)
        return node

    def child_scope(self, name, line):
        for child in self.scope.get_children():
            if child.get_name() == name and child.get_lineno() == line and child.get_id() not in self.used_scopes:
                self.used_scopes.add(child.get_id())
                return child
        raise ValueError("Cannot identify Python scope: " + self.module + ":" + name + ":" + str(line))

    def body_in_scope(self, node, name):
        parent = self.scope
        self.scope = self.child_scope(name, node.lineno)
        node.body = [result for item in node.body for result in self.statements(self.visit(item))]
        self.scope = parent
        return node

    @staticmethod
    def statements(value):
        return [] if value is None else value if isinstance(value, list) else [value]

    def visit_FunctionDef(self, node):
        original = node.name
        node.name = self.binding(original)
        node.decorator_list = [self.visit(item) for item in node.decorator_list]
        node.args.defaults = [self.visit(item) for item in node.args.defaults]
        node.args.kw_defaults = [self.visit(item) if item else None for item in node.args.kw_defaults]
        for argument in node.args.posonlyargs + node.args.args + node.args.kwonlyargs:
            if argument.annotation: argument.annotation = self.visit(argument.annotation)
        if node.returns: node.returns = self.visit(node.returns)
        return self.body_in_scope(node, original)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        original = node.name
        node.name = self.binding(original)
        node.bases = [self.visit(item) for item in node.bases]
        node.keywords = [self.visit(item) for item in node.keywords]
        node.decorator_list = [self.visit(item) for item in node.decorator_list]
        return self.body_in_scope(node, original)

    def visit_Lambda(self, node):
        node.args.defaults = [self.visit(item) for item in node.args.defaults]
        parent = self.scope
        self.scope = self.child_scope("lambda", node.lineno)
        node.body = self.visit(node.body)
        self.scope = parent
        return node

    def comprehension_scope(self, node, name):
        # The first iterable is evaluated in the enclosing scope, unlike the body.
        node.generators[0].iter = self.visit(node.generators[0].iter)
        parent = self.scope
        self.scope = self.child_scope(name, node.lineno)
        for index, generator in enumerate(node.generators):
            if index: generator.iter = self.visit(generator.iter)
            generator.target = self.visit(generator.target)
            generator.ifs = [self.visit(item) for item in generator.ifs]
        for field in ("elt", "key", "value"):
            if hasattr(node, field): setattr(node, field, self.visit(getattr(node, field)))
        self.scope = parent
        return node

    def visit_ListComp(self, node): return self.comprehension_scope(node, "listcomp")
    def visit_SetComp(self, node): return self.comprehension_scope(node, "setcomp")
    def visit_DictComp(self, node): return self.comprehension_scope(node, "dictcomp")
    def visit_GeneratorExp(self, node): return self.comprehension_scope(node, "genexpr")

    def visit_Global(self, node):
        node.names = [self.mappings[self.module].get(name, name) for name in node.names]
        return node

    def visit_If(self, node):
        if self.scope.get_type() == "module" and isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) and node.test.left.id in ("__name__", "__package__"):
            return None
        return self.generic_visit(node)

    def visit_Import(self, node):
        result = []
        for alias in node.names:
            target = self.binding(alias.asname or alias.name.split(".")[0])
            if alias.name in self.modules:
                name = alias.name if alias.asname else alias.name.split(".")[0]
                result.append(ast.Assign(targets=[ast.Name(target, ast.Store())], value=ast.Name("_file_" + prefix(name), ast.Load())))
            elif "." in alias.name and not alias.asname:
                result.append(ast.Import(names=[ast.alias(alias.name, None)]))
                result.append(ast.Import(names=[ast.alias(alias.name.split(".")[0], target)]))
            else:
                result.append(ast.Import(names=[ast.alias(alias.name, target)]))
        return result

    def visit_ImportFrom(self, node):
        if node.module not in self.modules:
            for alias in node.names: alias.asname = self.binding(alias.asname or alias.name)
            return node
        result = []
        for alias in node.names:
            target = self.binding(alias.asname or alias.name)
            child = node.module + "." + alias.name
            value = ast.Name("_file_" + prefix(child), ast.Load()) if child in self.modules else ast.Attribute(ast.Name("_file_" + prefix(node.module), ast.Load()), alias.name, ast.Load())
            if node.module == self.module and alias.name in self.mappings[self.module]:
                value = ast.Name(self.mappings[self.module][alias.name], ast.Load())
            result.append(ast.Assign(targets=[ast.Name(target, ast.Store())], value=value))
        return result


def runtime_sources():
    from compiler.generate import generated_source
    sources = {}
    for file in FILES:
        module = module_name(file)
        if file == "render.py":
            sources[module] = (ROOT / "engine/render/render.py").read_text(encoding="utf-8") + "\n" + (ROOT / "engine/render/render_terminal.py").read_text(encoding="utf-8")
            continue
        try:
            sources[module] = generated_source(module)
        except KeyError:
            sources[module] = (ROOT / file).read_text(encoding="utf-8-sig")
    # Generated official graphs are compiled away in the portable Python export.
    sources["content"] = ""
    sources["UI"]=""
    sources["engine"]=""
    sources["engine.content.operations"] = (ROOT / "engine/content/operations.py").read_text(encoding="utf-8")
    sources["engine.content.graph"] = (ROOT / "engine/content/graph.py").read_text(encoding="utf-8")
    # Editing and filesystem discovery do not belong in the playable export.
    sources["editor.art_library"] = """
def active_assets():
    import engine.entities as entities
    return {name: cls._asset_entry for name, cls in vars(entities).items() if isinstance(cls, type) and hasattr(cls, '_asset_entry')}
def known_actor(name):
    from editor.entity_catalog import ACTORS
    return name in ACTORS or name in active_assets()
def asset_catalog():
    return []
def load_class(name):
    import engine.entities as entities
    return getattr(entities, name)
"""
    sources["levels"] = sources["levels"].replace("from engine.content.modules import install\ninstall()\n", "")
    from engine.content.files import read
    from engine.content.levels import level_files
    handlers={read(path)["level"]["id"]:"levels."+path.stem for path in level_files(ROOT/'content/levels') if read(path)["level"].get("scene")!="origin"}
    tree=ast.parse(sources["levels"])
    function=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=="level_handlers")
    replacement="def level_handlers():\n"+"".join("    import "+name+"\n" for name in handlers.values())+"    return {"+", ".join(repr(key)+": "+name for key,name in handlers.items())+"}\n"
    lines=sources["levels"].splitlines(keepends=True);lines[function.lineno-1:function.end_lineno]=[replacement];sources["levels"]="".join(lines)
    sources["compiler"]=""
    sources["compiler.audio"]="def official_audio(name):\n    return None\n"
    sources["engine.content.files"]="from pathlib import Path\nROOT=Path('.')\nENGINE_ROOT=ROOT\n"
    sources["engine.content.assets"]=(ROOT/"engine/content/assets.py").read_text(encoding="utf-8")
    sources["editor.playtest"] = "def apply_editor_checkpoint(game):\n    pass\n"
    source = sources["editor.level_data"]
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "read_document")
    lines = source.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = ["def read_document(path=DATA_PATH):\n    from copy import deepcopy\n    return validate_document(deepcopy(_BUNDLED_LEVEL_DOCUMENT))\n"]
    sources["editor.level_data"] = "".join(lines)
    return sources


def build(output=ROOT / "dist/asciicat_single.py"):
    from editor.level_data import read_document
    output = Path(output).resolve()
    if output == Path(__file__).resolve() or output in {(ROOT / file).resolve() for file in FILES}:
        raise ValueError("Choose an export path outside the source modules.")
    sources = runtime_sources()
    mappings = {}
    for module, source in sources.items():
        table = symtable.symtable(source, module, "exec")
        mappings[module] = {
            symbol.get_name(): (symbol.get_name() if module == "entities" and symbol.is_namespace() else prefix(module) + "_" + symbol.get_name())
            for symbol in table.get_symbols() if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace()
        }
    chunks = ['# -*- coding: utf-8 -*-\n"""ASCIICat: appended Python source. Run with --bundle-check to verify.\nGenerated by tools/bundle_engine/game.py. Pygame is optional; terminal play needs ANSI and live input.\n"""\nfrom types import SimpleNamespace as _FileNamespace\n']
    chunks.append("_BUNDLED_LEVEL_DOCUMENT = " + pprint.pformat(read_document(), width=100, sort_dicts=False) + "\n")
    for module in sources: chunks.append("_file_" + prefix(module) + " = _FileNamespace()\n")
    for module, source in sources.items():
        tree = FlattenModule(module, source, mappings, sources).visit(ast.parse(source))
        ast.fix_missing_locations(tree)
        chunks.append("\n\n# " + "=" * 72 + "\n# " + module.replace(".", "/") + ".py\n# " + "=" * 72 + "\n\n")
        chunks.append(ast.unparse(tree) + "\n")
        exports = repr(mappings[module])
        chunks.append("_file_" + prefix(module) + ".__dict__.update({name: globals()[symbol] for name, symbol in " + exports + ".items() if symbol in globals()})\n")
        if "." in module:
            parent, name = module.rsplit(".", 1)
            chunks.append("_file_" + prefix(parent) + "." + name + " = _file_" + prefix(module) + "\n")
    chunks.append("\nGame = game_Game\nmain = main_main\nread_document = editor_level_data_read_document\nNativeCanvas = render_render_full_NativeCanvas\nArtworkCache = render_render_full_ArtworkCache\ncreate_game = render_render_pygame_create_game\n")
    chunks.append(CHECK_SOURCE)
    chunks.append('\nif __name__ == "__main__":\n    import sys\n    if "--bundle-check" in sys.argv:\n        _bundle_check()\n    else:\n        main()\n')
    text = "".join(chunks)
    compile(text, str(output), "exec")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as stream: stream.write(text)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "dist/asciicat_single.py")
    result = build(parser.parse_args().output)
    print("Exported: %s (%s bytes)" % (result, format(result.stat().st_size, ",")))


CHECK_SOURCE = '\ndef _bundle_check():\n    """Exercise all bundled levels and renderers without opening a window."""\n\n    class Input:\n        mouse_world = None\n        shift_held = False\n        def down(self, key): return False\n        def just_pressed(self, key): return False\n\n    count = 0\n    for name in ("forest", "collapse", "dungeon", "restoration", "timebox", "archive", "boss", "final_boss", "rat_chase_1", "warning", "independent_lab_2", "interference", "temporal_core", "surveillance"):\n        game = Game(Input(), 80, 36)\n        game.start_scene(name)\n        game.update(1 / 120)\n        canvas, hint = game.render_frame()\n        assert canvas.width == 80 and canvas.height == 36\n        count += 1\n    print("Bundle OK: %d scenes; %d authored sections." % (count, len(read_document()["levels"])))\n\n'

if __name__ == "__main__":
    main()
