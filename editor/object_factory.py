"""Object defaults shared by native palette placement and drag/drop."""
import copy
from engine.content.ids import new_id


def make_object(entry,x,y,timeline,level):
    from editor.world_tools import sync_terrain
    kind=entry['kind'];record={'id':new_id(kind),'type':kind,'x':x,'y':y}
    if kind=='terrain':
        record.update(points=[[x,y],[x+8,y+1],[x+16,y-1],[x+24,y]],bottom=y-12,roughness=0);sync_terrain(record)
    if kind in ('block','color_block','collision','python_art'):record.update(width=12,height=8)
    if kind=='python_art':record.update(type='decoration',kind='art')
    if kind=='block':record.update(material='slab',slippery=False)
    if kind=='color_block':record.update(color=[161,126,87],opacity=1,layer=1)
    if kind=='box':record.update(timebox=bool(entry.get('timebox')),timeline=timeline,trapped_region=None)
    if kind=='plate':record.update(name=record['id'],weight_mode='any')
    if kind=='door':record.update(inputs=[],normally_open=False,broken=False,latch=False)
    if kind=='piston':
        record.update(floor=y+2,axis='vertical',rotation=0,travel=15,speed=12,starts_extended=False,active_timelines=['lab'])
        plate=next((r for r in level['objects'] if r['type']=='plate'),None)
        if plate:record['source']=plate['name']
        else:record.update(inputs=[],source=None)
    if kind=='swing':record.update(trigger_x=x-30,checkpoint=[x-30,level['floor']])
    if kind=='decoration':record.update(kind='plant',seed=0,text='')
    if kind=='rat':record['sleeping']=True
    if kind=='collapse':record.update(width=5,height=8,trigger_x=x+12)
    if kind=='tunnel':record.update(width=40,height=8,roughness=1,seed=17,fill_polygon=False)
    if kind=='particles':record.update(width=5,height=5,rate=6,burst=0,gravity=0,gravity_enabled=True,collidable=False,stretch=1,room_contained=False,max_particles=150,particle_class='Particle',particle_settings={'gravity':0,'velocity_x':[-1,1],'velocity_y':[1,4],'lifetime':[1,3],'color':[160,190,160],'opacity':.5})
    if kind=='particles' and entry.get('preset')=='dripping_water':
        record.update(preset='dripping_water',width=5,height=.25,rate=3,gravity=18,collidable=True,stretch=2,room_contained=True,particle_settings={'velocity_x':[-.15,.15],'velocity_y':[-2,-1],'lifetime':[2,4],'color':[119,193,218],'opacity':.8})
    if kind=='actor':record.update(entity_class=entry.get('entity_class',entry.get('class')),settings={k:copy.deepcopy(v) for k,v in entry.get('defaults',{}).items() if v is not None})
    if record.get('entity_class')=='Elevator':
        record.update(width=14,height=18,inputs=[])
        record['settings'].update(end_x=x,end_y=y+30)
    if record.get('entity_class')=='BossTrigger':record.update(width=8,height=14)
    if record.get('entity_class')=='CameraTrigger':
        record['settings'].update(affect_position=True,target_x=x-47.5,target_y=y-17,target_width=120,target_height=54)
    if kind not in ('box','wire'):record['timelines']=[timeline]
    return record
