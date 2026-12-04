"""Editable external projects with public official interfaces and custom graphs."""
from pathlib import Path
import os


def activate(root):
    """Switch future content imports to an external authoring project."""
    import content.files,content.modules,compiler.generate
    root=Path(root).resolve();os.environ["TIMECAT_PROJECT_ROOT"]=str(root)
    content.files.ROOT=content.modules.ROOT=compiler.generate.ROOT=root
    # The generator's default argument was bound when the engine was imported.
    original=compiler.generate.entities_tree
    if not getattr(original,"_project_wrapper",False):
        def entities_tree(root=None,release=False):return original(root or content.files.ROOT,release)
        entities_tree._project_wrapper=True
        compiler.generate.entities_tree=entities_tree
    import editor.level_data
    editor.level_data.DATA_PATH=root/'assets/levels'
    # read_document's default path is fixed at definition time; its repository
    # lookup honours this explicit authoring environment in level_data.
    for name,module in list(__import__("sys").modules.items()):
        if name.startswith("levels.level") and name.rsplit(".",1)[1][5:].isdigit():
            __import__("sys").modules.pop(name,None)
            import levels
            if hasattr(levels,name.rsplit(".",1)[1]):delattr(levels,name.rsplit(".",1)[1])
    import engine.entities as entities
    content.modules.load_entities(vars(entities))
    import importlib,sys
    for name in ('engine.particles','engine.effects','engine.softlock','engine.mechanics','editor.level_data','content.campaign','game'):
        if name in sys.modules:importlib.reload(sys.modules[name])
    return root
