"""Timebox puzzle layout, edited through the Python level builders."""

from tools.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "timebox")
    return PuzzleLevel(
        data["name"],
        data["left"],
        data["right"],
        data["floor"],
        tuple(data["checkpoint"]),
        data.get("exit_timeline", "moss"),
        data.get("exit_y"),
    )


def build_timebox(level):
    level.configure(
        id="timebox",
        name="The travelling cube",
        left=1000,
        right=1340,
        floor=-28,
        checkpoint=[1008, -28],
        exit_timeline="lab",
        exit_y=-36,
    )
    level.block(
        "object_050", x=999, y=-71, width=41, height=43, timelines=["lab", "moss"]
    )
    level.block(
        "object_051", x=1054, y=-32, width=195, height=4, timelines=["lab", "moss"]
    )
    level.block(
        "object_052", x=1000, y=4, width=249, height=4, timelines=["lab", "moss"]
    )
    level.block(
        "object_053", x=1035, y=-71, width=238, height=25, timelines=["lab", "moss"]
    )
    level.block(
        "object_054", x=1035, y=-48, width=4, height=16, timelines=["lab", "moss"]
    )
    level.box(
        "object_056", x=1020, y=-28, timebox=False, timeline="moss", trapped_region=None
    )
    level.plate(
        "object_057", x=1064, y=-28, name="piston_entry", timelines=["lab", "moss"]
    )
    level.plate(
        "object_058",
        x=1092,
        y=-28,
        name="piston_return",
        timelines=["lab"],
        weight_mode="box",
    )
    level.plate("object_059", x=1170, y=-28, name="piston_hall", timelines=["moss"])
    level.plate("object_060", x=1229, y=-28, name="piston_lower", timelines=["lab"])
    level.door(
        "object_061",
        x=1080,
        y=-28,
        inputs=["piston_entry", "piston_return"],
        timelines=["lab", "moss"],
        latch=False,
        latch_inputs=["piston_return"],
    )
    level.block(
        "object_062", x=1080, y=-21, width=5, height=25, timelines=["lab", "moss"]
    )
    level.wire(
        "object_063",
        x=1064,
        y=-33,
        source="piston_entry",
        target="object_061",
        timelines=["lab", "moss"],
        route=[[1068, -28], [1068, -31], [1082.5, -31], [1082.5, -23]],
    )
    level.wire(
        "object_064",
        x=1080,
        y=-33,
        source="piston_return",
        target="object_061",
        timelines=["lab"],
        route=[[1096, -28], [1096, -31], [1082.5, -31], [1082.5, -23]],
    )
    level.door(
        "object_066",
        x=1186,
        y=-28,
        inputs=["piston_hall"],
        timelines=["moss"],
        latch=False,
    )
    level.wire(
        "object_068",
        x=1174,
        y=-31,
        source="piston_hall",
        target="object_066",
        timelines=["moss"],
        route=[[1174, -28], [1174, -31], [1188.5, -31], [1188.5, -23]],
    )
    level.block("object_069", x=1224, y=-13, width=21, height=17, timelines=["lab"])
    level.block(
        "object_070", x=1245, y=-28, width=4, height=32, timelines=["lab", "moss"]
    )
    level.block(
        "object_072", x=1118, y=-14, width=22, height=2, timelines=["lab", "moss"]
    )
    level.box(
        "object_073", x=1092, y=-11, timebox=True, timeline="moss", trapped_region=None
    )
    level.block("object_075", x=1171, y=-28, width=53, height=32, timelines=["lab"])
    level.swing("object_076", x=1147, y=-14, trigger_x=1088, checkpoint=[1090, -22])
    level.piston("object_077", x=1040, y=-30, floor=-28, source="piston_lower")
    level.wire(
        "object_078",
        x=1047,
        y=-35,
        source="piston_lower",
        target="object_077",
        timelines=["lab"],
        route=[[1233, -28], [1233, -35], [1047, -35], [1047, -30]],
    )
    level.block(
        "object_080", x=1249, y=-32, width=21, height=40, timelines=["lab", "moss"]
    )
    level.block("object_081", x=1224, y=-13, width=21, height=17, timelines=["moss"])
    level.block(
        "timebox_exit_floor",
        x=1338,
        y=-54,
        width=12,
        height=6,
        timelines=["lab", "moss"],
    )
    level.decoration(
        "timebox_fern_0", kind="plant", x=1015, y=-28, timelines=["moss"], seed=0
    )
    level.decoration(
        "timebox_fern_1", kind="plant", x=1061, y=-28, timelines=["moss"], seed=3
    )
    level.decoration(
        "timebox_fern_2", kind="plant", x=1107, y=-28, timelines=["moss"], seed=6
    )
    level.decoration(
        "timebox_fern_3", kind="plant", x=1153, y=-28, timelines=["moss"], seed=9
    )
    level.decoration(
        "timebox_fern_4", kind="plant", x=1199, y=-28, timelines=["moss"], seed=12
    )
    level.decoration(
        "timebox_fern_5", kind="plant", x=1245, y=-28, timelines=["moss"], seed=15
    )
    level.decoration(
        "timebox_fern_6", kind="plant", x=1291, y=-28, timelines=["moss"], seed=18
    )
    level.block(
        "timebox_lower_connection",
        x=1270,
        y=-54,
        width=75,
        height=6,
        timelines=["lab", "moss"],
    )
    level.block(
        "timebox_past_shelf", x=1085, y=-14, width=19, height=2, timelines=["lab"]
    )



def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)
