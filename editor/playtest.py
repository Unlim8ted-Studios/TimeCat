"""Start a local playtest from the editor's saved Python level source."""

import json
import os


def apply_editor_checkpoint(game,identifier=None,timeline=None,spawn=None):
    if identifier is not None:
        from engine.content.levels import resolve_level_id
        identifier=resolve_level_id(identifier)
    explicit=identifier is not None
    source = None if explicit else os.environ.get("ASCIICAT_ART_SOURCE")
    if source:
        import ast, pathlib, engine.entities as entities
        source_path=pathlib.Path(source)
        if source_path.is_dir():
            from engine.content.modules import load_entities
            load_entities(vars(entities));text=''
        else:text = source_path.read_text(encoding="utf-8")
        for node in ast.parse(text).body:
            if isinstance(node, ast.ClassDef) and any(isinstance(item, ast.Assign) and any(isinstance(target, ast.Name) and target.id in ("_editor_art", "_asset_entry") for target in item.targets) for item in node.body):
                exec(compile(ast.Module(body=[node], type_ignores=[]), source, "exec"), entities.__dict__)
    identifier = identifier or os.environ.get("ASCIICAT_EDITOR_LEVEL")
    if not identifier:
        return
    if identifier == "origin":
        point = spawn if explicit else json.loads(os.environ.get("ASCIICAT_EDITOR_SPAWN", "null"))
        if point is not None:
            game.cutscene = None
            game.player.sleep_amount = 0
            game.enter_stage("hike")
            game.player.x,game.player.y = point
            game.player.velocity_x = game.player.velocity_y = 0
        game.camera.x = game.player.x-game.camera.visible_width*.36
        game.camera.y = game.player.y-game.camera.visible_height*.2
        return
    if identifier in ("interference", "temporal_core", "surveillance") or identifier.startswith("experimental_lab_"):
        from story_finale import preview_finale
        preview_finale(game, identifier)
    if identifier.startswith("independent_lab_"):
        from story_distrust import preview_branch
        preview_branch(game, identifier)
    elif identifier == "loop_restoration":
        from story_distrust import preview_warning
        preview_warning(game)
        identifier = "restoration"
    scene = game.dungeon
    scene.button_eaten = scene.button.eaten = scene.time_unlocked = scene.gap_seen = (
        scene.power_hint_shown
    ) = scene.rat_spoken = True
    scene.puzzles.external_signals["rat_lever"] = True
    scene.rat.sleeping = False
    game.enter_stage("dungeon")
    data = next(level for level in scene.layout if level["id"] == identifier)
    if identifier in ("restoration", "timebox", "archive", "boss"):
        scene.preview_level(game, identifier)
    elif identifier in ("collapsed_light", "past_gate"):
        scene.enter_chamber(game, 2 if identifier == "collapsed_light" else 3)
    else:
        scene.puzzles.respawn(game, tuple(data["checkpoint"]))
    point = spawn if explicit else json.loads(os.environ.get("ASCIICAT_EDITOR_SPAWN", "null"))
    if point is not None:
        scene.puzzles.respawn(game, tuple(point))
    scene.timeline = timeline or os.environ.get("ASCIICAT_EDITOR_TIMELINE", "moss")
    for block in scene.puzzles.blocks:
        block.enabled = scene.timeline in block.timelines
    for box in scene.puzzles.boxes:
        box.enabled = not box.timebox or box.timeline == scene.timeline
    scene.puzzles.refresh()
    scene.locate(game)
    game.camera.x = game.player.x - game.camera.visible_width * 0.36
    game.camera.y = game.player.y - 8

def launch_terminal(project,level,timeline='moss',spawn=None):
    """Launch the selected saved project in its terminal fallback for playtesting."""
    import subprocess
    import sys
    from pathlib import Path
    from engine.content.files import ENGINE_ROOT
    from engine.content.files import project_root
    root=getattr(project,'root',None) or project_root(project.path) or project.path.parent
    env=os.environ.copy();env.update(TIMECAT_PROJECT_ROOT=str(root),ASCIICAT_LEVEL_SOURCE=str(root/'content/levels'),ASCIICAT_ART_SOURCE=str(root/'content/entities'),ASCIICAT_EDITOR_LEVEL=level['id'],ASCIICAT_EDITOR_TIMELINE=timeline,ASCIICAT_EDITOR_SPAWN=json.dumps(spawn))
    source=ENGINE_ROOT/'main.py'
    command=[sys.executable]+([str(source)] if source.exists() else [])+['--terminal','--scene','forest' if level.get('scene')=='origin' else 'dungeon']
    return subprocess.Popen(command,cwd=ENGINE_ROOT,env=env,creationflags=subprocess.CREATE_NEW_CONSOLE if os.name=='nt' else 0)
