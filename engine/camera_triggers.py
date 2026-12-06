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
    regions=[entity for entity in game.entities if getattr(entity,'camera_trigger',False) and not entity.dead and getattr(entity,'enabled',True) and timeline in getattr(entity,'timelines',('lab','moss')) and contains(entity,game.player)]
    region=max(regions,key=lambda item:getattr(item,'priority',0)) if regions else None
    state=getattr(camera,'_region_state',None)
    if state is None:
        if region is None:
            camera._region_shake=(0,0)
            return
        state={'baseline':camera.zoom,'zoom':camera.zoom,'offset_x':0.,'offset_y':0.}
        camera._region_state=state
    if region is not None:
        state.pop('exiting',None)
        width=getattr(region,'target_width',0);height=getattr(region,'target_height',0)
        zoom=max(width/camera.viewport_width,height/camera.viewport_height) if width>0 and height>0 else region.zoom
        width=width if width>0 else 80*region.zoom
        height=height if height>0 else 36*region.zoom
        x=getattr(region,'target_x',None);y=getattr(region,'target_y',None)
        x=region.x+region.width/2-width/2 if x is None else x
        y=region.y+region.height/2-height/2 if y is None else y
        state.update(target=max(.25,min(12,zoom)),seconds=max(0,region.transition_seconds),restore=region.restore_on_exit,
                     target_x=region.offset_x,target_y=region.offset_y,size=getattr(region,'affect_size',True),
                     position=getattr(region,'affect_position',False),center=(x+width/2,y+height/2),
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
    if state.get('position',False):
        desired_x=state['center'][0]-camera.visible_width/2+state['target_x']
        desired_y=state['center'][1]-camera.visible_height/2+state['target_y']
        state.setdefault('position_x',base_x+state.get('offset_x',0));state.setdefault('position_y',base_y+state.get('offset_y',0))
    else:desired_x=base_x+state['target_x'];desired_y=base_y+state['target_y']
    if 'position_x' in state:
        state['position_x']+=(desired_x-state['position_x'])*amount
        state['position_y']+=(desired_y-state['position_y'])*amount
        camera.x=state['position_x'];camera.y=state['position_y']
    else:
        for key in ('offset_x','offset_y'):state[key]+=(state['target_x' if key=='offset_x' else 'target_y']-state[key])*amount
        camera.x=base_x+state['offset_x'];camera.y=base_y+state['offset_y']
    camera._region_applied_offset=(camera.x-base_x,camera.y-base_y)
    state['applied_offset']=camera._region_applied_offset
    if region is None and state.get('restore',True) and abs(state['zoom']-state['baseline'])<.001 and abs(camera.x-base_x)+abs(camera.y-base_y)<.001 and state.get('shake',0)<.001:
        camera.zoom=state['baseline'];camera._region_state=None
        camera._region_applied_offset=(0,0)
        camera._region_shake=(0,0)


def respawn(game):
    """Settle the checkpoint view while recovery still covers the screen."""
    camera=game.camera;previous=getattr(camera,'_region_state',None)
    if previous is not None:camera.zoom=previous['baseline']
    camera._region_state=None;camera._region_applied_offset=(0,0);camera._region_shake=(0,0)
    camera.x=game.player.x-camera.visible_width*.36;camera.y=game.player.y-8
    update(game,0,instant=True)
