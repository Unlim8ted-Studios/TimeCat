"""Rat pursuit, the fatal return, and the spatially copied second iteration."""

from copy import deepcopy
import math

from collisions import move_on_terrain, overlap_depth, support_height
from entities import Entity
from helpers import PAST, PRESENT, clamp, follow_camera
from mechanics import Dialogue
from rat_poses import draw_running_rat
from render import lettering
from rig import blood_strokes, writing_target, solve_limb
from scene_audio import SceneAudio


def second_iteration_document(document):
    """Use editable copies as the original story rooms, preserving their logic.

    The editor keeps both sets. Runtime aliases restore the original references,
    plate names and handlers only when the reset actually happens.
    """
    document = deepcopy(document)
    copies = {room["replay_source"]: room for room in document["levels"]
              if room.get("replay_source")}

    def unprefix(value):
        if isinstance(value, str):
            return value[5:] if value.startswith("loop_") else value
        if isinstance(value, list):
            return [unprefix(item) for item in value]
        if isinstance(value, dict):
            return {key: unprefix(item) for key, item in value.items()}
        return value

    result = []
    for room in document["levels"]:
        if room.get("replay_source"):
            continue
        if room["id"] in copies:
            room = unprefix(copies[room["id"]])
            room.pop("replay_source", None)
        result.append(room)
    document["levels"] = result
    return document


class ChaseStage(Entity):
    def __init__(self, story):
        super().__init__(story.game.world_left, -1000,
                         story.game.world_right - story.game.world_left, 2000, 7)
        self.story = story

    def draw(self, game, canvas):
        self.story.draw_stage(canvas)


class ChaseStory:
    def __init__(self, scene, game, document):
        self.scene, self.game = scene, game
        self.document = deepcopy(document)
        self.iteration = getattr(game, "story_iteration", 1)
        self.state = "dormant"
        self.started = self.visible = self.frozen = False
        self.time = self.state_time = self.run_clock = 0
        self.jump_count = 0
        self.reappear_in = 0
        self.grace = 0
        self.events = []
        self.audio = SceneAudio(game)
        self.rat = scene.betrayal.rat if hasattr(scene, "betrayal") else Entity(0, 0, 11, 7)
        self.rat.width, self.rat.height = 11, 7
        self.return_room = next((room for room in scene.layout
                                 if room["id"] == ("restoration" if self.iteration == 2 else "loop_restoration")), None)
        self.drop_room = next((room for room in scene.layout if room["id"] == "rat_chase_6"), None)
        self.message_progress = 1 if self.iteration == 2 else 0
        self.ink = []
        self.wounded = self.extracted = False
        self.button_position = None
        self.wound_position = None
        self.message = getattr(game, "loop_message", None)
        if self.message:
            self.ink = blood_strokes(*self.message)
        self.distrust = None
        if self.iteration == 2:
            from story_distrust import DistrustStory
            self.distrust = DistrustStory(scene, game, self.message)
        if self.return_room:
            marker_id = self.return_room.get("refs", {}).get("warning_escape")
            if marker_id:
                scene.puzzles.level_objects[marker_id].dead = True
        self.stage = game.add(ChaseStage(self))
        if self.drop_room:
            marker = scene.puzzles.level_objects[self.drop_room["refs"]["drop"]]
            marker.dead = True

    @property
    def locked(self):
        if self.distrust is not None:
            return self.distrust.locked
        return self.state not in ("dormant", "chase")

    def change(self, state):
        self.state, self.state_time = state, 0
        if self.locked:
            self.game.player.velocity_x = self.game.player.velocity_y = 0

    def sound(self, name):
        self.events.append((name, self.time))
        self.audio.play(name, loops=-1 if name in ("chase_pulse", "muffled_heartbeat") else 0)

    def begin_chase(self):
        if self.started or self.iteration != 1:
            return
        self.started = self.visible = True
        self.scene.rat_hostile = self.scene.rat_can_time_travel = True
        self.rat = self.scene.betrayal.rat
        self.rat.width, self.rat.height = 11, 7
        if self.scene.betrayal.state != "finished":
            self.rat.x, self.rat.y = self.game.player.x - 38, self.game.player.y
        self.grace = 3
        self.change("chase")
        barrier = self.scene.puzzles.level_objects.get("final_arena_end")
        if barrier:
            barrier.enabled, barrier.timelines = False, ()
        self.sound("chase_pulse")

    def reset_checkpoint(self):
        if self.started:
            self.rat.x, self.rat.y = self.game.player.x - 38, self.game.player.y
            self.visible = True
            self.frozen = False
            self.reappear_in = 0
            self.grace = 3
            self.change("chase")

    def timeline_changed(self):
        if self.state != "chase":
            return
        self.jump_count += 1
        self.visible = False
        self.reappear_in = 1.05 if self.jump_count == 1 else .08
        self.game.camera.shake_time = 0
        self.audio.stop()
        callback = getattr(self.game, "on_sound", None)
        if callback:
            callback("chase_quiet")
        self.events.append(("chase_quiet", self.time))

    def materialize(self):
        player = self.game.player
        direction = player.facing_direction
        for distance in (30, 36, 24, 42, 18):
            x = player.x - direction * distance
            if overlap_depth(self.game, x, player.y, self.rat.width, self.rat.height) < .02:
                self.rat.x, self.rat.y = x, player.y
                break
        self.rat.velocity_x = direction * 22
        self.rat.velocity_y = 0
        self.visible = True
        self.grace = max(self.grace, .4)
        self.sound("rat_screech")
        self.sound("chase_pulse")

    def update(self, delta_time):
        if self.distrust is not None:
            return self.distrust.update(delta_time)
        self.time += delta_time
        self.state_time += delta_time
        player, scene = self.game.player, self.scene
        if self.state == "dormant":
            if self.iteration == 1 and scene.active_data["id"].startswith("rat_chase_"):
                self.begin_chase()
            return False
        if self.state == "chase":
            self.grace = max(0, self.grace - delta_time)
            if self.reappear_in > 0:
                self.reappear_in = max(0, self.reappear_in - delta_time)
                if self.reappear_in <= 1e-6:
                    self.reappear_in = 0
                    self.materialize()
                return False
            self.run_clock += delta_time
            self.pursue(delta_time)
            if self.drop_room and scene.active_data["id"] == self.drop_room["id"]:
                marker = scene.puzzles.level_objects[self.drop_room["refs"]["drop"]]
                if scene.timeline == PRESENT and player.x >= marker.x - 4 and player.y <= marker.y + 20:
                    self.begin_fall(marker)
                    return True
            if self.grace == 0 and abs(player.x - (self.rat.x + 9)) < 4 and abs(player.y - self.rat.y) < 5:
                scene.respawn(self.game, "rat")
            return False
        if self.state == "last_words":
            dialogue = scene.dialogue
            dialogue.update(self.game, delta_time)
            if dialogue.finished:
                scene.dialogue = None
                scene.popup = False
            return True
        self.cinematic(delta_time)
        return True

    def pursue(self, delta_time):
        player, rat = self.game.player, self.rat
        direction = 1 if player.x > rat.x else -1
        rat.velocity_x = direction * 22
        rat.velocity_y = max(-43, rat.velocity_y - 58 * delta_time)
        motion = move_on_terrain(self.game, rat, rat.velocity_x * delta_time, rat.velocity_y * delta_time)
        if motion.wall_hit and motion.grounded:
            rat.velocity_y = 27
        if rat.y < player.y - 45 or abs(rat.x - player.x) > 130:
            self.materialize()

    def begin_fall(self, marker):
        self.audio.stop()
        self.sound("box_smash")
        self.scene.puzzles.drop_box()
        self.fall_origin = (self.game.player.x, self.game.player.y)
        self.drop_x = marker.x
        self.return_y = self.return_room["floor"]
        self.landing_x = self.return_room["left"] + min(50, (self.return_room["right"] - self.return_room["left"]) * .45)
        self.message = (self.landing_x - 13, self.return_y - 2)
        self.change("collapse")

    def cinematic(self, delta_time):
        player, rat = self.game.player, self.rat
        t = self.state_time
        if self.state == "collapse":
            player.x += (self.drop_x - player.x) * min(1, delta_time * 8)
            player.tilt = math.sin(t * 40) * .1
            if t >= .7:
                floor = self.scene.puzzles.level_objects[self.drop_room["refs"]["collapse"]]
                floor.enabled = False
                floor.timelines = tuple(phase for phase in floor.timelines if phase != PRESENT)
                # The drop punches through the copied room's ceiling. The reset
                # rebuilds its pristine authored roof along with everything else.
                for record in self.return_room["objects"]:
                    if record["type"] == "block" and record["x"] <= self.landing_x <= record["x"] + record["width"] and self.return_y + 15 < record["y"] < self.return_y + 50:
                        roof = self.scene.puzzles.level_objects[record["id"]]
                        roof.enabled = False
                        roof.timelines = tuple(phase for phase in roof.timelines if phase != PRESENT)
                self.visible = False
                self.fall_origin = (player.x, player.y)
                self.change("fall")
        elif self.state == "fall":
            player.x = self.fall_origin[0] + (self.landing_x - self.fall_origin[0]) * clamp(t / 1.8, 0, 1)
            player.y = max(self.return_y, self.fall_origin[1] - 36 * t * t)
            player.tilt = -.7 * min(1, t)
            if player.y <= self.return_y:
                player.grounded = True
                self.rat.x, self.rat.y = player.x - 30, self.return_y
                self.change("struggle")
        elif self.state == "struggle":
            player.tilt = -.7 + math.sin(t * 4) * .15
            if t >= 1.4:
                self.visible = True
                self.change("fatal_attack")
        elif self.state == "fatal_attack":
            rat.x += (player.x - 5 - rat.x) * min(1, delta_time * 12)
            rat.y = self.return_y + math.sin(clamp(t / .6, 0, 1) * math.pi) * 3
            if t >= .6:
                self.wounded = True
                rat.y = self.return_y
                player.tilt = -1
                self.sound("rat_gag")
                self.sound("muffled_heartbeat")
                self.change("dying")
        elif self.state == "dying":
            player.x += delta_time * .7
            player.tilt = -.9 + math.sin(t * 6) * .04
            if t >= 2:
                self.change("recognize")
        elif self.state == "recognize":
            player.facing_direction = -1
            player.tilt = -.7
            if t >= 2:
                self.change("clench")
        elif self.state == "clench":
            player.tilt = -.7 + math.sin(t * 18) * .08
            if t >= 1:
                if self.scene.timeline != PAST:
                    self.scene.puzzles.switch()
                self.visible = False
                self.ink = blood_strokes(*self.message)
                self.change("write")
        elif self.state == "write":
            self.message_progress = clamp(t / 9, 0, 1)
            target = writing_target(self.ink, self.message_progress)
            player.x, player.y = target[0] - 2, target[1] + 1
            player.facing_direction = 1
            player.tilt = -.2
            player.paw_targets = {1: target}
            if t >= 9:
                self.message_progress = 1
                self.game.loop_message = self.message
                player.paw_targets = {}
                player.y = self.return_y
                rat.x, rat.y = self.message[0] - 25, self.return_y
                self.visible = True
                self.change("approach")
        elif self.state == "approach":
            rat.x = min(self.message[0] - 17, rat.x + delta_time * 3)
            if t >= 3.7:
                self.change("last_words")
                self.scene.dialogue = Dialogue([("Rat", "Now I have it all.")], lambda: self.change("extract_pin"))
                self.scene.popup = True
        elif self.state == "extract_pin":
            if t <= delta_time + .001:
                self.pin_origin = (rat.x, rat.y)
                self.pin_target = player.x - 16
            p = clamp(t / .65, 0, 1)
            rat.x = self.pin_origin[0] + (self.pin_target - self.pin_origin[0]) * p
            rat.y = self.return_y + math.sin(p * math.pi) * 5
            player.tilt = -.7
            if p >= 1:
                rat.y = self.return_y
                self.wound_position = player.transform_point(.3, .7)
                self.button_position = self.wound_position
                self.sound("rat_land")
                self.change("extract_grip")
        elif self.state == "extract_grip":
            player.tilt = -.7 + math.sin(t * 26) * .035
            if t >= .7:
                self.sound("component_extract")
                self.pull_origin = self.wound_position
                self.pull_target = (player.x - 1, self.return_y + 9)
                self.change("extract_pull")
        elif self.state == "extract_pull":
            p = clamp(t / 1.15, 0, 1)
            player.tilt = -.7 + math.sin(t * 24) * .025 * (1 - p)
            self.button_position = tuple(a + (b - a) * p for a, b in zip(self.pull_origin, self.pull_target))
            if p >= 1:
                self.scene.button.eaten = self.scene.button_eaten = self.scene.time_unlocked = False
                self.extracted = self.frozen = True
                self.game.camera.shake_time = 0
                self.audio.stop()
                SceneAudio.freeze_world()
                self.change("freeze")
        elif self.state == "freeze" and t >= 2.6:
            self.restart_iteration()

    def restart_iteration(self):
        from levels.level2 import enter
        self.audio.stop()
        SceneAudio.release_world()
        document = second_iteration_document(self.document)
        self.game.story_iteration = 2
        self.game.loop_message = self.message
        enter(self.game, document=document)
        scene, player = self.game.dungeon, self.game.player
        self.game.enter_stage("dungeon")
        offset_x, offset_y = getattr(self.game, "first_swallow_offset", None) or (-4, 0)
        player.x, player.y = scene.button.x + offset_x, scene.button.y + offset_y
        player.velocity_x = player.velocity_y = player.tilt = player.sleep_amount = 0
        player.facing_direction = 1
        scene.pickup_origin = (player.x, player.y)
        scene.pickup_time = 1.15
        scene.button.eaten = True
        self.game.camera.x = player.x - self.game.camera.visible_width * .36
        self.game.camera.y = player.y - 8

    def camera(self, camera, delta_time):
        if self.distrust is not None:
            return self.distrust.camera(camera, delta_time)
        reduced = getattr(self.game, "preferences", {}).get("reduced_motion", False)
        if self.state == "chase":
            camera.shake_time = 0 if not self.visible or reduced else .22
            return False
        if not self.locked:
            return False
        if self.frozen:
            return True
        if self.state in ("extract_pin", "extract_grip", "extract_pull"):
            camera.zoom += (.36 - camera.zoom) * min(1, delta_time * 5)
            focus = self.game.player.x + 1
            camera.x += (focus - camera.visible_width * .5 - camera.x) * min(1, delta_time * 5)
            camera.y += (self.return_y - 5 - camera.y) * min(1, delta_time * 5)
        elif self.state in ("write", "approach", "last_words") and self.message:
            camera.zoom += (.75 - camera.zoom) * min(1, delta_time * 3)
            camera.x += (self.message[0] + 18.5 - camera.visible_width * .5 - camera.x) * min(1, delta_time * 4)
            camera.y += (self.return_y - 10 - camera.y) * min(1, delta_time * 4)
        else:
            follow_camera(self.game, camera, delta_time, zoom=.75, height=.35)
        camera.shake_time = .6 if self.state == "collapse" and not reduced else 0
        return True

    def draw_stage(self, canvas):
        if self.distrust is None:
            from vents import draw_vent
            for room in self.scene.layout:
                if room["id"] in ("restoration", "loop_restoration"):
                    draw_vent(canvas, room["left"] + 63, room["floor"] + 12)
        if self.state == "collapse":
            for index in range(5):
                x = self.drop_x - 9 + index * 4
                depth = self.state_time / .7 * (2 + index % 3)
                canvas.line(x, self.fall_origin[1], x + 1, self.fall_origin[1] - depth, (38, 42, 42))
        elif self.state == "fall":
            for index in range(7):
                x = self.drop_x - 10 + index * 3 + math.sin(index) * self.state_time
                y = self.fall_origin[1] - 4 - (26 + index) * self.state_time ** 2
                canvas.polygon([(x, y), (x + 2, y + 1), (x + 3, y - 1), (x + .5, y - 2)], (100, 112, 109))
        if self.message and self.message_progress > 0:
            if not self.ink:
                self.ink = blood_strokes(*self.message)
            count = int(self.message_progress * len(self.ink)) if self.state == "write" else len(self.ink)
            for start, end in self.ink[:count]:
                canvas.rectangle(start[0], start[1], .34, .34, (134, 31, 35))
            if self.state == "write":
                start, end = self.ink[min(count, len(self.ink) - 1)]
                paw = writing_target(self.ink, self.message_progress)
                canvas.line(*start, *paw, (153, 38, 39))
        if self.wounded:
            player = self.game.player
            canvas.ellipse(player.x + 1, self.return_y + .2, 2.5, .4, (107, 24, 29))
        if self.visible and self.started:
            draw_running_rat(canvas, self.rat.x, self.rat.y, self.state_time if self.state == "extract_pin" else self.run_clock,
                             self.state in ("chase", "fatal_attack", "extract_pin"),
                             direction=1 if self.game.player.x >= self.rat.x else -1)
        if self.state in ("extract_grip", "extract_pull") or self.extracted:
            player = self.game.player
            wound = self.wound_position
            button = self.button_position
            # One paw pins the cat; the other unmistakably draws the component
            # from its abdomen to an outstretched hand, away from the fur.
            for shoulder, target, bend in (((self.rat.x + 10, self.rat.y + 4), (player.x + 1, player.y + 2.2), 1),
                                            ((self.rat.x + 12, self.rat.y + 4.5), button, -1)):
                elbow, hand = solve_limb(shoulder, target, 4.5, 4.5, bend=bend)
                for start, end, color in ((shoulder, elbow, (145, 105, 73)), (elbow, hand, (172, 126, 87))):
                    dx, dy = end[0] - start[0], end[1] - start[1]
                    length = max(.001, math.hypot(dx, dy))
                    nx, ny = -dy / length * .18, dx / length * .18
                    canvas.polygon([(start[0] + nx, start[1] + ny), (end[0] + nx, end[1] + ny),
                                    (end[0] - nx, end[1] - ny), (start[0] - nx, start[1] - ny)], color)
                canvas.circle(*elbow, .24, (172, 126, 87))
            canvas.circle(*button, .4, (183, 132, 92))
            canvas.line(wound[0] - .5, wound[1], wound[0] + .6, wound[1] + .2, (138, 24, 30))
            if self.state == "extract_pull" or self.extracted:
                if self.state == "extract_pull" and self.state_time < .45:
                    canvas.line(*wound, *button, (127, 28, 32), .7)
                canvas.circle(*button, 1.7, (91, 219, 187), .16)
                canvas.circle(*button, .95, (29, 79, 72))
                canvas.circle(*button, .7, (157, 250, 208))
                canvas.line(button[0] - .5, button[1], button[0] + .5, button[1], (237, 255, 231))
                for side in (-1, 1):
                    canvas.line(button[0] + side * .85, button[1] - .35,
                                button[0] + side * .45, button[1] - .8, (201, 150, 105))
            else:
                canvas.circle(*button, .65, (143, 232, 187), .25)

        if self.distrust is not None:
            self.distrust.draw(canvas)

    def draw_overlay(self, canvas):
        if self.distrust is not None:
            self.distrust.draw_overlay(canvas)
        if self.frozen:
            if self.state_time < .7:
                return
            if not getattr(self.game, "preferences", {}).get("reduced_motion"):
                canvas.distort_rows(self.state_time * 3, strength=clamp((self.state_time - .7) / .8, 0, 1))
            t = self.state_time
            if t < 1.8:
                for index in range(7):
                    y = canvas.y + canvas.world_height * ((index * .137 + t * .04) % 1)
                    offset = math.sin(index * 17 + t * 9) * t * .5
                    canvas.line(canvas.x, y, canvas.x + canvas.world_width, y + offset, (197, 223, 217), min(.35, t * .15))
                canvas.tint((13, 22, 26), min(.5, t * .25))
            alpha = clamp((t - 1.5) / .85, 0, 1)
            canvas.rectangle(canvas.x, canvas.y, canvas.world_width, canvas.world_height, (0, 0, 0), alpha)
