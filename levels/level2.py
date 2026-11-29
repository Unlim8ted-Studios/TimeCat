"""Arrival, swallowed button, and the first timeline gap."""

from editor.level_data import load_level
from entities import Door, TimelineBlock
from entities import ButtonPedestal, LooseObject
import math
from helpers import clamp
from effects import dust_system
from mechanics import Dialogue


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "dungeon_intro")
    values = list(objects.values())
    scene.bridge = objects[data["refs"]["bridge"]]
    scene.gate = objects[data["refs"]["gate"]]
    scene.button = objects[data["refs"]["button"]]
    scene.props = [item for item in values if isinstance(item, LooseObject)]
    scene.rat = objects[data["refs"]["rat"]]


class ButtonEating:
    def update_button_eating(self, game, delta_time):
        self.pickup_time += delta_time
        time = self.pickup_time
        self.button.eaten = time >= 1.15
        if time < 0.8:
            lift = 0
            game.player.tilt = math.sin(time * 15) * 0.1
        elif time < 2.8:
            lift = 8 * math.sin(clamp((time - 0.8) / 2, 0, 1) * math.pi / 2)
            game.player.tilt = math.sin(time * 6) * 0.12
        else:
            lift = max(0, 8 - 0.5 * 75 * (time - 2.8) ** 2)
            game.player.tilt *= 0.8
        game.player.x, game.player.y = (
            self.pickup_origin[0],
            self.pickup_origin[1] + lift,
        )
        for prop in self.props:
            prop.y = prop.base_y + lift * (0.7 + prop.seed % 3 * 0.2)
            prop.visible = not (
                0.8 < time < 2.8 and (int(time * 22) + prop.seed) % 7 == 0
            )
        # The first jump is involuntary; the cat has not discovered the control yet.
        if time >= 2.8 and self.timeline == "lab":
            self.puzzles.switch()
        if time >= 3.3 and not self.crashed:
            self.crashed = True
            game.camera.shake_time = 0.8
            game.particle_systems.append(
                dust_system(game.player.x + 2, self.pickup_origin[1], count=16)
            )
            for prop in self.props:
                prop.visible = True
                game.particle_systems.append(
                    dust_system(prop.x, self.pickup_origin[1], count=3)
                )
        if time >= 3.9:
            self.pickup_time = None
            self.button_eaten = True
            self.popup = False
            game.player.y = self.pickup_origin[1]
            game.player.velocity_x = game.player.velocity_y = game.player.tilt = 0
            game.player.grounded = True

    def draw_overlay(self, game, canvas):
        if not self.acquiring:
            return
        time = self.pickup_time
        eye_x, eye_y = game.player.transform_point(2.3, 2.5)
        if 0.8 < time < 2.8:
            ripple = (time - 0.8) * 20
            for index in range(40):
                angle, next_angle = index * math.tau / 40, (index + 1) * math.tau / 40
                canvas.line(
                    eye_x + math.cos(angle) * ripple,
                    eye_y + math.sin(angle) * ripple,
                    eye_x + math.cos(next_angle) * ripple,
                    eye_y + math.sin(next_angle) * ripple,
                    (169, 224, 185),
                    0.35,
                )
            canvas.distort_rows(time)
            if int(time * 25) % 5 != 0:
                end_x = eye_x + 48
                end_y = eye_y + math.sin(time * 21) * 12
                canvas.line(eye_x, eye_y, end_x, end_y, (102, 234, 208), 0.5)
                canvas.line(eye_x, eye_y + 0.5, end_x, end_y + 0.5, (244, 255, 220))
                canvas.circle(eye_x, eye_y, 2, (210, 255, 215), 0.4)


class IntroLevel(ButtonEating):

    def initialize_intro(self):
        self.arrival = None
        self.gap_seen = self.time_unlocked = self.power_hint_shown = False
        self.button_eaten = self.button_in_reach = False
        self.pickup_time = self.pickup_origin = None
        self.crashed = self.rat_spoken = False

    @property
    def acquiring(self):
        return self.pickup_time is not None

    @property
    def intro_locked(self):
        collapse = self.puzzles.level_objects[self.layout[0]["refs"]["collapse"]]
        return (
            self.button_eaten
            and self.rat_spoken
            and not self.power_hint_shown
            and collapse.time is not None
        )

    def update_intro(self, game, delta_time):
        if self.rat.lever_time is not None:
            self.rat.lever_time += delta_time
            if self.rat.lever_time >= 0.8:
                self.puzzles.external_signals["rat_lever"] = True
        if game.player.x >= self.bridge.x - 16:
            self.gap_seen = True
        if (
            self.button_eaten
            and not self.rat_spoken
            and self.rat.x - 10 <= game.player.x < self.rat.x + 20
        ):
            self.dialogue, self.popup = start_rat_introduction(self), True
            game.player.velocity_x = game.player.velocity_y = 0
            return True
        collapse = self.puzzles.level_objects[self.layout[0]["refs"]["collapse"]]
        if (
            self.rat_spoken
            and collapse.time is not None
            and collapse.time > 0.9
            and not self.power_hint_shown
        ):
            self.time_unlocked = self.power_hint_shown = self.gap_seen = True
            self.popup, self.popup_reason = True, "power"
            return True

        return False

    def after_intro(self, game, delta_time):
        self.button_in_reach = (
            not self.button_eaten
            and abs(game.player.x + 4 - self.button.button_x) < 4
            and abs(game.player.y - self.button.y) < 5
        )
        if self.button_in_reach:
            if getattr(game, "first_swallow_offset", None) is None:
                game.first_swallow_offset = (game.player.x - self.button.x, game.player.y - self.button.y)
            self.pickup_time = 0
            self.pickup_origin = (game.player.x, game.player.y)
            game.player.velocity_x = game.player.velocity_y = 0
            game.player.facing_direction = 1

    def reset_intro(self, game):
        self.puzzles.reset_level(self.layout[0], "lab")
        self.button_eaten = self.button.eaten = False
        self.pickup_time = self.pickup_origin = None
        self.crashed = self.rat_spoken = self.time_unlocked = self.power_hint_shown = (
            self.gap_seen
        ) = False
        self.rat.sleeping, self.rat.lever_time = True, None
        self.puzzles.external_signals["rat_lever"] = False

    def draw_intro_background(self, game, canvas):
        canvas.polygon(
            [
                (self.layout[0]["left"] + x, self.layout[0]["floor"] + y)
                for x, y in ((10, 28), (18, 28), (32, 0), (22, 0))
            ],
            (233, 219, 150),
            0.12,
        )

    def draw_intro_overlay(self, game, canvas):
        ButtonEating.draw_overlay(self, game, canvas)


def initialize(scene):
    scene.initialize_intro()


def update(scene, game, delta_time):
    return scene.update_intro(game, delta_time)


def after_update(scene, game, delta_time):
    scene.after_intro(game, delta_time)


def reset(scene, game):
    scene.reset_intro(game)


def locked(scene):
    return scene.intro_locked


def popup(scene, game):
    if game.key_pressed("f") or game.key_pressed("enter"):
        scene.popup = False
        if scene.popup_reason == "power" and game.key_pressed("f"):
            scene.switch_timeline(game)


def popup_text(scene):
    return [
        "That button is still inside me... What happens if I squeeze my stomach?",
        "Press F to clench your abdominal muscles and switch time.",
        "Enter: keep exploring.",
    ]


def draw_background(scene, game, canvas):
    scene.draw_intro_background(game, canvas)


def draw_overlay(scene, game, canvas):
    scene.draw_intro_overlay(game, canvas)


class DungeonArrival:
    def __init__(self, game, x=12, floor=0, delay=0):
        self.x, self.floor = x, floor
        self.delay = delay
        self.debris_spawned = False
        self.time = 0.0
        self.impact_time = math.sqrt(2 * 48 / 80)
        self.landed = False
        self.finished = False
        game.player.x, game.player.y = x, floor + 48
        game.player.velocity_x = game.player.velocity_y = 0
        game.player.grounded = False

    def update(self, game, delta_time):
        previous = self.time
        self.time += delta_time
        player = game.player
        if self.time < self.delay:
            return
        if not self.debris_spawned and self.delay > 0:
            self.debris_spawned = True
            from entities import FallingEarth
            for index in range(7):
                game.add(FallingEarth(self.x-5+index*1.7,self.floor+36+index%3*4,1.2+index%3*.5,index+470,grass=False))
        if not self.landed:
            falling_time = min(self.time-self.delay, self.impact_time)
            target_y = self.floor + 48 - 40 * falling_time * falling_time
            player.move(0, target_y - player.y)
            player.tilt = math.sin(self.time * 6) * 0.12
            if self.time-self.delay >= self.impact_time:
                self.landed = True
                player.y = self.floor
                player.velocity_y = player.tilt = 0
                player.grounded = True
                game.camera.shake_time = 0.7 if self.delay else 0.3
                from effects import dust_system

                game.add(dust_system(player.x + 2, self.floor, count=22 if self.delay else 9))
        if self.landed and self.time - self.delay - self.impact_time >= 0.55:
            self.finished = True
            game.enter_stage("dungeon")


INTRO_DIALOGUE = [
    ("Cat", "Sorry, I didn't mean to wake you."),
    ("Rat", "Oh! A visitor. Are you all right?"),
    ("Cat", "I fell in from the forest. This place looked completely different a moment ago."),
    ("Rat", "Something went wrong with the experiments here. I've been trying to work out what happened."),
    ("Cat", "The display said November 11. Now it says November 12."),
    ("Rat", "That's when it happened. Whatever they were working on didn't last the night."),
    ("Cat", "Do you know a way out?"),
    ("Rat", "Let's try the lower levels. I'll open this door for you."),
    ("Cat", "Thanks."),
]


def start_rat_introduction(scene):
    scene.rat.sleeping = False

    def finish():
        scene.rat.lever_time = 0
        scene.rat_spoken = True

    return Dialogue(INTRO_DIALOGUE, finish)


def build_dungeon_intro(level):
    level.configure(
        id="dungeon_intro",
        name="Dungeon Intro",
        left=-4,
        right=280,
        floor=0,
        checkpoint=[12, 0],
        refs={
            "bridge": "object_000",
            "gate": "object_001",
            "button": "object_009",
            "rat": "rat",
            "collapse": "intro_collapse",
        },
        signals=["rat_lever"],
    )
    level.block("object_000", x=148, y=-4, width=50, height=4, timelines=["lab"])
    level.door("object_001", x=228, y=0, inputs=[], timelines=["lab"], latch=False)
    level.block("object_002", x=228, y=7, width=5, height=20, timelines=["lab", "moss"])
    level.block(
        "object_003", x=-46, y=-33, width=194, height=33, timelines=["lab", "moss"]
    )
    level.block(
        "object_004", x=198, y=-34, width=85, height=34, timelines=["lab", "moss"]
    )
    level.block("object_005", x=-46, y=0, width=42, height=33, timelines=["lab", "moss"])
    level.block("object_006", x=-4, y=27, width=14, height=6, timelines=["lab", "moss"])
    level.block(
        "object_007", x=43, y=27, width=237, height=6, timelines=["lab", "moss"]
    )
    level.pedestal("object_009", x=27, y=0)
    level.prop("object_010", x=18, y=0, seed=0)
    level.prop("object_011", x=37, y=0, seed=1)
    level.prop("object_012", x=49, y=0, seed=2)
    level.prop("object_013", x=63, y=0, seed=3)
    level.prop("object_014", x=219, y=0, seed=4)
    level.prop("object_015", x=256, y=0, seed=5)
    level.block("block_mxpwscf", x=280, y=20, width=6, height=13, timelines=["lab"])
    level.block("block_gj2medx", x=280, y=20, width=7, height=13, timelines=["moss"])
    level.rat("rat", x=102, y=0, sleeping=True, hidden_until_button=True)
    level.decoration("rat_lever", kind="lever", x=114, y=0)
    level.door(
        "rat_exit",
        x=118,
        y=0,
        inputs=["rat_lever"],
        timelines=["lab", "moss"],
        latch=False,
    )
    level.block(
        "rat_exit_lintel", x=118, y=7, width=5, height=20, timelines=["lab", "moss"]
    )
    level.collapse("intro_collapse", x=121, y=0, width=5, height=8, trigger_x=134)
    level.decoration("cheese_0", kind="cheese", x=97, y=0, seed=0)
    level.decoration("cheese_1", kind="cheese", x=101, y=0, seed=1)
    level.decoration("cheese_2", kind="cheese", x=111, y=0, seed=2)
    level.decoration("cheese_3", kind="cheese", x=114, y=0, seed=3)
    level.decoration(
        "dungeon_intro_fern_0", kind="plant", x=15, y=0, timelines=["moss"], seed=0
    )
    level.decoration(
        "dungeon_intro_fern_1", kind="plant", x=61, y=0, timelines=["moss"], seed=3
    )
    level.decoration(
        "dungeon_intro_desk_1", kind="desk", x=71, y=0, timelines=["lab"], seed=1
    )
    level.decoration(
        "dungeon_intro_fern_2", kind="plant", x=107, y=0, timelines=["moss"], seed=6
    )
    level.decoration(
        "dungeon_intro_note_2",
        kind="writing",
        x=107,
        y=15,
        timelines=["lab"],
        text="E = MC2",
    )
    level.decoration(
        "dungeon_intro_fern_4", kind="plant", x=199, y=0, timelines=["moss"], seed=12
    )
    level.decoration(
        "dungeon_intro_fern_5", kind="plant", x=245, y=0, timelines=["moss"], seed=15
    )
    level.block(
        "entry_roof_right", x=18, y=27, width=25, height=6, timelines=["lab", "moss"]
    )
    level.decoration("cheese_trail_0", kind="cheese", x=39, y=0)
    level.decoration("cheese_trail_1", kind="cheese", x=43, y=0)
    level.decoration('decoration_4cf3b4e9', kind='plant', x=142, y=0, timelines=['moss'], seed=12)



def enter(game, arrival_delay=0, document=None):
    from scene_audio import SceneAudio
    SceneAudio.stop_music()
    from entities import Tail
    from levels import create_session
    for system in game.particle_systems:
        system.clear()
    game.particle_systems = []
    game._effect_groups = {}
    game.entities = [game.player, Tail(game.player)]
    game.terrain = []
    game.solids = []
    game.cutscene = None
    game.storm = False
    game.storm_intensity = game.storm_factor = game.flash_time = 0
    game.water_level = -100
    game.player.x, game.player.y = 8, 0
    game.player.velocity_x = game.player.velocity_y = game.player.tilt = 0
    game.player.set_black_coating(0)
    game.player.sleep_amount = game.player.eating_time = 0
    game.player.grounded = True
    game.dungeon = create_session(game, document=document)
    # Arrival predates the catastrophe, including on a fresh checkpoint replay.
    game.dungeon.puzzles.reset_level(game.dungeon.layout[0], "lab")
    game.dungeon.level_entries[game.dungeon.layout[0]["id"]] = "lab"
    from levels.level2 import DungeonArrival

    spawn_x = game.dungeon.layout[0]["checkpoint"][0]
    game.dungeon.arrival = DungeonArrival(
        game, spawn_x, game.dungeon.layout[0]["floor"], delay=arrival_delay
    )
    game.enter_stage("awakening")
    game.camera.zoom = 1
    game.camera.shake_time = 0
    game.camera.x = game.player.x - game.camera.visible_width * 0.36
    game.camera.y = game.dungeon.layout[0]["floor"] - 8


def add_effects(scene, game):
    import random
    from particles import ParticleSystem
    game.particle_systems.append(
            ParticleSystem(
                name="dungeon_dust",
                rate=3,
                position=lambda current: (
                    random.uniform(
                        current.camera.x,
                        current.camera.x + current.camera.visible_width,
                    ),
                    random.uniform(
                        current.camera.y,
                        current.camera.y + current.camera.visible_height,
                    ),
                ),
                particle_settings={
                    "velocity_x": (-0.5, 0.5),
                    "velocity_y": (-0.4, 0.2),
                    "lifetime": (2, 5),
                    "opacity": 0.25,
                    "color": (157, 166, 130),
                },
            )
        )



def enter_stage(game, stage):
    if stage == "dungeon" and game.dungeon.arrival is not None:
        game.player.y = game.dungeon.arrival.floor
        game.player.velocity_y = 0
        game.player.grounded = True
        game.dungeon.arrival = None


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    scene = game.dungeon
    if scene.arrival is not None:
        camera.x = scene.arrival.x - camera.visible_width * 0.3
        camera.y = scene.arrival.floor - 8
    else:
        closeup = scene.acquiring or scene.popup or scene.dialogue is not None
        if closeup:
            target_zoom = 0.75 if scene.dialogue is not None else 0.55
            camera.zoom += (target_zoom - camera.zoom) * min(1, delta_time * 4)
            focus_x, focus_y = game.player.x + 3, game.player.y + 4
            if scene.dialogue is not None:
                focus_x = (game.player.x + 2 + scene.rat.x + 6) / 2
                focus_y = game.player.y + 8
            camera.x += (focus_x - camera.visible_width * 0.5 - camera.x) * min(1, delta_time * 6)
            camera.y += (focus_y - camera.visible_height * 0.4 - camera.y) * min(1, delta_time * 6)
        else:
            from helpers import follow_camera
            follow_camera(game, camera, delta_time)
    camera.shake_time = max(0, camera.shake_time - delta_time)
