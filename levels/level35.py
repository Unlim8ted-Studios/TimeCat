"""Experimental Laboratory 4 (Empty); geometry remains editable in the level workshop."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "experimental_lab_4")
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
    preview_finale(game, "experimental_lab_4")

def build_experimental_lab_4(level):
    level.configure(
        id='experimental_lab_4',
        name='Experimental Laboratory 4 (Empty)',
        left=7489,
        right=7729,
        floor=-188,
        checkpoint=[7501, -188],
        refs={},
        signals=[],
    )
    level.block('experimental_lab_4_floor', x=7489, y=-200, width=240, height=12)
    level.block('experimental_lab_4_roof', x=7489, y=-148, width=240, height=5)
