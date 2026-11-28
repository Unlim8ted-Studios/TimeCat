"""Empty chase section 3; fill its puzzles in the editor."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "rat_chase_3")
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
    scene.preview_level(game, "rat_chase_3")
    scene.puzzles.reset_level(scene.active_data, "moss")
    scene.chase.begin_chase()

def build_rat_chase_3(level):
    level.configure(
        id='rat_chase_3',
        name='Rat Chase 3 (Empty)',
        left=4029,
        right=4269,
        floor=-68,
        checkpoint=[4041, -68],
        refs={},
        signals=[],
    )
    level.block('rat_chase_3_floor', x=4029, y=-80, width=240, height=12)
    level.block('rat_chase_3_ceiling', x=4029, y=-28, width=240, height=5)
