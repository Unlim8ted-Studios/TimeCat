"""Editable external projects with public official interfaces and custom graphs."""
from pathlib import Path
import os


def release_project(path=None):
    from content.files import user_root,write
    from content.examples import write_examples
    from content.native import release_manifest
    manifest=release_manifest()
    if manifest is None:return None
    root=Path(path or user_root()/"projects/TimeCat")
    if (root/"levels").is_dir():return root
    import importlib
    from content.program import encode
    import ast
    for name in manifest["all_levels"]:
        module=importlib.import_module(name)
        write(root/"levels"/(name.rsplit(".",1)[1]+".timecat"),{
            "format":"timecat","version":1,"kind":"level","module":name,"official_module":name,
            "level":module.timecat_level_data(),"graph":{"nodes":[],"links":[]},"editor":{}})
    write_examples(root/"entities")
    write(root/"entities/_index.timecat",{"format":"timecat","version":1,"kind":"entity_index",
          "definitions":["examplebutton.timecat","exampledoor.timecat"],"logic":encode(ast.parse(""))})
    write(root/"entities/_official.timecat",{"format":"timecat","version":1,"kind":"library",
          "public":manifest["public_entities"],"internal_graphs_accessible":False})
    return root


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
    editor.level_data.DATA_PATH=root/"levels"
    # read_document's default path is fixed at definition time; its repository
    # lookup honours this explicit authoring environment in level_data.
    for name,module in list(__import__("sys").modules.items()):
        if name.startswith("levels.level") and name.rsplit(".",1)[1][5:].isdigit():
            __import__("sys").modules.pop(name,None)
            import levels
            if hasattr(levels,name.rsplit(".",1)[1]):delattr(levels,name.rsplit(".",1)[1])
    import entities
    content.modules.load_entities(vars(entities))
    return root
