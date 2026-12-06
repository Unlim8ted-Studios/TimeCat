"""Live, side-effect-free game drawing for unsaved editor documents."""

import base64
from collections import OrderedDict
import hashlib
import json
import math
import struct
import threading
import zlib


def png_image(canvas):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    pixels = b"".join(b"\0" + bytes(channel for color in row for channel in color) for row in reversed(canvas.pixels))
    header = struct.pack(">IIBBBBB", canvas.width, canvas.height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels, 2)) + chunk(b"IEND", b"")


class EditorInput:
    shift_held = False
    mouse_world = None

    def down(self, key):
        return False


class EditorRenderer:
    def __init__(self):
        self.cache = OrderedDict()
        self.lock = threading.Lock()

    def prepare(self, document, identifier, timeline):
        from engine.game import Game
        from levels.level1 import initialize
        from levels.level2 import enter

        section = next((level for level in document["levels"] if level["id"] == identifier), None)
        if section is None:
            raise ValueError("Unknown render section.")
        if section.get("scene") == "origin":
            game = Game(EditorInput(), level_builder=lambda game: initialize(game, document))
            game.cutscene = None
            game.player.sleep_amount = 0
            game.stage = "hike"
        else:
            game = Game(EditorInput(), level_builder=lambda game: None)
            enter(game, document=document)
            game.enter_stage("dungeon")
            scene = game.dungeon
            scene.button_eaten = scene.button.eaten = scene.time_unlocked = scene.gap_seen = scene.rat_spoken = True
            scene.rat.sleeping = False
            scene.timeline = timeline
            from editor.visibility import apply_preview
            apply_preview(game,timeline)
            for block in scene.puzzles.blocks:
                block.enabled = timeline in block.timelines
            for box in scene.puzzles.boxes:
                box.enabled = not box.timebox or box.timeline == timeline
            scene.puzzles.refresh()
            for plate in scene.puzzles.plates.values():plate.travel = 1 if plate.pressed else 0
            for door in scene.puzzles.doors:door.open_amount = 1 if door.powered else 0
            for piston in scene.puzzles.pistons:piston.x,piston.y = piston.target_pose()
            game.player.x, game.player.y = section["checkpoint"]
            game.player.grounded = True
            scene.locate(game)
        return game

    def render(self, data, pending_art=None):
        from engine.render import Canvas
        from editor.level_data import validate_document

        document = validate_document(data["document"])
        identifier, timeline = data["level"], data.get("timeline", "moss")
        if timeline not in ("lab", "moss"):
            raise ValueError("Unknown render timeline.")
        camera = data["camera"]
        values = [camera.get(key) for key in ("x", "y", "world_width", "world_height")]
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in values) or min(values[2:]) <= 0:
            raise ValueError("Invalid render camera.")
        width = max(40, min(400, int(camera.get("pixels", 220))))
        units = values[2] / width
        height = max(12, min(240, round(values[3] / units)))
        time = data.get("time", 0)
        if not isinstance(time, (int, float)) or not math.isfinite(time):
            raise ValueError("Invalid render time.")
        digest = hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()
        key = digest, identifier, timeline
        with self.lock:
            game = self.cache.get(key)
            if game is None:
                game = self.prepare(document, identifier, timeline)
                if pending_art:
                    from types import MethodType
                    for entity in game.entities:
                        name=getattr(entity,"artwork_past" if timeline=="lab" else "artwork_present",None) or getattr(entity,"artwork",None)
                        if name not in pending_art:continue
                        namespace={}
                        exec(compile(pending_art[name]["code"],"<editor SVG drawing>","exec"),namespace)
                        function=namespace[name]
                        def draw(actor,game,canvas,function=function):
                            function(canvas,actor.x,actor.y,actor.art_width,actor.art_height)
                        entity.draw=MethodType(draw,entity)
                self.cache[key] = game
                while len(self.cache) > 2:
                    self.cache.popitem(last=False)
            self.cache.move_to_end(key)
            game.camera.viewport_width, game.camera.viewport_height = width, height
            game.camera.zoom = units
            game.camera.x, game.camera.y = values[:2]
            game.elapsed_time = max(1, time)
            for entity in game.entities:
                if hasattr(entity, "animation_time"):
                    entity.animation_time = time
            for system in game.particle_systems:
                system.update(game, .04)
            background = (65,112,125) if game.dungeon is None else (115,137,149) if timeline == "lab" else (13,24,18)
            canvas = Canvas(width, height, *values[:2], background, units)
            game.render_frame(canvas)
            return {"image": "data:image/png;base64," + base64.b64encode(png_image(canvas)).decode(), "width": width, "height": height}
