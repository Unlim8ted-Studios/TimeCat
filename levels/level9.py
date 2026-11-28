"""Empty laboratory section 1; puzzle geometry is authored in the editor."""

from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, _ = load_level(scene.puzzles, document, "deep_lab_1")
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)


def build_deep_lab_1(level):
    level.configure(id="deep_lab_1", name="Deep Laboratory 1 (Empty)", left=2009, right=2249, floor=-68, checkpoint=[2021, -68], refs={}, signals=[])
    level.block("deep_lab_1_floor", x=2009, y=-80, width=240, height=12)
    level.block("deep_lab_1_ceiling", x=2009, y=-28, width=240, height=5)
