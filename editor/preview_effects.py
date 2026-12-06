"""Animate mechanism artwork in game view without moving authored geometry."""
def advance(game,dt,timeline):
    from engine.scene_audio import SceneAudio
    game._editor_visual_only=True
    try:
        with SceneAudio.silenced():
            for entity in list(game.entities):
                if type(entity).__name__ in ('Fan','Effector'):entity.update(game,dt)
            for system in list(game.particle_systems):system.update(game,dt)
            game.particle_systems[:]=[system for system in game.particle_systems if not system.dead]
    finally:game._editor_visual_only=False


def draw_particles(editor,timeline):
    """Show actual simulated particle positions over the schematic viewport."""
    pg=editor.pg
    for system in editor.game.particle_systems:
        for particle in system.particles:
            if particle.dead or timeline not in getattr(particle,'editor_timelines',('lab','moss')):continue
            color=tuple(max(0,min(255,int(c))) for c in particle.color[:3])
            pos=editor.world_screen(particle.x,particle.y)
            if getattr(particle,'shape','')=='streak':
                end=editor.world_screen(particle.x-particle.velocity_x*.04,particle.y-particle.velocity_y*.04)
                pg.draw.aaline(editor.screen,color,pos,end)
            else:pg.draw.circle(editor.screen,color,pos,2)
