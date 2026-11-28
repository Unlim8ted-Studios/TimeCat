"""Assemble level handlers; gameplay remains in each owning level module."""

def level_handlers():
    from levels import (
        level2, level3, level4, level5, level6, level7, level8,
        level9, level10, level11, level12, level13, level14,
        level15, level16, level17, level18, level19, level20,
        level21, level22, level23, level24,
    )
    return {
        "dungeon_intro": level2,
        "collapsed_light": level3,
        "past_gate": level4,
        "restoration": level5,
        "timebox": level6,
        "archive": level7,
        "boss": level8,
        "deep_lab_1": level9,
        "deep_lab_2": level10,
        "deep_lab_3": level11,
        "deep_lab_4": level12,
        "deep_lab_5": level13,
        "final_boss": level14,
        "rat_chase_1": level15,
        "rat_chase_2": level16,
        "rat_chase_3": level17,
        "rat_chase_4": level18,
        "rat_chase_5": level19,
        "rat_chase_6": level20,
        "loop_dungeon_intro": level21,
        "loop_collapsed_light": level22,
        "loop_past_gate": level23,
        "loop_restoration": level24,
    }


def create_session(game, document=None):
    from mechanics import LevelSession
    from levels.level2 import IntroLevel
    from levels.level7 import ArchiveLevel
    class Session(LevelSession, IntroLevel, ArchiveLevel):
        pass
    return Session(game, level_handlers(), document=document)

def current_level(game):
    from levels import level1
    scene = game.dungeon
    return scene.handlers.get(scene.active_data["id"], level1) if scene else level1

def start_scene(game, name):
    from levels import level1, level2
    if name in ("forest", "house", "origin", "hike", "eruption", "collapse"):
        level1.start(game, name)
    else:
        level2.enter(game)
        if name != "dungeon":
            handler = game.dungeon.handlers.get(name)
            if handler and hasattr(handler, "start"):
                handler.start(game)
            else:
                game.dungeon.preview_level(game, name)
