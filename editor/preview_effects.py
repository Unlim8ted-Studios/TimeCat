"""Animate mechanism artwork in game view without moving authored geometry."""
def advance(game,dt,timeline):
    from engine.scene_audio import SceneAudio
    game._editor_visual_only=True
    try:
        with SceneAudio.silenced():
            from engine.level_regions import resident
            for entity in list(game.entities):
                if not resident(game,entity):continue
                if type(entity).__name__ in ('Fan','Effector','Water','Waterfall','Stream','DynamicRain'):entity.update(game,dt)
            for system in list(game.particle_systems):
                if resident(game,system):system.update(game,dt)
            game.particle_systems[:]=[system for system in game.particle_systems if not system.dead]
    finally:game._editor_visual_only=False


def draw_particles(editor,timeline):
    """Show actual simulated particle positions over the schematic viewport."""
    pg=editor.pg
    from engine.dynamic_rain import state
    for entity in getattr(editor.game,'water_volumes',()):
        if not getattr(entity,'dynamic_fluid',False):continue
        from engine.water import active
        if not active(editor.game,entity):continue
        for (x,y),(mass,age) in state(editor.game,entity)['cells'].items():
            data=state(editor.game,entity)
            velocity,phase=data.get('motion',{}).get((x,y),(0,0))
            falling=velocity>1 and (x,y-1) not in data['cells']
            offset=min(.95,phase+velocity*data['clock']) if falling else 0
            width=min(.85,.25+mass*.7) if falling else 1
            height=min(1.8,.35+velocity*.025) if falling else min(1,mass)
            a=editor.world_screen(x+(1-width)/2,y-offset);b=editor.world_screen(x+(1+width)/2,y-offset+height)
            rect=pg.Rect(a[0],b[1],max(1,b[0]-a[0]),max(1,a[1]-b[1]))
            if rect.colliderect(editor._pane_area):pg.draw.rect(editor.screen,entity.color,rect)
    for system in editor.game.particle_systems:
        for particle in system.particles:
            if particle.dead or timeline not in getattr(particle,'editor_timelines',('lab','moss')):continue
            color=tuple(max(0,min(255,int(c))) for c in particle.color[:3])
            pos=editor.world_screen(particle.x,particle.y)
            if getattr(particle,'shape','')=='streak':
                end=editor.world_screen(particle.x-particle.velocity_x*getattr(particle,'trail_duration',.04),particle.y-particle.velocity_y*getattr(particle,'trail_duration',.04))
                pg.draw.aaline(editor.screen,color,pos,end)
            else:pg.draw.circle(editor.screen,color,pos,2)


def animated(game,timelines=None):
    """Idle throttling must not stop effects in either visible timeline pane."""
    scene=getattr(game,'dungeon',None);original=getattr(scene,'timeline','moss')
    timelines=tuple(timelines or (original,))
    try:
        if any(getattr(v,'dynamic_fluid',False) and not v.dead for v in getattr(game,'water_volumes',())):return True
        for timeline in timelines:
            if scene is not None:scene.timeline=timeline
            for system in game.particle_systems:
                if any(not p.dead and timeline in getattr(p,'editor_timelines',('lab','moss')) for p in system.particles):return True
                if system.emitting and (system.enabled(game) if callable(system.enabled) else system.enabled):return True
        return False
    finally:
        if scene is not None:scene.timeline=original
