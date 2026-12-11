"""Directional wind volumes shared by authored mechanisms and environmental effects."""
import math


def apply_wind(game, emitter, direction, power, distance, width, dt):
    if getattr(game,'_editor_visual_only',False):return 0
    distance=max(0.,float(distance));dt=max(0.,float(dt));power=max(0.,float(power))
    if not distance or not dt or not power:return 0
    timeline=getattr(getattr(game,'dungeon',None),'timeline','moss')
    if timeline not in getattr(emitter,'timelines',('lab','moss')):return 0
    if timeline not in getattr(emitter,'editor_timelines',('lab','moss')):return 0
    angle=math.radians(direction);dx,dy=math.cos(angle),math.sin(angle)
    ox=emitter.x+emitter.width*.5;oy=emitter.y+emitter.height*.5
    from engine.level_regions import resident_entities
    targets=list(resident_entities(game))
    for system in getattr(game,'particle_systems',()):targets.extend(system.particles)
    affected=0
    for target in targets:
        if target is emitter or target.dead or not getattr(target,'enabled',True):continue
        if getattr(target,'wind_affected',None) is False:continue
        movable=target is game.player or getattr(target,'wind_affected',False) or type(target).__name__ in ('Box','HouseProp','LooseObject','Particle','FlyingLeaf','FlyingBranch')
        if not movable:continue
        if timeline not in getattr(target,'timelines',('lab','moss')):continue
        x=target.x+target.width*.5-ox;y=target.y+target.height*.5-oy
        forward=x*dx+y*dy;across=abs(-x*dy+y*dx)
        radius=max(target.width,target.height)*.35
        if forward<0 or forward>distance or across>width*.5+radius:continue
        force=power*dt*(.3+.7*(1-forward/distance))
        if getattr(target,'carried',False):
            world=getattr(target,'world',getattr(getattr(game,'dungeon',None),'puzzles',None))
            if world is not None and getattr(world,'carried',None) is target:
                world.drop_box()
            else:target.carried=False
            # A release impulse makes the loss of grip visible immediately.
            force+=max(6,power*.1)*(.3+.7*(1-forward/distance))
        target.velocity_x+=dx*force;target.velocity_y+=dy*force
        affected+=1
    return affected
