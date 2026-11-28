"""Continuous chamber geometry; shared encounter logic lives in mechanics."""

from editor.level_data import load_level
from mechanics import PuzzleLevel, Dialogue
import math
from helpers import PAST, PRESENT, BOTH


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "boss")
    scene.boss = SpiderBossEncounter(scene, scene.puzzles.game)
    return PuzzleLevel(
        data["name"],
        data["left"],
        data["right"],
        data["floor"],
        tuple(data["checkpoint"]),
        "moss",
        None,
    )


class SpiderBossEncounter:
    """Temporal boss state, attacks and recoverable arena damage.

    Leg health is authoritative history, shared by both timelines. Only reset()
    rewinds the encounter. Sound events provide a hook without requiring assets.
    """

    floor = -68

    def __init__(self, scene, game):
        from entities import MechanicalSpider

        self.scene, self.game = scene, game
        data = next(level for level in scene.layout if level["id"] == "boss")
        self.offset_x = data["left"] - 1920
        self.offset_y = data["floor"] + 68
        self.floor = data["floor"]
        self.actor = game.add(MechanicalSpider(self))
        self.islands = [
            scene.puzzles.level_objects[f"boss_island_{i}"] for i in range(7)
        ]
        self.wall = scene.puzzles.level_objects["boss_escape_wall"]
        self.reset()

    def world_x(self, value):
        return value + self.offset_x

    def world_y(self, value):
        return value + self.offset_y

    def update_camera(self, camera, delta_time):
        game = self.game
        target_zoom = max(1.4, 175 / camera.viewport_width, 84 / camera.viewport_height)
        if self.phase in (2, 3):
            target_zoom = max(
                0.8, 110 / camera.viewport_width, 42 / camera.viewport_height
            )
        if self.state in ("rat_arrival", "aftermath"):
            target_zoom = max(1, 90 / camera.viewport_width)
        camera.zoom += (target_zoom - camera.zoom) * min(1, delta_time * 2)
        if abs(camera.zoom - target_zoom) < 0.001:
            camera.zoom = target_zoom
        focus = min(
            self.world_x(2115),
            max(self.world_x(2010), (game.player.x + self.actor.center_x) / 2),
        )
        if self.phase in (2, 3):
            focus = game.player.x * 0.65 + self.actor.center_x * 0.35
        if self.state in ("rat_arrival", "aftermath"):
            focus = game.player.x + 15
        camera.x += (focus - camera.visible_width * 0.5 - camera.x) * min(
            1, delta_time * 4
        )
        floor_framing = self.floor - 4 if self.phase == 1 else self.floor - 6
        camera.y += (floor_framing - camera.y) * min(1, delta_time * 3)
        camera.shake_time = max(0, camera.shake_time - delta_time)
        return

    def hint(self):
        if self.state == "aftermath":
            return "A/D move | SPACE jump | Continue deeper into the laboratory"
        health = (
            f"CORE {self.core_health}/{self.max_health}"
            if self.phase == 3
            else f"LEGS {self.destroyed_legs}/4"
        )
        return f"CAT {self.player_health}/5 | {health} | J claw | Q/F time | SPACE jump | R retry"

    def reset(self):
        if getattr(self, "aftermath_rat", None) is not None:
            self.aftermath_rat.dead = True
        self.aftermath_rat = None
        self.rat_conversation_done = False
        self.state, self.phase = "waiting", 1
        self.time = self.state_time = 0
        self.leg_health = [2] * 8
        self.leg_flash = [0.0] * 8
        self.core_health = self.max_health = 5
        self.player_health = 5
        self.invulnerability = self.hit_pause = self.exposed = 0
        self.attack_cooldown = 0.8
        self.attack = None
        self.attack_time = self.attack_index = 0
        self.telegraph = 1
        self.target_x = self.world_x(2000)
        self.attack_resolved = False
        self.claw_cooldown = self.claw_flash = 0
        self.wall_damage = 0
        self.wall_cracks = []
        self.landed = False
        self.acid = 0
        self.island_damage = [0] * 7
        self.sink_timers = [0.0] * 7
        self.shockwaves = []
        self.sound_events = []
        self.actor.center_x, self.actor.center_y = self.world_x(2160), self.world_y(-8)
        self.actor.x, self.actor.y = self.actor.center_x - 90, self.floor
        self.wall.enabled = True
        self.wall.timelines = BOTH
        self.scene.puzzles.external_signals["boss_entry_open"] = True
        for island in self.islands:
            island.y, island.enabled = self.world_y(-80), True

    @property
    def active(self):
        return getattr(self.scene, "active_data", {}).get("id") == "boss"

    @property
    def locked(self):
        return self.active and self.state in ("intro", "curl", "unfold", "escape", "rat_arrival")

    @property
    def temporal_lock(self):
        """Each discovered stage must be completed before leaving its timeline."""
        return self.active and (
            self.locked or (self.state == "combat" and self.phase in (2, 3))
        )

    @property
    def destroyed_legs(self):
        return sum(health <= 0 for health in self.leg_health)

    def sound(self, name):
        self.sound_events.append((name, self.time))
        self.sound_events = self.sound_events[-32:]
        callback = getattr(self.game, "on_sound", None)
        if callback:
            callback(name)

    def impact(self, x, y, strength=0.5, sparks=False):
        from effects import spider_impact_system

        self.game.add(spider_impact_system(x, y, sparks))
        self.game.camera.shake_time = max(self.game.camera.shake_time, strength)
        self.sound("armor_ping" if sparks else "metal_impact")

    def change_state(self, state):
        self.state, self.state_time = state, 0
        self.attack = None
        self.attack_cooldown = 1.1

    def timeline_changed(self):
        self.attack = None
        self.attack_cooldown = 1.1
        self.exposed = 0
        self.invulnerability = max(self.invulnerability, 0.65)
        if self.destroyed_legs >= 4:
            if self.scene.timeline == PRESENT and self.phase != 3:
                self.phase = 3
                self.change_state("unfold")
                self.impact(self.actor.center_x, self.floor, 0.8)
            elif self.scene.timeline == PAST:
                self.change_state("shell")
            elif self.phase == 3:
                self.change_state("combat")
        else:
            self.phase = 2 if self.scene.timeline == PAST else 1
            self.actor.center_y = (
                self.floor + 17 if self.phase == 2 else self.world_y(-8)
            )
            self.change_state("combat")

    def hurt_player(self, source_x):
        if self.invulnerability > 0 or self.state != "combat":
            return
        self.player_health -= 1
        self.invulnerability = 1.4
        self.game.player.velocity_y = 18
        self.game.player.velocity_x = 18 if self.game.player.x > source_x else -18
        self.impact(self.game.player.x, self.game.player.y, 0.28)
        if self.player_health <= 0:
            self.scene.respawn(self.game, "acid" if self.acid > 0 else "boss")

    @staticmethod
    def distance_to_segment(point, start, end):
        px, py = point
        ax, ay = start
        bx, by = end
        dx, dy = bx - ax, by - ay
        t = max(
            0, min(1, ((px - ax) * dx + (py - ay) * dy) / max(0.001, dx * dx + dy * dy))
        )
        return math.hypot(px - ax - t * dx, py - ay - t * dy)

    def claw(self):
        if self.claw_cooldown > 0 or self.state != "combat":
            return False
        player = self.game.player
        self.claw_cooldown, self.claw_flash = 0.32, 0.16
        center = (player.x + 2 + player.facing_direction * 4, player.y + 3)
        if self.scene.timeline == PAST and self.destroyed_legs < 4:
            candidates = [
                (math.dist(center, self.actor.weak_point(i)), i)
                for i, h in enumerate(self.leg_health)
                if h > 0
            ]
            if candidates:
                distance, index = min(candidates)
                if distance <= 7:
                    return self.damage_leg(index)
        if self.phase == 3 and self.scene.timeline == PRESENT and self.exposed > 0:
            if math.dist(center, (self.actor.center_x, self.actor.center_y - 3)) <= 12:
                self.core_health -= 1
                self.exposed = 0
                self.hit_pause = 0.1
                self.impact(*center, 0.6, True)
                self.sound("core_hit")
                if self.core_health <= 0:
                    self.change_state("escape")
                    self.shockwaves.append([self.actor.center_x, 0, 1.4])
                    self.impact(self.actor.center_x, self.floor, 1.8)
                    self.sound("spider_shriek")
                return True
        extended_armor = (
            self.phase == 1
            and self.attack_resolved
            and (
                self.attack == "swipe"
                and abs(center[0] - self.actor.center_x) < 46
                or self.attack == "stab"
                and abs(center[0] - self.target_x) < 7
            )
        )
        if (
            extended_armor
            or math.dist(center, (self.actor.center_x, self.actor.center_y)) < 23
            or any(
                h > 0
                and self.distance_to_segment(center, *self.actor.leg_points(i)[1:]) < 8
                for i, h in enumerate(self.leg_health)
            )
        ):
            self.impact(*center, 0.1, True)
            player.velocity_x = -player.facing_direction * 10
        return False

    def damage_leg(self, index):
        if (
            self.scene.timeline != PAST
            or self.state != "combat"
            or self.leg_health[index] <= 0
        ):
            return False
        self.leg_health[index] -= 1
        self.leg_flash[index] = 0.3
        self.hit_pause = 0.07
        self.impact(*self.actor.weak_point(index), 0.3, True)
        self.sound("leg_hit")
        self.actor.center_x += 1 if self.game.player.x < self.actor.center_x else -1
        if self.leg_health[index] == 0:
            self.sound("leg_severed")
            self.shockwaves.append([self.actor.weak_point(index)[0], 0, 0.5])
        if self.destroyed_legs >= 4:
            self.change_state("curl")
            self.impact(self.actor.center_x, self.floor, 0.9)
        return True

    def damage_platform(self, x):
        index = int((x - self.world_x(1950)) // 30)
        if not 0 <= index < 7:
            return
        self.island_damage[index] += 1
        if self.island_damage[index] >= 2:
            # Leave at least two non-sinking islands; damaged islands return.
            if sum(timer > 0 for timer in self.sink_timers) < 5:
                self.sink_timers[index] = 4.5
        self.wall_damage = min(6, self.wall_damage + 1)
        if len(self.wall_cracks) < 6:
            self.wall_cracks.append(self.time)
        self.impact(x, self.floor, 0.65)
        self.shockwaves.append([x, 0, 0.65])

    def begin_attack(self, kind=None):
        if kind is None:
            pattern = ["advance", "stab", "swipe", "stab"]
            if self.destroyed_legs >= 2:
                pattern += ["barrage"]
            if self.phase == 3:
                pattern = ["acid", "stab", "advance", "stab", "swipe"]
            kind = pattern[self.attack_index % len(pattern)]
        self.attack_index += 1
        self.attack = kind
        self.attack_time = 0
        self.attack_resolved = False
        self.target_x = self.game.player.x + 2
        self.telegraph = (1.1 if kind == "acid" else 0.85) if self.phase != 2 else 1.1
        if self.phase == 3 and self.core_health <= 2:
            self.telegraph *= 0.85
        self.barrage_remaining = 3 if kind == "barrage" else 0
        if kind == "barrage":
            self.attack = "stab"
            self.telegraph = 0.75
        self.sound("servo_warning")

    def resolve_attack(self):
        player = self.game.player
        x = self.actor.center_x
        if self.attack == "stab":
            self.impact(self.target_x, self.floor, 0.65)
            if abs(player.x + 2 - self.target_x) < 4.5:
                self.hurt_player(self.target_x)
            if self.phase == 3:
                self.damage_platform(self.target_x)
                self.wall_damage = min(6, self.wall_damage + 1)
                if len(self.wall_cracks) < 6:
                    self.wall_cracks.append(self.time)
                self.impact(
                    self.world_x(2180), self.floor + 7 + self.wall_damage * 6, 0.35
                )
                self.exposed = 3.2
                self.actor.center_y = self.floor + 10
        elif self.attack == "swipe":
            if abs(player.x + 2 - x) < 46 and player.y < self.floor + 4:
                self.hurt_player(x)
            self.shockwaves.append([x, 0, 0.7])
        elif self.attack == "acid":
            self.acid = min(1, self.acid + 0.35)
            self.exposed = 4
            self.actor.center_y = self.floor + 10
            self.sound("acid_spray")
        elif self.attack == "advance":
            if (
                abs(player.x + 2 - x) < 16
                and abs(player.y + 2 - self.actor.center_y) < 13
            ):
                self.hurt_player(x)

    def update(self, delta_time):
        if not self.active:
            return
        game = self.game
        self.actor.x, self.actor.y = self.actor.center_x - 90, self.floor
        self.time += delta_time
        self.state_time += delta_time
        self.invulnerability = max(0, self.invulnerability - delta_time)
        self.claw_cooldown = max(0, self.claw_cooldown - delta_time)
        self.claw_flash = max(0, self.claw_flash - delta_time)
        self.leg_flash = [max(0, t - delta_time) for t in self.leg_flash]
        self.shockwaves = [
            [x, r + delta_time * 65, t - delta_time]
            for x, r, t in self.shockwaves
            if t > delta_time
        ]
        if self.state == "waiting":
            if game.player.x > self.world_x(1940):
                self.scene.timeline = PRESENT
                self.scene.puzzles.external_signals["boss_entry_open"] = False
                self.scene.puzzles.refresh()
                self.change_state("intro")
                game.player.velocity_x = 0
                self.sound("chamber_seal")
            return
        if self.state == "intro":
            crawl = max(0, min(1, (self.state_time - 0.9) / 1.9))
            self.actor.center_x = self.world_x(2160) - crawl * 85
            self.actor.center_y = self.world_y(-8) + math.sin(crawl * math.pi * 6) * 0.6
            if self.state_time >= 2.8 and not self.landed:
                self.landed = True
                self.impact(self.actor.center_x, self.floor, 1.5)
                self.shockwaves.append([self.actor.center_x, 0, 1.5])
                self.sound("ceiling_impact")
            if self.state_time > 4:
                self.change_state("combat")
            return
        if self.state == "curl":
            if self.state_time > 1.6:
                self.change_state("shell")
            return
        if self.state == "shell":
            return
        if self.state == "unfold":
            if self.state_time > 2:
                self.change_state("combat")
                self.begin_attack("acid")
            return
        if self.state == "escape":
            self.actor.center_x += (self.world_x(2180) - self.actor.center_x) * min(
                1, delta_time * 2
            )
            self.actor.center_y = self.floor + 17 + max(0, self.state_time - 1.2) * 24
            game.camera.shake_time = max(game.camera.shake_time, 0.6)
            if int(self.time * 12) != int((self.time - delta_time) * 12):
                self.impact(
                    self.world_x(2180), self.floor + min(65, self.state_time * 15), 0.6
                )
            if self.state_time > 3.6:
                self.wall.enabled = False
                self.wall.timelines = ()
                self.scene.puzzles.external_signals["boss_entry_open"] = True
                self.change_state("rat_arrival")
                from entities import Rat
                self.aftermath_rat = game.add(Rat(self.scene.puzzles, game.player.x - 38, game.player.y, sleeping=False))
                game.player.velocity_x = game.player.velocity_y = 0
                self.sound("wall_collapse")
            return
        if self.state == "rat_arrival":
            self.acid = max(0, self.acid - delta_time * 0.3)
            rat = self.aftermath_rat
            target = game.player.x - 12
            rat.x = min(target, rat.x + 14 * delta_time)
            if rat.x >= target:
                def finish():
                    self.rat_conversation_done = True
                    self.change_state("aftermath")
                self.scene.dialogue = Dialogue([
                    ("Rat", "So that's where it's been hiding."),
                    ("Cat", "It broke straight through the wall."),
                    ("Rat", "It used to maintain this place. Climbing the walls, carrying parts, fixing machinery."),
                    ("Rat", "Then the catastrophe happened. I've seen it tearing through the equipment ever since."),
                    ("Rat", "Something important went missing that night. A component from the experimental machinery."),
                    ("Cat", "You think it has it?"),
                    ("Rat", "I think so. It keeps disappearing into places I can't reach. There must be a reason."),
                    ("Rat", "That opening leads deeper into the facility. We might finally find out."),
                ], finish)
                self.scene.popup = True
            return
        if self.state == "aftermath":
            self.acid = max(0, self.acid - delta_time * 0.3)
            continuation = any(data["id"] == "deep_lab_1" for data in self.scene.layout)
            if continuation:
                barrier = self.scene.puzzles.level_objects.get("boss_far_wall")
                if barrier is not None:
                    barrier.enabled = False
                    barrier.timelines = ()
            elif game.player.x > self.world_x(2220):
                self.scene.completed = True
            self.update_islands(delta_time)
            return
        self.exposed = max(0, self.exposed - delta_time)
        self.update_islands(delta_time)
        if game.key_pressed("j"):
            self.claw()
        if self.state != "combat":
            return
        if self.phase == 3 and self.core_health <= 2:
            game.camera.shake_time = max(game.camera.shake_time, 0.12)
            if int(self.time * 2) != int((self.time - delta_time) * 2):
                from effects import spider_impact_system

                game.add(
                    spider_impact_system(
                        self.world_x(1980) + (int(self.time * 13) % 170), 8
                    )
                )
        target_height = (
            self.world_y(-8)
            if self.phase == 1
            else (self.floor + 10 if self.exposed else self.floor + 17)
        )
        self.actor.center_y += (target_height - self.actor.center_y) * min(
            1, delta_time * 4
        )
        if self.attack is None:
            self.attack_cooldown -= delta_time
            if self.attack_cooldown <= 0:
                self.begin_attack()
        else:
            self.attack_time += delta_time
            if self.attack == "advance" and self.attack_time < self.telegraph:
                self.actor.center_x += (
                    max(-1, min(1, game.player.x - self.actor.center_x))
                    * delta_time
                    * (12 if self.phase != 2 else 8)
                )
                self.actor.center_x = max(
                    self.world_x(1990), min(self.world_x(2140), self.actor.center_x)
                )
            if self.attack_time >= self.telegraph and not self.attack_resolved:
                self.attack_resolved = True
                self.resolve_attack()
            if self.attack_time > self.telegraph + 0.35:
                if self.barrage_remaining > 1:
                    self.barrage_remaining -= 1
                    self.attack_time = 0
                    self.attack_resolved = False
                    self.target_x = game.player.x + 2
                    self.telegraph = 0.75
                    self.sound("servo_warning")
                    return
                self.attack = None
                self.attack_cooldown = (
                    0.65 if self.destroyed_legs >= 2 else 1.0
                ) + self.exposed
        if self.acid > 0.15 and player_in_acid(
            game.player,
            self.floor + self.acid * 1.5,
            self.world_x(1950),
            self.world_x(2160),
        ):
            self.hurt_player(self.actor.center_x)

    def update_islands(self, delta_time):
        for index, island in enumerate(self.islands):
            timer = self.sink_timers[index]
            self.sink_timers[index] = max(0, timer - delta_time)
            target = self.world_y(-80) + self.acid * (3 + (index % 3) * 2)
            if timer > 0:
                target = self.world_y(-88)
            old_top = island.y + island.height
            island.y += max(-5 * delta_time, min(5 * delta_time, target - island.y))
            player = self.game.player
            if (
                player.grounded
                and island.x - 2 < player.x < island.x + island.width
                and abs(player.y - old_top) < 0.6
            ):
                player.y += island.y + island.height - old_top
            if timer > 0 and self.sink_timers[index] == 0:
                self.island_damage[index] = 0

    def draw_background(self, canvas):
        from render import lettering

        canvas.rectangle(
            self.world_x(1920),
            self.floor,
            267,
            80,
            (38, 55, 64) if self.scene.timeline == PAST else (10, 20, 26),
        )
        for index in range(13):
            x = self.world_x(1930) + index * 20
            canvas.rectangle(x, self.world_y(-67), 2, 77, (35, 48, 53))
            canvas.line(
                x,
                self.world_y(8),
                x + 15,
                self.world_y(-10) - index % 4 * 6,
                (83, 100, 98),
                0.6,
            )
            canvas.line(
                x + 3,
                self.world_y(10),
                x + 7,
                self.world_y(-22) - index % 3 * 12,
                (83, 100, 98),
                0.55,
            )
            if index % 3 == 0:
                canvas.rectangle(x, self.world_y(-66), 12, 10, (40, 60, 66))
                for row in range(3):
                    canvas.line(
                        x + 2,
                        self.world_y(-64) + row * 2,
                        x + 10,
                        self.world_y(-64) + row * 2,
                        (83, 115, 116),
                    )
            for strand in range(3):
                canvas.line(
                    x + strand * 3,
                    self.world_y(10),
                    x + strand * 3 + 1,
                    self.world_y(-4) - strand * 7,
                    (112, 130, 127),
                    0.3,
                )
        for x in (self.world_x(1960), self.world_x(2050), self.world_x(2140)):
            canvas.line(x, self.world_y(-65), x + 14, self.world_y(-43), (69, 84, 84))
            canvas.line(
                x + 14, self.world_y(-43), x + 7, self.world_y(-42), (131, 119, 87)
            )
        lettering(
            canvas,
            "CHAMBER 08",
            self.world_x(1945),
            self.world_y(-21),
            (110, 140, 139),
            0.7,
        )
        if self.state in ("rat_arrival", "aftermath"):
            canvas.rectangle(self.world_x(2187), self.world_y(-68), 68, 28, (6, 15, 13))
            for index in range(16):
                x = self.world_x(2190) + index * 4
                canvas.line(
                    x,
                    self.world_y(-41),
                    x + math.sin(self.time + index) * 2,
                    self.world_y(-56) - index % 5,
                    (47, 83, 49),
                )
                canvas.circle(x, self.world_y(-64), 2, (65, 99, 54), 0.5)

    def draw_overlay(self, canvas):
        from render import lettering

        if not self.active:
            return
        if self.temporal_lock:
            pulse = 0.5 + 0.5 * math.sin(self.time * 3)
            cx, cy = self.actor.center_x, self.actor.center_y
            for index in range(24):
                angle = index * math.tau / 24 + self.time * 0.12
                next_angle = angle + math.tau / 24 * 0.65
                radius = 19 + pulse
                canvas.line(
                    cx + math.cos(angle) * radius,
                    cy + math.sin(angle) * radius,
                    cx + math.cos(next_angle) * radius,
                    cy + math.sin(next_angle) * radius,
                    (181, 93, 243),
                    0.55 + pulse * 0.25,
                )
            canvas.rectangle(
                self.world_x(1928),
                self.floor,
                252,
                80,
                (107, 41, 166),
                0.08 + pulse * 0.035,
            )
            for x in (self.world_x(1928), self.world_x(2180)):
                canvas.line(
                    x,
                    self.floor,
                    x,
                    self.world_y(12),
                    (179, 96, 243),
                    0.6 + pulse * 0.3,
                )
                canvas.line(
                    x + 1, self.floor, x + 1, self.world_y(12), (124, 63, 200), 0.35
                )
            canvas.line(
                self.world_x(1928),
                self.floor + 0.2,
                self.world_x(2180),
                self.floor + 0.2,
                (162, 91, 221),
                0.6,
            )
            for index in range(16):
                x = self.world_x(1930) + index * 16
                y = self.floor + (self.time * 9 + index * 13) % 80
                canvas.line(x, y, x, y + 2, (186, 116, 241), 0.35)
        if self.acid > 0:
            surface = self.floor + 0.5 + self.acid * 1.5
            canvas.rectangle(
                self.world_x(1950),
                canvas.y,
                210,
                max(0, surface - canvas.y),
                (69, 119, 31),
                0.8,
            )
            canvas.line(
                self.world_x(1950), surface, self.world_x(2160), surface, (190, 236, 76)
            )
            for index in range(30):
                x = self.world_x(1950) + index * 7
                canvas.line(
                    x,
                    surface + math.sin(self.time * 3 + index) * 0.3,
                    x + 3,
                    surface,
                    (163, 217, 62),
                    0.8,
                )
            for i in range(30):
                x = self.world_x(1950) + i * 7
                canvas.circle(
                    x,
                    self.world_y(-69) + math.sin(self.time * 3 + i) * 0.5,
                    0.5,
                    (180, 215, 87),
                    self.acid * 0.5,
                )
        for index, island in enumerate(self.islands):
            if self.island_damage[index]:
                x = island.x + 7
                y = island.y + island.height
                canvas.line(x, y, x + 4, y - 2, (12, 23, 24))
                canvas.line(x + 4, y - 2, x + 9, y - 0.5, (12, 23, 24))
        for index in range(self.wall_damage):
            x = self.world_x(2180)
            y = self.floor + 5 + index * 9
            started = self.wall_cracks[index] if index < len(self.wall_cracks) else 0
            growth = min(1, max(0.1, (self.time - started) * 0.6))
            canvas.line(x, y, x + 4 * growth, y + 4 * growth, (182, 170, 126))
            if growth > 0.5:
                canvas.line(x + 4, y + 4, x + 1, y + 4 + 4 * growth, (182, 170, 126))
        for x, radius, lifetime in self.shockwaves:
            canvas.line(
                x - radius,
                self.floor + 0.4,
                x - radius - 5,
                self.floor + 0.4,
                (211, 220, 177),
                min(1, lifetime),
            )
            canvas.line(
                x + radius,
                self.floor + 0.4,
                x + radius + 5,
                self.floor + 0.4,
                (211, 220, 177),
                min(1, lifetime),
            )
        if self.claw_flash > 0:
            player = self.game.player
            x = player.x + 2 + player.facing_direction * 4
            canvas.line(x - 2, player.y + 1, x + 2, player.y + 5, (255, 233, 171))
            canvas.line(x - 1, player.y + 1, x + 3, player.y + 5, (255, 233, 171))
        if self.invulnerability > 0 and self.invulnerability % 0.2 < 0.1:
            canvas.circle(
                self.game.player.x + 2, self.game.player.y + 2, 4, (232, 204, 151), 0.2
            )
        if self.state == "escape":
            canvas.distort_rows(math.sin(self.state_time * 40) * 0.5)
        if self.state not in ("waiting", "intro", "aftermath", "escape", "rat_arrival"):
            width = canvas.world_width * 0.5
            height = max(canvas.world_height * 0.025, canvas.world_units_per_pixel)
            left = canvas.x + (canvas.world_width - width) / 2
            bottom = canvas.y + canvas.world_height - height * 2
            progress = (
                self.core_health / self.max_health
                if self.phase == 3
                else max(0, 1 - self.destroyed_legs / 4)
            )
            canvas.rectangle(left, bottom, width, height, (37, 29, 32))
            if progress > 0:
                canvas.rectangle(left, bottom, width * progress, height, (190, 76, 65))
        if self.scene.completed:
            lettering(
                canvas,
                "END OF CURRENT PROTOTYPE",
                canvas.x + canvas.world_width * 0.1,
                canvas.y + canvas.world_height * 0.6,
                (201, 220, 183),
                0.65 * self.game.camera.zoom,
            )


def player_in_acid(player, floor, left=1950, right=2160):
    return left < player.x < right and player.y < floor - 0.8


def update(scene, game, delta_time):
    scene.boss.update(delta_time)


def locked(scene):
    return scene.boss.locked


def reset(scene, game):
    scene.timeline = PRESENT
    for block in scene.puzzles.blocks:
        block.enabled = scene.timeline in block.timelines
    scene.boss.reset()


def draw_background(scene, game, canvas):
    scene.boss.draw_background(canvas)


def draw_overlay(scene, game, canvas):
    scene.boss.draw_overlay(canvas)


def build_boss(level):
    level.configure(
        id="boss",
        name="Mechanical Spider",
        left=1669,
        right=2009,
        floor=-68,
        checkpoint=[1681, -68],
        refs={},
        signals=["boss_entry_open"],
    )
    level.block("boss_entry_floor", x=1669, y=-80, width=30, height=12)
    level.block("boss_ceiling", x=1669, y=12, width=267, height=8)
    level.block("boss_exit_floor", x=1909, y=-80, width=100, height=12)
    level.block("boss_far_wall", x=2004, y=-68, width=5, height=33)
    level.block("boss_island_0", x=1699, y=-80, width=28, height=12)
    level.block("boss_island_1", x=1729, y=-80, width=28, height=12)
    level.block("boss_island_2", x=1759, y=-80, width=28, height=12)
    level.block("boss_island_3", x=1789, y=-80, width=28, height=12)
    level.block("boss_island_4", x=1819, y=-80, width=28, height=12)
    level.block("boss_island_5", x=1849, y=-80, width=28, height=12)
    level.block("boss_island_6", x=1879, y=-80, width=28, height=12)
    level.block("boss_perch_0", x=1704, y=-64, width=14, height=2)
    level.block("boss_perch_1", x=1736, y=-59, width=14, height=2)
    level.block("boss_perch_2", x=1768, y=-64, width=14, height=2)
    level.block("boss_perch_3", x=1800, y=-59, width=14, height=2)
    level.block("boss_perch_4", x=1832, y=-64, width=14, height=2)
    level.block("boss_perch_5", x=1864, y=-59, width=14, height=2)
    level.block("boss_escape_wall", x=1929, y=-68, width=7, height=80)
    level.block("boss_safe_roof", x=1936, y=-40, width=68, height=5)
    level.door("boss_entrance", x=1669, y=-68, inputs=["boss_entry_open"])
    level.block("boss_entry_lintel", x=1669, y=-61, width=5, height=73)



def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    if game.dungeon.boss.active:
        game.dungeon.boss.update_camera(camera, delta_time)
    else:
        from helpers import follow_camera
        follow_camera(game, camera, delta_time)
