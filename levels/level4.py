"""Past gate level."""

from editor.level_data import load_level
from mechanics import Chamber


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "past_gate")
    return Chamber(scene, data, objects, 3)


def build_past_gate(level):
    level.configure(
        id="past_gate",
        name="Past Gate",
        left=480,
        right=680,
        floor=-28,
        checkpoint=[492, -14],
    )
    level.block(
        "object_026", x=480, y=-63, width=200, height=35, timelines=["lab", "moss"]
    )
    level.block(
        "object_027", x=480, y=1, width=200, height=5, timelines=["lab", "moss"]
    )
    level.block(
        "object_028", x=480, y=-28, width=34, height=14, timelines=["lab", "moss"]
    )
    level.box(
        "object_029", x=535, y=-28, timebox=False, timeline="moss", trapped_region=None
    )
    level.plate("object_030", x=574, y=-28, name="intro_3", timelines=["lab"])
    level.door(
        "object_031", x=635, y=-28, inputs=["intro_3"], timelines=["lab"], latch=False
    )
    level.block(
        "object_032", x=635, y=-21, width=5, height=22, timelines=["lab", "moss"]
    )
    level.block("object_033", x=635, y=-28, width=5, height=7, timelines=["moss"])
    level.wire(
        "object_034",
        x=574,
        y=-33,
        source="intro_3",
        target="object_031",
        timelines=["lab"],
        route=[[578, -28], [578, -31], [637.5, -31], [637.5, -23]],
    )
    level.decoration(
        "past_gate_fern_0", kind="plant", x=495, y=-28, timelines=["moss"], seed=0
    )
    level.decoration(
        "past_gate_note_0",
        kind="writing",
        x=495,
        y=-13,
        timelines=["lab"],
        text="T+1 = T",
    )
    level.decoration(
        "past_gate_fern_1", kind="plant", x=541, y=-28, timelines=["moss"], seed=3
    )
    level.decoration(
        "past_gate_fern_2", kind="plant", x=587, y=-28, timelines=["moss"], seed=6
    )
    level.decoration(
        "past_gate_fern_3", kind="plant", x=633, y=-28, timelines=["moss"], seed=9
    )



def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)
