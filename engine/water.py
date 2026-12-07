"""Local fluid regions: swimming queries, drag, currents and bounded spray."""
import math
import random


def active(game,volume):
    from engine.level_regions import resident
    if not resident(game,volume):return False
    timeline=getattr(getattr(game,'dungeon',None),'timeline','moss')
    return not volume.dead and getattr(volume,'enabled',True) and timeline in getattr(volume,'editor_timelines',getattr(volume,'timelines',('lab','moss')))


def touches(volume,body):
    return (body.x+body.width>volume.x and body.x<volume.x+volume.width
            and body.y+body.height>volume.y and body.y<volume.y+volume.height)


def swimming_volume(game,body):
    for volume in getattr(game,'water_volumes',()):
        if not active(game,volume):continue
        if getattr(volume,'dynamic_fluid',False):
            from engine.dynamic_rain import volume_for
            pool=volume_for(game,volume,body)
            if pool and body.y+body.height*.35<pool.y+pool.height:return pool
        elif volume.swimmable and touches(volume,body) and body.y+body.height*.35<volume.y+volume.height:return volume
    return None


def update(game,volume,dt):
    if not active(game,volume):return
    if not getattr(game,'_editor_visual_only',False):
        targets=[game.player]+list(getattr(getattr(getattr(game,'dungeon',None),'puzzles',None),'boxes',()))
        for body in targets:
            if body.dead or not getattr(body,'enabled',True) or getattr(body,'carried',False) or not touches(volume,body):continue
            drag=math.exp(-max(0,volume.drag)*dt)
            body.velocity_x=body.velocity_x*drag+volume.current_x*dt
            body.velocity_y=body.velocity_y*drag+volume.current_y*dt
            if body is game.player:
                body.wet_amount=1.0
    camera=game.camera
    if volume.x+volume.width<camera.x or volume.x>camera.x+camera.visible_width or volume.y+volume.height<camera.y or volume.y>camera.y+camera.visible_height:return
    volume._spray_credit=min(8,getattr(volume,'_spray_credit',0)+max(0,min(120,volume.particle_rate))*dt)
    count=int(volume._spray_credit);volume._spray_credit-=count
    if not count:return
    from engine.particles import ParticleSystem
    from engine.entities import Particle
    system=getattr(volume,'_spray',None)
    if system is None or system not in game.particle_systems:
        system=ParticleSystem(max_particles=64,name='water spray')
        volume._spray=system;game.add(system)
    system.timelines=tuple(getattr(volume,'editor_timelines',volume.timelines))
    for _ in range(min(count,64-len(system.particles))):
        waterfall=volume.flow_kind=='waterfall'
        x=volume.x+random.random()*volume.width
        y=volume.y+(random.random()*volume.height if waterfall else volume.height)
        particle=Particle(x,y,velocity_x=random.uniform(-1.5,1.5)+volume.current_x*.12,
            velocity_y=random.uniform(-12,-5) if waterfall else random.uniform(1,3),
            gravity=12,lifetime=random.uniform(.3,.7),color=tuple(volume.color),opacity=.65)
        particle.editor_timelines=system.timelines;particle.wind_affected=False
        system.add(particle)


def draw(canvas,game,volume):
    if not active(game,volume):return
    x,y,w,h=volume.x,volume.y,volume.width,volume.height
    color=tuple(volume.color);t=game.elapsed_time
    canvas.rectangle(x,y,w,h,color,.28 if volume.flow_kind=='waterfall' else .46)
    if volume.flow_kind=='waterfall':
        for i in range(min(32,max(2,math.ceil(w/1.5)))):
            px=x+(i+.5)*w/max(2,math.ceil(w/1.5))
            py=y+(t*13+i*3.7)%max(.1,h)
            canvas.line(px,max(y,py-3),px,py,(166,224,237),.55)
        canvas.line(x,y,x+w,y,(204,243,246),.8)
    else:
        left=max(x,canvas.x);right=min(x+w,canvas.x+canvas.world_width)
        if right<left:return
        last=None
        for i in range(max(2,math.ceil((right-left)/2)+1)):
            px=min(right,left+i*2);py=y+h+math.sin(px*.55+t*2)*.16
            if last:canvas.line(*last,px,py,(157,223,236),.85)
            last=(px,py)
        if volume.flow_kind=='stream':
            for i in range(min(24,max(1,math.ceil(w/4)))):
                px=x+(i*4+t*volume.current_x*.2)%max(.1,w)
                canvas.line(px,y+h*.5,min(x+w,px+2),y+h*.5,(157,223,236),.55)
