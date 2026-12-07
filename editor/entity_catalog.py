"""Editor/runtime entity catalog. Add an entry here to expose another actor."""

CATALOG = {
    "color_block": {"label": "Colored block (no collision)", "class": "ColorBlock", "color": "#c59768"},
    "terrain": {"label": "Terrain / editable ground", "class": "Terrain", "color": "#a68557"},
    "collision": {"label": "Invisible collision", "class": "CollisionObject", "color": "#ef8fb6"},
    "block": {"label": "Solid geometry", "class": "TimelineBlock", "color": "#a3b9bc"},
    "box": {"label": "Wooden box", "class": "Box", "color": "#c79153"},
    "plate": {"label": "Pressure plate", "class": "PressurePlate", "color": "#dc9e70"},
    "door": {"label": "Door", "class": "Door", "color": "#7ba5b7"},
    "wire": {"label": "Wire", "class": "Wire", "color": "#a8e0a0"},
    "piston": {"label": "Piston", "class": "Piston", "color": "#bd956f"},
    "swing": {
        "label": "Swinging platform",
        "class": "SwingingPlatform",
        "color": "#9d9881",
    },
    "fixture": {"label": "Light fixture", "class": "LightFixture", "color": "#e8dca1"},
    "prop": {"label": "Loose object", "class": "LooseObject", "color": "#ab906d"},
    "mark": {"label": "Placement mark", "class": "PlacementMark", "color": "#708d96"},
    "pedestal": {
        "label": "Button pedestal",
        "class": "ButtonPedestal",
        "color": "#c89090",
    },
    "decoration": {
        "label": "Scenery / vegetation / webs",
        "class": "Decoration",
        "color": "#8ab8a2",
    },
    "rat": {"label": "Rat", "class": "Rat", "color": "#c2a78e"},
    "collapse": {"label": "Collapse", "class": "Collapse", "color": "#9caaa2"},
    "tunnel": {"label": "Rough tunnel", "class": "Terrain", "color": "#aa815e"},
    "python_art": {"label": "SVG to Python artwork", "class": "Decoration", "color": "#bd9ed6"},
    "particles": {"label": "Particle system", "class": "Particle", "color": "#e6b8da"},
}
ACTORS = (
    "Vent",
    "Calendar",
    "SludgeStain",
    "WoodFloor",
    "HangingLamp",
    "WarmHouse",
    "HouseFurniture",
    "HouseProp",
    "FallingEarth",
    "Branch",
    "Grass",
    "Tree",
    "Rock",
    "LightBeam",
    "Starfish",
    "Volcano",
    "Earth",
    "Terrain",
    "FlyingLeaf",
    "FlyingBranch",
    "Bubble",
    "Particle",
    "WebStrand",
    "MechanicalSpider",
)


def catalog():
    import inspect, engine.entities as entities

    result = [dict(kind=kind, **entry) for kind, entry in CATALOG.items()]
    names = list(ACTORS) + [name for name, cls in vars(entities).items() if isinstance(cls,type) and (getattr(cls, "__timecat_graph_entity__", False) or getattr(cls,"__timecat_custom__",False) or getattr(cls,"_editor_art",False)) and name not in ACTORS]
    for name in names:
        signature = inspect.signature(getattr(entities, name))
        fields = {}
        for key, parameter in signature.parameters.items():
            if parameter.kind in (inspect.Parameter.VAR_KEYWORD,inspect.Parameter.VAR_POSITIONAL):continue
            if key in ("x", "y", "game", "world", "player", "encounter"):
                continue
            default = parameter.default
            fields[key] = None if default is inspect.Parameter.empty else default
        if getattr(getattr(entities,name),"__timecat_graph_entity__",False):fields.update(getattr(getattr(entities,name),"_properties",{}))
        result.append(
            {
                "kind": "actor",
                "entity_class": name,
                "class": name,
                "label": name,
                "color": "#98a9c2",
                "defaults": fields,
            }
        )
    result.append(
        {
            "kind": "spawn",
            "class": "Player",
            "label": "Player / spawn",
            "color": "#e5bc7b",
        }
    )
    result.append({'kind':'particles','preset':'dripping_water','label':'Dripping water particles','class':'Particle','color':'#77c1da'})
    from editor.art_library import asset_catalog
    result.extend(asset_catalog())
    geometry={'color_block','terrain','collision','block','tunnel'}
    puzzles={'box','plate','door','wire','piston','swing','pedestal','collapse'}
    for entry in result:
        kind=entry['kind']
        entry['category']='Effects and scenery' if entry.get('entity_class') in ('Water','Waterfall','Stream','DynamicRain','VineSurface') else 'Artwork' if entry.get('asset') else 'Geometry' if kind in geometry else 'Puzzle objects' if kind in puzzles else 'Player' if kind=='spawn' else 'Characters and props' if kind in ('rat','actor') else 'Effects and scenery'
    order={name:i for i,name in enumerate(('Player','Geometry','Puzzle objects','Characters and props','Effects and scenery','Artwork'))}
    return sorted(result,key=lambda entry:(order[entry['category']],entry['label'].casefold()))


def create_actor(world, data):
    import engine.entities as entities, inspect

    name = data.get("entity_class")
    from editor.art_library import known_actor
    if not known_actor(name):
        raise ValueError("Unknown actor class: " + str(name))
    if name == "MechanicalSpider" and getattr(world.scene, "boss", None) is None:
        return world.game.add(entities.DeferredActor(world, data))
    cls = getattr(entities, name, None)
    if cls is None:
        from editor.art_library import load_class
        cls = load_class(name)
    arguments = dict(data.get("settings", {}))
    signature = inspect.signature(cls)
    for key in (signature.parameters if data.get("definition") else ("x","y","width","height")):
        if key in signature.parameters and key in data:
            arguments[key] = data[key]
    if "floor" in signature.parameters and (data.get("definition") or issubclass(cls,entities.Piston)):arguments.setdefault("floor",data.get("floor",data["y"]+2))
    if issubclass(cls,entities.PressurePlate) and not arguments.get("name"):arguments["name"]=data.get("id","plate_"+str(id(data)))
    if "world" in signature.parameters:
        arguments["world"] = world
    if 'timelines' in signature.parameters:
        if 'timelines' in data:arguments['timelines']=list(data['timelines'])
        else:arguments.setdefault('timelines',['lab','moss'])
    if "game" in signature.parameters:
        arguments["game"] = world.game
    if "player" in signature.parameters:
        arguments["player"] = world.game.player
    if "encounter" in signature.parameters:
        arguments["encounter"] = getattr(world.scene, "boss", None)
        if arguments["encounter"] is None:
            raise ValueError("Place the mechanical spider in the boss chamber.")
    if name == "WebStrand":
        arguments.setdefault("floor", data["y"])
    if name == "Terrain":
        arguments.setdefault(
            "points", [(data["x"], data["y"]), (data["x"] + 20, data["y"])]
        )
    for key in ("seed",):
        if key in signature.parameters:
            arguments.setdefault(key, 0)
    unknown = set(arguments) - set(signature.parameters)
    if unknown and not any(parameter.kind == inspect.Parameter.VAR_KEYWORD for parameter in signature.parameters.values()):
        raise ValueError("Unknown " + name + " settings: " + ", ".join(unknown))
    item = cls(**arguments)
    item.editor_timelines = tuple(data.get("timelines", ("lab", "moss")))
    if name == "Terrain":
        world.game.terrain.append(item)
    if name == "MechanicalSpider":
        item.center_x, item.center_y = data["x"], data["y"]
        item.x, item.y = data["x"] - 60, data["y"] - 15
    return world.add(item)
