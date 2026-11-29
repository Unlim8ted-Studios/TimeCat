"""Editable copy of Restoration for the second iteration."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "loop_restoration")
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)

def build_loop_restoration(level):
    level.configure(
        id='loop_restoration',
        name='Second Iteration - Restoration',
        left=4856,
        right=4989,
        floor=-188,
        checkpoint=[4866, -188],
        replay_source='restoration',
        refs={'warning_escape': 'loop_warning_escape'},
    )
    level.block('loop_object_035', x=4855, y=-231, width=134, height=43, timelines=['lab', 'moss'])
    level.block('loop_object_036', x=4856, y=-159, width=133, height=5, timelines=['lab', 'moss'], layer=4)
    level.box('loop_object_037', x=4876, y=-188, timebox=False, timeline='moss', trapped_region=None)
    level.plate('loop_object_038', x=4896, y=-188, name='loop_return_origin', timelines=['moss'])
    level.plate('loop_object_039', x=4919, y=-188, name='loop_return_middle', timelines=['moss'])
    level.mark('loop_object_040', x=4896, y=-188)
    level.door(
        'loop_object_042',
        x=4935,
        y=-188,
        inputs=['loop_return_middle'],
        timelines=['moss'],
        latch=False,
    )
    level.block('loop_object_043', x=4934, y=-181, width=7, height=24, timelines=['lab', 'moss'])
    level.block('loop_object_044', x=4934, y=-188, width=7, height=7, timelines=['lab'])
    level.wire(
        'loop_object_045',
        x=4885,
        y=-193,
        source='loop_return_middle',
        target='loop_object_042',
        timelines=['moss'],
        route=[[4924, -188], [4924, -190], [4937.5, -190], [4937.5, -188]],
        layer=4,
    )
    level.door(
        'loop_object_046',
        x=4961,
        y=-188,
        inputs=['loop_return_origin'],
        timelines=['moss'],
        latch=False,
    )
    level.block('loop_object_047', x=4960, y=-181, width=7, height=23, timelines=['lab', 'moss'])
    level.block('loop_object_048', x=4960, y=-188, width=7, height=7, timelines=['lab'])
    level.wire(
        'loop_object_049',
        x=4896,
        y=-193,
        source='loop_return_origin',
        target='loop_object_046',
        timelines=['moss'],
        route=[[4900, -188], [4900, -192], [4963.5, -192], [4963.5, -188]],
        layer=4,
    )
    level.decoration('loop_restoration_fern_0', kind='plant', x=4871, y=-188, timelines=['moss'], seed=0)
    level.decoration('loop_restoration_desk_0', kind='desk', x=4881, y=-188, timelines=['lab'], seed=0)
    level.decoration('loop_restoration_fern_1', kind='plant', x=4917, y=-188, timelines=['moss'], seed=3)
    level.decoration('loop_restoration_fern_2', kind='plant', x=4954, y=-188, timelines=['moss'], seed=6)

    level.mark("loop_warning_escape", x=4919, y=-176)
