"""Rat pursuit, the fatal return, and the spatially copied second iteration."""

from copy import deepcopy
import math

from collisions import move_on_terrain, overlap_depth, support_height
from entities import Entity
from helpers import PAST, PRESENT, clamp, follow_camera
from mechanics import Dialogue
from rat_poses import draw_running_rat
from render import lettering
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
        self.wounded = self.extracted = False
        self.message = getattr(game, "loop_message", None)
        self.stage = game.add(ChaseStage(self))
        if self.drop_room:
            marker = scene.puzzles.level_objects[self.drop_room["refs"]["drop"]]
            marker.dead = True

    @property
    def locked(self):
        return self.state not in ("dormant", "chase")

    def change(self, state):
        self.state, self.state_time = state, 0
        if self.locked:
            self.game.player.velocity_x = self.game.player.velocity_y = 0

    def sound(self, name):
        self.events.append((name, self.time))
        self.audio.play(name)

    def begin_chase(self):
        if self.started or self.iteration != 1:
            return
        self.started = self.visible = True
        self.scene.rat_hostile = self.scene.rat_can_time_travel = True
        self.rat = self.scene.betrayal.rat
        self.rat.width, self.rat.height = 11, 7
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
                if player.x >= marker.x - 4 and player.y <= marker.y + 20:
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
        self.message = (marker.x - 13, self.return_y + 1)
        self.change("collapse")

    def cinematic(self, delta_time):
        player, rat = self.game.player, self.rat
        t = self.state_time
        if self.state == "collapse":
            player.x += (self.drop_x - player.x) * min(1, delta_time * 8)
            player.tilt = math.sin(t * 40) * .1
            if t >= .7:
                floor = self.scene.puzzles.level_objects[self.drop_room["refs"]["collapse"]]
                floor.enabled, floor.timelines = False, ()
                # The drop punches through the copied room's ceiling. The reset
                # rebuilds its pristine authored roof along with everything else.
                for record in self.return_room["objects"]:
                    if record["type"] == "block" and record["x"] <= self.drop_x <= record["x"] + record["width"] and self.return_y + 15 < record["y"] < self.return_y + 50:
                        roof = self.scene.puzzles.level_objects[record["id"]]
                        roof.enabled, roof.timelines = False, ()
                self.visible = False
                self.fall_origin = (player.x, player.y)
                self.change("fall")
        elif self.state == "fall":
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
                self.change("write")
        elif self.state == "write":
            self.message_progress = clamp(t / 6, 0, 1)
            player.x = self.message[0] + self.message_progress * 25
            player.facing_direction = 1
            player.tilt = -.6 + math.sin(t * 8) * .04
            if t >= 6:
                self.game.loop_message = self.message
                rat.x, rat.y = player.x - 34, self.return_y
                self.visible = True
                self.change("approach")
        elif self.state == "approach":
            rat.x = min(player.x - 12, rat.x + delta_time * 6)
            if t >= 3.7:
                self.change("last_words")
                self.scene.dialogue = Dialogue([("Rat", "Now I have it all.")], lambda: self.change("extract"))
                self.scene.popup = True
        elif self.state == "extract":
            rat.x += (player.x - 6 - rat.x) * min(1, delta_time * 6)
            if t >= .9:
                self.scene.button.eaten = self.scene.button_eaten = self.scene.time_unlocked = False
                self.extracted = self.frozen = True
                self.game.camera.shake_time = 0
                self.audio.stop()
                self.change("freeze")
        elif self.state == "freeze" and t >= 2.6:
            self.restart_iteration()

    def restart_iteration(self):
        from levels.level2 import enter
        self.audio.stop()
        document = second_iteration_document(self.document)
        self.game.story_iteration = 2
        self.game.loop_message = self.message
        enter(self.game, document=document)
        scene, player = self.game.dungeon, self.game.player
        self.game.enter_stage("dungeon")
        player.x, player.y = scene.button.button_x - 4, scene.button.y
        player.velocity_x = player.velocity_y = player.tilt = player.sleep_amount = 0
        player.facing_direction = 1
        scene.pickup_origin = (player.x, player.y)
        scene.pickup_time = 1.15
        scene.button.eaten = True
        self.game.camera.x = player.x - self.game.camera.visible_width * .36
        self.game.camera.y = player.y - 8

    def camera(self, camera, delta_time):
        reduced = getattr(self.game, "preferences", {}).get("reduced_motion", False)
        if self.state == "chase":
            camera.shake_time = 0 if not self.visible or reduced else .22
            return False
        if not self.locked:
            return False
        if self.frozen:
            return True
        follow_camera(self.game, camera, delta_time, zoom=.75, height=.35)
        camera.shake_time = .6 if self.state == "collapse" and not reduced else 0
        return True

    def draw_stage(self, canvas):
        if self.message and self.message_progress > 0:
            x, y = self.message
            count = int(28 * self.message_progress)
            lettering(canvas, "DON'T TRUST HIM."[:count], x, y + 3, (134, 31, 35), .4)
            lettering(canvas, "KEEP IT ALIVE."[:max(0, count - 15)], x, y, (134, 31, 35), .4)
        if self.wounded:
            player = self.game.player
            canvas.ellipse(player.x + 1, self.return_y + .2, 2.5, .4, (107, 24, 29))
        if self.visible and self.started:
            draw_running_rat(canvas, self.rat.x, self.rat.y, self.run_clock,
                             self.state == "chase" or self.state == "fatal_attack")
        if self.state == "extract":
            player = self.game.player
            t = clamp(self.state_time / .9, 0, 1)
            canvas.line(self.rat.x + 12, self.rat.y + 3, player.x + 1, player.y + 1, (136, 96, 65))
            canvas.circle(player.x + 1 - t * 4, player.y + 1 + t * 3, .7, (151, 231, 196))

    def draw_overlay(self, canvas):
        if self.frozen:
            if not getattr(self.game, "preferences", {}).get("reduced_motion"):
                canvas.distort_rows(self.state_time * 12)
            alpha = clamp((self.state_time - 1.2) / 1, 0, 1)
            canvas.rectangle(canvas.x, canvas.y, canvas.world_width, canvas.world_height, (0, 0, 0), alpha)
