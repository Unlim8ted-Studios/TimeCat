"""Empty final arena and the rat's betrayal after the future spider fight.

Integration hooks:
* Set puzzles.external_signals['final_spider_defeated'] after the future fight,
  or press E beside the wreckage to preview the scene in the empty arena.
* Build the door puzzle in the editor. Power the door referenced by 'exit',
  or signal 'betrayal_door_solved', to finish the playable investigation.
* The 'remains', 'rat_entry', and 'timebox' placement marks are stage anchors.
  Moving the room or these marks moves the sequence with them.
"""

import math

from editor.level_data import load_level
from entities import Entity, Rat
from helpers import clamp, follow_camera
from mechanics import Dialogue, PuzzleLevel
from scene_audio import SceneAudio


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "final_boss")
    scene.betrayal = RatBetrayal(scene, scene.puzzles.game, data, objects)
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


class BetrayalStage(Entity):
    def __init__(self, sequence):
        super().__init__(sequence.data["left"], sequence.floor, sequence.data["right"] - sequence.data["left"], 40, 6)
        self.sequence = sequence

    def draw(self, game, canvas):
        if self.sequence.active:
            self.sequence.draw_stage(canvas)


class RatBetrayal:
    def __init__(self, scene, game, data, objects):
        self.scene, self.game, self.data = scene, game, data
        self.anchors = {role: objects[identifier] for role, identifier in data["refs"].items()}
        for role in ("remains", "rat_entry", "timebox"):
            self.anchors[role].dead = True  # Editor handles remain, runtime outlines do not.
        self.audio = SceneAudio(game)
        self.stage = game.add(BetrayalStage(self))
        self.reset()

    @property
    def floor(self):
        return self.data["floor"]

    @property
    def active(self):
        return getattr(self.scene, "active_data", {}).get("id") == self.data["id"]

    @property
    def locked(self):
        return self.active and self.state not in ("waiting", "investigate", "finished")

    def reset(self):
        self.audio.stop()
        self.state = "waiting"
        self.time = self.state_time = 0
        self.events = []
        self.rat = Rat(self.scene.puzzles, self.anchors["rat_entry"].x, self.anchors["rat_entry"].y, sleeping=False)
        self.box_broken = self.component_swallowed = self.recording_found = False
        self.scene.rat_hostile = False
        self.scene.rat_can_time_travel = False
        self.scene.puzzles.external_signals["final_spider_defeated"] = False
        self.scene.puzzles.external_signals["betrayal_door_solved"] = False
        self.story_timeline = self.scene.timeline
        self.camera_origin = None
        self.next_sound = 0

    def change(self, state):
        self.state, self.state_time = state, 0
        self.next_sound = 0
        if state == "chuckle":
            self.camera_origin = (self.game.camera.x, self.game.camera.y)
        if self.locked:
            self.game.player.velocity_x = self.game.player.velocity_y = 0

    def sound(self, name):
        self.events.append((name, self.time))
        self.audio.play(name)

    def talk(self, lines, next_state):
        self.change("dialogue")
        self.scene.dialogue = Dialogue(lines, lambda: self.change(next_state))
        self.scene.popup = True

    def begin(self):
        if self.state != "waiting":
            return
        self.scene.puzzles.drop_box()
        self.story_timeline = self.scene.timeline
        # Returning to the wreckage starts the post-fight sequence, not a fight.
        self.rat.x, self.rat.y = self.anchors["rat_entry"].x, self.anchors["rat_entry"].y
        self.change("enter")

    def walk_rat(self, x, y, speed, delta_time):
        distance = math.hypot(x - self.rat.x, y - self.rat.y)
        amount = min(1, speed * delta_time / max(.001, distance))
        self.rat.x += (x - self.rat.x) * amount
        self.rat.y += (y - self.rat.y) * amount
        return distance <= speed * delta_time + .01

    def update(self, delta_time):
        if not self.active:
            return False
        self.time += delta_time
        self.state_time += delta_time
        remains, door = self.anchors["remains"], self.anchors["exit"]
        player = self.game.player
        if self.state == "waiting":
            near = abs(player.x - remains.x) < 20 and abs(player.y - remains.y) < 10
            if self.scene.puzzles.external_signals.get("final_spider_defeated") or (near and self.game.key_pressed("e")):
                self.begin()
                return True
            return False
        if self.state == "enter":
            if self.walk_rat(remains.x - 19, remains.y, 13, delta_time):
                self.talk([("Rat", "You actually did it.")], "climb")
        elif self.state == "climb":
            if self.walk_rat(remains.x - 3, remains.y + 8, 9, delta_time):
                self.talk([("Rat", "Give me a moment. See if you can get that door open.")], "investigate")
        elif self.state == "investigate":
            # Nothing about the recording is shown or explained to the player.
            # Door geometry, inputs, and the actual solution belong to the editor.
            self.recording_found |= self.state_time >= 3
            at_door = abs(player.x - door.x) < 18 and abs(player.y - door.y) < 10
            solved = door.powered or self.scene.puzzles.external_signals.get("betrayal_door_solved")
            if self.recording_found and at_door and solved and self.scene.timeline == self.story_timeline:
                self.talk([("Cat", "I think I've got it.")], "no_response")
                return True
            return False
        elif self.state == "no_response" and self.state_time >= 1.8:
            self.talk([("Cat", "Rat?")], "chuckle")
        elif self.state == "chuckle":
            if self.next_sound == 0:
                self.sound("rat_chuckle")
                self.next_sound = 1
            if self.state_time >= 1.4:
                self.change("laughter")
        elif self.state == "laughter":
            if self.state_time >= self.next_sound:
                self.sound("rat_laughter" if self.state_time < 2.5 else "rat_screech")
                self.next_sound = self.state_time + 1
            if self.state_time >= 5.5:
                self.audio.stop()
                self.change("descend")
        elif self.state == "descend":
            if self.walk_rat(remains.x + 18, remains.y, 14, delta_time):
                self.change("grab_box")
        elif self.state == "grab_box":
            box = self.anchors["timebox"]
            if self.walk_rat(box.x - 5, box.y, 18, delta_time):
                self.change("lift_box")
        elif self.state == "lift_box" and self.state_time >= .8:
            self.change("smash")
        elif self.state == "smash" and self.state_time >= .25:
            self.box_broken = True
            self.sound("box_smash")
            if not getattr(self.game, "preferences", {}).get("reduced_motion"):
                self.game.camera.shake_time = .45
            self.change("retrieve")
        elif self.state == "retrieve" and self.state_time >= 1:
            self.change("adjust")
        elif self.state == "adjust":
            if self.state_time >= 1.8 and self.next_sound == 0:
                self.sound("dial_click")
                self.next_sound = 1
            if self.state_time >= 2.8:
                self.change("swallow")
                self.sound("rat_gag")
        elif self.state == "swallow":
            if self.state_time >= 1.2:
                self.component_swallowed = True
            if self.state_time >= 2:
                self.audio.stop()
                self.change("silence")
        elif self.state == "silence" and self.state_time >= 1.3:
            self.lunge_origin = (self.rat.x, self.rat.y)
            self.lunge_target = player.x + (9 if player.x < self.rat.x else -22)
            self.change("lunge")
        elif self.state == "lunge":
            t = clamp(self.state_time / .65, 0, 1)
            self.rat.x = self.lunge_origin[0] + (self.lunge_target - self.lunge_origin[0]) * t
            self.rat.y = self.floor + math.sin(t * math.pi) * 9
            if t >= 1:
                self.sound("rat_land")
                self.scene.rat_hostile = self.scene.rat_can_time_travel = True
                self.change("finished")
                if getattr(self.scene, "chase", None) is not None:
                    self.scene.chase.begin_chase()
        return self.state != "finished"

    def update_camera(self, camera, delta_time):
        if self.state in ("waiting", "investigate", "no_response", "dialogue"):
            # During the playable puzzle, keep the recording and rat offscreen.
            follow_camera(self.game, camera, delta_time, zoom=.8)
            return
        if self.state == "finished":
            follow_camera(self.game, camera, delta_time)
            return
        target_zoom = .65
        camera.zoom += (target_zoom - camera.zoom) * min(1, delta_time * 2)
        target_x = self.rat.x + 6 - camera.visible_width * .5
        target_y = self.rat.y + 8 - camera.visible_height * .4
        if self.state in ("chuckle", "laughter") and self.camera_origin is not None:
            elapsed = self.state_time + (1.4 if self.state == "laughter" else 0)
            t = clamp(elapsed / 4, 0, 1)
            t = t * t * (3 - 2 * t)
            camera.x = self.camera_origin[0] + (target_x - self.camera_origin[0]) * t
            camera.y = self.camera_origin[1] + (target_y - self.camera_origin[1]) * t
        else:
            camera.x += (target_x - camera.x) * min(1, delta_time * 4)
            camera.y += (target_y - camera.y) * min(1, delta_time * 4)
        camera.shake_time = max(0, camera.shake_time - delta_time)

    def draw_stage(self, canvas):
        remains = self.anchors["remains"]
        x, y = remains.x, remains.y
        # A collapsed shell, severed legs and exposed wiring; no readable screen.
        for index in range(8):
            side = -1 if index < 4 else 1
            spread = index % 4
            canvas.line(x + side * 7, y + 5, x + side * (14 + spread * 3), y + 2 + spread, (79, 91, 94), .7)
            canvas.line(x + side * (14 + spread * 3), y + 2 + spread, x + side * (20 + spread * 3), y + .5, (56, 66, 70), .6)
        canvas.ellipse(x, y + 4.5, 12, 4.5, (57, 68, 73))
        canvas.ellipse(x - .5, y + 6, 8.5, 2, (92, 107, 112))
        canvas.rectangle(x - 2, y + 6, 6, 3, (14, 20, 23))
        for index in range(4):
            canvas.line(x - 1 + index, y + 6, x - 3 + index, y + 4, (121, 84, 58), .25)
        # The casing faces the camera: the recording itself is never displayed.
        canvas.rectangle(x + 1, y + 7, 1.5, 3, (44, 52, 57))
        self.draw_box(canvas)
        if self.state == "waiting" or (self.state == "investigate" and self.scene.timeline != self.story_timeline):
            return
        if not (self.state == "finished" and getattr(self.scene, "chase", None) and self.scene.chase.started):
            self.draw_rat(canvas)

    def draw_box(self, canvas):
        box = self.anchors["timebox"]
        x, y = box.x, box.y
        if self.box_broken:
            for index in range(7):
                dx = (index - 3) * 1.6
                canvas.polygon([(x + dx, y), (x + dx + 2, y + .3), (x + dx + .5, y + 1 + index % 2)], (37, 135, 89))
            return
        if self.state == "lift_box":
            y += clamp(self.state_time / .8, 0, 1) * 13
        elif self.state == "smash":
            y += 13 * (1 - clamp(self.state_time / .25, 0, 1))
        canvas.rectangle(x, y, 5, 5, (17, 76, 48))
        canvas.rectangle(x + .5, y + .5, 4, 4, (33, 133, 78))
        canvas.line(x, y, x + 5, y + 5, (91, 230, 151), .3)
        canvas.line(x, y + 5, x + 5, y, (91, 230, 151), .3)
        canvas.circle(x + 2.5, y + 2.5, .7, (180, 255, 198))

    def draw_rat(self, canvas):
        rat, time = self.rat, self.state_time
        low = self.state in ("lunge", "finished")
        width, height = 13, 17
        x, y = rat.x, rat.y
        if low:
            from rat_poses import draw_running_rat
            draw_running_rat(canvas, x, y, time, self.state == "lunge", direction=1 if self.game.player.x >= x else -1)
            return
        reduced = getattr(self.game, "preferences", {}).get("reduced_motion", False)
        if self.state == "laughter" and not reduced:
            x += math.sin(time * 38) * (.15 + time * .06)
            height += math.sin(time * 24) * .6
        if self.state == "swallow":
            height -= abs(math.sin(time * 10)) * 4
            width += abs(math.sin(time * 10)) * 2
        if self.state in ("enter", "climb", "descend", "grab_box"):
            y += abs(math.sin(time * 11)) * .35
        name = "lever" if self.state in ("investigate", "adjust", "retrieve", "lift_box") else "wake"
        frame = int(time * 5) % 4 if name == "lever" else 0
        rat.draw(self.game, canvas, frame=(name, frame), bounds=(x, y, width, height))
        if self.state in ("retrieve", "adjust", "swallow") and not self.component_swallowed:
            progress = clamp(time / 1.2, 0, 1) if self.state == "swallow" else 0
            cx, cy = x + 10 - progress * 2, y + 8 + progress * 4
            if self.state == "retrieve":
                t = clamp(time, 0, 1)
                box = self.anchors["timebox"]
                cx = box.x + 2 + (cx - box.x - 2) * t
                cy = box.y + 1 + (cy - box.y - 1) * t
            canvas.circle(cx, cy, .8, (131, 229, 199))
            canvas.circle(cx, cy, .35, (225, 255, 232))
            if self.state == "adjust":
                angle = time * 6
                canvas.line(cx, cy, cx + math.cos(angle) * 1.2, cy + math.sin(angle) * 1.2, (239, 225, 153), .2)
                canvas.line(cx + .5, cy + .5, cx + 4, cy + 3, (160, 171, 178), .3)
                canvas.line(cx + 4, cy + 3, cx + 5, cy + 4, (177, 87, 53), .6)


def update(scene, game, delta_time):
    return scene.betrayal.update(delta_time)


def locked(scene):
    return scene.betrayal.locked


def can_time_travel(scene):
    return scene.betrayal.state in ("waiting", "investigate", "finished")


def hint(scene):
    sequence = scene.betrayal
    if sequence.state == "waiting":
        return "A/D move | SPACE jump | E: inspect the spider's remains"
    if sequence.state == "investigate":
        return scene.puzzles.hint()
    return "A/D move | SPACE jump" if sequence.state == "finished" else ""


def start(game):
    scene = game.dungeon
    scene.preview_level(game, "final_boss")
    scene.puzzles.reset_level(scene.active_data, "moss")


def reset(scene, game):
    scene.betrayal.reset()
    scene.chase.started = scene.chase.visible = False
    scene.chase.change("dormant")


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    game.dungeon.betrayal.update_camera(camera, delta_time)


def build_final_boss(level):
    level.configure(id="final_boss", name="Final Spider (Empty Arena)", left=3209, right=3549, floor=-68, checkpoint=[3221, -68], refs={"remains": "final_spider_remains", "rat_entry": "betrayal_rat_entry", "timebox": "betrayal_timebox", "exit": "betrayal_exit"}, signals=["final_spider_defeated", "betrayal_door_solved"])
    level.block("final_arena_floor", x=3209, y=-80, width=340, height=12)
    level.block("final_arena_ceiling", x=3209, y=-28, width=340, height=5)
    level.block("final_arena_end", x=3544, y=-68, width=5, height=40)
    level.mark("final_spider_remains", x=3301, y=-68)
    level.mark("betrayal_rat_entry", x=3225, y=-68)
    level.mark("betrayal_timebox", x=3330, y=-68)
    level.door("betrayal_exit", x=3519, y=-68, inputs=["betrayal_door_solved"], latch=True)
    level.block("betrayal_exit_lintel", x=3519, y=-61, width=5, height=33)
