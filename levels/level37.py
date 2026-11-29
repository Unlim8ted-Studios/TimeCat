"""Central Temporal Chamber; geometry remains editable in the level workshop."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "temporal_core")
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
    preview_finale(game, "temporal_core")

def build_temporal_core(level):
    level.configure(
        id='temporal_core',
        name='Central Temporal Chamber',
        left=7969,
        right=8449,
        floor=-188,
        checkpoint=[7993, -188],
        refs={'machine_0': 'temporal_core_machine_0',
         'machine_1': 'temporal_core_machine_1',
         'machine_2': 'temporal_core_machine_2',
         'exit': 'temporal_core_exit_wall'},
        signals=['temporal_core_stop_0', 'temporal_core_stop_1', 'temporal_core_stop_2', 'core_escape'],
    )
    level.block('temporal_core_floor', x=7969, y=-200, width=480, height=12)
    level.block('temporal_core_roof', x=7969, y=-124, width=480, height=5)
    level.mark('temporal_core_machine_0', x=8029, y=-188)
    level.mark('temporal_core_machine_1', x=8185, y=-188)
    level.mark('temporal_core_machine_2', x=8341, y=-188)
    level.block('temporal_core_exit_wall', x=8442, y=-188, width=7, height=64)
