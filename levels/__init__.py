"""Assemble level handlers; gameplay remains in each owning level module."""

def level_handlers():
    from levels import level2, level3, level4, level5, level6, level7, level8
    return dict(zip(("dungeon_intro", "collapsed_light", "past_gate", "restoration", "timebox", "archive", "boss"), (level2, level3, level4, level5, level6, level7, level8)))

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
