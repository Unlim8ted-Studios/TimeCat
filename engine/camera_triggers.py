"""Smooth, prioritized camera regions independent of collision geometry."""
import math

def contains(region,player):
    angle=math.radians(getattr(region,'art_rotation',0));c=math.cos(angle);s=math.sin(angle)
    x=player.x+player.width/2-region.x-region.width/2
    y=player.y+player.height/2-region.y-region.height/2
    return abs(x*c+y*s)<=region.width/2 and abs(-x*s+y*c)<=region.height/2

def update(game,dt):
    if game.cutscene is not None or getattr(game.camera,'node_locked',False):return
    camera=game.camera;timeline=getattr(game.dungeon,'timeline','moss')
    regions=[entity for entity in game.entities if getattr(entity,'camera_trigger',False) and not entity.dead and getattr(entity,'enabled',True) and timeline in getattr(entity,'timelines',('lab','moss')) and contains(entity,game.player)]
    region=max(regions,key=lambda item:getattr(item,'priority',0)) if regions else None
    state=getattr(camera,'_region_state',None)
    if state is None:
        if region is None:return
        state={'baseline':camera.zoom,'zoom':camera.zoom,'offset_x':0.,'offset_y':0.}
        camera._region_state=state
    if region is not None:
        state.update(target=max(.25,min(12,region.zoom)),seconds=max(0,region.transition_seconds),restore=region.restore_on_exit,
                     target_x=region.offset_x,target_y=region.offset_y)
    elif state.get('restore',True):
        state.update(target=state['baseline'],target_x=0,target_y=0)
    amount=1 if state.get('seconds',0)<=0 else 1-math.exp(-max(0,dt)*5/state['seconds'])
    for key,target in [('zoom','target'),('offset_x','target_x'),('offset_y','target_y')]:state[key]+=(state[target]-state[key])*amount
    # Keep the player's existing screen framing as the visible area changes.
    old_zoom=camera.zoom
    camera.x-=camera.viewport_width*(state['zoom']-old_zoom)*.36
    camera.y-=camera.viewport_height*(state['zoom']-old_zoom)*.2
    camera.zoom=state['zoom']
    camera.x+=state['offset_x'];camera.y+=state['offset_y']
    camera._region_applied_offset=(state['offset_x'],state['offset_y'])
    if region is None and state.get('restore',True) and abs(state['zoom']-state['baseline'])<.001 and abs(state['offset_x'])+abs(state['offset_y'])<.001:
        camera.zoom=state['baseline'];camera._region_state=None
        camera._region_applied_offset=(0,0)
