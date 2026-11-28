"""Editable copy of Past Gate for the second iteration."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "loop_past_gate")
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)

def build_loop_past_gate(level):
    level.configure(
        id='loop_past_gate',
        name='Second Iteration - Past Gate',
        left=4656,
        right=4856,
        floor=-188,
        checkpoint=[4668, -174],
        replay_source='past_gate',
    )
    level.block('loop_object_026', x=4656, y=-223, width=200, height=35, timelines=['lab', 'moss'])
    level.block('loop_object_027', x=4656, y=-159, width=200, height=5, timelines=['lab', 'moss'])
    level.block('loop_object_028', x=4656, y=-188, width=34, height=14, timelines=['lab', 'moss'])
    level.box('loop_object_029', x=4711, y=-188, timebox=False, timeline='moss', trapped_region=None)
    level.plate('loop_object_030', x=4750, y=-188, name='loop_intro_3', timelines=['lab'])
    level.door('loop_object_031', x=4811, y=-188, inputs=['loop_intro_3'], timelines=['lab'], latch=False)
    level.block('loop_object_032', x=4811, y=-181, width=5, height=22, timelines=['lab', 'moss'])
    level.block('loop_object_033', x=4811, y=-188, width=5, height=7, timelines=['moss'])
    level.wire(
        'loop_object_034',
        x=4750,
        y=-193,
        source='loop_intro_3',
        target='loop_object_031',
        timelines=['lab'],
        route=[[4754, -188], [4754, -191], [4813.5, -191], [4813.5, -183]],
    )
    level.decoration('loop_past_gate_fern_0', kind='plant', x=4671, y=-188, timelines=['moss'], seed=0)
    level.decoration(
        'loop_past_gate_note_0',
        kind='writing',
        x=4671,
        y=-173,
        timelines=['lab'],
        text='T+1 = T',
    )
    level.decoration('loop_past_gate_fern_1', kind='plant', x=4717, y=-188, timelines=['moss'], seed=3)
    level.decoration('loop_past_gate_fern_2', kind='plant', x=4763, y=-188, timelines=['moss'], seed=6)
    level.decoration('loop_past_gate_fern_3', kind='plant', x=4809, y=-188, timelines=['moss'], seed=9)
