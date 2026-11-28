"""Editable copy of Collapsed Light for the second iteration."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "loop_collapsed_light")
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)

def build_loop_collapsed_light(level):
    level.configure(
        id='loop_collapsed_light',
        name='Second Iteration - Collapsed Light',
        left=4456,
        right=4656,
        floor=-174,
        checkpoint=[4468, -160],
        replay_source='collapsed_light',
    )
    level.block('loop_object_016', x=4455, y=-203, width=201, height=29, timelines=['lab', 'moss'])
    level.block('loop_object_017', x=4456, y=-145, width=200, height=5, timelines=['lab', 'moss'])
    level.block('loop_object_018', x=4456, y=-174, width=34, height=14, timelines=['lab', 'moss'])
    level.box(
        'loop_object_019',
        x=4536,
        y=-174,
        timebox=False,
        timeline='moss',
        trapped_region=[4529, 4547, -174],
    )
    level.plate('loop_object_020', x=4572, y=-174, name='loop_intro_2', timelines=['moss'])
    level.door('loop_object_021', x=4611, y=-174, inputs=['loop_intro_2'], timelines=['moss'], latch=False)
    level.block('loop_object_022', x=4611, y=-167, width=5, height=22, timelines=['lab', 'moss'])
    level.block('loop_object_023', x=4611, y=-174, width=5, height=7, timelines=['lab'])
    level.wire(
        'loop_object_024',
        x=4572,
        y=-179,
        source='loop_intro_2',
        target='loop_object_021',
        timelines=['moss'],
        route=[[4576, -174], [4576, -177], [4613.5, -177], [4613.5, -169]],
    )
    level.fixture('loop_object_025', x=4538, y=-154)
    level.decoration('loop_collapsed_light_fern_0', kind='plant', x=4471, y=-174, timelines=['moss'], seed=0)
    level.decoration('loop_collapsed_light_fern_1', kind='plant', x=4517, y=-174, timelines=['moss'], seed=3)
    level.decoration('loop_collapsed_light_fern_2', kind='plant', x=4563, y=-174, timelines=['moss'], seed=6)
    level.decoration('loop_collapsed_light_desk_2', kind='desk', x=4573, y=-174, timelines=['lab'], seed=2)
    level.decoration('loop_collapsed_light_fern_3', kind='plant', x=4609, y=-174, timelines=['moss'], seed=9)
    level.actor(
        'loop_actor_0bd38153',
        x=4551,
        y=-170,
        entity_class='Calendar',
        settings={'width': 8, 'height': 10, 'layer': 1},
        timelines=['lab'],
    )
    level.actor(
        'loop_actor_3801dcd5',
        x=4551,
        y=-174,
        entity_class='Calendar',
        settings={'width': 8, 'height': 10, 'layer': 1},
        timelines=['moss'],
        rotation=0,
        layer=4,
    )
