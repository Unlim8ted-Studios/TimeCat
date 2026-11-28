"""Restoration puzzle layout, edited through the Python level builders."""

from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "restoration")
    return PuzzleLevel(
        data["name"],
        data["left"],
        data["right"],
        data["floor"],
        tuple(data["checkpoint"]),
        data.get("exit_timeline", "moss"),
        data.get("exit_y"),
    )


def build_restoration(level):
    level.configure(
        id="restoration",
        name="Restoration",
        left=680,
        right=813,
        floor=-28,
        checkpoint=[690, -28],
    )
    level.block(
        "object_035", x=679, y=-71, width=134, height=43, timelines=["lab", "moss"]
    )
    level.block('object_036', x=680, y=1, width=133, height=5, timelines=['lab', 'moss'], layer=4)
    level.box(
        "object_037", x=700, y=-28, timebox=False, timeline="moss", trapped_region=None
    )
    level.plate("object_038", x=720, y=-28, name="return_origin", timelines=["moss"])
    level.plate("object_039", x=743, y=-28, name="return_middle", timelines=["moss"])
    level.mark("object_040", x=720, y=-28)
    level.door(
        "object_042",
        x=759,
        y=-28,
        inputs=["return_middle"],
        timelines=["moss"],
        latch=False,
    )
    level.block(
        "object_043", x=758, y=-21, width=7, height=24, timelines=["lab", "moss"]
    )
    level.block("object_044", x=758, y=-28, width=7, height=7, timelines=["lab"])
    level.wire(
        'object_045',
        x=709,
        y=-33,
        source='return_middle',
        target='object_042',
        timelines=['moss'],
        route=[[748, -28], [748, -30], [761.5, -30], [761.5, -28]],
        layer=4,
    )
    level.door(
        "object_046",
        x=785,
        y=-28,
        inputs=["return_origin"],
        timelines=["moss"],
        latch=False,
    )
    level.block(
        "object_047", x=784, y=-21, width=7, height=23, timelines=["lab", "moss"]
    )
    level.block("object_048", x=784, y=-28, width=7, height=7, timelines=["lab"])
    level.wire(
        'object_049',
        x=720,
        y=-33,
        source='return_origin',
        target='object_046',
        timelines=['moss'],
        route=[[724, -28], [724, -32], [787.5, -32], [787.5, -28]],
        layer=4,
    )
    level.decoration(
        "restoration_fern_0", kind="plant", x=695, y=-28, timelines=["moss"], seed=0
    )
    level.decoration(
        "restoration_desk_0", kind="desk", x=705, y=-28, timelines=["lab"], seed=0
    )
    level.decoration(
        "restoration_fern_1", kind="plant", x=741, y=-28, timelines=["moss"], seed=3
    )
    level.decoration(
        "restoration_fern_2", kind="plant", x=778, y=-28, timelines=["moss"], seed=6
    )



def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)
