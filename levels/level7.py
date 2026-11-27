"""The dark archive, sideways piston and buried tunnel."""

from tools.level_data import load_level
from mechanics import PuzzleLevel
from mechanics import Dialogue


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "archive")
    scene.return_rat = objects[data["refs"]["rat"]]
    scene.puzzles.external_signals["archive_entry_open"] = True
    return PuzzleLevel(
        data["name"],
        data["left"],
        data["right"],
        data["floor"],
        tuple(data["checkpoint"]),
        data.get("exit_timeline", "moss"),
        data.get("exit_y"),
    )


class ArchiveLevel:

    def initialize_archive(self):
        self.archive_entered = self.lights_on = self.flashlight = False
        self.flashlight_swallow = 0
        self.flashlight_on = self.flashlight_notice_pending = False
        self.return_started = False
        self.burst_time = None
        self.slam_time = 0

    @property
    def archive_locked(self):
        return self.flashlight_swallow > 0 or (
            self.burst_time is not None and not self.return_started
        )

    def update_archive(self, game, delta_time):
        if not self.archive_entered:
            self.archive_entered = True
            self.slam_time = 1.4
            game.camera.shake_time = 0.7
        entrance = self.puzzles.level_objects[
            self.active_data["refs"]["entry_collapse"]
        ]
        if entrance.time is not None:
            self.puzzles.external_signals["archive_entry_open"] = False
        pickup = self.puzzles.level_objects[self.active_data["refs"]["flashlight"]]
        if (
            not self.flashlight
            and abs(game.player.x - pickup.x) < 4
            and abs(game.player.y - pickup.y) < 5
        ):
            self.flashlight, pickup.collected, pickup.enabled = True, True, False
            self.flashlight_swallow = 1.25
            self.flashlight_notice_pending = True
            self.flashlight_on = False
            game.player.velocity_x = game.player.velocity_y = 0
        if self.flashlight_swallow > 0:
            return
        if game.player.x >= self.return_rat.x - 32 and self.burst_time is None:
            self.burst_time = 0
            self.lights_on = True
            game.flash_time = 0.45
            game.camera.shake_time = 0.45
            game.player.velocity_x = 0
        if self.burst_time is not None and not self.return_started:
            self.burst_time += delta_time
            if self.burst_time >= 0.65:
                self.dialogue, self.popup = start_rat_return(self), True
                self.return_started = True

    def tick_archive(self, game, delta_time):
        self.flashlight_swallow = max(0, self.flashlight_swallow - delta_time)
        self.slam_time = max(0, self.slam_time - delta_time)
        if self.flashlight_notice_pending and self.flashlight_swallow <= 0:
            self.flashlight_notice_pending = False
            self.flashlight_on = True
            self.popup, self.popup_reason = True, "flashlight"

    def reset_archive(self, game):
        self.puzzles.external_signals["archive_entry_open"] = True
        self.archive_entered = self.lights_on = self.flashlight = (
            self.return_started
        ) = False
        self.burst_time = None
        self.flashlight_on = self.flashlight_notice_pending = False
        self.flashlight_swallow = 0

    def draw_archive_background(self, game, canvas):
        burrow = next(
            data for data in self.active_data["objects"] if data["type"] == "tunnel"
        )
        canvas.rectangle(
            burrow["x"],
            burrow["y"] - 12,
            burrow["width"],
            burrow["height"] + 60,
            (25, 20, 16),
        )
        for offset in range(0, int(burrow["width"]), 5):
            x = burrow["x"] + offset
            if canvas.x - 5 <= x <= canvas.x + canvas.world_width + 5:
                canvas.line(
                    x,
                    burrow["y"] + 2 + (offset % 4),
                    x + 2,
                    burrow["y"] + 2.5 + (offset % 4),
                    (33, 26, 19),
                )

    def draw_archive_overlay(self, game, canvas):
        if self.flashlight_swallow > 0:
            pickup = self.puzzles.level_objects[self.active_data["refs"]["flashlight"]]
            elapsed = 1.25 - self.flashlight_swallow
            fraction = min(1, elapsed / 0.85)
            mouth_x, mouth_y = game.player.transform_point(3, 1.6)
            x = pickup.x + (mouth_x - pickup.x) * fraction
            y = pickup.y + (mouth_y - pickup.y) * fraction
            if elapsed > 0.85:
                swallow = min(1, (elapsed - 0.85) / 0.4)
                throat_x, throat_y = game.player.transform_point(0.7, 0.8)
                x += (throat_x - x) * swallow
                y += (throat_y - y) * swallow
            else:
                import math

                y += math.sin(fraction * math.pi) * 1.5
            canvas.rectangle(
                x, y, max(0.4, 4 * (1 - fraction * 0.8)), 1.2, (126, 143, 108)
            )
            canvas.rectangle(
                x + max(0.4, 3 * (1 - fraction * 0.8)),
                y - 0.2,
                0.8,
                1.6,
                (235, 232, 177),
            )
        from render import dark_archive

        dark_archive(self, game, canvas)

    def update_equipment(self, game):
        if self.flashlight and game.key_pressed("l"):
            self.flashlight_on = not self.flashlight_on


def initialize(scene):
    scene.initialize_archive()


def before_update(scene, game, delta_time):
    scene.tick_archive(game, delta_time)


def after_update(scene, game, delta_time):
    scene.update_archive(game, delta_time)


def reset(scene, game):
    scene.reset_archive(game)


def locked(scene):
    return scene.archive_locked


def popup(scene, game):
    if scene.popup_reason == "flashlight" and game.key_pressed("l"):
        scene.flashlight_on = True
        scene.popup = False
    elif game.key_pressed("f") or game.key_pressed("enter"):
        scene.popup = False


def popup_text(scene):
    return [
        "You ate a flashlight!",
        "Press L to toggle your light.",
        "Enter: continue.",
    ]


def draw_background(scene, game, canvas):
    scene.draw_archive_background(game, canvas)


def draw_overlay(scene, game, canvas):
    scene.draw_archive_overlay(game, canvas)


def can_time_travel(scene):
    return scene.puzzles.game.player.x < scene.return_rat.x - 35


RETURN_DIALOGUE = [
    ("Cat", "What are you doing here?"),
    ("Rat", "What are you doing here?"),
    ("Rat", "I wouldn't linger here alone if I were you."),
    (
        "Rat",
        "This part of the lab... it isn't stable. Floors give way, machines... bite. Heh.",
    ),
    ("Rat", "Strange things creep in when you're by yourself."),
    ("Rat", "Stay sharp, little paws. I'll be close if you... need me."),
    ("Cat", "Bro don't call me that... we're not like that"),
]


def start_rat_return(scene):
    def finish():
        scene.puzzles.external_signals["rat_exit_open"] = True

    return Dialogue(RETURN_DIALOGUE, finish)


def build_archive(level):
    level.configure(
        id="archive",
        name="Unlim8ted archives",
        left=1345,
        right=1920,
        floor=-48,
        checkpoint=[1350, -48],
        exit_timeline="moss",
        exit_y=-60,
        refs={
            "rat": "rat_return",
            "flashlight": "archive_flashlight",
            "entry_collapse": "archive_entry_collapse",
            "tunnel_collapse": "archive_tunnel_collapse",
        },
        signals=["archive_entry_open", "rat_exit_open"],
    )
    level.block(
        "archive_floor_left",
        x=1345,
        y=-52,
        width=145,
        height=4,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.block(
        "archive_floor_right",
        x=1504,
        y=-52,
        width=26,
        height=4,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.block(
        "archive_future_shaft_cap",
        x=1490,
        y=-52,
        width=14,
        height=4,
        timelines=["moss"],
        material="slab",
    )
    level.block(
        "archive_roof",
        x=1345,
        y=-19,
        width=185,
        height=5,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.block(
        "archive_past_partition",
        x=1383,
        y=-48,
        width=7,
        height=29,
        timelines=["lab"],
        material="slab",
    )
    level.block(
        "archive_lower_floor",
        x=1478,
        y=-80,
        width=52,
        height=12,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.block(
        "archive_lower_left",
        x=1474,
        y=-80,
        width=4,
        height=28,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.block(
        "archive_past_unexcavated",
        x=1530,
        y=-80,
        width=295,
        height=68,
        timelines=["lab"],
        material="dirt",
    )
    level.block(
        "archive_past_lower_wall",
        x=1525,
        y=-68,
        width=5,
        height=16,
        timelines=["lab"],
        material="slab",
    )
    level.block(
        "archive_lower_lintel",
        x=1525,
        y=-61,
        width=5,
        height=9,
        timelines=["moss"],
        material="slab",
    )
    level.block(
        "archive_rat_floor",
        x=1825,
        y=-80,
        width=95,
        height=12,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.block(
        "archive_rat_ceiling",
        x=1825,
        y=-36,
        width=95,
        height=5,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.block(
        "archive_end_wall",
        x=1915,
        y=-61,
        width=5,
        height=25,
        timelines=["lab", "moss"],
        material="slab",
    )
    level.plate(
        "archive_plate", name="archive_release", x=1363, y=-48, timelines=["lab"]
    )
    level.piston(
        "archive_piston",
        x=1490,
        y=-50,
        floor=-48,
        axis="horizontal",
        source="archive_release",
        timelines=["lab"],
    )
    level.wire(
        "archive_piston_wire",
        x=1363,
        y=-54,
        source="archive_release",
        target="archive_piston",
        timelines=["lab"],
        route=[[1367, -48], [1367, -54], [1497, -54], [1497, -50]],
    )
    level.box(
        "archive_timebox",
        x=1510,
        y=-48,
        timebox=True,
        timeline="moss",
        trapped_region=None,
    )
    level.collapse(
        "archive_entry_collapse", x=1341, y=-48, width=4, height=12, trigger_x=1353
    )
    level.collapse(
        "archive_tunnel_collapse", x=1526, y=-68, width=4, height=8, trigger_x=1542
    )
    level.door(
        "archive_broken_door",
        x=1525,
        y=-68,
        inputs=[],
        normally_open=True,
        timelines=["moss"],
        latch=False,
        broken=True,
    )
    level.decoration("archive_sign", kind="sign", x=1349, y=-35, timelines=["lab"])
    level.decoration(
        "archive_broken_sign", kind="broken_sign", x=1355, y=-48, timelines=["moss"]
    )
    level.decoration(
        "archive_blood",
        kind="blood",
        text="On Rus Him",
        x=1490,
        y=-57,
        timelines=["moss"],
    )
    level.decoration(
        "archive_flashlight", kind="flashlight", x=1625, y=-68, timelines=["moss"]
    )
    level.rat("rat_return", x=1860, y=-68, sleeping=False, timelines=["moss"])
    level.decoration(
        "archive_monitor_0", kind="monitor", x=1396, y=-45, timelines=["moss"], seed=1
    )
    level.decoration(
        "archive_monitor_1", kind="monitor", x=1421, y=-39, timelines=["moss"], seed=2
    )
    level.decoration(
        "archive_monitor_2", kind="monitor", x=1458, y=-45, timelines=["moss"], seed=3
    )
    level.decoration(
        "archive_monitor_3", kind="monitor", x=1507, y=-39, timelines=["moss"], seed=4
    )
    level.decoration(
        "archive_lower_tv_0", kind="monitor", x=1481, y=-67, timelines=["moss"], seed=2
    )
    level.decoration(
        "archive_lower_tv_1", kind="monitor", x=1508, y=-67, timelines=["moss"], seed=4
    )
    level.decoration(
        "archive_web_0", kind="web", x=1372, y=-48, timelines=["moss"], seed=0
    )
    level.decoration(
        "archive_web_1", kind="web", x=1408, y=-48, timelines=["moss"], seed=1
    )
    level.decoration(
        "archive_web_2", kind="web", x=1444, y=-48, timelines=["moss"], seed=2
    )
    level.decoration(
        "archive_web_3", kind="web", x=1470, y=-48, timelines=["moss"], seed=3
    )
    level.decoration(
        "archive_web_4", kind="web", x=1504, y=-48, timelines=["moss"], seed=4
    )
    level.decoration(
        "tunnel_roots_0", kind="roots", x=1560, y=-68, timelines=["moss"], seed=0
    )
    level.decoration(
        "tunnel_roots_1", kind="roots", x=1589, y=-68, timelines=["moss"], seed=1
    )
    level.decoration(
        "tunnel_roots_2", kind="roots", x=1660, y=-68, timelines=["moss"], seed=2
    )
    level.decoration(
        "tunnel_roots_3", kind="roots", x=1690, y=-68, timelines=["moss"], seed=3
    )
    level.decoration(
        "tunnel_roots_4", kind="roots", x=1745, y=-68, timelines=["moss"], seed=4
    )
    level.decoration(
        "tunnel_roots_5", kind="roots", x=1780, y=-68, timelines=["moss"], seed=5
    )
    level.door(
        "archive_slam_door",
        x=1340,
        y=-48,
        inputs=["archive_entry_open"],
        timelines=["lab", "moss"],
        latch=False,
    )
    level.block(
        "archive_slam_lintel",
        x=1340,
        y=-41,
        width=5,
        height=25,
        timelines=["lab", "moss"],
    )
    level.decoration(
        "archive_rocks_0", kind="rocks", x=1479, y=-68, timelines=["moss"], seed=0
    )
    level.decoration(
        "archive_rocks_1", kind="rocks", x=1508, y=-68, timelines=["moss"], seed=1
    )
    level.decoration(
        "archive_rocks_2", kind="rocks", x=1517, y=-68, timelines=["moss"], seed=2
    )
    level.tunnel(
        "archive_burrow",
        x=1530,
        y=-68,
        width=295,
        height=8,
        seed=17,
        roughness=1,
        timelines=["moss"],
    )
    level.decoration(
        "tunnel_pebbles_0", kind="rocks", x=1565, y=-68, timelines=["moss"], seed=0
    )
    level.decoration(
        "tunnel_pebbles_1", kind="rocks", x=1608, y=-68, timelines=["moss"], seed=1
    )
    level.decoration(
        "tunnel_pebbles_2", kind="rocks", x=1694, y=-68, timelines=["moss"], seed=2
    )
    level.decoration(
        "tunnel_pebbles_3", kind="rocks", x=1720, y=-68, timelines=["moss"], seed=3
    )
    level.decoration(
        "tunnel_pebbles_4", kind="rocks", x=1770, y=-68, timelines=["moss"], seed=4
    )
    level.decoration(
        "tunnel_pebbles_5", kind="rocks", x=1810, y=-68, timelines=["moss"], seed=5
    )
    level.block(
        "archive_past_rat_wall",
        x=1825,
        y=-80,
        width=95,
        height=54,
        timelines=["lab"],
        material="slab",
    )
    level.door(
        "archive_rat_exit", x=1915, y=-68, inputs=["rat_exit_open"], timelines=["moss"]
    )
    level.decoration(
        "archive_strand_0", kind="strand", x=1396.5, y=-48, seed=0, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_1", kind="strand", x=1398.84, y=-48, seed=1, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_2", kind="strand", x=1402.28, y=-48, seed=2, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_3", kind="strand", x=1399.64, y=-48, seed=3, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_4", kind="strand", x=1415.65, y=-48, seed=4, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_5", kind="strand", x=1412.47, y=-48, seed=5, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_6", kind="strand", x=1412.32, y=-48, seed=6, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_7", kind="strand", x=1413.2, y=-48, seed=7, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_8", kind="strand", x=1416.62, y=-48, seed=8, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_9", kind="strand", x=1420.13, y=-48, seed=9, timelines=["moss"]
    )
    level.decoration(
        "archive_strand_10",
        kind="strand",
        x=1412.95,
        y=-48,
        seed=10,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_11",
        kind="strand",
        x=1448.66,
        y=-48,
        seed=11,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_12",
        kind="strand",
        x=1448.75,
        y=-48,
        seed=12,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_13",
        kind="strand",
        x=1447.58,
        y=-48,
        seed=13,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_14",
        kind="strand",
        x=1473.55,
        y=-48,
        seed=14,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_15",
        kind="strand",
        x=1477.54,
        y=-48,
        seed=15,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_16",
        kind="strand",
        x=1482.09,
        y=-48,
        seed=16,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_17",
        kind="strand",
        x=1480.99,
        y=-48,
        seed=17,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_18",
        kind="strand",
        x=1478.94,
        y=-48,
        seed=18,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_19",
        kind="strand",
        x=1478.29,
        y=-48,
        seed=19,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_20",
        kind="strand",
        x=1507.33,
        y=-48,
        seed=20,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_21",
        kind="strand",
        x=1506.24,
        y=-48,
        seed=21,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_22",
        kind="strand",
        x=1509.09,
        y=-48,
        seed=22,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_23",
        kind="strand",
        x=1506.52,
        y=-48,
        seed=23,
        timelines=["moss"],
    )
    level.decoration(
        "archive_strand_24",
        kind="strand",
        x=1510.06,
        y=-48,
        seed=24,
        timelines=["moss"],
    )



def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    scene = game.dungeon
    target_zoom = 0.75 if scene.dialogue is not None else 0.55 if scene.flashlight_swallow > 0 or scene.popup else 0.72
    camera.zoom += (target_zoom - camera.zoom) * min(1, delta_time * 4)
    if abs(camera.zoom - target_zoom) < 0.001:
        camera.zoom = target_zoom
    focus_x = game.player.x - camera.visible_width * 0.36
    focus_y = game.player.y + (3 if game.player.y < scene.active_data["floor"] - 10 else 10) - camera.visible_height * 0.5
    if scene.dialogue is not None:
        focus_x = (game.player.x + 2 + scene.return_rat.x + 6) / 2 - camera.visible_width * 0.5
        focus_y = game.player.y + 8 - camera.visible_height * 0.4
    camera.x += (focus_x - camera.x) * min(1, delta_time * 5)
    camera.y += (focus_y - camera.y) * min(1, delta_time * 4)
    camera.shake_time = max(0, camera.shake_time - delta_time)
