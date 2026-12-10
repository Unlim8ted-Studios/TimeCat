"""Load Python level-builder calls through the shared entity registry."""

import math
import keyword
from pathlib import Path
from types import SimpleNamespace
from engine.entities import Box, Door, Piston, SwingingPlatform, Wire
from engine.helpers import BOTH
from engine.entities import LooseObject, ButtonPedestal
from engine.entities import LightFixture, PlacementMark
from engine.entities import Decoration, Rat, Collapse

DATA_PATH = Path(__file__).resolve().parents[1] / 'content/levels'
TYPES = {
    "color_block",
    "terrain",
    "collision",
    "block",
    "box",
    "plate",
    "door",
    "wire",
    "piston",
    "swing",
    "fixture",
    "pedestal",
    "prop",
    "mark",
    "decoration",
    "rat",
    "collapse",
    "tunnel",
    "particles",
    "actor",
}


def validate_document(document):
    if (
        not isinstance(document, dict)
        or document.get("version") != 1
        or not isinstance(document.get("levels"), list)
    ):
        raise ValueError("Expected a version 1 level document.")
    ids, names, objects = set(), set(), []
    external_signals = set()
    level_ids = set()
    for level in document["levels"]:
        if level.get("id") in level_ids or not isinstance(level.get("id"), str):
            raise ValueError("Level IDs must be unique strings.")
        if not level["id"].isidentifier() or keyword.iskeyword(level["id"]):
            raise ValueError("Level IDs must be valid Python identifiers.")
        level_ids.add(level["id"])
        external_signals.update(level.get("signals", []))
        for field in ("left", "right", "floor"):
            _number(level.get(field), field)
        if level["right"] <= level["left"]:
            raise ValueError("Level right bound must exceed its left bound.")
        _point(level.get("checkpoint"), "checkpoint")
        if level.get('bounds_polygon'):
            polygon=level['bounds_polygon']
            if not isinstance(polygon,list) or len(polygon)<3:raise ValueError('Level shape needs at least three vertices')
            for point in polygon:_point(point,'Level boundary vertex')
            from engine.polygon_solids import area
            if area(polygon)<.001:raise ValueError('Level shape must enclose an area')
        if level.get("exit_timeline", "moss") not in BOTH:
            raise ValueError("Unknown exit timeline.")
        if level.get("exit_y") is not None:
            _number(level["exit_y"], "exit_y")
        for item in level.get("objects", []):
            if (
                item.get("type") not in TYPES
                or not isinstance(item.get("id"), str)
                or item["id"] in ids
            ):
                raise ValueError("Objects need a supported type and unique ID.")
            if any(
                not isinstance(key, str)
                or not key.isidentifier()
                or keyword.iskeyword(key)
                for key in item
            ):
                raise ValueError(
                    "Object property names must be valid Python keyword arguments."
                )
            ids.add(item["id"])
            for field in ("x", "y"):
                _number(item.get(field), field)
            if any(t not in BOTH for t in item.get("timelines", BOTH)):
                raise ValueError("Unknown object timeline.")
            if item["type"] == "terrain" or item["type"] == "actor" and item.get("entity_class") == "Terrain":
                points = item.get("points") if item["type"] == "terrain" else item.get("settings",{}).get("points")
                if not isinstance(points,list) or len(points)<2:raise ValueError("Terrain needs at least two points.")
                for point in points:_point(point,"Terrain point")
                if any(a[0]>=b[0] for a,b in zip(points,points[1:])):raise ValueError("Terrain points must run left to right.")
                bottom=item.get("bottom") if item["type"] == "terrain" else -item.get("settings",{}).get("depth",100)
                _number(bottom,"Terrain bottom")
                if bottom>=min(y for x,y in points):raise ValueError("Terrain bottom must be below its surface.")
            if item["type"] in ("block", "collapse", "tunnel", "collision", "color_block"):
                for field in ("width", "height"):
                    _number(item.get(field), field)
                    if item[field] <= 0:
                        raise ValueError("Block dimensions must be positive.")
            polygon=item.get('dirt_polygon') if item['type']=='tunnel' else item.get('polygon_points') if item.get('polygon_mode') else None
            if polygon:
                if not isinstance(polygon,list) or len(polygon)<3:raise ValueError('Polygon needs at least three vertices')
                for vertex in polygon:_point(vertex,'Polygon vertex')
                from engine.polygon_solids import area
                if area(polygon)<.001:raise ValueError('Polygon must enclose an area')
            if item["type"] == "color_block":
                color=item.get("color",[161,126,87])
                if not isinstance(color,(list,tuple)) or len(color)!=3 or any(type(channel) is not int or not 0<=channel<=255 for channel in color):raise ValueError("Color needs three RGB integers from 0 to 255.")
                opacity=item.get("opacity",1)
                _number(opacity,"Opacity")
                if not 0<=opacity<=1:raise ValueError("Opacity must be between 0 and 1.")
            for field in ("layer", "art_width", "art_height"):
                if field in item:
                    _number(item[field], field)
            for field in ("scale_x", "scale_y"):
                if field in item:
                    _number(item[field], field)
                    if not .01 <= item[field] <= 100:
                        raise ValueError("Scale must be between 0.01 and 100.")
            if item["type"] == "plate":
                if (
                    not isinstance(item.get("name"), str)
                    or not item["name"]
                    or item["name"] in names
                ):
                    raise ValueError("Plate names must be nonempty and unique.")
                names.add(item["name"])
            if item["type"] == "box":
                if item.get("timeline", "moss") not in BOTH:
                    raise ValueError("Unknown box timeline.")
                region = item.get("trapped_region")
                if region is not None:
                    if not isinstance(region, list) or len(region) != 3:
                        raise ValueError("Trapped region needs left, right, floor.")
                    for value in region:
                        _number(value, "trapped region")
            if item["type"] == "piston":
                _number(item.get("floor"), "piston floor")
            if item["type"] in ("swing", "collapse"):
                _number(item.get("trigger_x"), "swing trigger")
                if item["type"] == "swing":
                    _point(item.get("checkpoint"), "swing checkpoint")
            if item["type"] == "wire":
                for point in item.get("route", []):
                    _point(point, "wire point")
            objects.append(item)
    if document.get('campaign')!='custom':
        if not {
            "dungeon_intro",
            "collapsed_light",
            "past_gate",
            "restoration",
            "timebox",
            "archive",
            "boss",
        }.issubset(level_ids):
            raise ValueError("Keep the story level IDs; their geometry is freely editable.")
        # References are authoring bindings, not a reason to reject a draft.
        # Deleting a target clears its stale binding; required intro anchors are
        # checked separately below because the introductory machinery needs them.
        for level in document["levels"]:
            refs=level.get('refs',{})
            for name,reference in list(refs.items()):
                if reference is not None and not isinstance(reference,str):
                    raise ValueError('Reference '+str(name)+' must be an object ID')
                if not reference or reference not in ids:refs.pop(name,None)
        intro = next(
            level for level in document["levels"] if level["id"] == "dungeon_intro"
        )
        by_intro = {item["id"]: item for item in intro["objects"]}
        for role, expected in (
            ("bridge", "block"),
            ("gate", "door"),
            ("button", "pedestal"),
        ):
            ref = intro.get("refs", {}).get(role)
            if ref not in by_intro or by_intro[ref]["type"] != expected:
                raise ValueError("Keep the introductory " + role + " story object.")
    by_id = {item["id"]: item for item in objects}
    for item in objects:
        if "rotation" in item:
            _number(item["rotation"], "rotation")
        if item["type"] == "actor":
            from editor.art_library import known_actor

            if not known_actor(item.get("entity_class")):
                raise ValueError("Unknown actor class.")
            if not isinstance(item.get("settings", {}), dict):
                raise ValueError("Actor settings must be an object.")
        if item["type"] == "particles":
            from engine.particles import ParticleSystem,emitter_position
            import engine.entities as entities

            name = item.get("particle_class", "Particle")
            if name not in ("Particle", "FlyingLeaf", "FlyingBranch", "Bubble"):
                raise ValueError("Unknown particle class.")
            ParticleSystem(
                rate=item.get("rate", 5),
                burst=item.get("burst", 0),
                duration=item.get("duration"),
                max_particles=item.get("max_particles", 150),
                particle_type=getattr(entities, name),
                particle_settings=item.get("particle_settings", {}),
                room_contained=item.get("room_contained",False),
            )
        if item["type"] == "piston":
            for key in ("speed", "travel"):
                if key in item:
                    _number(item[key], key)
                    if item[key] < 0:
                        raise ValueError(key + " cannot be negative.")
            if item.get("signal_mode", "any") not in ("any", "all", "inverted"):
                raise ValueError("Unknown signal mode.")
        if item["type"] == "tunnel":
            _number(item.get("roughness", 1), "Tunnel roughness")
            _number(item.get("seed", 17), "Tunnel seed")
            if not 0 <= item.get("roughness", 1) <= 2:
                raise ValueError("Tunnel roughness must be between zero and two.")
        if item["type"] == "wire" and item.get("source") not in names:
            raise ValueError("Wires must start at a pressure plate.")
        if item["type"] == "piston" and item.get("axis", "vertical") not in (
            "horizontal",
            "vertical",
        ):
            raise ValueError("Piston axis must be horizontal or vertical.")
        if item["type"] == "plate" and item.get("weight_mode", "any") not in (
            "any",
            "box",
        ):
            raise ValueError("Plate weight mode must be any or box.")
        if any(
            source not in names and source not in external_signals
            for source in item.get("latch_inputs", [])
        ):
            raise ValueError("Unknown latch source.")
        sources = (
            item.get("inputs", [])
            if item["type"] == "door"
            else (
                item.get("inputs", [item.get("source")])
                if item["type"] == "piston"
                else [item.get("source")] if item["type"] == "wire" else []
            )
        )
        if not isinstance(sources, list) or any(
            source not in names and source not in external_signals for source in sources
        ):
            raise ValueError("Circuit references an unknown pressure plate.")
        if item["type"] == "wire" and (
            item.get("target") not in by_id
            or (by_id[item["target"]]["type"] not in ("door", "piston", "particles") and by_id[item['target']].get('entity_class') not in ('Fan','Effector','Elevator'))
        ):
            raise ValueError("Wire target must reference a door, piston, particle system or fan.")
    return document


def _number(value, label):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or abs(value) > 100000
    ):
        raise ValueError(label + " must be a finite number within the map limits.")


def _point(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(label + " needs two coordinates.")
    for coordinate in value:
        _number(coordinate, label)


def read_document(path=DATA_PATH):
    import os
    if os.environ.get("TIMECAT_PROJECT_ROOT") and Path(path)==Path(__file__).resolve().parents[1]/'content/levels':path=Path(os.environ["TIMECAT_PROJECT_ROOT"])/'content/levels'
    from editor.level_source import read_source
    import os

    if Path(path) == DATA_PATH:
        path = os.environ.get("ASCIICAT_LEVEL_SOURCE", path)
    if not Path(path).exists():
        from engine.content.native import release_manifest
        if release_manifest():
            from engine.content.levels import read_document as native_document
            return validate_document(native_document(path))
    return validate_document(read_source(path))


def load_level(world, document, level_id):
    level = next(level for level in document["levels"] if level["id"] == level_id)
    previous_section=getattr(world.game,'_building_section',None)
    world.game._building_section=level_id
    for signal in level.get("signals", []):
        world.external_signals.setdefault(signal, False)
    objects = {}
    for data in level["objects"]:
        kind, x, y = data["type"], data["x"], data["y"]
        timelines = data.get("timelines", BOTH)
        if kind == "wire":
            continue
        if data.get("definition"):
            from editor.entity_catalog import create_actor
            item=create_actor(world,dict(data,entity_class=data["definition"]))
        elif kind == "color_block":
            from engine.entities import ColorBlock
            item=world.game.add(ColorBlock(world,x,y,data["width"],data["height"],data.get("color",[161,126,87]),data.get("opacity",1),data.get("layer",1),timelines))
        elif kind == "terrain":
            from engine.entities import Terrain
            item=world.game.add(Terrain(data["points"],depth=-data["bottom"],roughness=data.get("roughness",0)))
            world.game.terrain.append(item)
        elif kind == "collision":
            from engine.entities import CollisionObject
            item = world.add(CollisionObject(world,x,y,data["width"],data["height"],timelines))
        elif kind == "block":
            item = world.block(x, y, data["width"], data["height"], timelines)
        elif kind == "tunnel":
            from engine.helpers import build_burrow

            item = build_burrow(world, data)
        elif kind == "box":
            item = world.box(
                x,
                y,
                timebox=data.get("timebox", False),
                timeline=data.get("timeline", "moss"),
                trapped_region=data.get("trapped_region"),
            )
        elif kind == "plate":
            item = world.plate(data["name"], x, y, timelines)
        elif kind == "door":
            item = world.add(
                Door(
                    world,
                    x,
                    y,
                    data.get("inputs", []),
                    timelines,
                    data.get("latch", False),
                )
            )
        elif kind == "piston":
            item = world.add(
                Piston(
                    world,
                    x,
                    data["floor"],
                    data["source"],
                    data.get("axis", "vertical"),
                )
            )
        elif kind == "swing":
            item = world.add(
                SwingingPlatform(
                    world, x, y, data["trigger_x"], tuple(data["checkpoint"])
                )
            )
        elif kind == "decoration" and data.get("kind") == "strand":
            from engine.entities import WebStrand

            item = world.game.add(WebStrand(world, x, y, data.get("seed", 0)))
        elif kind == "decoration":
            item = world.game.add(
                Decoration(
                    world,
                    x,
                    y,
                    data.get("kind", "plant"),
                    data.get("text", ""),
                    timelines,
                    data.get("seed", 0),
                )
            )
        elif kind == "particles":
            from engine.particles import ParticleSystem,emitter_position
            import engine.entities as entities

            particle_class = getattr(entities, data.get("particle_class", "Particle"))
            item = world.game.add(
                ParticleSystem(
                    name=data["id"],
                    position=emitter_position(data),
                    rate=data.get("rate", 5),
                    burst=data.get("burst", 0),
                    duration=data.get("duration"),
                    max_particles=data.get("max_particles", 150),
                    particle_type=particle_class,
                    particle_settings=data.get("particle_settings", {}),
                    room_contained=data.get("room_contained",False),
                    gravity=data.get('gravity',data.get('particle_settings',{}).get('gravity',0)) if data.get('gravity_enabled',True) else 0,
                    collidable=data.get('collidable',data.get('particle_settings',{}).get('collides',False)),
                    stretch=data.get('stretch',1),
                    on_impact=__import__('engine.particles',fromlist=['dripping_impact']).dripping_impact if data.get('preset')=='dripping_water' else None,
                    enabled=lambda game, t=tuple(timelines), source=data.get(
                        "source"
                    ): game.dungeon.timeline
                    in t
                    and (not source or world.signal(source)),
                )
            )
        elif kind == "actor":
            from editor.entity_catalog import create_actor

            item = create_actor(world, data)
        elif kind == "rat":
            item = world.game.add(Rat(world, x, y, data.get("sleeping", True)))
        elif kind == "collapse":
            item = world.game.add(
                Collapse(world, x, y, data["width"], data["height"], data["trigger_x"],timelines=timelines)
            )
        elif kind == "prop":
            item = world.game.add(LooseObject(x, y, data.get("seed", 0)))
        elif kind == "pedestal":
            item = world.game.add(ButtonPedestal(x, y))
        elif kind == "mark":
            item = world.game.add(PlacementMark(x, y, world))
        elif kind == "fixture":
            item = world.game.add(
                LightFixture(
                    SimpleNamespace(
                        origin=x - 82, floor=y - 20, number=2, scene=world.scene
                    )
                )
            )
        if kind == "decoration" and data.get("kind") in (
            "plant",
            "flashlight",
            "rocks",
        ):
            tunnels = [
                entry
                for entry in level["objects"]
                if entry["type"] == "tunnel"
                and entry["x"] <= x < entry["x"] + entry["width"]
            ]
            if tunnels:
                from engine.helpers import tunnel_profile

                tunnel = tunnels[0]
                item.y = (
                    tunnel["y"]
                    + tunnel_profile(
                        x - tunnel["x"],
                        tunnel["width"],
                        tunnel["height"],
                        tunnel.get("seed", 17),
                        tunnel.get("roughness", 1),
                    )[0]
                )
        if kind == "particles":
            item.x, item.y, item.width, item.height = x, y, data.get("width",1), data.get("height",1)
            item.timelines=tuple(timelines)
            if item.room_contained:
                from engine.helpers import section_bounds
                item.room_bounds=section_bounds(level)
        elif "layer" in data:
            item.layer = data["layer"]
        if kind != "particles":
            item.editor_base_class=type(item).__name__
            for key in ("artwork","artwork_past","artwork_present","artwork_variant","artwork_definition"):
                if data.get(key):setattr(item,key,data[key])
            item.art_width=data.get("art_width",data.get("width",item.width))
            item.art_height=data.get("art_height",data.get("height",item.height))
        if kind == "actor":
            item.editor_timelines = tuple(timelines)
        objects[data["id"]] = item
        item.editor_id = data["id"]
        item.level_id = level["id"]
        if kind not in ("piston", "particles") and data.get("rotation"):
            item.art_rotation = data["rotation"]
        if kind == "block":
            item.material = data.get("material", "slab")
            item.slippery = bool(data.get("slippery", False))
            if data.get('polygon_mode') and data.get('polygon_points'):
                from engine.polygon_solids import attach
                attach(item,data['polygon_points'])
                item.art_rotation=0;item.scale_x=item.scale_y=1
        if kind == "piston":
            item.rotation = data.get("rotation", 0)
            item.starts_extended = data.get("starts_extended", False)
            item.travel = data.get("travel", 16 if item.axis == "horizontal" else 15)
            item.speed = data.get("speed", 12)
            item.active_timelines = tuple(data.get("active_timelines", ["lab"]))
            item.inputs = tuple(data.get("inputs", [item.source]))
            item.signal_mode = data.get("signal_mode", "any")
            angle = math.radians(item.rotation + (90 if item.axis == "horizontal" else 0))
            item.width = abs(14 * math.cos(angle)) + abs(4 * math.sin(angle))
            item.height = abs(14 * math.sin(angle)) + abs(4 * math.cos(angle))
            item.x, item.y = item.target_pose()
            item.timelines = tuple(timelines)
            item.enabled = world.timeline in item.timelines
        if kind == "rat":
            item.timelines = tuple(timelines)
            item.enabled = world.timeline in item.timelines
            item.hidden_until_button = data.get("hidden_until_button", False)
        if kind == "plate":
            item.weight_mode = data.get("weight_mode", "any")
        if kind == "door":
            item.normally_open = data.get("normally_open", False)
            item.broken = data.get("broken", False)
            item.latch_inputs = tuple(data.get("latch_inputs", []))
    for data in level["objects"]:
        item=objects.get(data["id"])
        if item is not None and data["type"] != "particles":
            item.scale_x,item.scale_y=data.get("scale_x",1),data.get("scale_y",1)
            item.width*=item.scale_x
            item.height*=item.scale_y
            if data["type"] == "piston":item.x,item.y=item.target_pose()
            if data.get("snap_to_ground",data["type"]=="actor" and data.get("entity_class") in ("Tree","Grass","Rock","LightBeam")):
                ground=world.game.surface(item.x)
                if ground is not None:item.y=ground+data.get("ground_offset",0)
    world.level_objects.update(objects)
    for data in level["objects"]:
        if data["type"] == "wire":
            item = world.add(
                Wire(
                    world,
                    data["source"],
                    world.level_objects[data["target"]],
                    data.get("timelines", BOTH),
                    data.get("route"),
                )
            )
            item.editor_id = data["id"]
            item.level_id = level["id"]
            objects[data["id"]] = item
    world.level_objects.update(objects)
    world.game._building_section=previous_section
    return level, objects
