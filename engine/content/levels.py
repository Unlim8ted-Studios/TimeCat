"""JSON levels keep geometry in the engine's existing builder vocabulary."""
import copy
from pathlib import Path
import re
from functools import lru_cache
from engine.content.files import read, write


def level_files(path):
    files=sorted((file for file in Path(path).glob("level*.timecat") if re.fullmatch(r"level\d+\.timecat",file.name)),key=lambda file:int(file.stem[5:]))
    project=Path(path).parent/'project.timecat'
    order=read(project).get('level_order',[]) if project.exists() else []
    positions={name:index for index,name in enumerate(order)}
    return sorted(files,key=lambda file:(positions.get(file.name,len(order)),int(file.stem[5:])))



def read_document(path):
    paths = level_files(path)
    levels=[]
    for file in paths:
        stat=file.stat()
        levels.append(copy.deepcopy(_cached_level(str(file),stat.st_mtime_ns,stat.st_size)))
    if not paths:
        from engine.content.native import release_manifest
        manifest = release_manifest()
        if manifest:
            import importlib
            levels = [importlib.import_module(name).timecat_level_data() for name in manifest["all_levels"]]
    levels.sort(key=lambda section: section.get("scene") == "origin")
    document={"version":1,"levels":levels}
    from engine.content.files import project_root
    project=(project_root(path) or Path(path).parent)/'content/project.timecat'
    if project.exists() and not read(project).get('official',False):document['campaign']='custom'
    return document


@lru_cache(maxsize=128)
def _cached_level(path,stamp,size):
    """Cache geometry, not runtime state or editor-owned mutable records."""
    level=apply_circuits(read(path))
    from engine.level_regions import refresh_outline
    refresh_outline(level)
    return level


def save_document(path, document):
    owners = {read(file)["level"]["id"]: file for file in level_files(path)}
    next_number = max((int(file.stem[5:]) for file in level_files(path)), default=0) + 1
    for level in document["levels"]:
        file = owners.get(level["id"])
        if file is None:
            file = Path(path) / ("level" + str(next_number) + ".timecat")
            next_number += 1
            data = {"format": "timecat", "version": 1, "kind": "level", "module": "levels." + file.stem,
                    "level": level, "graph": placement_graph(level), "editor": {}}
        else:
            data = read(file)
            if apply_circuits(data)==level:continue
            data["level"] = copy.deepcopy(level)
            data["graph"] = placement_graph(level, data.get("graph"))
        write(file, data)


def placement_graph(level, previous=None):
    previous = previous or {}
    old = {node["id"]: node for node in previous.get("nodes", [])}
    nodes = []
    from engine.content.files import ROOT
    paths=tuple((str(path),path.stat().st_mtime_ns) for path in sorted((ROOT/'content/entities').rglob("*.timecat")) if not path.name.startswith("_"))
    custom_sockets=_custom_sockets(paths)
    names = {record.get("name"): record["id"] for record in level["objects"] if record["type"] == "plate"}
    links = []
    for index, record in enumerate(level["objects"]):
        nodes.append({"id": record["id"], "op": "entity.instance", "entity": record["id"],
                      "definition": record.get("definition",record.get("entity_class", record["type"])),
                      "sockets":custom_sockets.get(record.get("entity_class"),{}),
                      "editor": old.get(record["id"], {}).get("editor", {"x": (index % 5) * 240, "y": (index // 5) * 150})})
        if record["type"] in ("door","piston"):
            for signal in record.get("inputs", [record.get("source")]):
                if signal in names:
                    links.append({"from": [names[signal], "pressed"], "to": [record["id"], "open" if record["type"]=="door" else "signal"], "binding": "circuit"})
        if record.get('entity_class') in ('Fan','Effector','Elevator'):
            overridden=any(link['to']==[record['id'],'signal'] and link.get('binding') not in ('entity_signal','circuit') for link in previous.get('links',[]))
            if not overridden:
                for signal in record.get('inputs',[]):
                    if signal in names:links.append({'from':[names[signal],'pressed'],'to':[record['id'],'signal'],'binding':'entity_signal'})
    nodes.extend(node for node in previous.get("nodes", []) if node.get("op") != "entity.instance")
    links.extend(link for link in previous.get("links", []) if link.get("binding") not in ("circuit","entity_signal"))
    # Placement rebuilds replace nodes/links, not the shared story definitions.
    # The editor transaction already owns its undo snapshot; copying every
    # embedded cutscene here only stalls adding and connecting simple objects.
    return {**previous, "circuit_version":2, "version": 1, "nodes": nodes, "links": links,
            "variables": previous.get("variables", {}), "functions": previous.get("functions", {})}


def apply_circuits(data):
    level = copy.deepcopy(data["level"])
    objects = {record["id"]: record for record in level["objects"]}
    grouped = {}
    for link in data.get("graph", {}).get("links", []):
        if link.get("binding") != "circuit": continue
        source, target = link["from"][0], link["to"][0]
        if source not in objects or target not in objects: raise ValueError("Missing circuit entity")
        if objects[source]["type"] != "plate" or objects[target]["type"] not in ("door","piston"):
            raise ValueError("Circuit bindings connect a pressure plate to a door or piston")
        grouped.setdefault(target, []).append(objects[source]["name"])
    for target, record in objects.items():
        if record["type"] not in ("door","piston"): continue
        if record["type"]=="piston" and data.get("graph",{}).get("circuit_version",1)<2:continue
        names = grouped.get(target, [])
        # External story signals remain available alongside editable plate links.
        record = objects[target]
        plate_names = {item["name"] for item in objects.values() if item["type"] == "plate"}
        record["inputs"] = [name for name in record.get("inputs", [record.get("source")]) if name and name not in plate_names] + names
        if record["type"]=="piston":record["source"]=next(iter(record["inputs"]),"")
    return level


@lru_cache(maxsize=2)
def _custom_sockets(paths):
    result={}
    for path,stamp in paths:
        data=read(path)
        properties=data.get("properties",{})
        if properties:result[data["id"]]={key:value.get("type","any") if isinstance(value,dict) else "any" for key,value in properties.items()}
        base=data.get("base_definition")
        if base in ("PressurePlate","Door","Piston"):
            result.setdefault(data["id"],{}).update({key:"boolean" for key in {"PressurePlate":["pressed"],"Door":["open"],"Piston":["signal","powered"]}[base]})
    return result


def resolve_level_id(identifier,root=None):
    if root is None:
        from engine.content.files import ROOT
        root=ROOT
    project=Path(root)/'content/project.timecat'
    aliases=read(project).get('level_aliases',{}) if project.exists() else {}
    seen=set()
    while identifier in aliases and identifier not in seen:
        seen.add(identifier);identifier=aliases[identifier]
    return identifier
