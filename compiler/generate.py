"""Generate ordinary engine-compatible Python from .timecat content."""
import ast
import copy
import keyword
from pathlib import Path

from engine.content.files import ROOT, read
from engine.content.ir import decode


def import_bindings(records):
    """Declared engine interfaces are module metadata, not executable content."""
    from engine.content.program import CAPABILITIES
    result=[]
    for record in records:
        module=record['module']
        if module not in CAPABILITIES:raise ValueError('Unknown engine capability: '+module)
        names=record.get('names')
        if names is None:result.append(ast.Import(names=[ast.alias(name=module,asname=None)]))
        else:
            if any(not name.isidentifier() or name.startswith('_') for name in names):raise ValueError('Invalid public capability name')
            result.append(ast.ImportFrom(module=module,names=[ast.alias(name=name,asname=None) for name in names],level=0))
    return result


def builder_source(level):
    # Geometry retains precisely the builder representation used by the engine.
    lines = ["def build_" + level["id"] + "(level):"]
    values = {key: value for key, value in level.items() if key != "objects"}
    lines.append("    level.configure(" + ", ".join(key + "=" + repr(value) for key, value in values.items()) + ")")
    for record in level["objects"]:
        values = {key: value for key, value in record.items() if key not in ("id", "type")}
        lines.append("    level." + record["type"] + "(" + repr(record["id"]) + ", " +
                     ", ".join(key + "=" + repr(value) for key, value in values.items()) + ")")
    return "\n".join(lines) + "\n"


def implementation_tree(data):
    body = decode(data["logic"]).body if data.get("logic") else []
    # Cutscene definitions on the level graph own the actual implementation.
    for node in sorted(data.get("graph",{}).get("nodes",[]),key=lambda node:node.get("source_position",10**9)):
        if node.get("op")=="cutscene.definition":
            if node.get('export_module') and node['export_module']!=data.get('module'):continue
            if node['implementation'].get('blueprint'):
                from compiler.blueprints import entity_tree
                parts=entity_tree(node['implementation'])
            else:
                implementation=decode(node["implementation"])
                parts=implementation.body if isinstance(implementation,ast.Module) else [implementation]
            names={part.name for part in parts if isinstance(part,(ast.ClassDef,ast.FunctionDef))}
            body=[part for part in body if not isinstance(part,(ast.ClassDef,ast.FunctionDef)) or part.name not in names]
            insertion=node.get("source_position",next((i for i,part in enumerate(body) if isinstance(part,ast.ClassDef)),len(body)))
            body[insertion:insertion]=parts
    return ast.fix_missing_locations(ast.Module(body=body,type_ignores=[]))


def module_tree(data, release=False):
    from engine.content.levels import apply_circuits
    body=import_bindings(data.get('imports',[]))
    for name,value in data.get('constants',{}).items():
        if not name.isidentifier() or name.startswith('_') or keyword.iskeyword(name):
            raise ValueError('Invalid content constant name')
        body.extend(ast.parse(name+' = '+repr(value)).body)
    body.extend(implementation_tree(data).body)
    for name,definition in data.get('classes',{}).items():
        if definition.get('id')!=name:raise ValueError('Component name must match its definition ID')
        from compiler.blueprints import entity_tree
        body.extend(entity_tree(definition))
    if data.get('functions'):
        from compiler.library_graphs import function_tree
        body.extend(function_tree(data['functions']))
    for name,reference in data.get('constant_exports',{}).items():
        if not name.isidentifier() or name.startswith('_') or keyword.iskeyword(name):raise ValueError('Invalid constant export')
        graph=data['functions'][reference['function']]['graph']
        node=next(node for node in graph['nodes'] if node['id']==reference['node'])
        socket=reference.get('input','items')
        if any(link['to']==[node['id'],socket] for link in graph.get('links',[])):raise ValueError('A constant export needs a literal input')
        value=copy.deepcopy(node['inputs'][socket])
        def tuples(value,depth):
            if depth==0:return tuple(value)
            if isinstance(value,dict):return {key:tuples(item,depth-1) for key,item in value.items()}
            return [tuples(item,depth-1) for item in value]
        if 'tuple_depth' in reference:value=tuples(value,reference['tuple_depth'])
        body.extend(ast.parse(name+' = '+repr(value)).body)
    if data["kind"] == "level":
        if data.get("official_module") and not data.get("logic"):
            module=data["official_module"]
            if not module.startswith("levels.level") or not module.rsplit(".",1)[1][5:].isdigit():raise ValueError("Invalid official level reference")
            leaf=module.rsplit(".",1)[1]
            body.extend(ast.parse("from engine.content.native import load_official\n_official=load_official("+repr("timecat_official."+leaf)+","+repr('content/levels/'+leaf+".tcat")+")\nglobals().update({key:value for key,value in vars(_official).items() if not key.startswith('__')})").body)
        level = apply_circuits(data)
        if release:
            level.pop("editor", None)
        if not any(isinstance(node, ast.FunctionDef) and node.name == "build" for node in body) and level.get("scene") != "origin" and not data.get("official_module"):
            template = '''
def build(scene, document):
    from editor.level_data import load_level
    from engine.mechanics import PuzzleLevel
    data, objects = load_level(scene.puzzles, document, LEVEL_ID)
    return PuzzleLevel(data['name'], data['left'], data['right'], data['floor'], tuple(data['checkpoint']),data.get('exit_timeline','moss'),data.get('exit_y'))
def update_game(game, dt):
    game.dungeon.update(game, dt)
def update_camera(game, camera, dt):
    from engine.helpers import follow_camera
    follow_camera(game, camera, dt)
'''.replace("LEVEL_ID", repr(level["id"]))
            body.extend(ast.parse(template).body)
            if data.get('level_model',{}).get('type')=='chamber':
                number=data['level_model'].get('number')
                if not isinstance(number,int) or isinstance(number,bool):raise ValueError('Chamber number must be an integer')
                build=next(node for node in body if isinstance(node,ast.FunctionDef) and node.name=='build')
                build.body.insert(0,ast.parse('from engine.mechanics import Chamber').body[0])
                build.body[-1]=ast.parse('return Chamber(scene,data,objects,'+repr(number)+')').body[0]
            if any(node.get('op')=='event.custom' and node.get('inputs',{}).get('name')=='level_load' for node in data.get('graph',{}).get('nodes',[])):
                build=next(node for node in body if isinstance(node,ast.FunctionDef) and node.name=='build')
                build.body.insert(-1,ast.parse("timecat_graph_level_load(scene,scene.puzzles.game,0,payload={'objects':objects,'level':data})").body[0])
        body.extend(ast.parse(builder_source(level)).body)
        body.extend(ast.parse("def timecat_level_data():\n    return " + repr(level)).body)
        from engine.content.graph import compile_function
        graph = data.get("graph", {})
        events = {"update"}
        for node in graph.get("nodes", []):
            op = node.get("op", "")
            if op.startswith("event.") and op not in ("event.emit", "event.custom"):
                events.add(op.split(".",1)[1])
            elif op == "event.custom": events.add(node.get("inputs",{}).get("name", "custom"))
        for event in sorted(events):
            if not event.isidentifier(): raise ValueError("Invalid event name")
            body.append(compile_function(graph, "timecat_graph_" + event, event=event))
        if 'start' in events and not any(isinstance(node,ast.FunctionDef) and node.name=='start' for node in body):
            body.extend(ast.parse('def start(game):\n    return timecat_graph_start(game.dungeon,game,0)').body)
        if 'reset' in events and not any(isinstance(node,ast.FunctionDef) and node.name=='reset' for node in body):
            body.extend(ast.parse('def reset(scene,game):\n    return timecat_graph_reset(scene,game,0)').body)
        body.extend(ast.parse("timecat_events = " + repr(sorted(events))).body)
    return ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))


def module_source(data, release=False):
    return ast.unparse(module_tree(data, release=release)) + "\n"


def entities_tree(root=ROOT, release=False):
    index = read(Path(root) / 'content/entities' / "_index.timecat")
    body = decode(index["logic"]).body if index.get('logic') else import_bindings(index.get('imports',[]))
    for filename in index["definitions"]:
        data = read(Path(root) / 'content/entities' / filename)
        if data.get('blueprint'):
            from compiler.blueprints import entity_tree
            body.extend(entity_tree(data,root))
        elif data.get("logic"):
            node = decode(data["logic"])
            parts = node.body if isinstance(node, ast.Module) else [node]
            from compiler.blueprints import artwork_fields
            for item in parts:
                if isinstance(item,ast.ClassDef) and item.name==data['id']:
                    for field,value in artwork_fields(data,root).items():item.body.extend(ast.parse(field+'='+repr(value)).body)
            for item in parts:
                if isinstance(item, ast.ClassDef) and item.name == "Door":
                    for method in item.body:
                        if isinstance(method, ast.FunctionDef) and method.name == "evaluate":
                            for statement in method.body:
                                if isinstance(statement, ast.Assign) and any(isinstance(target,ast.Attribute) and target.attr == "powered" for target in statement.targets):
                                    original = statement.value
                                    statement.value = ast.IfExp(test=ast.Compare(left=ast.Call(func=ast.Name(id="getattr",ctx=ast.Load()),args=[ast.Name(id="self",ctx=ast.Load()),ast.Constant("_graph_open"),ast.Constant(None)],keywords=[]),ops=[ast.IsNot()],comparators=[ast.Constant(None)]),
                                                               body=ast.BoolOp(op=ast.And(),values=[ast.Name(id="active",ctx=ast.Load()),ast.Attribute(value=ast.Name(id="self",ctx=ast.Load()),attr="_graph_open",ctx=ast.Load())]),orelse=original)
            for item in parts:
                if isinstance(item,ast.ClassDef) and item.name=="Piston":
                    method=next((method for method in item.body if isinstance(method,ast.FunctionDef) and method.name=="target_pose"),None)
                    if method:
                        for index,statement in enumerate(method.body):
                            if isinstance(statement,ast.Assign) and any(isinstance(target,ast.Attribute) and target.attr=="powered" for target in statement.targets):
                                method.body[index:index]=ast.parse("if getattr(self, '_graph_signal', None) is not None:\n    powered = self.world.timeline in self.active_timelines and bool(self._graph_signal)").body
                                break
            # Hand-authored method graphs replace implementation methods.
            for cls in (part for part in parts if isinstance(part,ast.ClassDef)):
                for method_name,graph in data.get('graphs',{}).items():
                    if graph.get('method')!=method_name:continue
                    from engine.content.graph import compile_function
                    callback_name='_nodes_'+cls.name+'_'+method_name
                    body.append(compile_function(graph,callback_name,event=method_name))
                    wrapper=ast.parse('def '+method_name+'(self,game):\n    return '+callback_name+'(self.world.scene,game,0,owner=self)').body[0]
                    cls.body=[method for method in cls.body if not isinstance(method,ast.FunctionDef) or method.name!=method_name]+[wrapper]
            body.extend(parts)
            if data.get("properties"):
                for cls in (part for part in parts if isinstance(part,ast.ClassDef)):
                    constructor=next((method for method in cls.body if isinstance(method,ast.FunctionDef) and method.name=="__init__"),None)
                    if constructor:
                        parameters=constructor.args.args
                        for index,argument in enumerate(parameters[-len(constructor.args.defaults):] if constructor.args.defaults else []):
                            entry=data["properties"].get(argument.arg)
                            if entry is not None:
                                value=entry.get("default") if isinstance(entry,dict) else entry
                                if value is None and not (isinstance(constructor.args.defaults[index],ast.Constant) and constructor.args.defaults[index].value is None):continue
                                if isinstance(constructor.args.defaults[index],ast.Tuple) and isinstance(value,list):value=tuple(value)
                                constructor.args.defaults[index]=ast.parse(repr(value),mode="eval").body
            if data.get("graphs"):
                body.extend(extension_tree(data))
        else:
            from engine.content.graph import compile_entity
            body.extend(node for node in ast.parse(compile_entity(data)).body if not (isinstance(node,ast.ImportFrom) and node.module=="entities"))
    if release:
        # The native module defines these classes itself. Importing them back
        # from engine.entities during its bootstrap creates a circular import.
        owned={read(Path(root)/'content/entities'/filename)['id'] for filename in index['definitions']}
        standalone=[]
        for node in body:
            if isinstance(node,ast.ImportFrom) and node.module in ('engine.entities','entities'):
                remaining=[alias for alias in node.names if alias.name not in owned]
                if remaining:standalone.append(ast.ImportFrom(module=node.module,names=remaining,level=node.level))
                for alias in node.names:
                    if alias.name in owned and alias.asname:
                        standalone.append(ast.Assign(targets=[ast.Name(id=alias.asname,ctx=ast.Store())],value=ast.Name(id=alias.name,ctx=ast.Load())))
            else:standalone.append(node)
        body=standalone
    return ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))


def extension_tree(data):
    """Additional visual events compose with preserved official behavior."""
    from engine.content.graph import compile_function
    name=data["id"];body=[]
    if not name.isidentifier():raise ValueError("Invalid entity identifier")
    for event,graph in data["graphs"].items():
        if not event.isidentifier():raise ValueError("Invalid entity event")
        graph=copy.deepcopy(graph);graph.setdefault('functions',{}).update(data.get('functions',{}))
        function=compile_function(graph,"_"+name+"_node_"+event,event)
        body.append(function)
        body.extend(ast.parse(name+"._graph_"+event+"=staticmethod("+function.name+")").body)
    source=f'''
def _{name}_event(self,event,game,dt=0,payload=None,canvas=None):
    from engine.content.graph import dispatch_entity
    return dispatch_entity(self,event,game,dt,payload,canvas)
{name}.timecat_event=_{name}_event
{name}._timecat_original_update={name}.update
def _{name}_update(self,game,dt):
    result={name}._timecat_original_update(self,game,dt)
    self.timecat_event('update',game,dt)
    return result
{name}.update=_{name}_update
{name}._timecat_original_draw={name}.draw
def _{name}_draw(self,game,canvas,*args,**kwargs):
    result={name}._timecat_original_draw(self,game,canvas,*args,**kwargs)
    if game is not None:self.timecat_event('draw',game,0,canvas=canvas)
    return result
{name}.draw=_{name}_draw
'''
    if 'draw' in data.get('graph_overrides',[]):
        source+=f'''
def _{name}_visual_draw(self,game,canvas,*args,**kwargs):
    game=game if game is not None else getattr(self.world,'game',None)
    if game is None:
        from types import SimpleNamespace
        game=SimpleNamespace(dungeon=getattr(self,'world',None),elapsed_time=0)
    return self.timecat_event('draw',game,0,canvas=canvas)
{name}.draw=_{name}_visual_draw
'''
    return body+ast.parse(source).body


def generated_source(module, root=ROOT, release=False):
    if module in ("entities", "entities_impl"):
        return ast.unparse(entities_tree(root, release)) + "\n"
    if module.startswith("levels.level"):
        return module_source(read(Path(root) / 'content/levels' / (module.rsplit(".", 1)[1] + ".timecat")), release)
    from engine.content.modules import LIBRARIES as libraries
    if module in libraries:
        from engine.content.modules import library_document
        data=library_document(read(Path(root)/libraries[module]),module)
        return module_source(data,release)
    raise KeyError(module)
