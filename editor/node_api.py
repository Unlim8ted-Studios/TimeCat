"""Graph metadata and revision-checked JSON content editing helpers."""
import ast
import copy
import keyword
from pathlib import Path

from engine.content.files import read, write, revision, read_with_revision
from engine.content.graph import NODES, ENTITY_PORTS, validate, compile_entity
from engine.content.ir import decode, encode
from engine.content.levels import level_files, placement_graph


def locate(server,kind,identifier):
    directory=Path(server.data_path)
    if not directory.is_dir():raise ValueError("Node editing requires a .timecat level directory")
    if kind=="level":
        path=next((path for path in level_files(directory) if read(path)["level"]["id"]==identifier),None)
    elif kind=="entity":
        path=next((path for path in server.art_path.rglob("*.timecat") if not path.name.startswith("_") and read(path).get("id")==identifier),None)
    elif kind=="library":
        path=next((path for folder in (directory,server.art_path) for path in folder.glob("_*.timecat") if read(path).get("module")==identifier and read(path).get("logic")),None)
    else:raise ValueError("Unknown node content kind")
    if path is None:raise ValueError("Unknown "+kind+": "+identifier)
    return path


def catalog(server):
    result=[]
    for path in server.art_path.rglob("*.timecat"):
        if path.name.startswith("_"):continue
        data=read(path)
        if data.get('kind')!='entity':continue
        result.append({"id":data["id"],"official":data.get("official",False),
                       "base_definition":data.get("base_definition"),
                       "properties":data.get("properties",data.get("public",{}).get("properties",{})),
                       "editable":bool(data.get("logic") or data.get("graphs")),"source":path.name})
    return sorted(result,key=lambda item:item["id"].lower())


def load(server,kind,identifier):
    path=locate(server,kind,identifier);data,stamp=read_with_revision(path)
    if kind=="level":data["graph"]=placement_graph(data["level"],data.get("graph"))
    if data.get('logic',{}).get('format')=='timecat.program':
        from engine.content.organization import organize
        organize(data['logic'])
    from engine.content.ownership import sources
    from engine.content.program import templates
    return {"content":data,"revision":stamp,"source":str(path),"operations":NODES,'related_graphs':sources(data['level'],Path(server.data_path)) if kind=='level' else [],
            "entity_ports":ENTITY_PORTS,"definitions":catalog(server),"syntax_templates":syntax_templates() if data.get('logic',{}).get('format')=='timecat.syntax' else {},'program_templates':templates(),
            "libraries":[{"id":read(path)["module"],"source":str(path)} for folder in (Path(server.data_path),server.art_path) for path in folder.glob("_*.timecat") if read(path).get("module") and read(path).get("logic")]}


def syntax_templates():
    examples={"Value":"0", "Variable":"value", "Set variable":"value = 0", "Property":"self.x",
              "Set property":"self.x = 0", "Arithmetic":"0 + 1", "Compare":"0 > 1", "If / Else":"if True:\n    pass\nelse:\n    pass",
              "For":"for item in []:\n    pass", "While":"while False:\n    pass", "Function":"def custom_function(value):\n    return value",
              "Return":"return None", "Call":"callback()", "Polygon":"canvas.polygon([(0,0),(5,0),(5,5)],(255,255,255))",
              "Circle":"canvas.circle(0,0,5,(255,255,255))", "Path":"canvas.path([('M',0,0),('L',5,5)],(255,255,255))"}
    return {name:encode(ast.parse(source).body[0]) for name,source in examples.items()}


def save(server,payload):
    path=locate(server,payload["kind"],payload["id"]);current,stamp=read_with_revision(path)
    if current.get('logic',{}).get('format')=='timecat.program':
        from engine.content.organization import organize
        organize(current['logic'])
    updates=payload.get("changes",{})
    allowed={"graph","logic","editor"} if payload["kind"]=="level" else {"graphs","logic","properties","children","functions","editor","public"}
    if set(updates)-allowed:raise ValueError("Only graphs and definition properties can be edited here")
    if payload.get('revision')!=stamp:
        if not isinstance(payload.get('base'),dict):raise FileExistsError('Node content changed on disk. Reload the graph before saving.')
        from engine.content.merge import merge
        if current['kind']=='level':current['graph']=placement_graph(current['level'],current.get('graph'))
        updates={key:merge(payload['base'].get(key),current.get(key),value,key) for key,value in updates.items()}
    if current.get('logic',{}).get('format')=='timecat.program' and updates.get('logic',{}).get('format')=='timecat.syntax':raise FileExistsError('The implementation format was converted. Reload this graph before editing its implementation.')
    current.update(copy.deepcopy(updates))
    if current.get("logic"):
        decoded=decode(current["logic"])
        tree=decoded if isinstance(decoded,ast.Module) else ast.Module(body=[decoded],type_ignores=[])
        compile(ast.fix_missing_locations(tree),str(path),"exec")
    if payload["kind"]=="level":
        from compiler.generate import module_tree
        validate(current.get("graph",{}));compile(module_tree(current),str(path),"exec")
    elif payload["kind"]=="entity":
        for graph in current.get("graphs",{}).values():validate(graph)
        if current.get('blueprint'):
            from compiler.blueprints import entity_tree
            from engine.content.files import project_root
            compile(ast.fix_missing_locations(ast.Module(body=entity_tree(current,project_root(path)),type_ignores=[])),str(path),'exec')
        elif not current.get("logic"):compile(compile_entity(current),str(path),"exec")
    saved_revision=write(path,current,stamp)
    from editor.level_source import revision as repository_revision
    return {"saved":True,"revision":saved_revision,"repository_revision":repository_revision(server.data_path),"source":str(path),'content':current}


def create(server,payload):
    name=payload["name"]
    if not name.isidentifier() or keyword.iskeyword(name) or name.startswith("_"):raise ValueError("Use a public identifier for the definition name")
    directory=server.art_path;path=directory/(name.lower()+".timecat")
    if path.exists() or any(entry["id"]==name for entry in catalog(server)):raise ValueError("Definition already exists")
    if payload.get("copy_from"):
        from editor.project import clone_definition
        original=clone_definition(read(locate(server,"entity",payload["copy_from"])),name)
        write(path,original)
        index_path=directory/"_index.timecat";index=read(index_path);index["definitions"].append(path.name);write(index_path,index)
    else:
        from editor.project import create_entity
        create_entity(path,name)
    import engine.entities as entities
    from compiler.generate import entities_tree
    # Reuse existing class identities; only register the new definition.
    data=read(path)
    if data.get("logic"):tree=ast.fix_missing_locations(ast.Module(body=[decode(data["logic"])],type_ignores=[]));code=compile(tree,str(path),"exec")
    else:code=compile(compile_entity(data),str(path),"exec")
    exec(code,vars(entities))
    return load(server,"entity",name)
