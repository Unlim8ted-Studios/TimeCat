"""Animate mechanism artwork in game view without moving authored geometry."""
def advance(game,dt,timeline):
    from engine.scene_audio import SceneAudio
    game._editor_visual_only=True
    try:
        with SceneAudio.silenced():
            for entity in list(game.entities):
                if type(entity).__name__=='Fan':entity.update(game,dt)
            for system in list(game.particle_systems):system.update(game,dt)
            game.particle_systems[:]=[system for system in game.particle_systems if not system.dead]
    finally:game._editor_visual_only=False
