"""Empty chase section 6; fill its puzzles in the editor."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "rat_chase_6")
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)


def reset(scene, game):
    scene.chase.reset_checkpoint()


def start(game):
    scene = game.dungeon
    scene.preview_level(game, "rat_chase_6")
    scene.puzzles.reset_level(scene.active_data, "moss")
    scene.chase.begin_chase()

def build_rat_chase_6(level):
    level.configure(
        id='rat_chase_6',
        name='Rat Chase 6 (Empty)',
        left=4749,
        right=4989,
        floor=-68,
        checkpoint=[4761, -68],
        refs={'drop': 'chase_return_drop', 'collapse': 'chase_return_floor'},
        signals=[],
    )
    level.block('chase_last_floor_left', x=4749, y=-80, width=149, height=12)
    level.block('chase_return_floor', x=4898, y=-80, width=20, height=12)
    level.block('chase_last_floor_right', x=4918, y=-80, width=71, height=12)
    level.mark('chase_return_drop', x=4906, y=-68)
    level.block('rat_chase_6_ceiling', x=4749, y=-28, width=240, height=5)

    level.block("chase_return_past_wall", x=4904, y=-68, width=5, height=40, timelines=["lab"])
