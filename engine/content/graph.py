"""Typed visual operations compiled to ordinary Python, shared by both modes."""
import ast
import copy
import keyword
from contextlib import contextmanager
import math
from contextvars import ContextVar

_EXECUTION = ContextVar('timecat_graph_execution', default=None)


class GraphBreakpoint(RuntimeError):pass


def spec(category, inputs=None, outputs=None):
    return {"category": category, "inputs": inputs or {}, "outputs": {"value": "any"} if outputs is None else outputs}


NODES = {
    "cutscene.definition": spec("Story", outputs={}),
    "story.reference": spec("Story", outputs={}),
    "event.spawn": spec("Events", outputs={"exec":"execution","entity":"entity"}),
    "event.draw": spec("Events", outputs={"exec": "execution"}),
    "event.function": spec("Functions", outputs={"exec": "execution"}),
    "event.update": spec("Events", outputs={"exec": "execution", "dt": "number"}),
    "event.initialize": spec("Events", outputs={"exec": "execution"}),
    "event.collision": spec("Events", outputs={"exec": "execution", "other": "entity"}),
    "event.death": spec("Events", outputs={"exec": "execution"}),
    "event.time_travel": spec("Events", outputs={"exec": "execution"}),
    "event.custom": spec("Events", {"name": "string"}, {"exec": "execution"}),
    "value.number": spec("Variables", {"value": "number"}, {"value": "number"}),
    "value.boolean": spec("Variables", {"value": "boolean"}, {"value": "boolean"}),
    "value.string": spec("Variables", {"value": "string"}, {"value": "string"}),
    "value.color": spec("Drawing", {"value": "color"}, {"value": "color"}),
    "value.vector": spec("Mathematics", {"x": "number", "y": "number"}, {"value": "vector"}),
    "value.geometry": spec("Drawing", {"value": "geometry"}, {"value": "geometry"}),
    "entity.instance": spec("Entities"),
    "entity.self": spec("Entities", outputs={"value": "entity"}),
    "entity.reference": spec("Entities", {"id": "string"}, {"value": "entity"}),
    "entity.get": spec("Entities", {"entity": "entity", "property": "string"}),
    "entity.set": spec("Entities", {"exec": "execution", "entity": "entity", "property": "string", "value": "any"}, {"exec": "execution", "value":"any"}),
    "entity.spawn": spec("Entities", {"exec": "execution", "definition": "string", "position": "vector", "properties": "dictionary"}, {"exec": "execution", "entity": "entity"}),
    "entity.destroy": spec("Entities", {"exec": "execution", "entity": "entity"}, {"exec": "execution"}),
    "control.if": spec("Control flow", {"exec": "execution", "condition": "boolean"}, {"then": "execution", "else": "execution"}),
    "control.switch": spec("Control flow", {"exec":"execution","value":"string"}, {"default":"execution"}),
    "control.sequence": spec("Control flow", {"exec": "execution"}, {"exec": "execution"}),
    "control.for": spec("Control flow", {"exec": "execution", "count": "number"}, {"body": "execution", "exec": "execution", "index": "number"}),
    "control.while": spec("Control flow", {"exec": "execution", "condition": "boolean"}, {"body": "execution", "exec": "execution"}),
    "variable.get": spec("Variables", {"name": "string"}),
    "variable.set": spec("Variables", {"exec": "execution", "name": "string", "value": "any"}, {"exec": "execution"}),
    "array.make": spec("Variables", {"items": "array"}, {"value": "array"}),
    "array.get": spec("Variables", {"array": "array", "index": "number"}),
    "array.append": spec("Variables", {"exec": "execution", "array": "array", "value": "any"}, {"exec": "execution"}),
    "dictionary.make": spec("Variables", {"items": "dictionary"}, {"value": "dictionary"}),
    "dictionary.get": spec("Variables", {"dictionary": "dictionary", "key": "any", "default": "any"}),
    "dictionary.set": spec("Variables", {"exec": "execution", "dictionary": "dictionary", "key": "any", "value": "any"}, {"exec": "execution"}),
    "physics.velocity": spec("Physics", {"exec": "execution", "entity": "entity", "value": "vector"}, {"exec": "execution"}),
    "physics.force": spec("Physics", {"exec": "execution", "entity": "entity", "value": "vector"}, {"exec": "execution"}),
    "physics.gravity": spec("Physics", {"exec": "execution", "entity": "entity", "strength": "number"}, {"exec": "execution"}),
    "physics.move": spec("Physics", {"exec": "execution", "entity": "entity", "delta": "vector"}, {"exec": "execution"}),
    "physics.raycast": spec("Physics", {"origin": "vector", "direction": "vector", "length": "number"}, {"value": "dictionary"}),
    "draw.polygon": spec("Drawing", {"exec": "execution", "points": "geometry", "color": "color"}, {"exec": "execution"}),
    "draw.path": spec("Drawing", {"exec": "execution", "commands": "geometry", "color": "color", "gradient": "any"}, {"exec": "execution"}),
    "draw.circle": spec("Drawing", {"exec": "execution", "position": "vector", "radius": "number", "color": "color"}, {"exec": "execution"}),
    "draw.sprite": spec("Drawing", {"exec": "execution", "name": "string", "frame": "number", "position": "vector", "size": "vector"}, {"exec": "execution"}),
    "draw.gradient": spec("Drawing", {"stops": "array", "axis": "array"}),
    "draw.transform": spec("Drawing", {"exec": "execution", "position": "vector", "scale": "vector", "rotation": "number"}, {"body": "execution", "exec": "execution"}),
    "draw.local": spec("Drawing", {"exec": "execution", "position": "vector", "scale": "vector"}, {"body": "execution", "exec": "execution"}),
    "draw.ellipse": spec("Drawing", {"exec": "execution", "position": "vector", "radius": "vector", "color": "color"}, {"exec": "execution"}),
    "animation.state": spec("Animation", {"name": "string"}, {"value": "string"}),
    "animation.play": spec("Animation", {"exec": "execution", "name": "string", "duration": "number"}, {"exec": "execution"}),
    "audio.play": spec("Audio", {"exec": "execution", "name": "string", "volume": "number", "pitch": "number", "loops": "number"}, {"exec": "execution"}),
    "audio.stop": spec("Audio", {"exec": "execution"}, {"exec": "execution"}),
    "time.delay": spec("Time", {"exec": "execution", "seconds": "number"}, {"exec": "execution"}),
    "time.timer": spec("Time", {"seconds": "number"}, {"value": "boolean"}),
    "time.cooldown": spec("Time", {"seconds": "number"}, {"value": "boolean"}),
    "time.previous": spec("Time", {"value": "any", "default": "any"}),
    "function.parameter": spec("Functions", {"name": "string"}),
    "function.call": spec("Functions", {"exec": "execution", "name": "string", "arguments": "dictionary", "receiver":"entity"}, {"exec": "execution", "value": "any"}),
    "function.return": spec("Functions", {"exec": "execution", "value": "any"}, {}),
    "function.output": spec("Functions", {"value":"any"}, {}),
    "event.emit": spec("Events", {"exec": "execution", "name": "string", "payload": "dictionary"}, {"exec": "execution"}),
}
for operation in ("add", "subtract", "multiply", "divide", "modulo", "power", "min", "max"):
    NODES["math." + operation] = spec("Mathematics", {"a": "number", "b": "number"}, {"value": "number"})
for operation in ("sin", "cos", "tan", "sqrt", "exp", "abs", "floor", "ceil"):
    NODES["math." + operation] = spec("Mathematics", {"value": "number"}, {"value": "number"})
NODES["math.lerp"] = spec("Animation", {"a": "any", "b": "any", "factor": "number"})
for operation in ("greater", "less", "equal", "greater_equal", "less_equal"):
    NODES["logic." + operation] = spec("Logic", {"a": "any", "b": "any"}, {"value": "boolean"})
for operation in ("and", "or"):
    NODES["logic." + operation] = spec("Logic", {"a": "boolean", "b": "boolean"}, {"value": "boolean"})
NODES["control.else"] = spec("Control flow", {"exec":"execution"}, {"exec":"execution"})
NODES["logic.select"] = spec("Logic", {"condition":"boolean", "true":"any", "false":"any"})
NODES["logic.not"] = spec("Logic", {"value": "boolean"}, {"value": "boolean"})
NODES["physics.overlap"] = spec("Physics", {"a":"entity", "b":"entity"}, {"value":"boolean"})
NODES["entity.query"] = spec("Entities", {"definition":"string","subclasses":"boolean"}, {"value":"array"})
NODES["draw.rectangle"] = spec("Drawing", {"exec":"execution","position":"vector","size":"vector","color":"color"}, {"exec":"execution"})
NODES["draw.line"] = spec("Drawing", {"exec":"execution","start":"vector","end":"vector","color":"color"}, {"exec":"execution"})
NODES["math.vector_add"] = spec("Mathematics", {"a":"vector","b":"vector"}, {"value":"vector"})
NODES["math.vector_subtract"] = spec("Mathematics", {"a":"vector","b":"vector"}, {"value":"vector"})
NODES["math.vector_scale"] = spec("Mathematics", {"vector":"vector","scale":"number"}, {"value":"vector"})
NODES["math.vector_length"] = spec("Mathematics", {"vector":"vector"}, {"value":"number"})
NODES["math.vector_normalize"] = spec("Mathematics", {"vector":"vector"}, {"value":"vector"})
NODES["math.vector_dot"] = spec("Mathematics", {"a":"vector","b":"vector"}, {"value":"number"})
NODES["variable.global_get"] = spec("Variables", {"name":"string"})
NODES["variable.global_set"] = spec("Variables", {"exec":"execution","name":"string","value":"any"}, {"exec":"execution"})
NODES["animation.frame"] = spec("Animation", {"fps":"number","frames":"number","loop":"boolean"}, {"value":"number"})
for operation in ("draw.polygon","draw.path","draw.circle","draw.ellipse","draw.rectangle","draw.line","draw.sprite"):
    NODES[operation]["inputs"]["alpha"]="number"
    NODES[operation]["defaults"]={"color":[255,255,255],"alpha":1,"position":[0,0],"size":[5,5]}
NODES["draw.polygon"]["defaults"]["points"]=[[0,0],[5,0],[5,5],[0,5]]
NODES["draw.path"]["defaults"]["commands"]=[["M",0,0],["L",5,5]]
NODES["draw.circle"]["defaults"]["radius"]=2
NODES["draw.ellipse"]["defaults"]["radius"]=[2,1]
NODES['draw.ellipse']['inputs'].update(fill='boolean',stroke_width='number')
NODES['draw.ellipse']['defaults'].update(fill=True,stroke_width=1)
NODES["draw.local"]["defaults"]={"position":[0,0],"scale":[1,1]}
NODES["draw.line"]["defaults"].update(start=[0,0],end=[5,5])
NODES["draw.sprite"]["defaults"].update(name="player_avatar",frame=0,size=[17,17])
for operation in ("draw.polygon","draw.path","draw.circle","draw.ellipse","draw.rectangle","draw.line","draw.sprite"):
    NODES[operation]["defaults"]={key:value for key,value in NODES[operation]["defaults"].items() if key in NODES[operation]["inputs"]}
for operation in ("math.divide","math.modulo","math.power"):NODES[operation]["defaults"]={"b":1}

NODES['event.condition'] = spec('Events', {'condition':'boolean','enabled':'boolean','initial':'string','reset':'execution'},
    {name:'execution' for name in ('while_true','while_false','became_true','became_false','first_true','changed')})
NODES['event.condition']['defaults']={'condition':False,'enabled':True,'initial':'fire'}
NODES['timeline'] = spec('Animation', {**{name:'execution' for name in ('start','stop','pause','resume','reset','set_time')},
    'time':'number','playback_speed':'number','reverse':'boolean','loop':'boolean'},
    {**{name:'execution' for name in ('started','stopped','finished','paused','resumed','looped','update')},
     'playing':'boolean','current_time':'number','duration':'number','progress':'number'})
NODES['timeline']['defaults']={'time':0,'playback_speed':1,'reverse':False,'loop':False}
NODES['timeline']['inputs'].update(duration_override='number',marker_times='dictionary')
NODES['timeline']['defaults'].update(duration_override=None,marker_times={})
NODES['timeline.event'] = spec('Animation', outputs={'exec':'execution'})
NODES['timeline.update'] = spec('Animation', outputs={'exec':'execution','dt':'number'})
NODES['timeline.interpolate'] = spec('Animation', outputs={'value':'any'})
from engine.content.operations import REGISTRY as EXTRA_NODES, PURE as EXTRA_PURE
NODES.update(EXTRA_NODES)
NODES['control.do_once']=spec('Control flow',{'exec':'execution','reset':'execution'},{'exec':'execution'})
NODES['control.gate']=spec('Control flow',{name:'execution' for name in ('exec','open','close','toggle')},{'exec':'execution','open':'boolean'})
NODES['control.toggle']=spec('Control flow',{'exec':'execution'},{'exec':'execution','value':'boolean'})
NODES['control.for_each']=spec('Control flow',{'exec':'execution','collection':'array'},{'body':'execution','exec':'execution','item':'any','index':'number'})
NODES['control.break']=spec('Control flow',{'exec':'execution'},{})
NODES['control.continue']=spec('Control flow',{'exec':'execution'},{})
NODES['collection.pack']=spec('Variables',{}, {'value':'array'})

ENTITY_PORTS = {"entity": "entity", "position": "vector", "velocity": "vector", "color": "color", "open": "boolean",
                **{key: "number" for key in ("x", "y", "width", "height", "health", "velocity_x", "velocity_y", "time")},
                **{key: "boolean" for key in ("pressed", "powered", "signal", "enabled", "dead", "grounded", "eaten")}}


def argument_socket(name):
    return 'argument_'+name if name in ('exec','name','receiver','arguments') else name


def ports(node, output=False):
    if node.get('interface'):
        return node['interface'].get('outputs' if output else 'inputs',{})
    if node.get("op") == "entity.instance": return {**ENTITY_PORTS,**node.get("sockets",{})}
    result = dict(NODES.get(node.get("op"), {}).get("outputs" if output else "inputs", {}))
    if node.get('op')=='control.switch':
        cases=node.get('cases',[])
        if not isinstance(cases,list) or len(cases)>64 or any(not isinstance(case,str) or not case or case=='default' for case in cases) or len(set(cases))!=len(cases):raise ValueError('Switch cases must be unique names other than default')
        if output:result.update({case:'execution' for case in cases})
    if node.get('op')=='collection.pack' and not output:
        count=node.get('arity',0)
        if not isinstance(count,int) or isinstance(count,bool) or not 0<=count<=256:raise ValueError('Pack node arity must be between zero and 256')
        result={str(i):'any' for i in range(count)}
    if node.get('op')=='function.call' and not output and node.get('parameters'):
        result={'exec':'execution','name':'string','receiver':'entity',**{argument_socket(key):kind for key,kind in node['parameters'].items()}}
    if node.get('op')=='dictionary.make' and not output and node.get('keys'):
        if any(not isinstance(key,str) for key in node['keys']) or len(set(node['keys']))!=len(node['keys']):raise ValueError('Dictionary keys must be unique strings')
        result={key:'any' for key in node['keys']}
    if node.get("output_type") and "value" in result: result["value"] = node["output_type"]
    if node.get('op')=='timeline.interpolate':result['value']={'integer':'number','angle':'number'}.get(node.get('value_type'),node.get('value_type','number'))
    return result


def validate(graph,_depth=0):
    if _depth>32:raise ValueError('Nested graph depth exceeded')
    nodes = {node["id"]: node for node in graph.get("nodes", [])}
    if len(nodes) != len(graph.get("nodes", [])): raise ValueError("Duplicate graph node IDs")
    for node in nodes.values():
        if node["op"] not in NODES: raise ValueError("Unknown node operation: " + node["op"])
        if node['op']=='cutscene.definition':
            if node['implementation'].get('blueprint'):
                from compiler.blueprints import entity_tree
                tree=ast.Module(body=entity_tree(node['implementation']),type_ignores=[])
            else:
                from engine.content.ir import decode
                tree=decode(node['implementation'])
                if not isinstance(tree,ast.Module):tree=ast.Module(body=[tree],type_ignores=[])
            compile(ast.fix_missing_locations(tree),'<cutscene>','exec')
        if node['op']=='timeline':
            from engine.content.timeline import validate_timeline
            validate_timeline(node);validate(node.get('graph',{}),_depth+1)
        for key,value in node.get("inputs",{}).items():
            if key not in ports(node):raise ValueError('Unknown input socket: '+node['id']+'.'+key)
            kind=ports(node)[key]
            valid=True
            if kind=="number":valid=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
            elif kind=="boolean":valid=isinstance(value,bool)
            elif kind=="string":valid=isinstance(value,str)
            elif kind in ("color","vector"):valid=isinstance(value,(list,tuple)) and len(value) in ((2,) if kind=="vector" else (3,4)) and all(isinstance(part,(int,float)) and not isinstance(part,bool) and math.isfinite(part) for part in value)
            elif kind=="array":valid=isinstance(value,list)
            elif kind=="dictionary":valid=isinstance(value,dict)
            if not valid:raise ValueError("Invalid "+kind+" value on "+node["id"]+"."+key)
    incoming=set();dependencies={key:set() for key in nodes}
    for link in graph.get("links", []):
        source, target = link["from"], link["to"]
        if source[0] not in nodes or target[0] not in nodes: raise ValueError("Dangling graph connection")
        a, b = ports(nodes[source[0]], True).get(source[1]), ports(nodes[target[0]]).get(target[1])
        if a is None or b is None: raise ValueError("Unknown socket")
        if a != b and ("execution" in (a,b) or "any" not in (a, b)): raise ValueError("Incompatible sockets: " + a + " -> " + b)
        # Legacy circuit bindings describe the engine's multi-plate AND circuit;
        # they are consumed by apply_circuits, not continuous graph assignments.
        if a!='execution' and link.get('binding')!='circuit':
            target_key=tuple(target)
            if target_key in incoming:raise ValueError('Multiple continuous connections to '+'.'.join(target))
            incoming.add(target_key)
            if nodes[target[0]]['op']!='time.previous':dependencies[target[0]].add(source[0])
    visiting=set();visited=set()
    def visit(key):
        if key in visiting:raise ValueError('Data cycle; use Previous Tick to break feedback')
        if key in visited:return
        visiting.add(key)
        for parent in dependencies[key]:visit(parent)
        visiting.remove(key);visited.add(key)
    for key in nodes:visit(key)
    for name,definition in graph.get('functions',{}).items():
        if not name.isidentifier() or keyword.iskeyword(name):raise ValueError('Invalid function name')
        validate(definition.get('graph',definition),_depth+1)
    return graph


def compile_function(graph, name, event="update"):
    if not name.isidentifier() or keyword.iskeyword(name):raise ValueError('Invalid generated function name')
    validate(graph)
    updating=event in ('update','timeline_update','timeline_monitor')
    nodes = {node["id"]: node for node in graph.get("nodes", [])}
    links = [link for link in graph.get("links", []) if link.get("binding") != "circuit"]
    incoming = {(link["to"][0], link["to"][1]): link["from"] for link in links}
    lines = [f"def {name}(scene, game, dt, owner=None, canvas=None, payload=None):"]
    roots = [node for node in nodes.values() if node["op"] == "event." + event or (node["op"] == "event.custom" and node.get("inputs",{}).get("name") == event)
             or (node['op']=='timeline.event' and event=='marker:'+node['id']) or (node['op']=='timeline.update' and event=='timeline_update')]
    implicit = [link for link in links if nodes[link["to"][0]]["op"] == "entity.instance" and link["to"][1] not in ("entity", "exec")] if event == "update" else []
    if not roots and not implicit and not (updating and any(node["op"]!="entity.instance" for node in nodes.values())) and not (event=='register' and any(node['op']=='timeline' for node in nodes.values())):
        return ast.parse("\n".join(lines + ["    return None"])).body[0]
    lines.extend(["    from engine.content.graph import get_context, lerp, unobserved, debug_enabled", "    import math",
                  f"    ctx = get_context(scene, game, dt, owner, canvas, payload, {name!r}, {graph.get('variables', {})!r}, {graph.get('globals', [])!r})"])
    lines.append("    _debug = debug_enabled(game,owner)")
    lines.append("    _observe = ctx.observe if _debug else unobserved")
    if event == "update": lines.append("    if not ctx.nested_call: ctx.advance(dt)")
    registrations=[]
    for node in nodes.values():
        if node['op']!='timeline':continue
        callbacks={}
        for index,inner in enumerate(node.get('graph',{}).get('nodes',[])):
            if inner['op'] not in ('timeline.event','timeline.update'):continue
            key=inner['id'] if inner['op']=='timeline.event' else 'update'
            nested_name='_timeline_'+str(len(lines))+'_'+str(index)
            nested=compile_function(node['graph'],nested_name,'marker:'+inner['id'] if inner['op']=='timeline.event' else 'timeline_update')
            lines.extend('    '+line for line in ast.unparse(nested).splitlines())
            callbacks[key]=nested_name
        if 'update' not in callbacks:
            nested_name='_timeline_update_'+str(len(lines))
            nested=compile_function(node.get('graph',{}),nested_name,'timeline_update')
            lines.extend('    '+line for line in ast.unparse(nested).splitlines())
            callbacks['update']=nested_name
        nested_name='_timeline_monitor_'+str(len(lines))
        nested=compile_function(node.get('graph',{}),nested_name,'timeline_monitor')
        lines.extend('    '+line for line in ast.unparse(nested).splitlines());callbacks['monitor']=nested_name
        definition={key:value for key,value in node.items() if key not in ('editor',)}
        registrations.append((len(lines),node))
        lines.append(f"    ctx.register_timeline({node['id']!r}, {definition!r}, {{"+', '.join(repr(key)+': '+value for key,value in callbacks.items())+'})')
    for function_name, definition in graph.get("functions", {}).items():
        nested = compile_function(definition.get("graph", definition), "_custom_" + function_name, "function")
        setup = 3 if nested.body and isinstance(nested.body[0], ast.ImportFrom) else 0
        nested.body = nested.body[setup:] or [ast.Pass()]
        nested.args = ast.arguments(posonlyargs=[], args=[], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[])
        lines.extend("    " + line for line in ast.unparse(nested).splitlines())
        lines.append(f"    ctx.functions[{function_name!r}] = _custom_{function_name}")
    active = set()

    def inp(node, key, default=None):
        ref = incoming.get((node["id"], key))
        return expression(*ref) if ref else repr(node.get("inputs", {}).get(key,NODES.get(node["op"],{}).get("defaults",{}).get(key,default)))

    def expression(identifier, port="value"):
        node = nodes[identifier]; op = node["op"]
        if op == "time.previous": return f"ctx.previous.get({identifier!r}, {inp(node, 'default')})"
        if identifier in active: raise ValueError("Data cycle; use Previous Tick to break feedback")
        active.add(identifier)
        try:
            if op == "entity.instance":
                ref = f"ctx.ref({node.get('entity', identifier)!r})"
                result = ref if port == "entity" else f"ctx.get_property({ref}, {port!r})"
            elif op=='context.game':result='game'
            elif op=='context.scene':result='scene'
            elif op=='entity.player':result='game.player'
            elif op=='physics.surface':
                width=inp(node,'width',0);maximum=inp(node,'maximum_y',None)
                result=(f"game.surface({inp(node,'x',0)})" if width=='0' else
                        f"ctx.operation({identifier!r},'physics.surface',{{'x':{inp(node,'x',0)},'width':{width},'maximum_y':{maximum}}})")
            elif op=='math.clamp':result=f"max({inp(node,'min',0)}, min({inp(node,'max',1)}, {inp(node,'value',0)}))"
            elif op in ('math.vector_x','math.vector_y'):result=f"({inp(node,'vector',[0,0])})[{0 if op.endswith('_x') else 1}]"
            elif op=='collection.length':result=f"len({inp(node,'collection')})"
            elif op=='logic.valid':result=f"({inp(node,'value')} is not None)"
            elif op=='logic.is_null':result=f"({inp(node,'value')} is None)"
            elif op=='logic.contains':result=f"({inp(node,'b')} in {inp(node,'a',[])})"
            elif op=='era.current':result="getattr(owner,'world',scene).timeline"
            elif op=='signal.any':result=f"any(ctx.scene.puzzles.signal(_signal_name) for _signal_name in {inp(node,'names',[])})"
            elif op=='dictionary.get':result=f"({inp(node,'dictionary',{})}).get({inp(node,'key')}, {inp(node,'default')})"
            elif op=='physics.query':result=f"ctx.query_physics({inp(node,'around')}, {inp(node,'definition','')}, {inp(node,'margin',1)})"
            elif op=='physics.supports':result=f"ctx.supports({inp(node,'support')}, {inp(node,'item')}, {inp(node,'inset',.5)}, {inp(node,'tolerance',.9)})"
            elif op in EXTRA_PURE:
                args='{'+', '.join(repr(key)+': '+inp(node,key) for key in ports(node))+'}'
                result=f"ctx.operation({identifier!r}, {op!r}, {args})"
                if port!='value':result=f'({result})[{port!r}]'
            elif op in EXTRA_NODES:result=f"ctx.results.get({identifier!r})"
            elif op == "entity.self": result = "owner"
            elif op == "entity.reference": result = f"ctx.ref({inp(node, 'id', '')})"
            elif op == "entity.get":
                field=node.get('inputs',{}).get('property')
                aliases={'position','velocity','artwork_aspect','open_override','signal_override','open','signal'}
                if isinstance(field,str) and not field.startswith('_') and field not in aliases and (identifier,'property') not in incoming:
                    result=f"getattr({inp(node,'entity')}, {field!r}, None)"
                else:result = f"ctx.get_property({inp(node, 'entity')}, {inp(node, 'property', '')})"
            elif op == "entity.query": result = f"ctx.query_entities({inp(node,'definition','')}, {inp(node,'subclasses',False)})"
            elif op == "physics.overlap": result = f"ctx.overlap({inp(node,'a')},{inp(node,'b')})"
            elif op.startswith("value."): result = f"({inp(node, 'x', 0)}, {inp(node, 'y', 0)})" if op == "value.vector" else inp(node, "value", 0)
            elif op == "variable.get": result = f"ctx.variables.get({inp(node, 'name', '')})"
            elif op == "variable.global_get": result = f"ctx.global_get({inp(node,'name','')})"
            elif op=='dictionary.make' and node.get('keys'):result='{'+', '.join(repr(key)+': '+inp(node,key) for key in node['keys'])+'}'
            elif op in ("array.make", "dictionary.make"): result = inp(node, "items", [] if op == "array.make" else {})
            elif op=='collection.pack':
                values=', '.join(inp(node,str(i)) for i in range(node.get('arity',0)))
                result=('('+values+(',' if node.get('arity')==1 else '')+')') if node.get('container')=='tuple' else '['+values+']'
            elif op == "array.get": result = f"({inp(node, 'array', [])})[int({inp(node, 'index', 0)})]"
            elif op == "dictionary.get": result = f"({inp(node, 'dictionary', {})}).get({inp(node, 'key', '')}, {inp(node, 'default')})"
            elif op == "function.parameter": result = f"ctx.payload.get({inp(node, 'name', '')})"
            elif op in ("entity.spawn", "entity.set", "function.call"): result = f"ctx.results.get({identifier!r})"
            elif op == "control.for": result = f"ctx.results.get({identifier!r}, 0)"
            elif op=='control.for_each':result=f"ctx.results.get({identifier!r}, {{}}).get({port!r})"
            elif op in ('control.toggle','control.gate'):result=f"ctx.control_state.get({identifier!r}, False)"
            elif op=='timeline':result=f"ctx.timeline_value({identifier!r}, {port!r})"
            elif op=='timeline.interpolate':result=f"ctx.interpolate({node!r})"
            elif op=='timeline.update':result='dt'
            elif op == "event.update": result = "dt"
            elif op.startswith("event."): result = f"ctx.payload.get({port!r})"
            elif op == "physics.raycast": result = f"ctx.raycast({inp(node, 'origin', [0,0])}, {inp(node, 'direction', [1,0])}, {inp(node, 'length', 10)})"
            elif op == "math.lerp": result = f"lerp({inp(node, 'a',0)}, {inp(node,'b',1)}, {inp(node,'factor',.5)})"
            elif op.startswith("math.vector_"): result = f"ctx.vector({op[12:]!r}, {inp(node,'a',[0,0])}, {inp(node,'b',[0,0])}, {inp(node,'vector',[0,0])}, {inp(node,'scale',1)})"
            elif op in ("math.sin", "math.cos", "math.tan", "math.sqrt", "math.exp", "math.floor", "math.ceil"): result = f"math.{op.split('.')[1]}({inp(node,'value',0)})"
            elif op == "math.abs": result = f"abs({inp(node,'value',0)})"
            elif op in ("math.min", "math.max"): result = f"{op.split('.')[1]}({inp(node,'a',0)}, {inp(node,'b',0)})"
            elif op == "logic.select": result = f"({inp(node,'true')} if {inp(node,'condition',False)} else {inp(node,'false')})"
            elif op.startswith(("math.", "logic.")):
                operators = {"add":"+", "subtract":"-", "multiply":"*", "divide":"/", "modulo":"%", "power":"**",
                             "greater":">", "less":"<", "equal":"==", "greater_equal":">=", "less_equal":"<=", "and":"and", "or":"or"}
                result = f"(not {inp(node,'value',False)})" if op == "logic.not" else f"({inp(node,'a',0)} {operators[op.split('.')[1]]} {inp(node,'b',0)})"
            elif op in ("time.timer", "time.cooldown"): result = f"ctx.timer({identifier!r}, {inp(node, 'seconds',1)}, {op == 'time.cooldown'!r})"
            elif op == "animation.state": result = "ctx.animation"
            elif op == "animation.frame": result = f"ctx.frame({inp(node,'fps',12)}, {inp(node,'frames',1)}, {inp(node,'loop',True)})"
            elif op == "draw.gradient": result = "{'stops': " + inp(node,'stops',[]) + ", 'axis': " + inp(node,'axis',[0,0,1,1]) + "}"
            else: raise ValueError("Not a value node: " + op)
        finally: active.remove(identifier)
        return f"_observe({identifier!r}, {port!r}, {result})"

    def targets(identifier, socket="exec"):
        return [link["to"] for link in links if link["from"] == [identifier, socket]]

    # A shared continuation belongs after an If, not in both branches. Repeated
    # expansion used to turn the cat's 200-node update into 27,000 Python lines
    # and a C translation unit large enough to exhaust the native compiler.
    postdom_cache={}
    def postdominators(identifier,visiting=frozenset()):
        if identifier in postdom_cache:return postdom_cache[identifier]
        if identifier in visiting:return {None}
        current=nodes[identifier];op=current['op']
        if op in ('time.delay','timeline','event.condition','function.return','control.break','control.continue'):
            following=[]
        elif op=='control.if':
            following=[targets(identifier,'then'),targets(identifier,'else')]
        elif op=='control.switch':
            following=[targets(identifier,case) for case in (*current.get('cases',[]),'default')]
        elif op in ('control.gate','control.do_once'):
            following=[targets(identifier),[]]
        else:following=[targets(identifier)]
        paths=[]
        for children in following:
            if not children:paths.append({None})
            elif len(children)==1:paths.append(postdominators(children[0][0],visiting|{identifier}))
            else:paths.append({None})  # Preserve explicit fan-out execution counts.
        result={identifier}|(set.intersection(*paths) if paths else {None})
        postdom_cache[identifier]=result
        return result

    def common_join(identifier):
        branches=[targets(identifier,'then'),targets(identifier,'else')]
        if any(len(branch)!=1 for branch in branches):return None
        first,second=[branch[0][0] for branch in branches]
        shared=(postdominators(first)&postdominators(second))-{None}
        # The closest common postdominator contains all the later ones.
        candidates=sorted(shared,key=lambda key:len(postdominators(key)),reverse=True)
        for key in candidates:
            incoming=[link for link in links if link['to'][0]==key and ports(nodes[link['from'][0]],True).get(link['from'][1])=='execution']
            if incoming and all(link['to'][1]=='exec' for link in incoming):return key
        return None

    def flow(identifier, indent=1, chain=(), input_socket='exec',stop_at=None):
        if identifier==stop_at:return
        if identifier in chain: raise ValueError("Execution cycle; use a While node")
        chain = chain + (identifier,)
        node = nodes[identifier]; op = node["op"]; pad = "    " * indent
        lines.append(pad + "ctx.guard()")
        lines.append(pad+f"if _debug: ctx.trace_node({identifier!r}, {op!r}, {bool(node.get('breakpoint',False))!r})")
        if not op.startswith(('draw.','control.','event.','local.')) and op not in ('random.sample','animation.pose','function.call','function.return','timeline.event','timeline.update'):
            lines.append(pad+'ctx.writable()')
        def emit(text): lines.append(pad + text)
        def branch(socket, level=indent,halt=None):
            children = targets(identifier, socket)
            before=len(lines)
            for child,socket in children:flow(child,level,chain,socket,None if halt is False else stop_at if halt is None else halt)
            if len(lines)==before:lines.append("    "*level+"pass")
        if op in EXTRA_NODES:
            options='{'+', '.join(repr(key)+': '+inp(node,key) for key in ports(node) if key!='exec')+'}'
            emit(f"ctx.results[{identifier!r}] = ctx.operation({identifier!r}, {op!r}, {options})")
        elif op=='event.condition':emit(f"ctx.reset_condition({identifier!r})");return
        elif op=='timeline':
            emit(f"ctx.timeline_command({identifier!r}, {input_socket!r}, {inp(node,'time',0)}, {inp(node,'playback_speed',1)}, {inp(node,'reverse',False)}, {inp(node,'loop',False)})")
            return
        elif op in ('timeline.event','timeline.update'):pass
        elif op.startswith("event.") and op != "event.emit": pass
        elif op == "control.if":
            join=common_join(identifier)
            emit(f"if {inp(node,'condition',False)}:");branch("then",indent+1,join)
            emit("else:");branch("else",indent+1,join)
            if join is not None:flow(join,indent,chain,'exec',stop_at)
            return
        elif op=='control.switch':
            emit(f"ctx.results[{identifier!r}] = {inp(node,'value','')}")
            for index,case in enumerate(node.get('cases',[])):
                emit(('if' if index==0 else 'elif')+f" ctx.results[{identifier!r}] == {case!r}:")
                branch(case,indent+1)
            if node.get('cases'):
                emit('else:');branch('default',indent+1)
            else:branch('default')
            return
        elif op == "control.for":
            emit(f"for _index in range(max(0, int({inp(node,'count',0)}))):")
            lines.append(pad + "    ctx.guard()")
            lines.append(pad + f"    ctx.results[{identifier!r}] = _index")
            branch("body", indent+1,False)
        elif op=='control.for_each':
            emit(f"for _index, _item in enumerate({inp(node,'collection',[])}):")
            lines.append(pad+'    ctx.guard()')
            lines.append(pad+f"    ctx.results[{identifier!r}] = {{'index':_index, 'item':_item}}")
            branch('body',indent+1,False)
        elif op in ('control.break','control.continue'):
            if not any(nodes[key]['op'] in ('control.for','control.for_each','control.while') for key in chain[:-1]):raise ValueError('Break and Continue require an enclosing loop')
            emit('break' if op=='control.break' else 'continue');return
        elif op=='control.do_once':
            emit('ctx.writable()')
            if input_socket=='reset':emit(f"ctx.control_state[{identifier!r}]=False");return
            emit(f"if not ctx.control_state.get({identifier!r},False):")
            lines.append(pad+f"    ctx.control_state[{identifier!r}]=True")
            branch('exec',indent+1);return
        elif op=='control.gate':
            emit('ctx.writable()')
            if input_socket!='exec':
                emit(f"ctx.control_state[{identifier!r}] = "+('True' if input_socket=='open' else 'False' if input_socket=='close' else f"not ctx.control_state.get({identifier!r},False)"));return
            emit(f"if ctx.control_state.get({identifier!r},False):");branch('exec',indent+1);return
        elif op=='control.toggle':emit('ctx.writable()');emit(f"ctx.control_state[{identifier!r}] = not ctx.control_state.get({identifier!r},False)")
        elif op == "control.while":
            emit(f"while {inp(node,'condition',False)}:")
            lines.append(pad + "    ctx.guard()")
            branch("body", indent+1,False)
        elif op == "time.delay":
            callback = "_after_" + str(len(lines))
            emit(f"def {callback}():"); branch("exec", indent+1)
            emit(f"ctx.delay({inp(node,'seconds',0)}, {callback})")
            return
        elif op == "variable.set": emit(f"ctx.set_variable({inp(node,'name','')}, {inp(node,'value')})")
        elif op == "variable.global_set": emit(f"ctx.global_set({inp(node,'name','')}, {inp(node,'value')})")
        elif op == "entity.set": emit(f"ctx.results[{identifier!r}] = ctx.set_property({inp(node,'entity')}, {inp(node,'property','')}, {inp(node,'value')})")
        elif op == "entity.destroy": emit(f"ctx.set_property({inp(node,'entity')}, 'dead', True)")
        elif op == "entity.spawn": emit(f"ctx.results[{identifier!r}] = ctx.spawn({inp(node,'definition','')}, {inp(node,'position',[0,0])}, {inp(node,'properties',{})})")
        elif op.startswith("physics."): emit(f"ctx.physics({op.split('.')[1]!r}, {inp(node,'entity')}, {inp(node, 'value' if 'value' in ports(node) else 'delta' if op == 'physics.move' else 'strength', 40 if op=='physics.gravity' else [0,0])})")
        elif op.startswith("draw."):
            if op == 'draw.local':
                emit(f"with ctx.local_canvas({inp(node,'position',[0,0])}, {inp(node,'scale',[1,1])}):")
                branch('body',indent+1,False)
            elif op == "draw.transform":
                emit(f"with ctx.transform({inp(node,'position',[0,0])}, {inp(node,'scale',[1,1])}, {inp(node,'rotation',0)}):")
                branch("body", indent+1,False)
            else:
                options = "{" + ", ".join(repr(key) + ": " + inp(node,key) for key in ports(node) if key != "exec") + "}"
                emit(f"ctx.draw({op.split('.')[1]!r}, {options})")
        elif op == "array.append": emit(f"({inp(node,'array',[])}).append({inp(node,'value')})")
        elif op == "dictionary.set": emit(f"({inp(node,'dictionary',{})})[{inp(node,'key','')}] = {inp(node,'value')}")
        elif op == "audio.play": emit(f"ctx.audio_play({inp(node,'name','')}, {inp(node,'volume',1)}, {inp(node,'pitch',1)}, {inp(node,'loops',0)})")
        elif op == "audio.stop": emit("ctx.audio.stop()")
        elif op == "animation.play": emit(f"ctx.play_animation({inp(node,'name','')}, {inp(node,'duration',0)})")
        elif op == "event.emit": emit(f"ctx.emit({inp(node,'name','')}, {inp(node,'payload',{})})")
        elif op == "function.call":
            arguments=('{'+', '.join(repr(key)+': '+inp(node,argument_socket(key)) for key in node['parameters'])+'}') if node.get('parameters') else inp(node,'arguments',{})
            emit(f"ctx.results[{identifier!r}] = ctx.call({inp(node,'name','')}, {arguments}, {inp(node,'receiver')})")
        elif op == "function.return": emit("return " + inp(node,"value")); return
        elif op not in ("control.sequence", "control.else"): raise ValueError("Not an execution node: " + op)
        for child,socket in targets(identifier):flow(child,indent,chain,socket,stop_at)

    for node in roots: flow(node["id"])
    if updating:
        for node in nodes.values():
            if node['op']!='event.condition' or event=='timeline_update':continue
            lines.append(f"    _condition_outputs = ctx.condition({node['id']!r}, {inp(node,'condition',False)}, {inp(node,'enabled',True)}, {inp(node,'initial','fire')})")
            for socket in ports(node,True):
                children=targets(node['id'],socket)
                if not children:continue
                lines.append(f"    if {socket!r} in _condition_outputs:")
                for child,input_socket in children:flow(child,2,(),input_socket)
        for node in nodes.values():
            if node['op']!='timeline' or event=='timeline_monitor':continue
            lines.append(f"    _timeline_outputs = ctx.advance_timeline({node['id']!r}, dt, {inp(node,'playback_speed',1)}, {inp(node,'reverse',False)}, {inp(node,'loop',False)})")
            for socket in ('started','stopped','finished','paused','resumed','looped','update'):
                children=targets(node['id'],socket)
                if not children:continue
                lines.append(f"    for _timeline_event in _timeline_outputs:")
                lines.append(f"        if _timeline_event == {socket!r}:")
                for child,input_socket in children:flow(child,3,(),input_socket)
    for link in implicit:
        target = nodes[link["to"][0]]
        lines.append(f"    ctx.set_property(ctx.ref({target.get('entity',target['id'])!r}), {link['to'][1]!r}, {expression(*link['from'])})")
    previous={node["id"]:inp(node,'value') for node in nodes.values() if node["op"]=="time.previous"} if updating else {}
    if previous:lines.append("    ctx.previous.update({"+", ".join(repr(key)+": "+value for key,value in previous.items())+"})")
    outputs=[node for node in nodes.values() if node['op']=='function.output']
    if len(outputs)>1:raise ValueError('A graph can have only one function output')
    if outputs:lines.append('    return '+inp(outputs[0],'value'))
    for index,node in registrations:
        lines[index]=lines[index][:-1]+', duration_override='+inp(node,'duration_override')+', marker_times='+inp(node,'marker_times',{})+')'
    function=ast.parse("\n".join(lines) + "\n").body[0]
    # One shared budget and Draw restriction spans nested calls and custom events.
    function.body[3:]=[ast.With(items=[ast.withitem(context_expr=ast.Call(func=ast.Attribute(value=ast.Name(id='ctx',ctx=ast.Load()),attr='execution',ctx=ast.Load()),args=[ast.Constant(value=event)],keywords=[]),optional_vars=None)],body=function.body[3:] or [ast.Pass()],type_comment=None)]
    if graph.get('pure'):
        from compiler.pure_graphs import fast_body
        fast=fast_body(function,graph)
        debug=ast.parse("debug_enabled(game,owner)",mode='eval').body
        function.body=[ast.ImportFrom(module="engine.content.graph",names=[ast.alias(name="debug_enabled")],level=0),ast.If(test=debug,body=function.body,orelse=fast)]
    return ast.fix_missing_locations(function)


def unobserved(identifier,port,value):return value


def debug_enabled(game,owner):
    if not getattr(game,'_timecat_debug_enabled',False):return False
    scope=getattr(game,'_timecat_debug_owner_ids',None)
    return scope is None or owner is None or id(owner) in scope


def lerp(a, b, factor):
    if isinstance(a, (tuple, list)): return type(a)(lerp(x,y,factor) for x,y in zip(a,b))
    return a + (b-a) * factor


def evaluate_pure(receiver,name,arguments,game=None):
    """Evaluate a validated read-only group without exposing arbitrary callbacks."""
    if name not in getattr(receiver,'_graph_pure_methods',()):
        raise ValueError('Choose a pure authored function')
    game=game if game is not None else getattr(receiver,'game',None)
    scene=getattr(receiver,'scene',getattr(game,'dungeon',None))
    values={**getattr(receiver,'_graph_defaults',{}).get(name,{}),**arguments}
    return getattr(receiver,'_graph_'+name)(scene,game,0,owner=receiver,payload=values)


class Context:
    def __init__(self, scene, game, owner, defaults):
        self.scene, self.game, self.owner = scene, game, owner
        self.variables = getattr(owner, "state", None) if owner is not None else None
        if self.variables is not None and not isinstance(self.variables,dict):self.variables=getattr(owner,"_node_variables",None)
        if self.variables is None: self.variables = copy.deepcopy(defaults)
        else:
            for key,value in defaults.items():self.variables.setdefault(key,copy.deepcopy(value))
        if owner is not None:owner._node_variables=self.variables
        self.previous, self.results, self.timers, self.cooldowns = {}, {}, [], {}
        self.timer_values = {}
        self.conditions = {}
        self.timelines = {}
        self.timeline_callbacks = {}
        self.timeline_pending = {}
        self.timeline_stack = []
        self.value_cache,self.randoms,self.changed_values={},{},{}
        self.control_state={}
        self.debug_values={};self.debug_execution=[];self.debug_error=None
        self.clock = 0
        self.animation = ""
        self.functions = {}
        self.nested_call = False
        self.payload = {}
        from engine.scene_audio import SceneAudio
        self.audio = SceneAudio(game)

    def guard(self):
        scope=_EXECUTION.get()
        if scope is not None:
            scope['steps']+=1
            if scope['steps']>scope.get('limit',100000):raise RuntimeError('Node execution budget exceeded')
        else:
            self.steps += 1
            if self.steps > 100000: raise RuntimeError("Node execution budget exceeded")

    @contextmanager
    def execution(self,event):
        previous_locals=getattr(self,'locals',None)
        self.locals={}
        scope=_EXECUTION.get();token=None
        if scope is None:
            # A long simulation tick can legitimately replay many fixed steps.
            # Nested calls share this budget and cannot replenish it. Community
            # graphs use their separate interpreter and fixed instruction limit.
            ticks=max(1,min(600,math.ceil(self.dt*60))) if isinstance(self.dt,(int,float)) and math.isfinite(self.dt) else 1
            scope={'steps':0,'limit':1000000*ticks,'depth':0,'draw':False};token=_EXECUTION.set(scope)
        previous=scope['draw'];scope['depth']+=1;scope['draw']=previous or event=='draw'
        self._active_count=getattr(self,'_active_count',0)+1
        try:
            if scope['depth']>64:raise RuntimeError('Node call depth exceeded')
            yield
        finally:
            self.locals=previous_locals
            self._active_count-=1
            scope['depth']-=1;scope['draw']=previous
            if token is not None:_EXECUTION.reset(token)

    def writable(self):
        if _EXECUTION.get() and _EXECUTION.get()['draw']:raise RuntimeError('Draw graphs cannot modify gameplay state')

    def new_random(self,seed):
        import random
        generator=random.Random(seed)
        _EXECUTION.get().setdefault('randoms',set()).add(generator)
        return generator

    def sample_random(self,generator,distribution,minimum,maximum,choices):
        if generator not in _EXECUTION.get().get('randoms',set()):raise ValueError('Use a random generator created during this graph invocation')
        if distribution=='uniform':return generator.uniform(minimum,maximum)
        if distribution=='integer':return generator.randint(int(minimum),int(maximum))
        if distribution=='range':return generator.randrange(int(minimum),int(maximum))
        if distribution=='choice':return generator.choice(choices)
        raise ValueError('Unknown random distribution: '+str(distribution))

    def observe(self,key,port,value):
        if getattr(self.game,'_timecat_debug_enabled',False):
            if len(self.debug_values)>4096:self.debug_values.clear()
            self.debug_values[(key,port)]=(self.clock,value if isinstance(value,(str,int,float,bool,type(None))) else repr(value)[:180])
        return value

    def trace_node(self,key,op,breakpoint=False):
        if not getattr(self.game,'_timecat_debug_enabled',False):return
        self.debug_execution.append((self.clock,key,op));self.debug_execution=self.debug_execution[-256:]
        if breakpoint:raise GraphBreakpoint('Breakpoint at '+key+' ('+op+')')

    def operation(self,key,op,arguments):
        from engine.content.operations import execute
        self.guard();return execute(self,key,op,arguments)

    def condition(self,key,value,enabled=True,initial='fire'):
        self.writable()
        if initial not in ('fire','observe'):raise ValueError('Condition initialization must be fire or observe')
        state=self.conditions.setdefault(key,{'previous':None,'first':False,'active':False,'tick':None,'outputs':[]})
        if state['tick']==self.clock:return state['outputs']
        state['tick']=self.clock
        if not enabled:state['active']=False;state['outputs']=[];return []
        value=bool(value);outputs=['while_true' if value else 'while_false']
        before=state['previous'] if state['active'] else (False if initial=='fire' else value)
        if value!=before:outputs.extend(['changed','became_true' if value else 'became_false'])
        if value and not state['first']:
            if state['active'] or initial=='fire':outputs.append('first_true')
            state['first']=True
        state.update(previous=value,active=True,outputs=outputs)
        return outputs

    def reset_condition(self,key):
        self.writable();state=self.conditions.get(key)
        if state is not None:state['first']=False;state['tick']=None

    def register_timeline(self,key,definition,callbacks,duration_override=None,marker_times=None):
        from engine.content.timeline import Playback,validate_timeline
        fresh=key not in self.timelines
        preview=getattr(self.game,'_timecat_preview_seeking',False)
        if fresh or preview:
            if duration_override is not None or marker_times:
                definition=copy.deepcopy(definition)
                if duration_override is not None:definition['duration']=duration_override
                for marker in definition.get('graph',{}).get('nodes',[]):
                    if marker['op']=='timeline.event' and marker['id'] in (marker_times or {}):marker['time']=marker_times[marker['id']]
                validate_timeline(definition)
            if fresh:
                self.timelines[key]=Playback(definition)
                if definition.get('autostart',False):self.timeline_pending.setdefault(key,[]).extend(self.timelines[key].command('start'))
            elif self.timelines[key].definition!=definition:
                validate_timeline(definition)
                self.timelines[key].definition=definition
                self.timelines[key].time=min(self.timelines[key].time,self.timelines[key].duration)
        self.timeline_callbacks[key]=callbacks

    def ensure_timeline(self,key):
        if key not in self.timelines:
            initializer=getattr(self.owner,'_graph_timeline_initializers',{}).get(key)
            if initializer is None:raise ValueError('Unknown timeline: '+str(key))
            initializer(self.scene,self.game,0,owner=self.owner,canvas=self.canvas,payload=self.payload)
        return self.timelines[key]

    def timeline_command(self,key,command,time=0,speed=1,reverse=False,loop=False):
        self.writable();playback=self.timelines[key]
        playback.speed=speed;playback.reverse=reverse;playback.loop=loop
        self.timeline_pending.setdefault(key,[]).extend(playback.command(command,time))

    def timeline_value(self,key,port):
        state=self.timelines[key]
        return {'playing':state.playing and not state.paused,'current_time':state.time,'duration':state.duration,'progress':state.time/state.duration}[port]

    def interpolate(self,track):
        from engine.content.timeline import sample
        return sample(track,self.timelines[self.timeline_stack[-1]].time if self.timeline_stack else 0)

    def advance_timeline(self,key,dt,speed,reverse,loop):
        self.writable();state=self.timelines[key]
        state.speed=speed;state.reverse=reverse;state.loop=loop
        outputs=self.timeline_pending.pop(key,[])
        def dispatch(event):
            callback=self.timeline_callbacks.get(key,{}).get(event)
            if callback:
                self.timeline_stack.append(key)
                try:callback(self.scene,self.game,dt,self.owner,self.canvas,self.payload)
                finally:self.timeline_stack.pop()
        if state.playing:dispatch('monitor')
        outputs.extend(state.advance(dt,self.guard,dispatch))
        if state.playing and not state.paused or 'finished' in outputs:
            dispatch('update');outputs.append('update')
        return outputs

    def advance(self, dt):
        if not math.isfinite(dt) or dt<0:raise ValueError('Graph dt must be finite and nonnegative')
        self.clock += dt
        due = [item for item in self.timers if item[0] <= self.clock]
        self.timers = [item for item in self.timers if item[0] > self.clock]
        for _, callback in due: callback()

    def delay(self, seconds, callback):
        self.writable()
        if not math.isfinite(seconds):raise ValueError('Delay must be finite')
        if len(self.timers)>=4096:raise RuntimeError('Timer limit exceeded')
        self.timers.append((self.clock + max(0,seconds), callback))
    def timer(self, key, seconds, cooldown=False):
        if key in self.timer_values and self.timer_values[key][0] == self.clock: return self.timer_values[key][1]
        deadline = self.cooldowns.setdefault(key, self.clock + seconds)
        ready = self.clock >= deadline
        if ready and cooldown: self.cooldowns[key] = self.clock + seconds
        self.timer_values[key] = (self.clock, ready)
        return ready
    def ref(self, identifier):
        if identifier == "player": return self.game.player
        if identifier == "self": return self.owner
        return self.scene.puzzles.level_objects.get(identifier)
    def query_physics(self, anchor, definition, margin=1):
        from engine.entities import Entity
        import engine.entities as entities
        kind=getattr(entities,definition,None)
        if anchor is None or not isinstance(kind,type) or not issubclass(kind,Entity):return []
        margin=max(0,min(1000,margin))
        world=getattr(self.scene,'puzzles',None)
        if definition=='Box' and hasattr(self.game,'solids'):
            solids=self.game.solids
            cache=getattr(self.game,'_box_query_cache',None)
            if cache is None or cache[0] is not solids or cache[1]!=len(solids):
                cache=(solids,len(solids),tuple(item for item in solids if isinstance(item,kind)))
                self.game._box_query_cache=cache
            candidates=cache[2]
        elif hasattr(self.game,'solids'):
            from engine.collisions import nearby_solids
            candidates=nearby_solids(self.game,anchor.x-margin,anchor.width+margin*2)
        else:candidates=getattr(world,'boxes',self.game.entities)
        return [item for item in candidates if isinstance(item,kind) and not item.dead
                and item.x+item.width>anchor.x-margin and item.x<anchor.x+anchor.width+margin
                and item.y+item.height>anchor.y-margin and item.y<anchor.y+anchor.height+margin]

    def query_entities(self,definition,subclasses=False):
        if not subclasses:return [item for item in self.game.entities if type(item).__name__==definition]
        import engine.entities as entities
        kind=getattr(entities,definition,None)
        if not isinstance(kind,type) or not issubclass(kind,entities.Entity):raise ValueError('Unknown entity definition')
        return [item for item in self.game.entities if isinstance(item,kind)]
    def get_property(self, entity, name):
        if entity is None: return None
        if name == "position": return (entity.x, entity.y)
        if name == "artwork_aspect":return getattr(entity,"_asset_entry",{}).get("aspect",1)
        if name == "open_override":return getattr(entity,"_graph_open",None)
        if name == 'signal_override':return getattr(entity,'_graph_signal',None)
        if name == "velocity": return (entity.velocity_x, entity.velocity_y)
        if name == "open": return getattr(entity,"_graph_open",getattr(entity,"powered",False))
        if name == "signal":
            value=getattr(entity,'signal',None)
            return getattr(entity,"_graph_signal",value if isinstance(value,bool) else getattr(entity,"powered",False))
        if name.startswith("_"): raise ValueError("Private engine properties are not exposed")
        return getattr(entity, name, None)
    def overlap(self,a,b):
        from engine.helpers import overlaps
        return bool(a is not None and b is not None and overlaps(a,b))
    @staticmethod
    def supports(support,item,inset=.5,tolerance=.9):
        return bool(support is not None and item is not None and item.x+item.width>support.x+inset and item.x<support.x+support.width-inset and abs(item.y-support.y)<tolerance)
    def play_animation(self,name,duration):
        self.writable()
        self.animation=name
        if self.owner is not None:self.owner.animation_state=name
        if duration>0:self.delay(duration,lambda:self.play_animation("",0))
    def frame(self,fps,frames,loop):
        frames=max(1,int(frames));value=max(0,int(self.clock*fps))
        return value%frames if loop else min(frames-1,value)
    def vector(self,op,a,b,vector,scale):
        if op=="add":return tuple(x+y for x,y in zip(a,b))
        if op=="subtract":return tuple(x-y for x,y in zip(a,b))
        if op=="dot":return sum(x*y for x,y in zip(a,b))
        if op=="scale":return tuple(x*scale for x in vector)
        length=math.hypot(*vector)
        return length if op=="length" else tuple(x/length if length else 0 for x in vector)
    def global_get(self,name):
        if name not in self.allowed_globals:raise ValueError("Global variable is not exposed: "+name)
        return getattr(self.game,"node_globals",{}).get(name)
    def global_set(self,name,value):
        self.writable()
        if name not in self.allowed_globals:raise ValueError("Global variable is not exposed: "+name)
        if not hasattr(self.game,"node_globals"):self.game.node_globals={}
        self.game.node_globals[name]=value
    def set_property(self, entity, name, value):
        self.writable()
        if entity is None: return
        if name.startswith("_"): raise ValueError("Private engine properties are not exposed")
        if name in ("open_override","signal_override","artwork_aspect"):raise ValueError("Read-only engine property")
        if name == "signal" or (name=="powered" and entity is not self.owner and hasattr(entity,"target_pose") and hasattr(entity,"active_timelines")):
            entity._graph_signal=bool(value)
        elif name == "open": entity._graph_open = bool(value)
        elif name == "position": entity.x, entity.y = value
        elif name == "velocity": entity.velocity_x, entity.velocity_y = value
        else: setattr(entity, name, value)
        if isinstance(getattr(entity,"state",None),dict) and name in entity.state: entity.state[name] = copy.deepcopy(value)
        return self.get_property(entity,name)
    def set_variable(self, name, value):
        self.writable()
        self.variables[name] = value
        if self.owner is not None and name in getattr(self.owner,"_properties",{}): setattr(self.owner,name,value)
    def physics(self, operation, entity, value):
        self.writable()
        if entity is None:return
        if operation == "velocity": entity.velocity_x,entity.velocity_y=value
        elif operation == "force": entity.velocity_x+=value[0]*self.dt;entity.velocity_y+=value[1]*self.dt
        elif operation == "gravity": entity.velocity_y-=value*self.dt
        elif operation == "move":
            from engine.collisions import move_on_terrain
            motion=move_on_terrain(self.game,entity,*value)
            entity.grounded=motion.grounded
    def raycast(self, origin, direction, length):
        from engine.collisions import overlap_depth
        steps=max(1,min(4096,int(length*4)))
        norm=max(.0001,math.hypot(*direction))
        point=origin
        for index in range(steps+1):
            point=tuple(origin[i]+direction[i]/norm*length*index/steps for i in range(2))
            if overlap_depth(self.game,*point,.05,.05,0)>0:return {"hit":True,"position":point}
        return {"hit":False,"position":point}
    def spawn(self, definition, position, properties):
        self.writable()
        from editor.entity_catalog import create_actor
        return create_actor(self.scene.puzzles,{"type":"actor","entity_class":definition,"x":position[0],"y":position[1],"settings":properties})
    def draw(self, operation, options):
        if self.canvas is None: return
        options=dict(options);color=options.get("color",[255,255,255])
        alpha=options.get("alpha",1)
        if color is not None:
            if len(color)>3:alpha*=color[3]/255
            options["color"]=tuple(max(0,min(255,round(channel))) for channel in color[:3])
        if operation=="pixel":self.canvas.pixel(*options['position'],options['color'],alpha)
        elif operation=='screen_pixel':self.canvas.screen_pixel(*options['position'],options['color'],alpha)
        elif operation=="circle":self.canvas.circle(*options["position"],options["radius"],options["color"],alpha)
        elif operation=="ellipse":self.canvas.ellipse(*options['position'],*options['radius'],options['color'],alpha,fill=options.get('fill',True),stroke_width=options.get('stroke_width',1))
        elif operation=="polygon":self.canvas.polygon(options["points"],options["color"],alpha)
        elif operation=="path":self.canvas.path(options["commands"],options["color"],alpha,**({"gradient":options["gradient"]} if options.get("gradient") else {}))
        elif operation=="rectangle":self.canvas.rectangle(*options["position"],*options["size"],options["color"],alpha)
        elif operation=="line":self.canvas.line(*options["start"],*options["end"],options["color"],alpha)
        elif operation=="sprite":
            from engine.content.drawing import sprite
            sprite(self.canvas,options["name"],int(options["frame"]),options["position"],options["size"],alpha,self.game)
    @contextmanager
    def local_canvas(self,position,scale):
        old=self.canvas
        self.canvas=old.local(*position,*scale)
        try:yield
        finally:self.canvas=old
    @contextmanager
    def transform(self, position, scale, rotation):
        from engine.render import ScaledCanvas,RotatedCanvas
        old=self.canvas
        rotated=RotatedCanvas(old,*position,rotation)
        self.canvas=rotated if tuple(scale)==(1,1) else ScaledCanvas(rotated,*position,*scale)
        try:yield
        finally:self.canvas=old
    def audio_play(self,name,volume,pitch,loops=0):
        self.writable()
        if not getattr(self.game,'_timecat_preview_seeking',False):self.audio.play(name,volume=volume,pitch=pitch,loops=int(loops))
    def call(self,name,arguments,receiver=None):
        old=self.payload
        self.payload=arguments
        try:
            if '.' in name and receiver is None:
                import importlib
                from engine.content.modules import LIBRARIES
                module,member=name.rsplit('.',1)
                level_module=module.startswith('levels.level') and module.rsplit('.',1)[1][5:].isdigit()
                if module not in LIBRARIES and not level_module:raise ValueError('Unknown authored function library: '+module)
                library=importlib.import_module(module)
                callback=getattr(library,'__timecat_graph_functions__',{}).get(member)
                if callback is None:raise ValueError('Unknown authored library function: '+name)
                values={**getattr(library,'__timecat_graph_defaults__',{}).get(member,{}),**arguments}
                return callback(self.scene,self.game,0,owner=library._timecat_function_scope,canvas=self.canvas,payload=values)
            target=self.owner if receiver is None else receiver
            if target is self.owner and name in self.functions:return self.functions[name]()
            native=getattr(target,'_graph_native_callbacks',{}).get(name)
            if native is not None:return native(target,**{'canvas':self.canvas,'game':self.game,**arguments})
            callback=getattr(target,'_graph_'+name,None)
            if callback is None:raise ValueError('Unknown entity function: '+name)
            values={**getattr(target,'_graph_defaults',{}).get(name,{}),**arguments}
            return callback(self.scene,self.game,0,owner=target,canvas=self.canvas,payload=values)
        finally:self.payload=old
    def emit(self,name,payload):
        self.writable();emit_event(self.scene,self.game,name,self.dt,payload)


def get_context(scene, game, dt, owner, canvas, payload, key, defaults, permitted=None):
    host=owner if owner is not None else scene
    if not hasattr(host,"_timecat_contexts"):host._timecat_contexts={}
    key = "entity" if owner is not None else getattr(scene,'active_data',{}).get('id',key)
    if key not in host._timecat_contexts: host._timecat_contexts[key] = Context(scene,game,owner,defaults)
    ctx=host._timecat_contexts[key]
    if getattr(ctx,'_active_count',0):
        # A property or helper may run inside another graph on the same entity.
        # Keep persistent state shared, but protect the caller's canvas, payload
        # and intermediate outputs from the nested invocation.
        ctx=copy.copy(ctx);ctx._active_count=0;ctx.results={};ctx.functions=dict(ctx.functions);ctx.nested_call=True
    ctx.scene,ctx.game=scene,game
    ctx.audio.game=game
    ctx.dt,ctx.canvas,ctx.payload,ctx.steps=dt,canvas,payload or {},0
    ctx.allowed_globals=set(permitted or [])
    return ctx


def emit_event(scene,game,event,dt=0,payload=None):
    handler=scene.handlers.get(scene.active_data["id"])
    callback=getattr(handler,"timecat_graph_"+event,None)
    if callback:callback(scene,game,dt,payload=payload)
    # Intrinsic entity Update runs once through Game.update, never via broadcast.
    if event=="update":return
    for entity in game.entities:
        # Level activation is not a second spawn for every existing entity.
        # Replaying intrinsic initialization overwrites authored instance values
        # (for example piston travel) and resets distant rooms on each crossing.
        if event=='initialize' and getattr(entity,'_node_initialized',False):continue
        callback=getattr(entity,"timecat_event",None)
        if callback:callback(event,game,dt,payload)


def dispatch_entity(owner,event,game,dt=0,payload=None,canvas=None):
    scene=getattr(game,"dungeon",None)
    if scene is None:
        from types import SimpleNamespace
        if not hasattr(game,"_origin_node_scene"):
            game._origin_node_scene=SimpleNamespace(active_data={"id":"origin"},handlers={},puzzles=SimpleNamespace(level_objects={}))
        scene=game._origin_node_scene
    if not getattr(owner,"_node_initialized",False):
        owner._node_initialized=True
        initialize=getattr(owner,"_graph_initialize",None)
        result=initialize(scene,game,0,owner) if initialize else None
        if event=="initialize":return result
    callback=getattr(owner,"_graph_"+event,None)
    if callback:return callback(scene,game,dt,owner,canvas,payload)
    if event=="update":
        for ctx in getattr(owner,"_timecat_contexts",{}).values():
            ctx.steps=0;ctx.dt=dt;ctx.advance(dt)


def compile_entity(data):
    name=data["id"]
    if not name.isidentifier() or keyword.iskeyword(name):raise ValueError("Invalid entity definition name")
    properties=data.get("properties",{})
    defaults={key:entry.get("default") if isinstance(entry,dict) else entry for key,entry in properties.items()}
    graphs=copy.deepcopy(data.get("graphs",{}))
    for graph in graphs.values():graph.setdefault("functions",{}).update(data.get("functions",{}))
    lines=["from engine.entities import Entity", "import copy",f"class {name}(Entity):", "    __timecat_graph_entity__ = True",
           f"    _properties = {defaults!r}",
           "    def __init__(self, world, x=0, y=0, **properties):",
           "        super().__init__(x,y,properties.get('width',5),properties.get('height',5),properties.get('layer',5))",
           "        self.world = world", "        self.state = copy.deepcopy(self._properties)",
           "        self.state.update(properties)",
           "        for key,value in self.state.items(): setattr(self,key,copy.deepcopy(value))",
           "        self.children = []",
           f"        for child in {data.get('children',[])!r}:",
           "            from editor.entity_catalog import create_actor",
           "            spec = copy.deepcopy(child)",
           "            spec.update(type='actor', x=x+spec.get('x',0), y=y+spec.get('y',0))",
           "            item=create_actor(world,spec)",
           "            item._parent_offset=(child.get('x',0),child.get('y',0))",
           "            item._follow_parent=child.get('follow',True)",
           "            item.parent=self",
           "            self.children.append(item)",
           "        self.timecat_event('initialize',world.game,0)",
           "    def update(self, game, dt):",
           "        self.timecat_event('update',game,dt)",
           "        for child in self.children:",
           "            if getattr(child,'_follow_parent',True):child.x,child.y=self.x+child._parent_offset[0],self.y+child._parent_offset[1]",
           "    def draw(self, game, canvas): self.timecat_event('draw',game,0,canvas=canvas)",
           "    def timecat_event(self,event,game,dt=0,payload=None,canvas=None):",
           "        from engine.content.graph import dispatch_entity",
           "        return dispatch_entity(self,event,game,dt,payload,canvas)"]
    for event,graph in graphs.items():
        function=compile_function(graph,"_graph_"+event,event)
        source=ast.unparse(function)
        lines.append("    @staticmethod\n"+"\n".join("    "+line for line in source.splitlines()))
    return "\n".join(lines)+"\n"
