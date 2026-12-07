"""Shared native-editor model; content edits never write authored Python."""
import ast
import copy
from pathlib import Path
import re
import keyword

from engine.content.files import ROOT, read, write, revision, read_with_revision
from engine.content.graph import NODES, ports, validate
from engine.content.ir import decode
from engine.content.program import encode
from engine.content.ids import new_id


def definitions(root=ROOT):
    return [(path, read(path)) for path in (Path(root)/'content/entities').rglob("*.timecat")
            if not path.name.startswith("_") and read(path).get('kind')=='entity']


def definition_path(name, root=ROOT):
    return next((path for path, data in definitions(root) if data["id"] == name), None)


def store_class(node, root=None):
    """Legacy artwork import is converted to nodes immediately, never persisted as Python."""
    from engine.content.files import ROOT
    root=root or ROOT
    from tools.migration.migrate_timecat import public_definition
    path = definition_path(node.name, root) or Path(root)/'content/entities'/(node.name.lower()+".timecat")
    data = {"format":"timecat","version":1,"kind":"entity","id":node.name,"official":False,
            "public":public_definition(node),"logic":encode(node),"editor":{}}
    write(path,data)
    index_path = Path(root)/'content/entities/_index.timecat'
    index = read(index_path)
    relative=path.relative_to(Path(root)/'content/entities').as_posix()
    if relative not in index["definitions"]:
        index["definitions"].append(relative)
        write(index_path,index)
    return path


class LevelSnapshot:
    """Geometry-only undo entry; moving a room never copies its story graphs."""
    def __init__(self,level):self.level=copy.deepcopy(level)


class Project:
    def __init__(self,path,geometry_only=False):
        self.path=Path(path);self.data,self.revision=read_with_revision(path)
        self.history,self.future=[],[];self.dirty=False;self.edit_version=0
        self._materialized=not (geometry_only and self.data['kind']=='level')
        if self._materialized:
            self.normalize();self.base=copy.deepcopy(self.data)
        else:
            self.base=self.data;self.data=dict(self.data)
            self.data['level']=copy.deepcopy(self.base['level'])

    @classmethod
    def from_geometry(cls,path,level,source_revision=None):
        """Open a cached map room without parsing or copying its story graph."""
        project=cls.__new__(cls);project.path=Path(path)
        project.revision=source_revision or revision(path)
        project.history=[];project.future=[];project.dirty=False;project.edit_version=0
        project._materialized=False;project._geometry_base=copy.deepcopy(level)
        project.data={'format':'timecat','version':1,'kind':'level','level':copy.deepcopy(level)}
        project.base=None
        return project

    def normalize(self):
        if self.data['kind']=='level':
            from engine.content.ids import ensure_object_ids
            ensure_object_ids(self.data['level'])
            from engine.content.levels import placement_graph
            self.data['graph']=placement_graph(self.data['level'],self.data.get('graph'))
        if self.data.get('logic',{}).get('format')=='timecat.program':
            from engine.content.organization import organize
            organize(self.data['logic'])

    def materialize(self):
        if self._materialized:return
        level=self.data['level']
        if hasattr(self,'_geometry_base'):
            current,stamp=read_with_revision(self.path)
            if stamp!=self.revision:
                from engine.content.merge import merge
                level=merge(self._geometry_base,current['level'],level)
            self.data=current;self.normalize();self.base=copy.deepcopy(self.data)
            self.data['level']=level;self.revision=stamp;self._materialized=True
            from engine.content.levels import placement_graph
            self.data['graph']=placement_graph(level,self.data.get('graph'))
            del self._geometry_base
            return
        self.data=copy.deepcopy(self.base);self.normalize();self.base=copy.deepcopy(self.data)
        self.data['level']=level;self._materialized=True

    @property
    def root(self):
        from engine.content.files import project_root
        return project_root(self.path) or self.path.parent

    @property
    def level(self): return self.data.get("level")

    def graph(self, name="graph"):
        self.materialize()
        if name.startswith('class:'):
            _,component,method=name.split(':',2)
            return self.data['classes'][component]['graphs'][method]
        if name.startswith('module:'):
            return self.data['functions'][name.split(':',1)[1]]['graph']
        if name.startswith('library:'):
            parts=name.split(':',2);library=self.data['libraries'][parts[1]]
            if len(parts)>2 and '.' in parts[2]:
                component,method=parts[2].split('.',1)
                return library['classes'][component]['graphs'][method]
            if library.get('functions'):
                function=parts[2] if len(parts)>2 else next(iter(library['functions']))
                return library['functions'][function]['graph']
            if library.get('classes'):
                component=next(iter(library['classes'].values()))
                return component['graphs'].get('update',next(iter(component['graphs'].values())))
            return library['logic']
        if name.startswith('cutscene:'):
            parts=name.split(':',2);identifier=parts[1]
            implementation=next(n for n in self.data['graph']['nodes'] if n['id']==identifier)['implementation']
            if implementation.get('blueprint'):
                method=parts[2] if len(parts)>2 else ('update' if 'update' in implementation['graphs'] else next(iter(implementation['graphs'])))
                return implementation['graphs'][method]
            return implementation
        if name.startswith('timeline:'):
            return self.timeline_definition(name).setdefault('graph',{'nodes':[],'links':[]})
        if name.startswith("function:"):
            host=self.data if self.data["kind"]=="entity" else self.data.setdefault("graph",{})
            return host.setdefault("functions",{}).setdefault(name.split(":",1)[1],{"nodes":[],"links":[]})
        if name == "logic": return self.data["logic"]
        if self.data["kind"] == "entity":
            return self.data.setdefault("graphs",{}).setdefault(name,{"nodes":[],"links":[],"variables":{}})
        return self.data.setdefault("graph",{"nodes":[],"links":[],"variables":{}})

    def timeline_definition(self,path):
        parts=path.split(':')[1:]
        count=1
        if parts[0]=='cutscene':
            count=2
            definition=next(node['implementation'] for node in self.data['graph']['nodes'] if node['id']==parts[1])
            if len(parts)>2 and parts[2] in definition.get('graphs',{}):count=3
        elif parts[0]=='library':
            count=2
            if len(parts)>2 and (parts[2] in self.data['libraries'][parts[1]].get('functions',{}) or '.' in parts[2]):count=3
        elif parts[0]=='class':count=3
        elif parts[0]=='module':count=2
        group=self.graph(':'.join(parts[:count]))
        for identifier in parts[count:]:
            node=next(node for node in group['nodes'] if node['id']==identifier and node['op']=='timeline')
            group=node.setdefault('graph',{'nodes':[],'links':[]})
        return node

    def checkpoint(self):
        self.edit_version+=1
        self.materialize()
        self.history.append(copy.deepcopy(self.data))
        self.history = self.history[-40:]
        self.future.clear()
        self.dirty = True

    def checkpoint_level(self):
        self.edit_version+=1
        self.history.append(LevelSnapshot(self.level));self.history=self.history[-40:]
        self.future.clear();self.dirty=True

    def restore(self,snapshot):
        if isinstance(snapshot,LevelSnapshot):
            inverse=LevelSnapshot(self.level);self.data['level']=snapshot.level
            from engine.content.levels import placement_graph
            if self._materialized:self.data['graph']=placement_graph(self.level,self.data.get('graph'))
            return inverse
        inverse=self.data;self.data=snapshot;return inverse

    def undo(self):
        self.edit_version+=1
        if self.history:self.future.append(self.restore(self.history.pop()));self.dirty=True

    def redo(self):
        self.edit_version+=1
        if self.future:self.history.append(self.restore(self.future.pop()));self.dirty=True

    def save(self):
        if self.level:
            from engine.level_regions import refresh_outline
            refresh_outline(self.level)
        self.materialize()
        current,stamp=read_with_revision(self.path)
        if current.get('logic',{}).get('format')=='timecat.program':
            from engine.content.organization import organize
            organize(current['logic'])
        if stamp!=self.revision:
            if self.level:
                from engine.content.levels import placement_graph
                current['graph']=placement_graph(current['level'],current.get('graph'))
            from engine.content.merge import merge
            self.data=merge(self.base,current,self.data)
            self.revision=stamp
        if self.data.get("logic"):
            tree=decode(self.data["logic"])
            if not isinstance(tree,ast.Module):tree=ast.fix_missing_locations(ast.Module(body=[tree],type_ignores=[]))
            compile(tree,str(self.path),"exec")
        for graph in ([self.data["graph"]] if "graph" in self.data else self.data.get("graphs",{}).values()): validate(graph)
        if self.data.get('blueprint'):
            from compiler.blueprints import entity_tree
            compile(ast.fix_missing_locations(ast.Module(body=entity_tree(self.data,self.root),type_ignores=[])),str(self.path),'exec')
        if self.level:
            from engine.content.levels import apply_circuits
            self.data["level"]=apply_circuits(self.data)
            from editor.level_data import validate_document
            from engine.content.levels import read_document
            document=read_document(self.path.parent)
            document["levels"]=[self.level if level["id"]==self.level["id"] else level for level in document["levels"]]
            validate_document(document)
        self.revision=write(self.path,self.data,self.revision)
        self.base=copy.deepcopy(self.data)
        self.dirty=False

    def add_node(self, operation, position, name="graph"):
        if operation not in NODES: raise ValueError("Unknown operation")
        self.checkpoint();graph=self.graph(name)
        identifier=new_id()
        node={"id":identifier,"op":operation,"inputs":copy.deepcopy(NODES[operation].get("defaults",{})),"editor":{"x":position[0],"y":position[1]}}
        if operation=='timeline':node.update(name='Timeline',duration=5,graph={'nodes':[],'links':[]})
        elif operation=='timeline.event':node.update(name='Event',time=0)
        elif operation=='timeline.interpolate':node.update(name='Track',value_type='number',keyframes=[])
        graph["nodes"].append(node)
        return node

    def connect(self, source, target, name="graph"):
        graph=self.graph(name)
        candidate=copy.deepcopy(graph)
        candidate["links"]=[link for link in candidate.get("links",[]) if link["to"]!=list(target)]
        candidate["links"].append({"from":list(source),"to":list(target)})
        if candidate.get('format')=='timecat.program':
            source_node=next(n for n in candidate['nodes'] if n['id']==source[0])
            if ports(source_node,True).get(source[1])=='execution':candidate['links']=[l for l in candidate['links'] if l['from']!=list(source) or l['to']==list(target)]
            decode(candidate)
        else:validate(candidate)
        self.checkpoint();graph.update(candidate)

    def add_object(self, record):
        from engine.content.levels import placement_graph
        if any(item['id']==record['id'] for item in self.level['objects']):raise ValueError('Duplicate entity ID')
        self.checkpoint();self.level["objects"].append(record)
        self.data["graph"]=placement_graph(self.level,self.graph())

    def unique(self, record, new_name):
        if not new_name.isidentifier() or keyword.iskeyword(new_name): raise ValueError("Use an identifier for the definition name")
        root=self.root
        from editor.entity_catalog import CATALOG
        original=record.get("definition",record.get("entity_class",CATALOG.get(record["type"],{}).get("class",record["type"])))
        path=definition_path(original,root)
        if path is None: raise ValueError("Choose a custom actor to make unique")
        destination=root/'content/entities'/(new_name.lower()+".timecat")
        if destination.exists(): raise ValueError("Definition already exists")
        data=clone_definition(read(path),new_name)
        write(destination,data)
        index_path=root/'content/entities/_index.timecat';index=read(index_path)
        index["definitions"].append(destination.name);write(index_path,index)
        self.checkpoint()
        if record["type"]=="actor":record["entity_class"]=new_name
        else:record["definition"]=new_name
        return destination

    def set_spatial_threshold(self,node,axis,value):
        if node["op"] not in ("logic.greater","logic.less","logic.greater_equal","logic.less_equal"):
            raise ValueError("Select a comparison node")
        self.checkpoint();node.setdefault("inputs",{})["b"]=round(value,3)
        node.setdefault("editor",{})["spatial"]={"axis":axis,"input":"b"}


def create_entity(path, name):
    if not name.isidentifier() or keyword.iskeyword(name) or name.startswith("_"):raise ValueError("Use a public identifier for the entity name")
    data={"format":"timecat","version":1,"kind":"entity","id":name,"official":False,
          "properties":{"width":{"type":"number","default":5},"height":{"type":"number","default":5}},
          "graphs":{name:{"nodes":[{"id":"event","op":"event."+name,"editor":{"x":0,"y":0}}],"links":[]}
                    for name in ("initialize","update","draw","collision","death","time_travel")},
          "children":[],"functions":{},"editor":{}}
    write(path,data)
    index_path=Path(path).parent/"_index.timecat"
    index=read(index_path);index["definitions"].append(Path(path).name);write(index_path,index)
    return Project(path)


def clone_definition(original,name):
    """Keep engine type capabilities while making all source graphs independent."""
    data=copy.deepcopy(original);old=data["id"]
    data.update(id=name,official=False,base_definition=old)
    data.setdefault("public",{})["name"]=name
    if data.get("logic"):
        tree=decode(data["logic"])
        for node in ast.walk(tree):
            if isinstance(node,ast.ClassDef) and node.name==old:node.name=name
            if isinstance(node,ast.Name) and node.id==old:node.id=name
        class PreserveSuper(ast.NodeTransformer):
            def visit_Call(self,node):
                self.generic_visit(node)
                if isinstance(node.func,ast.Name) and node.func.id=="super" and not node.args:
                    node.args=[ast.Name(id=old,ctx=ast.Load()),ast.Name(id="self",ctx=ast.Load())]
                return node
        tree=PreserveSuper().visit(tree)
        if isinstance(tree,ast.ClassDef):
            tree.bases=[ast.Name(id=old,ctx=ast.Load())]
            tree.body.extend(ast.parse("__timecat_custom__=True").body)
        data["logic"]=encode(ast.fix_missing_locations(tree))
    return data


def arrange_graph(graph,visible=None,heights=None):
    """Layer connections from left to right, with measured non-overlapping rows."""
    from engine.content.graph import ports
    records={node["id"]:node for node in graph.get("nodes",[]) if visible is None or node["id"] in visible}
    incoming={key:[] for key in records};outgoing={key:[] for key in records}
    for link in graph.get("links",[]):
        a,b=link["from"][0],link["to"][0]
        if a in records and b in records and records[b]["op"]!="time.previous":incoming[b].append(a);outgoing[a].append(b)
    counts={key:len(value) for key,value in incoming.items()};rank={key:0 for key in records}
    queue=[key for key in records if not counts[key]]
    while queue:
        key=queue.pop(0)
        for child in outgoing[key]:
            rank[child]=max(rank[child],rank[key]+1);counts[child]-=1
            if not counts[child]:queue.append(child)
    # Unwired story cards and group overviews read as a compact shelf.
    if records and not any(outgoing.values()):
        y=0;keys=sorted(records,key=lambda key:records[key].get('name',key).casefold())
        for offset in range(0,len(keys),3):
            row=keys[offset:offset+3];row_height=0
            for column,key in enumerate(row):
                node=records[key];height=(heights or {}).get(key,max(92,58+max(len(ports(node)),len(ports(node,True)))*22))
                node.setdefault('editor',{}).update(x=column*300,y=y,web_y=y,native_layout=True,web_layout=True)
                row_height=max(row_height,height)
            y+=row_height+40
        return
    columns={}
    for key in records:columns.setdefault(rank[key],[]).append(key)
    for column,keys in sorted(columns.items()):
        y=0
        for key in sorted(keys):
            node=records[key];node.setdefault("editor",{}).update(x=column*300,y=y,web_y=y,native_layout=True,web_layout=True)
            y+=(heights or {}).get(key,max(92,58+max(len(ports(node)),len(ports(node,True)))*22))+40
