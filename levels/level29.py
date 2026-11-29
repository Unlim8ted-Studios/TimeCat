"""Empty independent exploration section 5; build the puzzles in the editor."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "independent_lab_5")
    if "rat" in data.get("refs", {}):
        objects[data["refs"]["rat"]].dead = True
    return PuzzleLevel(data["name"], data["left"], data["right"], data["floor"], tuple(data["checkpoint"]))


def update_game(game, delta_time):
    game.dungeon.update(game, delta_time)


def update_camera(game, camera, delta_time):
    from helpers import follow_camera
    follow_camera(game, camera, delta_time)


def start(game):
    from story_distrust import preview_branch
    preview_branch(game, "independent_lab_5")


def build_independent_lab_5(level):
    level.configure(id="independent_lab_5", name="Independent Laboratory 5 (Empty)", left=5949, right=6189, floor=-188, checkpoint=[5961, -188], refs={}, signals=[])
    level.block("independent_lab_5_floor", x=5949, y=-200, width=240, height=12)
    level.block("independent_lab_5_ceiling", x=5949, y=-148, width=240, height=5)
