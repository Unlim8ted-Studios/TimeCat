"""Surveillance Room; geometry remains editable in the level workshop."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "surveillance")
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
    preview_finale(game, "surveillance")

def build_surveillance(level):
    level.configure(
        id='surveillance',
        name='Surveillance Room',
        left=8449,
        right=8609,
        floor=-212,
        checkpoint=[8473, -212],
        refs={'terminal': 'surveillance_terminal',
         'timebox': 'surveillance_timebox',
         'breach': 'surveillance_breach',
         'monitor': 'surveillance_monitor'},
        signals=[],
    )
    level.block('surveillance_floor', x=8449, y=-224, width=160, height=12)
    level.block('surveillance_roof', x=8449, y=-172, width=160, height=5)
    level.block('surveillance_left_wall', x=8449, y=-212, width=6, height=40)
    level.block('surveillance_right_wall', x=8603, y=-212, width=6, height=40)
    level.mark('surveillance_terminal', x=8504, y=-212)
    level.mark('surveillance_timebox', x=8567, y=-212)
    level.mark('surveillance_breach', x=8449, y=-194)
    level.mark('surveillance_monitor', x=8500, y=-205)
