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
        data=read(self.path)
        import hashlib,json,copy
        def behavior(value):
            if isinstance(value,dict):
                if 'nodes' in value and 'links' in value:
                    connected={end[0] for link in value['links'] for end in (link['from'],link['to'])}
                    value={**value,'nodes':[node for node in value['nodes'] if node.get('op')!='entity.instance' or node['id'] in connected]}
                return {k:behavior(v) for k,v in value.items() if k!='editor'}
            if isinstance(value,list):return [behavior(v) for v in value]
            return value
        definition=library_document(data,self.name)
        signature=hashlib.sha256(json.dumps(behavior({k:v for k,v in definition.items() if k!='level'}),sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if getattr(module,'__timecat_logic_hash__',None)!=signature:
            code=compiled([self.path],lambda:module_tree(definition),str(self.path)+'#'+self.name)
            exec(code,module.__dict__)
        # Geometry-only edits do not recompile large story/cutscene graphs.
        # Keep the public geometry accessors current even when code is reused.
        if definition.get('kind')=='level':
            level=copy.deepcopy(data['level'])
            module.timecat_level_data=lambda level=level:copy.deepcopy(level)
            def build_geometry(builder,level=level):
                builder.configure(**{k:copy.deepcopy(v) for k,v in level.items() if k!='objects'})
                for record in level['objects']:
                    getattr(builder,record['type'])(record['id'],**{k:copy.deepcopy(v) for k,v in record.items() if k not in ('id','type')})
            setattr(module,'build_'+level['id'],build_geometry)
        module.__timecat_logic_hash__=signature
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
        if not source.is_file() and fullname.startswith('levels.level'):
            project=ROOT/'content/project.timecat'
            aliases=read(project).get('level_module_aliases',{}) if project.exists() else {}
            target=fullname;seen=set()
            while target in aliases and target not in seen:
                seen.add(target);target=aliases[target]
            leaf=target.rsplit('.',1)[-1]
            if target.startswith('levels.level') and leaf[5:].isdigit():
                source=ROOT/'content/levels'/(leaf+'.timecat')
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
