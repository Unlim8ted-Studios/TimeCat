"""Empty independent exploration section 2; build the puzzles in the editor."""
from editor.level_data import load_level
from mechanics import PuzzleLevel


def build(scene, document):
    data, objects = load_level(scene.puzzles, document, "independent_lab_2")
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
    preview_branch(game, "independent_lab_2")


def build_independent_lab_2(level):
    level.configure(id="independent_lab_2", name="Independent Laboratory 2 (Empty)", left=5229, right=5469, floor=-188, checkpoint=[5241, -188], refs={"rat": "independent_lab_2_rat"}, signals=[])
    level.block("independent_lab_2_floor", x=5229, y=-200, width=240, height=12)
    level.block("independent_lab_2_ceiling", x=5229, y=-148, width=240, height=5)
    level.mark("independent_lab_2_rat", x=5349, y=-188)
