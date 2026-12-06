"""Import compatibility for JSON-authored levels and reusable node libraries."""
import importlib.abc
import importlib.util
from pathlib import Path
import sys

from engine.content.files import ROOT, ENGINE_ROOT, install_root, read

LIBRARIES = {
    "story_chase": 'content/levels/level20.timecat', "story_distrust": 'content/levels/level24.timecat',
    "story_finale": 'content/levels/level38.timecat', "story_art": 'content/levels/level38.timecat',
    "rat_poses": 'content/entities/actors/rat.timecat', "vents": 'content/entities/scenery/vent.timecat',
    "timelapse": 'content/entities/actors/cat.timecat',
}


def library_document(owner,name):
    library=owner.get('libraries',{}).get(name)
    if library is None:return owner
    definitions=[node for node in owner.get('graph',{}).get('nodes',[]) if node.get('export_module')==name]
    if not definitions:return library
    return {**library,'graph':{**library.get('graph',{}),'nodes':definitions,'links':[]}}


class NodeModuleLoader(importlib.abc.Loader):
    def __init__(self, name, path): self.name, self.path = name, Path(path)
    def create_module(self, spec): return None
    def exec_module(self, module):
        from compiler.generate import module_tree
        module.__file__ = str(self.path)
        module.__timecat__ = str(self.path)
        from engine.content.cache import compiled
        def tree():
            data=read(self.path)
            return module_tree(library_document(data,self.name))
        code = compiled([self.path],tree, str(self.path)+'#'+self.name)
        exec(code, module.__dict__)
        stamp=self.path.stat()
        module.__timecat_revision__=(stamp.st_mtime_ns,stamp.st_size)


class LevelPackageLoader(importlib.abc.Loader):
    """Compatibility namespace; level data and coordination live elsewhere."""
    def create_module(self,spec):return None
    def exec_module(self,module):
        from engine import scenes
        for name in ('level_handlers','create_session','current_level','start_scene'):
            setattr(module,name,getattr(scenes,name))


class NodeModuleFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname=='levels':
            return importlib.util.spec_from_loader(fullname,LevelPackageLoader(),is_package=True)
        if fullname in LIBRARIES:
            source = ROOT / LIBRARIES[fullname]
            if not source.exists():source=ENGINE_ROOT/LIBRARIES[fullname]
        elif fullname.startswith("levels.level") and fullname.rsplit(".", 1)[1][5:].isdigit():
            source = ROOT / 'content/levels' / (fullname.rsplit(".", 1)[1] + ".timecat")
        else:
            return None
        if source.is_file():
            return importlib.util.spec_from_loader(fullname, NodeModuleLoader(fullname, source), origin=str(source))
        from engine.content.native import official_spec
        return official_spec(fullname)


def install():
    if not any(isinstance(finder, NodeModuleFinder) for finder in sys.meta_path):
        sys.meta_path.insert(0, NodeModuleFinder())


def load_entities(namespace):
    install()
    from engine.content.native import release_manifest
    if release_manifest():
        from engine.content.native import load_official
        module=load_official("entities_impl","entities.tcat")
        namespace.update({key:value for key,value in vars(module).items() if not key.startswith("__")})
    if ROOT!=ENGINE_ROOT and not release_manifest() and (ENGINE_ROOT/'content/entities/_index.timecat').exists():
        from compiler.generate import entities_tree
        exec(compile(entities_tree(ENGINE_ROOT),"<official-entities>","exec"),namespace)
    if (ROOT / 'content/entities' / "_index.timecat").exists():
        from compiler.generate import entities_tree
        from engine.content.cache import compiled
        paths = [ROOT / 'content/entities' / "_index.timecat"] + [ROOT / 'content/entities' / file for file in read(ROOT / 'content/entities' / "_index.timecat")["definitions"]]
        code = compiled(paths, entities_tree, paths[0])
        exec(code, namespace)
    elif not release_manifest():
        from engine.content.native import load_official
        module = load_official("entities_impl", "entities.tcat")
        namespace.update({key: value for key, value in vars(module).items() if key not in ("__name__", "__spec__", "__loader__", "__package__", "__file__")})
