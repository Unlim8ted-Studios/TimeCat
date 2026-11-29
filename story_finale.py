"""Acts VIII–XII: protection battles, the recording, and the unobserved repair.

Machine anchors and room shells are editor-owned. E disables an adjacent active
machine; a plate or external signal named '<room>_stop_<index>' also disables it.
The final puzzle uses G to regurgitate, and separate E actions to pick up, place,
and send the button. CREDITS is intentionally editable without invented names.
"""
import math
from types import SimpleNamespace

from entities import Entity, MechanicalSpider, Rat
from helpers import clamp, follow_camera, PRESENT
from mechanics import Dialogue
from render import lettering
from scene_audio import SceneAudio
from story_art import SceneView, SurveillanceFilm, RotatingIsland


CREDITS = ("TIMECAT", "AN ASCIICAT GAME", "MADE WITH PYTHON", "THANK YOU FOR PLAYING")
FIGHT_ROOMS = ("interference", "temporal_core")


class ProtectionFight:
    def __init__(self, owner, data):
        self.owner, self.game, self.scene, self.data = owner, owner.game, owner.scene, data
        self.core = data["id"] == "temporal_core"
        floor_record = next(record for record in data["objects"] if record["id"] == data["id"] + "_floor")
        floor = self.scene.puzzles.level_objects[floor_record["id"]]
        floor.timelines = tuple(floor_record.get("timelines", ("lab", "moss")))
        floor.enabled = self.scene.timeline in floor.timelines
        self.goal = 6 if self.core else 3
        self.progress = self.reported = 0
        self.disabled = set()
        self.time = self.attack_clock = self.danger = self.invulnerability = 0
        self.health, self.spider_health = 5, 6
        self.target = self.game.player.x
        self.attack_resolved = False
        self.machines = [self.scene.puzzles.level_objects[data["refs"]["machine_" + str(i)]] for i in range(3)]
        self.machine_heights = []
        for marker in self.machines:
            record = next(record for record in data["objects"] if record["id"] == marker.editor_id)
            marker.y = record["y"]
            self.machine_heights.append(record["y"] - data["floor"])
        for i in range(3): self.scene.puzzles.external_signals[data["id"] + "_stop_" + str(i)] = False
        self.pose = SimpleNamespace(scene=self.scene, phase=2, floor=data["floor"], time=0,
                                    state="combat", leg_health=[2] * 8, leg_flash=[0] * 8,
                                    exposed=0, attack="stab", attack_time=0, telegraph=1.5, target_x=self.target)
        self.spider = MechanicalSpider(self.pose)
        self.spider.center_x, self.spider.center_y = data["left"] + 210, data["floor"] + 27
        self.rat = Rat(self.scene.puzzles, data["left"] + 40, data["floor"], sleeping=False)
        self.islands = []
        if self.core:
            for i in range(6):
                self.islands.append(self.game.add(RotatingIsland(data["left"] + 44 + i * 76, data["floor"])))

    def activate_islands(self):
        floor = self.scene.puzzles.level_objects[self.data["id"] + "_floor"]
        floor.enabled, floor.timelines = False, ()
        for island in self.islands: island.enabled = True

    def tick_islands(self, delta_time, collapse=False):
        for i, island in enumerate(self.islands):
            if island.enabled:
                sink = self.owner.state_time * (5 + i) if collapse else 0
                island.tick(self.game.player, self.time, i, sink)

    def step(self, delta_time):
        self.time += delta_time
        self.pose.time = self.time
        self.invulnerability = max(0, self.invulnerability - delta_time)
        self.tick_islands(delta_time)
        player = self.game.player
        if self.core and any(island.enabled for island in self.islands):
            for marker, offset in zip(self.machines, self.machine_heights):
                tops = [island.surface_height(marker.x) for island in self.islands]
                marker.y = next((value + offset for value in tops if value is not None), self.data["floor"] + offset)
            tops = [island.surface_height(self.rat.x + 6) for island in self.islands]
            self.rat.y = next((value for value in tops if value is not None), self.data["floor"])
        self.spider.center_x += (player.x + 48 - self.spider.center_x) * min(1, delta_time * .3)
        self.spider.center_x = clamp(self.spider.center_x, self.data["left"] + 85, self.data["right"] - 70)
        self.spider.center_y = self.data["floor"] + 24 + math.sin(self.time * 2) * 3
        self.attack_clock += delta_time
        self.pose.attack_time = self.attack_clock
        if self.attack_clock >= 3.2:
            self.attack_clock = 0
            self.target, self.attack_resolved = player.x + 2, False
        self.pose.target_x = self.target
        if self.attack_clock >= self.pose.telegraph and not self.attack_resolved:
            self.attack_resolved = True
            if abs(player.x + 2 - self.target) < 5 and player.y < self.data["floor"] + 5 and not self.invulnerability:
                self.health -= 1
                self.invulnerability = 1.3
                player.velocity_y = 15
                self.owner.audio.play("box_smash")
        active = [i for i in range(3) if i not in self.disabled]
        if active:
            target = self.machines[active[0]]
            self.rat.x += (target.x - 8 - self.rat.x) * min(1, delta_time * .9)
        for i in active:
            marker = self.machines[i]
            signal = self.data["id"] + "_stop_" + str(i)
            near = abs(player.x - marker.x) < 10 and abs(player.y - marker.y) < 14
            if self.scene.puzzles.signal(signal) or (near and self.game.key_pressed("e")):
                self.disabled.add(i)
                self.progress += 1
                self.scene.puzzles.external_signals[signal] = True
                self.owner.audio.play("dial_click")
                break
        self.danger += delta_time * (3 - len(self.disabled)) / 3
        if self.danger >= 8:
            self.danger = 0
            self.spider_health -= 1
            self.owner.audio.play("electronics")
        if self.game.key_pressed("j"):
            self.owner.audio.play("electronics")  # Clawing never advances a kill objective.
        if self.health <= 0 or self.spider_health <= 0 or player.y < self.data["floor"] - 40:
            self.scene.respawn(self.game, "boss")
            return "failed"
        return "progress" if self.progress != self.reported else None

    def draw(self, canvas):
        self.spider.draw(self.game, canvas)
        walking = self.owner.state in ("aftermath", "spider_escape")
        frame = ("wake", 0) if walking else ("lever", int(self.time * 4) % 4)
        self.rat.draw(self.game, canvas, frame=frame,
                      bounds=(self.rat.x, self.rat.y + (abs(math.sin(self.time * 10)) * .3 if walking else 0), 13, 17))
        for i, marker in enumerate(self.machines):
            off = i in self.disabled
            color = (94, 205, 151) if off else (228, 104, 64)
            canvas.rectangle(marker.x - 2, marker.y, 5, 5, (43, 66, 73))
            canvas.circle(marker.x + .5, marker.y + 3, .7, color)
            if not off:
                canvas.line(marker.x, marker.y + 5, self.spider.center_x, self.spider.center_y, color, .15 + self.danger / 30)


class FinaleStage(Entity):
    def __init__(self, owner):
        super().__init__(owner.game.world_left, -1000, owner.game.world_right - owner.game.world_left, 2000, 7)
        self.owner = owner

    def draw(self, game, canvas):
        if self.owner.active or (self.owner.state == "aftermath" and self.owner.fight is not None):
            self.owner.draw_stage(canvas)


class FinaleStory:
    def __init__(self, scene, game):
        self.scene, self.game = scene, game
        self.rooms = {room["id"]: room for room in scene.layout if room["id"] in (*FIGHT_ROOMS, "surveillance")}
        self.state, self.section = "idle", None
        self.time = self.state_time = 0
        self.fight = None
        self.audio = SceneAudio(game)
        self.film = SurveillanceFilm(game, scene)
        self.progress = dict(getattr(game, "finale_progress", {}))
        self.recording_seen = self.progress.get("recording_seen", False)
        self.button_state = self.progress.get("button_state", "inside")
        self.button_pos = self.progress.get("button_pos")
        self.restored = self.progress.get("restored", False)
        self.film_events = set()
        self.ending_idle = 0
        self.fizzle = 0
        self.stage = game.add(FinaleStage(self))
        if getattr(game, "story_iteration", 1) == 2 and "interference" in self.rooms:
            barrier = scene.puzzles.level_objects.get("independent_lab_end")
            if barrier: barrier.enabled, barrier.timelines = False, ()

    @property
    def active(self):
        return getattr(self.game, "story_iteration", 1) == 2 and (self.scene.active_data["id"] in self.rooms or self.state in ("core_jump", "surveillance_wake"))

    @property
    def locked(self):
        return self.active and self.state not in ("combat", "core_escape", "aftermath", "room_free", "trapped")

    @property
    def intentional_trap(self):
        return self.active and (self.section == "surveillance" or self.scene.active_data["id"] == "surveillance")

    def keep(self):
        self.progress.update(recording_seen=self.recording_seen, button_state=self.button_state,
                             button_pos=self.button_pos, restored=self.restored)
        self.game.finale_progress = dict(self.progress)
        self.game._last_saved_checkpoint = None

    def change(self, state):
        self.state, self.state_time = state, 0
        if self.locked:
            self.game.player.velocity_x = self.game.player.velocity_y = 0
        if state == "ending":
            self.audio.music("BeachDance-full-sad.wav", .45)

    def talk(self, lines, next_state):
        self.change("dialogue")
        self.scene.dialogue = Dialogue(lines, lambda: self.change(next_state))
        self.scene.popup = True

    def retry(self):
        self.audio.stop()
        if self.fight:
            for island in self.fight.islands:
                island.dead, island.enabled = True, False
        self.fight = None
        self.section, self.state = None, "idle"
        self.game.player.paw_targets = {}
        self.game.player.curl_amount = 0

    def enter(self, identifier):
        self.section = identifier
        self.scene.rat_hostile = self.scene.rat_can_time_travel = False
        if identifier in FIGHT_ROOMS:
            self.fight = ProtectionFight(self, self.rooms[identifier])
            if identifier == "interference" and self.progress.get("interference_done"):
                self.open_exit()
                self.fight.pose.state = "aftermath"
                self.change("aftermath")
                return
            self.audio.music("LabBossLoop.wav")
            self.talk([("Cat", "No! Stop! I'm trying to help you!"),
                       ("Rat", "What are you waiting for?")] if identifier == "interference" else
                      [("Rat", "Get clear of the machinery! I'll bring it down!"),
                       ("Cat", "Don't hurt it!")], "combat")
        else:
            self.enter_surveillance()

    def enter_surveillance(self):
        self.section = "surveillance"
        self.audio.stop_music()
        self.audio.stop()
        self.game.camera.shake_time = 0
        if self.restored:
            self.apply_restoration()
            self.change("trapped")
        else:
            self.audio.play("distant_fighting", loops=-1)
            self.change("room_free")
        if self.button_state != "inside":
            self.scene.button_eaten = self.scene.time_unlocked = False
        if self.button_state == "held":
            self.button_state = "floor"
        if self.button_state == "floor" and self.button_pos is None:
            box = self.anchor("timebox")
            self.button_pos = [box.x - 8, box.y]

    def open_exit(self):
        data = self.rooms[self.section]
        wall = self.scene.puzzles.level_objects[data["refs"]["exit"]]
        wall.enabled, wall.timelines = False, ()

    def anchor(self, name):
        return self.scene.puzzles.level_objects[self.rooms["surveillance"]["refs"][name]]

    def update(self, delta_time):
        if not self.active:
            if self.state == "aftermath" and self.fight is not None:
                self.fight.rat.x += delta_time * 14
                self.fight.time += delta_time
            return False
        self.time += delta_time
        self.state_time += delta_time
        identifier = self.scene.active_data["id"]
        if identifier != self.section and self.state not in ("core_jump", "surveillance_wake"):
            self.enter(identifier)
        player = self.game.player
        t = self.state_time
        if self.state == "dialogue":
            dialogue = self.scene.dialogue
            dialogue.update(self.game, delta_time)
            if dialogue.finished:
                self.scene.dialogue, self.scene.popup = None, False
            return True
        if self.state in ("combat", "core_escape"):
            return self.update_fight(delta_time)
        if self.state == "spider_escape":
            self.fight.pose.attack = None
            self.fight.spider.center_x += delta_time * 22
            self.fight.spider.center_y += delta_time * 9
            if t >= 2.5:
                self.audio.play("explosion")
                self.open_exit()
                self.progress["interference_done"] = True
                self.keep()
                self.fight.pose.state = "aftermath"
                self.audio.stop_music()
                self.change("aftermath")
            return True
        if self.state == "aftermath":
            self.fight.rat.x += delta_time * 14
            self.fight.time += delta_time
            return False
        if self.state == "core_jump":
            self.fight.time += delta_time
            self.fight.tick_islands(delta_time, collapse=True)
            room = self.rooms["surveillance"]
            p = clamp(t / 1.8, 0, 1)
            player.x = self.jump_origin[0] + (room["left"] + 24 - self.jump_origin[0]) * p
            player.y = self.jump_origin[1] + (room["floor"] - self.jump_origin[1]) * p + math.sin(p * math.pi) * 15
            if p >= 1:
                self.scene.puzzles.reset_level(room, PRESENT)
                self.scene.locate(self.game)
                self.section = "surveillance"
                self.progress["core_done"] = True
                self.audio.stop_music()
                self.audio.stop()
                self.audio.play("distant_fighting", loops=-1)
                self.game.camera.shake_time = 0
                player.grounded = True
                self.change("surveillance_wake")
            return True
        if self.state == "surveillance_wake":
            player.tilt = -.6 * max(0, 1 - t)
            if t >= 1:
                self.change("room_free")
                self.keep()
            return True
        if self.state == "room_free":
            return self.update_room()
        if self.state == "recording":
            for threshold, event in ((10, "alarm"), (16, "explosion")):
                if t >= threshold and event not in self.film_events:
                    self.film_events.add(event)
                    self.audio.play(event)
            if t >= self.film.duration:
                self.audio.stop()
                self.recording_seen = True
                self.change("screen_stare")
            return True
        if self.state == "screen_stare":
            if t >= 1.8:
                self.audio.play("distant_fighting", loops=-1)
                self.change("room_free")
                self.keep()
            return True
        if self.state == "regurgitate":
            player.eating_time = max(0, 1.5 - t)
            player.tilt = math.sin(t * 16) * .14
            if t >= 1.5:
                player.tilt = player.eating_time = 0
                self.button_state = "floor"
                room = self.rooms["surveillance"]
                self.button_pos = [clamp(player.x + 5, room["left"] + 10, room["right"] - 10), room["floor"] + .4]
                self.scene.button_eaten = self.scene.time_unlocked = False
                self.change("room_free")
                self.keep()
            return True
        if self.state == "return_button":
            if t >= 6:
                self.audio.stop()
                self.audio.stop_music()
                self.change("repair")
            return True
        if self.state == "repair":
            if t >= 2.5:
                player.facing_direction = -1
            if t >= 4.5:
                self.restored = True
                self.apply_restoration()
                self.change("trapped")
                self.keep()
            return True
        if self.state == "trapped":
            self.fizzle = max(0, self.fizzle - delta_time)
            if self.game.key_pressed("f") or self.game.key_pressed("q"):
                self.fizzle = .25
            player.tilt = math.sin(self.fizzle * 30) * .06 if self.fizzle else 0
            near = abs(player.x - self.anchor("terminal").x) < 12
            self.ending_idle = self.ending_idle + delta_time if near and abs(player.velocity_x) < 1 else 0
            if t >= 5 and self.ending_idle >= 1.3:
                self.change("ending")
            return False
        if self.state == "ending":
            player.x += (self.anchor("terminal").x + 4 - player.x) * min(1, delta_time * 2)
            player.curl_amount = clamp((t - 2) / 2, 0, 1)
            if t >= 18:
                self.change("credits")
            return True
        if self.state == "credits":
            if t >= 18:
                self.change("done")
            return True
        return True

    def update_fight(self, delta_time):
        fight = self.fight
        result = fight.step(delta_time)
        if result == "failed":
            return True
        if self.state == "core_escape":
            room = self.rooms["temporal_core"]
            player = self.game.player
            if (player.x >= room["right"] - 36 and self.game.key_pressed("space")) or self.scene.puzzles.signal("core_escape"):
                self.jump_origin = (player.x, player.y)
                self.change("core_jump")
            return False
        if result == "progress":
            fight.reported = fight.progress
            if fight.core:
                if fight.progress == 3:
                    fight.activate_islands()
                    fight.disabled.clear()
                    for i in range(3): self.scene.puzzles.external_signals["temporal_core_stop_" + str(i)] = False
                    self.audio.play("explosion")
                    self.talk([("Rat", "The floor! Get away from the core!"),
                               ("Cat", "Stop firing at it!")], "combat")
                    return True
                if fight.progress >= fight.goal:
                    fight.pose.attack = "stab"
                    self.talk([("Rat", "Keep moving! The whole chamber's coming down!")], "core_escape")
                    return True
            else:
                if fight.progress == 1:
                    self.talk([("Rat", "It's that message, isn't it?"),
                               ("Rat", "It put that there. It's tricking you!")], "combat")
                elif fight.progress == 2:
                    self.talk([("Rat", "Look at what it's doing to you!"),
                               ("Cat", "I'm trying to keep it alive!")], "combat")
                else:
                    self.talk([("Rat", "I'm trying to help you!")], "spider_escape")
                return True
        return False

    def update_room(self):
        player = self.game.player
        player.paw_targets = {1: (player.x + 4, player.y + 2)} if self.button_state == "held" else {}
        room = self.rooms["surveillance"]
        # The high, rubble-choked breach is a one-way arrival, not a new exit.
        player.x = clamp(player.x, room["left"] + 7, room["right"] - 10)
        if self.recording_seen and self.button_state == "inside" and self.game.key_pressed("g"):
            if self.scene.timeline != PRESENT:
                return True
            self.change("regurgitate")
            return True
        if not self.game.key_pressed("e"):
            return False
        box, terminal = self.anchor("timebox"), self.anchor("terminal")
        if self.button_state == "floor" and self.button_pos and abs(player.x - self.button_pos[0]) < 7:
            self.button_state = "held"
            self.keep()
            return True
        if abs(player.x - box.x) < 10:
            if self.button_state == "held":
                self.button_state = "boxed"
                player.paw_targets = {}
                self.keep()
                return True
            if self.button_state == "boxed":
                self.button_state = "sent"
                self.change("return_button")
                self.keep()
                return True
        if abs(player.x - terminal.x) < 9:
            self.film_events.clear()
            self.audio.stop()
            self.change("recording")
            return True
        return False

    def apply_restoration(self):
        if self.scene.timeline != PRESENT:
            self.scene.puzzles.reset_level(self.rooms["surveillance"], PRESENT)
        self.scene.restored = True
        for entity in self.game.entities:
            if isinstance(entity, RotatingIsland):
                entity.enabled = False
        core = self.rooms.get("temporal_core")
        if core:
            record = next(item for item in core["objects"] if item["id"] == "temporal_core_floor")
            floor = self.scene.puzzles.level_objects[record["id"]]
            floor.timelines = tuple(record.get("timelines", ("lab", "moss")))
            floor.enabled = True
        self.audio.stop()
        self.audio.stop_music()
        for decoration in self.scene.decorations:
            if decoration.kind in ("plant", "roots", "web"):
                decoration.collected, decoration.enabled = True, False
        self.scene.button_eaten = self.scene.time_unlocked = False
        self.scene.button.eaten = False
        self.scene.chase.message = None
        self.scene.chase.ink = []
        self.game.loop_message = None
        self.game.camera.shake_time = 0

    def can_time_travel(self):
        return not self.active or self.state in ("combat", "core_escape", "aftermath") or (self.state == "room_free" and self.button_state == "inside")

    def hint(self):
        if self.state in ("combat", "core_escape"):
            f = self.fight
            if self.state == "core_escape": return "Reach the breach | SPACE: jump through | F: time"
            return f"CAT {f.health}/5 | SPIDER {f.spider_health}/6 | MACHINES {f.progress}/{f.goal} | E: disable nearby machinery | F: time"
        if self.state == "aftermath": return "Continue deeper into the facility"
        if self.state != "room_free": return ""
        if self.scene.timeline != PRESENT and self.button_state == "inside": return "F: return to November 12 before removing the button"
        if not self.recording_seen: return "A/D move | E: examine terminal"
        return {"inside": "G: regurgitate button | E: terminal", "floor": "E: pick up button",
                "held": "E: place button in TimeBox", "boxed": "E: press the button in the TimeBox"}.get(self.button_state, "")

    def camera(self, camera, delta_time):
        if not self.active:
            return False
        if self.section in FIGHT_ROOMS and self.state != "core_jump":
            follow_camera(self.game, camera, delta_time, zoom=1.5, height=.2)
            if self.fight and any(island.enabled for island in self.fight.islands):
                camera.shake_time = 0 if getattr(self.game, "preferences", {}).get("reduced_motion") else .18
        elif self.state == "return_button":
            monitor = self.anchor("monitor")
            camera.zoom += (.5 - camera.zoom) * min(1, delta_time * 3)
            camera.x += (monitor.x + 11 - camera.visible_width / 2 - camera.x) * min(1, delta_time * 4)
            camera.y += (monitor.y + 6 - camera.visible_height / 2 - camera.y) * min(1, delta_time * 4)
            camera.shake_time = 0
        elif self.state == "repair":
            room = self.rooms["surveillance"]
            camera.zoom += (1.9 - camera.zoom) * min(1, delta_time * 2)
            camera.x += ((room["left"] + room["right"]) / 2 - camera.visible_width / 2 - camera.x) * min(1, delta_time * 3)
            camera.y += (room["floor"] - 9 - camera.y) * min(1, delta_time * 3)
            camera.shake_time = 0
        elif self.state == "ending":
            room = self.rooms["surveillance"]
            camera.zoom += (min(2.3, .75 + max(0, self.state_time - 8) * .15) - camera.zoom) * min(1, delta_time * 2)
            camera.x += ((room["left"] + room["right"]) / 2 - camera.visible_width / 2 - camera.x) * min(1, delta_time * 2)
        else:
            follow_camera(self.game, camera, delta_time, zoom=.75)
            camera.shake_time = 0
        return True

    def draw_background(self, canvas):
        if not self.active or self.section not in FIGHT_ROOMS:
            return
        room = self.rooms[self.section]
        x, y = (room["left"] + room["right"]) / 2, room["floor"] + 27
        if self.section == "temporal_core":
            color = (141, 66, 49) if self.fight and self.fight.progress >= 3 else (69, 139, 151)
            for radius in (15, 21, 27):
                for index in range(32):
                    a = index * math.tau / 32 + self.time * .15
                    b = a + math.tau / 40
                    canvas.line(x + math.cos(a) * radius, y + math.sin(a) * radius * .7,
                                x + math.cos(b) * radius, y + math.sin(b) * radius * .7, color, .65)
            canvas.circle(x, y, 9, (17, 51, 63))
            canvas.circle(x, y, 5, color, .6)
            for side in (-1, 1):
                canvas.line(x + side * 24, y, x + side * 33, room["floor"] + 63, (84, 111, 121))

    def draw_stage(self, canvas):
        if self.section in FIGHT_ROOMS and self.state not in ("core_jump", "surveillance_wake"):
            if self.fight:
                self.fight.draw(canvas)
            return
        if self.scene.active_data["id"] != "surveillance": return
        terminal, box, monitor, breach = (self.anchor(name) for name in ("terminal", "timebox", "monitor", "breach"))
        room = self.rooms["surveillance"]
        repairing = clamp(self.state_time / 4.5, 0, 1) if self.state == "repair" else (1 if self.restored else 0)
        if not self.restored:
            canvas.rectangle(breach.x, breach.y, 6, 10, (6, 12, 15))
            for i in range(4): canvas.line(breach.x + 1, breach.y + i * 2, breach.x + 5, breach.y + 1 + i * 2, (72, 85, 84))
        if repairing:
            canvas.rectangle(breach.x, breach.y, 6, 10 * repairing, (198, 215, 219))
        for index in range(3):
            x = room["left"] + 12 + index * 10
            canvas.rectangle(x, room["floor"], 8, 14, (54, 76, 83) if not self.restored else (131, 155, 163))
            for offset in (3, 7, 11):
                canvas.line(x + 1, room["floor"] + offset, x + 7, room["floor"] + offset, (21, 37, 44))
            angle = self.time * (1 if self.restored else .4) + index
            for offset in (2.5, 5.5):
                cy = room["floor"] + 10
                canvas.circle(x + offset, cy, 1.3, (153, 175, 175))
                canvas.line(x + offset, cy, x + offset + math.cos(angle), cy + math.sin(angle), (53, 76, 81))
        canvas.rectangle(terminal.x - 3, terminal.y, 8, 5, (82, 108, 116))
        canvas.rectangle(monitor.x, monitor.y, 22, 13, (28, 43, 49))
        canvas.rectangle(monitor.x + 1, monitor.y + 1, 20, 11, (11, 26, 30))
        view = SceneView(canvas, monitor.x + 1, monitor.y + 1, 20, 11)
        if self.state == "return_button": self.film.return_component(view, self.state_time)
        elif self.restored:
            self.film.peaceful(view, min(self.state_time, 11.9) if self.state == "ending" else self.time)
            other = SceneView(canvas, monitor.x + 24, monitor.y + 1, 16, 10)
            self.film.peaceful(other, min(self.state_time, 11.9) if self.state == "ending" else self.time, rat_view=True)
        else:
            lettering(canvas, "REC", monitor.x + 3, monitor.y + 4, (107, 171, 150), .45)
        canvas.rectangle(box.x, box.y, 6, 5, (25, 104, 63))
        canvas.line(box.x, box.y, box.x + 6, box.y + 5, (105, 228, 157))
        canvas.line(box.x, box.y + 5, box.x + 6, box.y, (105, 228, 157))
        point = None
        if self.button_state == "floor": point = self.button_pos
        elif self.button_state == "held":
            p = self.game.player
            point = (p.x + 4, p.y + 2)
        elif self.button_state == "boxed": point = (box.x + 3, box.y + 3)
        if self.state == "regurgitate":
            p = self.game.player
            t = clamp(self.state_time / 1.5, 0, 1)
            point = (p.x + 3 + t * 2, p.y + 2 * (1 - t))
        if point:
            canvas.circle(*point, .75, (163, 244, 205))
            canvas.circle(*point, .3, (234, 255, 225))
        if not self.restored:
            for i in range(3):
                canvas.line(room["left"] + 36 + i * 5, room["floor"], room["left"] + 37 + i * 5, room["floor"] + 3 - i % 2, (59, 91, 57))
        if self.state == "repair":
            canvas.tint((201, 233, 228), .08 + .12 * max(0, math.sin(self.state_time * 18)))

    def draw_overlay(self, canvas):
        if not self.active: return
        if self.state == "recording":
            view = SceneView(canvas, canvas.x, canvas.y, canvas.world_width, canvas.world_height)
            self.film.catastrophe(view, self.state_time)
        if self.state == "screen_stare":
            canvas.tint((8, 14, 17), .15)
        if self.state == "ending":
            canvas.tint((5, 14, 20), min(.25, self.state_time * .025))
        if self.state == "ending" and self.state_time > 16:
            canvas.rectangle(canvas.x, canvas.y, canvas.world_width, canvas.world_height, (0, 0, 0), clamp((self.state_time - 16) / 2, 0, 1))
        if self.state in ("credits", "done"):
            canvas.rectangle(canvas.x, canvas.y, canvas.world_width, canvas.world_height, (0, 0, 0))
            unit = max(.35, canvas.world_width / 130)
            if self.state == "done":
                lettering(canvas, "TIMECAT", canvas.x + canvas.world_width * .35, canvas.y + canvas.world_height * .5, (173, 193, 188), unit)
            else:
                for i, line in enumerate(CREDITS):
                    y = canvas.y + canvas.world_height * .25 + self.state_time * unit * 2 - i * unit * 13
                    lettering(canvas, line, canvas.x + (canvas.world_width - len(line) * unit * 4) / 2, y, (173, 193, 188), unit)


def preview_finale(game, identifier, ending=False):
    from story_distrust import preview_iteration
    game.warning_seen = True
    game.finale_progress = {"restored": True, "recording_seen": True, "button_state": "sent"} if ending else {}
    preview_iteration(game)
    game.dungeon.preview_level(game, identifier)
    game.dungeon.puzzles.reset_level(game.dungeon.active_data, PRESENT)
