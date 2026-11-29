"""The warning confrontation and the rat's increasingly defensive encounters."""

import math

from entities import Entity, Rat
from helpers import clamp, follow_camera
from mechanics import Dialogue
from vents import draw_vent, climb_pose
from scene_audio import SceneAudio


RAT_ENCOUNTERS = {
    "independent_lab_2": [
        ("Rat", "You've barely looked at me since that room."),
        ("Cat", "Stay there."),
        ("Rat", "All right. Just tell me what you think I did."),
        ("Cat", "I don't know."),
        ("Rat", "Then why are you so afraid of me?"),
    ],
    "independent_lab_4": [
        ("Rat", "I've been thinking about the message."),
        ("Rat", "Someone wanted you to find it."),
        ("Cat", "Someone?"),
        ("Rat", "The spider can get into every part of this place. Places neither of us can reach."),
        ("Cat", "You think it wrote that?"),
        ("Rat", "I think it wanted us apart."),
    ],
    "independent_lab_6": [
        ("Rat", "You still think that warning was about me."),
        ("Cat", "It said not to trust you."),
        ("Rat", "And now you're on your own, while that machine is still out there."),
        ("Rat", "It put that there. It knew you'd believe it."),
        ("Cat", "You don't know that."),
        ("Rat", "Then why would it want you keeping it alive?"),
    ],
}


class DistrustStory:
    def __init__(self, scene, game, message):
        self.scene, self.game, self.message = scene, game, message
        self.room = next(room for room in scene.layout if room["id"] == "restoration")
        marker = self.room.get("refs", {}).get("warning_escape")
        self.exit = scene.puzzles.level_objects.get(marker) if marker else None
        if self.exit is None:
            self.exit = Entity(self.room["left"] + 63, self.room["floor"] + 12)
        self.exit.dead = True
        self.audio = SceneAudio(game)
        self.cover_start = None
        self.destination_vent = None
        self.destination_start = None
        self.state = "explore"
        self.state_time = self.time = 0
        self.seen = bool(getattr(game, "warning_seen", False))
        self.encounters = set(getattr(game, "rat_encounters", []))
        self.visible = False
        self.rat = Rat(scene.puzzles, self.room["left"] + 5, self.room["floor"], sleeping=False)
        self.npcs = {}
        self.npc_phases = {}
        self.current_encounter = None
        self.scene.rat_hostile = self.scene.rat_can_time_travel = False
        if self.seen:
            self.open_branch()

    @property
    def locked(self):
        return self.state != "explore"

    def open_branch(self):
        barrier = self.scene.puzzles.level_objects.get("distrust_branch_entry")
        if barrier:
            barrier.enabled, barrier.timelines = False, ()

    def change(self, state):
        self.state, self.state_time = state, 0
        if self.locked:
            self.game.player.velocity_x = self.game.player.velocity_y = 0
        if state == "back_away":
            self.retreat_x = min(self.exit.x - 5, self.game.player.x + 5)

    def talk(self, lines, next_state, encounter=None):
        def finish():
            if encounter:
                self.encounters.add(encounter)
                self.game.rat_encounters = sorted(self.encounters)
                self.game._last_saved_checkpoint = None
            self.change(next_state)
        self.change("dialogue")
        self.scene.dialogue = Dialogue(lines, finish)
        self.scene.popup = True

    def update(self, delta_time):
        self.time += delta_time
        self.state_time += delta_time
        player = self.game.player
        if self.state == "explore":
            if not self.seen and self.message and self.scene.active_data["id"] == "restoration":
                if player.x >= self.message[0] + 4 and abs(player.y - self.room["floor"]) < 1:
                    self.scene.puzzles.drop_box()
                    player.facing_direction = -1
                    self.change("stare")
                    return True
            self.update_encounters()
            return self.locked
        if self.state == "dialogue":
            dialogue = self.scene.dialogue
            dialogue.update(self.game, delta_time)
            if dialogue.finished:
                self.scene.dialogue = None
                self.scene.popup = False
            return True
        t = self.state_time
        if self.state == "stare" and t >= .8:
            self.talk([("Cat", "Rat?")], "rat_enter")
        elif self.state == "rat_enter":
            self.visible = True
            target = self.message[0] - 14
            self.rat.x = min(target, self.rat.x + delta_time * 8)
            if self.rat.x >= target:
                self.change("examine")
        elif self.state == "examine" and t >= .9:
            self.talk([("Rat", "Interesting.")], "silence")
        elif self.state == "silence" and t >= 2.6:
            self.talk([("Rat", "How many times have we had this conversation?")], "back_away")
        elif self.state == "back_away":
            player.facing_direction = -1
            player.tilt = -.08
            player.velocity_x = 5
            player.move(min(max(0, self.retreat_x - player.x), delta_time * 5), 0)
            if player.x >= self.retreat_x - .1 or t >= 1.2:
                self.change("rat_approach")
        elif self.state == "rat_approach":
            self.rat.x = min(player.x - 14, self.rat.x + delta_time * 3)
            if t >= 1.4:
                player.facing_direction = 1
                player.tilt = 0
                self.change("escape")
        elif self.state == "escape":
            player.velocity_x = 28
            player.move(delta_time * 28, 0)
            if player.x >= self.exit.x - 1 or t >= 2:
                self.change("vent_climb")
        elif self.state == "vent_climb":
            y = min(self.exit.y - 2, player.y + delta_time * 7)
            climb_pose(player, self.exit.x, y, self.time)
            if y >= self.exit.y - 2:
                self.change("vent_rip")
        elif self.state == "vent_rip":
            player.paw_targets = {1: (self.exit.x + 2 + math.sin(t * 14), self.exit.y + 2)}
            if t >= .9:
                self.audio.play("vent_break")
                self.cover_start = self.time
                self.change("vent_enter")
        elif self.state == "vent_enter":
            player.x = self.exit.x - 3 + clamp(t, 0, 1) * 6
            player.y = self.exit.y - 1
            player.sleep_amount = .4
            if t >= 1:
                player.paw_targets = {}
                player.wall_contact = 0
                self.change("exit_fade")
        elif self.state == "exit_fade" and t >= .35:
            destination = next(room for room in self.scene.layout if room["id"] == "independent_lab_1")
            self.scene.puzzles.respawn(self.game, tuple(destination["checkpoint"]))
            self.game.player.grounded = False
            self.game.player.sleep_amount = 0
            self.destination_vent = (player.x - 3, destination["floor"] + 16)
            self.destination_start = self.time
            player.y = destination["floor"] + 14
            self.audio.play("vent_break")
            self.scene.locate(self.game)
            self.seen = self.game.warning_seen = True
            self.game._last_saved_checkpoint = None
            self.visible = False
            self.open_branch()
            self.game.camera.x = player.x - self.game.camera.visible_width * .36
            self.game.camera.y = player.y - 8
            self.change("entry_fade")
        elif self.state == "entry_fade":
            floor = self.scene.active_data["floor"]
            player.y = max(floor, floor + 14 - 20 * t * t)
            player.tilt = math.sin(t * 8) * .08
            if t >= .95:
                player.y, player.tilt = floor, 0
                player.grounded = True
                self.change("explore")
        return True

    def update_encounters(self):
        identifier = self.scene.active_data["id"]
        if not self.seen or identifier not in RAT_ENCOUNTERS:
            return
        room = self.scene.active_data
        if identifier not in self.npcs:
            anchor = self.scene.puzzles.level_objects[room["refs"]["rat"]]
            self.npcs[identifier] = Rat(self.scene.puzzles, anchor.x, anchor.y, sleeping=False)
            self.npc_phases[identifier] = self.scene.timeline
        rat = self.npcs[identifier]
        if self.scene.timeline != self.npc_phases[identifier]:
            return
        player = self.game.player
        if identifier not in self.encounters and abs(player.x - rat.x) < 16 and abs(player.y - rat.y) < 6:
            self.current_encounter = identifier
            self.talk(RAT_ENCOUNTERS[identifier], "explore", encounter=identifier)

    def camera(self, camera, delta_time):
        if not self.locked:
            return False
        if self.current_encounter:
            rat = self.npcs[self.current_encounter]
            focus = (self.game.player.x + rat.x + 6) / 2
        elif self.state in ("exit_fade", "entry_fade"):
            follow_camera(self.game, camera, delta_time, zoom=.75)
            return True
        else:
            focus = self.message[0] + 8
        camera.zoom += (.65 - camera.zoom) * min(1, delta_time * 3)
        camera.x += (focus - camera.visible_width * .5 - camera.x) * min(1, delta_time * 4)
        camera.y += (self.game.player.y - 9 - camera.y) * min(1, delta_time * 4)
        camera.shake_time = 0
        return True

    def draw(self, canvas):
        draw_vent(canvas, self.exit.x, self.exit.y, opened=self.seen or self.cover_start is not None,
                  cover_time=(self.time - self.cover_start) if self.cover_start is not None and self.time - self.cover_start < 2 else None)
        if self.destination_vent:
            dx, dy = self.destination_vent
            draw_vent(canvas, dx, dy, opened=True,
                      cover_time=(self.time - self.destination_start) if self.destination_start is not None and self.time - self.destination_start < 2 else None)
        if self.visible:
            examining = self.state in ("examine", "silence")
            height = 14 if examining else 17
            bob = abs(math.sin(self.time * 9)) * .2 if self.state in ("rat_enter", "rat_approach") else 0
            self.rat.draw(self.game, canvas, frame=("wake", 0), bounds=(self.rat.x, self.rat.y + bob, 13, height))
        identifier = self.scene.active_data["id"]
        if identifier in self.npcs and self.scene.timeline == self.npc_phases[identifier]:
            self.npcs[identifier].draw(self.game, canvas)

    def draw_overlay(self, canvas):
        if self.state in ("exit_fade", "entry_fade"):
            alpha = clamp(self.state_time / .35, 0, 1) if self.state == "exit_fade" else 1 - clamp(self.state_time / .55, 0, 1)
            canvas.rectangle(canvas.x, canvas.y, canvas.world_width, canvas.world_height, (0, 0, 0), alpha)


def preview_iteration(game):
    from editor.level_data import read_document
    from levels.level2 import enter
    from story_chase import second_iteration_document
    document = second_iteration_document(read_document())
    room = next(room for room in document["levels"] if room["id"] == "restoration")
    game.story_iteration = 2
    game.loop_message = (room["left"] + min(50, (room["right"] - room["left"]) * .45) - 13, room["floor"] - 2)
    enter(game, document=document)


def preview_warning(game):
    game.warning_seen = False
    game.rat_encounters = []
    preview_iteration(game)
    scene = game.dungeon
    scene.preview_level(game, "restoration")
    game.player.x = game.loop_message[0] + 4
    game.player.y = scene.active_data["floor"]
    game.player.grounded = True
    game.camera.x = game.player.x - game.camera.visible_width * .36
    game.camera.y = game.player.y - 8


def preview_branch(game, identifier):
    game.warning_seen = True
    game.rat_encounters = []
    preview_iteration(game)
    game.dungeon.preview_level(game, identifier)
    game.dungeon.puzzles.reset_level(game.dungeon.active_data, "moss")
