"""Non-solid rectangular force regions shared by authored effector graphs."""
import math

def apply(game,entity,force_x,force_y,dt,affect_player=True,affect_boxes=True,affect_particles=True):
    if getattr(game,'_editor_visual_only',False):affect_player=affect_boxes=False
    timeline=getattr(getattr(game,'dungeon',None),'timeline','moss')
    if not getattr(entity,'enabled',True) or timeline not in getattr(entity,'timelines',('lab','moss')):return 0
    from engine.entities import Particle
    targets=list(game.entities)
    if affect_particles:
        for system in game.particle_systems:targets.extend(system.particles)
    angle=math.radians(getattr(entity,'art_rotation',0));c=math.cos(angle);s=math.sin(angle)
    cx=entity.x+entity.width/2;cy=entity.y+entity.height/2;count=0
    for target in targets:
        if target is entity or target.dead or not getattr(target,'enabled',True):continue
        particle=isinstance(target,Particle)
        if target is game.player:
            if not affect_player:continue
        elif particle:
            if not affect_particles:continue
        elif type(target).__name__ in ('Box','LooseObject','HouseProp'):
            if not affect_boxes or getattr(target,'carried',False):continue
        else:continue
        x=target.x+target.width/2-cx;y=target.y+target.height/2-cy
        lx=x*c+y*s;ly=-x*s+y*c
        if abs(lx)>entity.width/2+target.width/2 or abs(ly)>entity.height/2+target.height/2:continue
        target.velocity_x+=float(force_x)*dt;target.velocity_y+=float(force_y)*dt;count+=1
    return count
