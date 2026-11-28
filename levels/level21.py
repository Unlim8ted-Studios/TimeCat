"""Editable copy of Dungeon Intro for the second iteration."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "loop_dungeon_intro")
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)

def build_loop_dungeon_intro(level):
    level.configure(
        id='loop_dungeon_intro',
        name='Second Iteration - Dungeon Intro',
        left=4172,
        right=4456,
        floor=-160,
        checkpoint=[4188, -160],
        refs={'bridge': 'loop_object_000',
         'gate': 'loop_object_001',
         'button': 'loop_object_009',
         'rat': 'loop_rat',
         'collapse': 'loop_intro_collapse'},
        signals=['loop_rat_lever'],
        replay_source='dungeon_intro',
    )
    level.block('loop_object_000', x=4324, y=-164, width=50, height=4, timelines=['lab'])
    level.door('loop_object_001', x=4404, y=-160, inputs=[], timelines=['lab'], latch=False)
    level.block('loop_object_002', x=4404, y=-153, width=5, height=20, timelines=['lab', 'moss'])
    level.block('loop_object_003', x=4130, y=-193, width=194, height=33, timelines=['lab', 'moss'])
    level.block('loop_object_004', x=4374, y=-194, width=85, height=34, timelines=['lab', 'moss'])
    level.block('loop_object_005', x=4130, y=-160, width=42, height=33, timelines=['lab', 'moss'])
    level.block('loop_object_006', x=4172, y=-133, width=14, height=6, timelines=['lab', 'moss'])
    level.block('loop_object_007', x=4219, y=-133, width=237, height=6, timelines=['lab', 'moss'])
    level.pedestal('loop_object_009', x=4203, y=-160)
    level.prop('loop_object_010', x=4194, y=-160, seed=0)
    level.prop('loop_object_011', x=4213, y=-160, seed=1)
    level.prop('loop_object_012', x=4225, y=-160, seed=2)
    level.prop('loop_object_013', x=4239, y=-160, seed=3)
    level.prop('loop_object_014', x=4395, y=-160, seed=4)
    level.prop('loop_object_015', x=4432, y=-160, seed=5)
    level.block('loop_block_mxpwscf', x=4456, y=-140, width=6, height=13, timelines=['lab'])
    level.block('loop_block_gj2medx', x=4456, y=-140, width=7, height=13, timelines=['moss'])
    level.loop_rat('loop_rat', x=4278, y=-160, sleeping=True, hidden_until_button=True)
    level.decoration('loop_rat_lever', kind='lever', x=4290, y=-160)
    level.door(
        'loop_rat_exit',
        x=4294,
        y=-160,
        inputs=['loop_rat_lever'],
        timelines=['lab', 'moss'],
        latch=False,
    )
    level.block('loop_rat_exit_lintel', x=4294, y=-153, width=5, height=20, timelines=['lab', 'moss'])
    level.collapse('loop_intro_collapse', x=4297, y=-160, width=5, height=8, trigger_x=4310)
    level.decoration('loop_cheese_0', kind='cheese', x=4273, y=-160, seed=0)
    level.decoration('loop_cheese_1', kind='cheese', x=4277, y=-160, seed=1)
    level.decoration('loop_cheese_2', kind='cheese', x=4287, y=-160, seed=2)
    level.decoration('loop_cheese_3', kind='cheese', x=4290, y=-160, seed=3)
    level.decoration('loop_dungeon_intro_fern_0', kind='plant', x=4191, y=-160, timelines=['moss'], seed=0)
    level.decoration('loop_dungeon_intro_fern_1', kind='plant', x=4237, y=-160, timelines=['moss'], seed=3)
    level.decoration('loop_dungeon_intro_desk_1', kind='desk', x=4247, y=-160, timelines=['lab'], seed=1)
    level.decoration('loop_dungeon_intro_fern_2', kind='plant', x=4283, y=-160, timelines=['moss'], seed=6)
    level.decoration(
        'loop_dungeon_intro_note_2',
        kind='writing',
        x=4283,
        y=-145,
        timelines=['lab'],
        text='E = MC2',
    )
    level.decoration('loop_dungeon_intro_fern_4', kind='plant', x=4375, y=-160, timelines=['moss'], seed=12)
    level.decoration('loop_dungeon_intro_fern_5', kind='plant', x=4421, y=-160, timelines=['moss'], seed=15)
    level.block('loop_entry_roof_right', x=4194, y=-133, width=25, height=6, timelines=['lab', 'moss'])
    level.decoration('loop_cheese_trail_0', kind='cheese', x=4215, y=-160)
    level.decoration('loop_cheese_trail_1', kind='cheese', x=4219, y=-160)
    level.decoration('loop_decoration_4cf3b4e9', kind='plant', x=4318, y=-160, timelines=['moss'], seed=12)
