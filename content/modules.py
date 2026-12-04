"""Import compatibility for JSON-authored levels and reusable node libraries."""
import importlib.abc
import importlib.util
from pathlib import Path
import sys

from content.files import ROOT, ENGINE_ROOT, install_root, read

LIBRARIES = {
    "story_chase": 'assets/levels/_story_chase.timecat', "story_distrust": 'assets/levels/_story_distrust.timecat',
    "story_finale": 'assets/levels/_story_finale.timecat', "story_art": 'assets/levels/_story_art.timecat',
    "rat_poses": 'assets/entities/actors/rat.timecat', "vents": 'assets/entities/scenery/vent.timecat',
    "timelapse": 'assets/entities/actors/cat.timecat',
}


class NodeModuleLoader(importlib.abc.Loader):
    def __init__(self, name, path): self.name, self.path = name, Path(path)
    def create_module(self, spec): return None
    def exec_module(self, module):
        from compiler.generate import module_tree
        module.__file__ = str(self.path)
        module.__timecat__ = str(self.path)
        from content.cache import compiled
        def tree():
            data=read(self.path)
            return module_tree(data.get('libraries',{}).get(self.name,data))
        code = compiled([self.path],tree, str(self.path)+'#'+self.name)
        exec(code, module.__dict__)


class NodeModuleFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in LIBRARIES:
            source = ROOT / LIBRARIES[fullname]
            if not source.exists():source=ENGINE_ROOT/LIBRARIES[fullname]
        elif fullname.startswith("levels.level") and fullname.rsplit(".", 1)[1][5:].isdigit():
            source = ROOT / 'assets/levels' / (fullname.rsplit(".", 1)[1] + ".timecat")
        else:
            return None
        if source.is_file():
            return importlib.util.spec_from_loader(fullname, NodeModuleLoader(fullname, source), origin=str(source))
        from content.native import official_spec
        return official_spec(fullname)


def install():
    if not any(isinstance(finder, NodeModuleFinder) for finder in sys.meta_path):
        sys.meta_path.insert(0, NodeModuleFinder())


def load_entities(namespace):
    install()
    from content.native import release_manifest
    if release_manifest():
        from content.native import load_official
        module=load_official("entities_impl","entities.tcat")
        namespace.update({key:value for key,value in vars(module).items() if not key.startswith("__")})
    if ROOT!=ENGINE_ROOT and not release_manifest() and (ENGINE_ROOT/'assets/entities/_index.timecat').exists():
        from compiler.generate import entities_tree
        exec(compile(entities_tree(ENGINE_ROOT),"<official-entities>","exec"),namespace)
    if (ROOT / 'assets/entities' / "_index.timecat").exists():
        from compiler.generate import entities_tree
        from content.cache import compiled
        paths = [ROOT / 'assets/entities' / "_index.timecat"] + [ROOT / 'assets/entities' / file for file in read(ROOT / 'assets/entities' / "_index.timecat")["definitions"]]
        code = compiled(paths, entities_tree, paths[0])
        exec(code, namespace)
    elif not release_manifest():
        from content.native import load_official
        module = load_official("entities_impl", "entities.tcat")
        namespace.update({key: value for key, value in vars(module).items() if key not in ("__name__", "__spec__", "__loader__", "__package__", "__file__")})
