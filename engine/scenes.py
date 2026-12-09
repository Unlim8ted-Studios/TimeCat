"""Assemble JSON-authored levels through engine-compatible module imports."""
from engine.content.modules import install
install()

from functools import lru_cache


@lru_cache(maxsize=128)
def _level_identity(path,stamp,size):
    from engine.content.files import read
    level=read(path)['level']
    return level['id'],level.get('scene')


def level_handlers():
    import importlib
    from engine.content.levels import level_files
    from engine.content.files import ROOT
    paths = level_files(ROOT / 'content/levels')
    if paths:
        handlers={}
        for path in paths:
            stat=path.stat();identifier,scene=_level_identity(str(path),stat.st_mtime_ns,stat.st_size)
            if scene!='origin':handlers[identifier]=importlib.import_module('levels.'+path.stem)
        return handlers
    from engine.content.native import release_manifest
    manifest=release_manifest()
    return {identifier:importlib.import_module(module) for identifier,module in manifest["levels"].items()}



def create_session(game, document=None):
    from engine.mechanics import LevelSession
    from levels.level2 import IntroLevel
    from levels.level7 import ArchiveLevel
    class Session(LevelSession, IntroLevel, ArchiveLevel):
        pass
    return Session(game, level_handlers(), document=document)

def current_level(game):
    scene = game.dungeon
    if scene is not None and getattr(scene,'custom_campaign',False):
        from engine.content import campaign
        return campaign
    from levels import level1
    return scene.handlers.get(scene.active_data["id"], level1) if scene else level1

def start_scene(game, name):
    from engine.content.levels import resolve_level_id
    name=resolve_level_id(name)
    if getattr(game.dungeon,'custom_campaign',False):
        data=next((level for level in game.dungeon.layout if level['id']==name),None)
        if data:game.dungeon.puzzles.respawn(game,tuple(data['checkpoint']));game.dungeon.locate(game)
        return
    from levels import level1, level2
    if name in ("truth", "ending"):
        from story_finale import preview_finale
        preview_finale(game, "surveillance", ending=name == "ending")
        return
    if name == "warning":
        from story_distrust import preview_warning
        preview_warning(game)
        return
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
