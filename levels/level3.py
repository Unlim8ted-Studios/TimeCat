"""Collapsed light level."""

from editor.level_data import load_level
from mechanics import Chamber


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "collapsed_light")
    return Chamber(scene, data, objects, 2)


def build_collapsed_light(level):
    level.configure(
        id="collapsed_light",
        name="Collapsed Light",
        left=280,
        right=480,
        floor=-14,
        checkpoint=[292, 0],
    )
    level.block(
        "object_016", x=279, y=-43, width=201, height=29, timelines=["lab", "moss"]
    )
    level.block(
        "object_017", x=280, y=15, width=200, height=5, timelines=["lab", "moss"]
    )
    level.block(
        "object_018", x=280, y=-14, width=34, height=14, timelines=["lab", "moss"]
    )
    level.box(
        "object_019",
        x=360,
        y=-14,
        timebox=False,
        timeline="moss",
        trapped_region=[353, 371, -14],
    )
    level.plate("object_020", x=396, y=-14, name="intro_2", timelines=["moss"])
    level.door(
        "object_021", x=435, y=-14, inputs=["intro_2"], timelines=["moss"], latch=False
    )
    level.block(
        "object_022", x=435, y=-7, width=5, height=22, timelines=["lab", "moss"]
    )
    level.block("object_023", x=435, y=-14, width=5, height=7, timelines=["lab"])
    level.wire(
        "object_024",
        x=396,
        y=-19,
        source="intro_2",
        target="object_021",
        timelines=["moss"],
        route=[[400, -14], [400, -17], [437.5, -17], [437.5, -9]],
    )
    level.fixture("object_025", x=362, y=6)
    level.decoration(
        "collapsed_light_fern_0", kind="plant", x=295, y=-14, timelines=["moss"], seed=0
    )
    level.decoration(
        "collapsed_light_fern_1", kind="plant", x=341, y=-14, timelines=["moss"], seed=3
    )
    level.decoration(
        "collapsed_light_fern_2", kind="plant", x=387, y=-14, timelines=["moss"], seed=6
    )
    level.decoration(
        "collapsed_light_desk_2", kind="desk", x=397, y=-14, timelines=["lab"], seed=2
    )
    level.decoration(
        "collapsed_light_fern_3", kind="plant", x=433, y=-14, timelines=["moss"], seed=9
    )
    level.actor(
        'actor_0bd38153',
        x=375,
        y=-10,
        entity_class='Calendar',
        settings={'width': 8, 'height': 10, 'layer': 1},
        timelines=['lab'],
    )
    level.actor(
        'actor_3801dcd5',
        x=375,
        y=-14,
        entity_class='Calendar',
        settings={'width': 8, 'height': 10, 'layer': 1},
        timelines=['moss'],
        rotation=0,
        layer=4,
    )



def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)
