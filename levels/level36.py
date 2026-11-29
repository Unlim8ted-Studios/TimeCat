"""Experimental Laboratory 5 (Empty); geometry remains editable in the level workshop."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "experimental_lab_5")
    for item in objects.values():
        if type(item).__name__ == "PlacementMark":
            item.dead = True
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)


def reset(scene, game):
    scene.finale.retry()


def start(game):
    from story_finale import preview_finale
    preview_finale(game, "experimental_lab_5")

def build_experimental_lab_5(level):
    level.configure(
        id='experimental_lab_5',
        name='Experimental Laboratory 5 (Empty)',
        left=7729,
        right=7969,
        floor=-188,
        checkpoint=[7741, -188],
        refs={},
        signals=[],
    )
    level.block('experimental_lab_5_floor', x=7729, y=-200, width=240, height=12)
    level.block('experimental_lab_5_roof', x=7729, y=-148, width=240, height=5)
