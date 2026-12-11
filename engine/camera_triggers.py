"""Smooth, prioritized camera regions independent of collision geometry."""
import math

def contains(region,player):
    angle=math.radians(getattr(region,'art_rotation',0));c=math.cos(angle);s=math.sin(angle)
    x=player.x+player.width/2-region.x-region.width/2
    y=player.y+player.height/2-region.y-region.height/2
    return abs(x*c+y*s)<=region.width/2 and abs(-x*s+y*c)<=region.height/2

def update(game,dt,*,instant=False):
    if game.cutscene is not None or getattr(game.camera,'node_locked',False):
        game.camera._region_shake=(0,0)
        return
    camera=game.camera;timeline=getattr(game.dungeon,'timeline','moss')
    regions=[]
    for entity in game.entities:
        if not getattr(entity,'camera_trigger',False) or entity.dead:continue
        inside=getattr(entity,'enabled',True) and timeline in getattr(entity,'timelines',('lab','moss')) and contains(entity,game.player)
        if inside and not getattr(entity,'_camera_timer_started',False):entity._camera_timer_started=True;entity._camera_elapsed=0
        duration=max(0,getattr(entity,'disable_after',0))
        if duration and getattr(entity,'_camera_timer_started',False) and not getattr(entity,'_camera_expired',False):
            entity._camera_elapsed+=max(0,dt)
            if entity._camera_elapsed>=duration:entity._camera_expired=True
        if inside and not getattr(entity,'_camera_expired',False):regions.append(entity)
    region=max(regions,key=lambda item:getattr(item,'priority',0)) if regions else None
    state=getattr(camera,'_region_state',None)
    if state is not None and getattr(state.get('trigger'),'_camera_expired',False):
        state['restore']=True;state['seconds']=max(.25,state.get('seconds',0))
    if state is None:
        if region is None:
            camera._region_shake=(0,0)
            return
        state={'baseline':camera.zoom,'zoom':camera.zoom,'offset_x':0.,'offset_y':0.}
        camera._region_state=state
    if region is not None:
        previous=state.get('trigger')
        if previous is not None and previous is not region:
            # Carry the displayed displacement across framing modes/axes.
            # Absolute -> offset/follow must not discard the outgoing view.
            state['offset_x'],state['offset_y']=state.get('applied_offset',(0,0))
            state.pop('position_x',None);state.pop('position_y',None)
            seconds=max(.35,state.get('seconds',0),region.transition_seconds)
            state['handoff_seconds']=seconds;state['handoff_remaining']=seconds*1.5
        state.pop('exiting',None)
        width=getattr(region,'target_width',0);height=getattr(region,'target_height',0)
        zoom=max(width/camera.viewport_width,height/camera.viewport_height) if width>0 and height>0 else region.zoom
        width=width if width>0 else 80*region.zoom
        height=height if height>0 else 36*region.zoom
        x=getattr(region,'target_x',None);y=getattr(region,'target_y',None)
        x=region.x+region.width/2-width/2 if x is None else x
        y=region.y+region.height/2-height/2 if y is None else y
        state.update(trigger=region,target=max(.25,min(12,zoom)),seconds=max(0,region.transition_seconds),restore=region.restore_on_exit,
                     target_x=region.offset_x,target_y=region.offset_y,size=getattr(region,'affect_size',True),
                     position=getattr(region,'affect_position',False),affect_x=getattr(region,'affect_x',True),affect_y=getattr(region,'affect_y',True),center=(x+width/2,y+height/2),
                     shake_target=max(0,getattr(region,'shake_strength',1)) if getattr(region,'affect_shake',False) else 0,
                     shake_speed=max(0,getattr(region,'shake_speed',12)),
                     shake_horizontal=getattr(region,'shake_horizontal',True),shake_vertical=getattr(region,'shake_vertical',True))
    elif state.get('restore',True):
        if not state.get('exiting',False):
            # Fade the displacement itself; do not low-pass the moving follow
            # target a second time, which otherwise never catches up vertically.
            state['offset_x'],state['offset_y']=state.get('applied_offset',(0,0))
            state.pop('position_x',None);state.pop('position_y',None)
            state['exiting']=True
        state.update(target=state['baseline'],target_x=0,target_y=0,size=True,position=False,shake_target=0)
    if state.get('handoff_remaining',0)>0:
        state['seconds']=max(state.get('seconds',0),state['handoff_seconds'])
        state['handoff_remaining']=max(0,state['handoff_remaining']-max(0,dt))
    amount=1 if instant or state.get('seconds',0)<=0 else 1-math.exp(-max(0,dt)*5/state['seconds'])
    state['shake']=state.get('shake',0)+(state.get('shake_target',0)-state.get('shake',0))*amount
    state['shake_clock']=state.get('shake_clock',0)+max(0,dt)*state.get('shake_speed',12)*math.tau
    phase=state['shake_clock'];strength=state['shake']
    sx=(math.sin(phase)*.65+math.sin(phase*1.73)*.35)*strength if state.get('shake_horizontal',True) else 0
    sy=(math.sin(phase*1.31)*.65+math.sin(phase*2.11)*.35)*strength if state.get('shake_vertical',True) else 0
    camera._region_shake=(sx,sy)
    desired_zoom=state['target'] if state.get('size',True) else state['baseline']
    state['zoom']+=(desired_zoom-state['zoom'])*amount
    old_zoom=camera.zoom
    base_x=camera.x-camera.viewport_width*(state['zoom']-old_zoom)*.36
    base_y=camera.y-camera.viewport_height*(state['zoom']-old_zoom)*.2
    camera.zoom=state['zoom']
    for axis,index,base in (('x',0,base_x),('y',1,base_y)):
        enabled=state.get('affect_'+axis,True)
        position='position_'+axis;offset='offset_'+axis
        if state.get('position',False) and enabled:
            span=camera.visible_width if axis=='x' else camera.visible_height
            desired=state['center'][index]-span/2+state['target_'+axis]
            state.setdefault(position,base+state.get(offset,0))
            state[position]+=(desired-state[position])*amount
            setattr(camera,axis,state[position])
        else:
            state.pop(position,None)
            target=state['target_'+axis] if enabled else 0
            state[offset]+=(target-state[offset])*amount
            setattr(camera,axis,base+state[offset])
    camera._region_applied_offset=(camera.x-base_x,camera.y-base_y)
    state['applied_offset']=camera._region_applied_offset
    if region is None and state.get('restore',True) and abs(state['zoom']-state['baseline'])<.001 and abs(camera.x-base_x)+abs(camera.y-base_y)<.001 and state.get('shake',0)<.001:
        camera.zoom=state['baseline'];camera._region_state=None
        camera._region_applied_offset=(0,0)
        camera._region_shake=(0,0)


def respawn(game):
    """Settle the checkpoint view while recovery still covers the screen."""
    for entity in game.entities:
        if getattr(entity,'camera_trigger',False):
            entity._camera_expired=False;entity._camera_timer_started=False;entity._camera_elapsed=0
    camera=game.camera;previous=getattr(camera,'_region_state',None)
    if previous is not None:camera.zoom=previous['baseline']
    camera._region_state=None;camera._region_applied_offset=(0,0);camera._region_shake=(0,0)
    camera.x=game.player.x-camera.visible_width*.36;camera.y=game.player.y-8
    update(game,0,instant=True)
