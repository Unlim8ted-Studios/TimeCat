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
        left=814,
        right=1084,
        floor=-28,
        checkpoint=[822, -28],
        exit_timeline="lab",
        exit_y=-36,
    )
    level.block(
        "object_050", x=813, y=-71, width=41, height=43, timelines=["lab", "moss"]
    )
    level.block(
        "object_051", x=868, y=-32, width=195, height=4, timelines=["lab", "moss"]
    )
    level.block('object_052', x=814, y=4, width=249, height=4, timelines=['lab', 'moss'], layer=4)
    level.block(
        "object_053", x=854, y=-71, width=230, height=25, timelines=["lab", "moss"]
    )
    level.box(
        "object_056", x=834, y=-28, timebox=False, timeline="moss", trapped_region=None
    )
    level.plate(
        "object_057", x=878, y=-28, name="piston_entry", timelines=["lab", "moss"]
    )
    level.plate(
        "object_058",
        x=906,
        y=-28,
        name="piston_return",
        timelines=["lab"],
        weight_mode="box",
    )
    level.plate("object_059", x=984, y=-28, name="piston_hall", timelines=["moss"])
    level.plate("object_060", x=1043, y=-28, name="piston_lower", timelines=["lab"])
    level.door(
        "object_061",
        x=894,
        y=-28,
        inputs=["piston_entry", "piston_return"],
        timelines=["lab", "moss"],
        latch=False,
        latch_inputs=["piston_return"],
    )
    level.block(
        "object_062", x=894, y=-21, width=5, height=25, timelines=["lab", "moss"]
    )
    level.wire(
        'object_063',
        x=878,
        y=-33,
        source='piston_entry',
        target='object_061',
        timelines=['lab', 'moss'],
        route=[[882, -28], [882, -30], [896, -30], [896.5, -28]],
        layer=4,
    )
    level.wire(
        'object_064',
        x=894,
        y=-33,
        source='piston_return',
        target='object_061',
        timelines=['lab'],
        route=[[910, -28], [910, -30], [897, -30], [896.5, -28]],
        layer=4,
    )
    level.door(
        "object_066",
        x=1000,
        y=-28,
        inputs=["piston_hall"],
        timelines=["moss"],
        latch=False,
    )
    level.wire(
        'object_068',
        x=988,
        y=-30,
        source='piston_hall',
        target='object_066',
        timelines=['moss'],
        route=[[988, -28], [988, -30], [1002.5, -30], [1002.5, -28]],
        layer=4,
    )
    level.block("object_069", x=1038, y=-13, width=21, height=17, timelines=["lab"])
    level.block(
        "object_070", x=1059, y=-28, width=4, height=32, timelines=["lab", "moss"]
    )
    level.block(
        "object_072", x=932, y=-14, width=22, height=2, timelines=["lab", "moss"]
    )
    level.box(
        "object_073", x=906, y=-11, timebox=True, timeline="moss", trapped_region=None
    )
    level.block("object_075", x=985, y=-28, width=53, height=32, timelines=["lab"])
    level.swing("object_076", x=961, y=-14, trigger_x=902, checkpoint=[904, -22])
    level.piston(
        'object_077',
        x=854,
        y=-30,
        floor=-28,
        source='piston_lower',
        layer=9,
        artwork='draw_edited_7553c848a91d',
        art_width=14,
        art_height=4,
    )
    level.wire(
        'object_078',
        x=862,
        y=-35,
        source='piston_lower',
        target='object_077',
        timelines=['lab'],
        route=[[1048, -28], [1048, -31], [868, -31], [868, -47], [861, -47]],
        layer=8,
    )
    level.block(
        "object_080", x=1063, y=-32, width=21, height=40, timelines=["lab", "moss"]
    )
    level.block("object_081", x=1038, y=-13, width=21, height=18, timelines=["moss"])
    level.decoration(
        "timebox_fern_0", kind="plant", x=829, y=-28, timelines=["moss"], seed=0
    )
    level.decoration(
        "timebox_fern_1", kind="plant", x=875, y=-28, timelines=["moss"], seed=3
    )
    level.decoration(
        "timebox_fern_2", kind="plant", x=921, y=-28, timelines=["moss"], seed=6
    )
    level.decoration(
        "timebox_fern_3", kind="plant", x=967, y=-28, timelines=["moss"], seed=9
    )
    level.decoration(
        "timebox_fern_4", kind="plant", x=1013, y=-28, timelines=["moss"], seed=12
    )
    level.decoration(
        "timebox_fern_5", kind="plant", x=1055, y=-28, timelines=["moss"], seed=15
    )
    level.block(
        "timebox_past_shelf", x=899, y=-14, width=19, height=2, timelines=['lab', 'moss']
    )
    level.block('block_3498a9cd', x=999, y=-20, width=39, height=25, material='slab', timelines=['moss'])
    level.block('block_94a2784b', x=984, y=-14, width=15, height=19, material='slab', timelines=['moss'])



def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)
