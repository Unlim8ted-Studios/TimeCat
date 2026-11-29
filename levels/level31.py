"""Spider Chamber - Interference; geometry remains editable in the level workshop."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "interference")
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
    preview_finale(game, "interference")

def build_interference(level):
    level.configure(
        id='interference',
        name='Spider Chamber - Interference',
        left=6429,
        right=6769,
        floor=-188,
        checkpoint=[6441, -188],
        refs={'machine_0': 'interference_machine_0',
         'machine_1': 'interference_machine_1',
         'machine_2': 'interference_machine_2',
         'exit': 'interference_exit_wall'},
        signals=['interference_stop_0', 'interference_stop_1', 'interference_stop_2'],
    )
    level.block('interference_floor', x=6429, y=-200, width=340, height=12)
    level.block('interference_roof', x=6429, y=-124, width=340, height=5)
    level.mark('interference_machine_0', x=6489, y=-188)
    level.mark('interference_machine_1', x=6585, y=-188)
    level.mark('interference_machine_2', x=6681, y=-188)
    level.block('interference_exit_wall', x=6762, y=-188, width=7, height=64)
