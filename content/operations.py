"""General engine capabilities exposed as typed nodes, never authored callbacks."""
import copy
import math
import random


def spec(category,inputs,outputs=None,defaults=None):
    fallback={'number':0,'boolean':False,'string':'','vector':[0,0],'color':[255,255,255],'array':[],'dictionary':{}}
    values={key:copy.deepcopy(fallback[kind]) for key,kind in inputs.items() if kind in fallback}
    values.update({key:value for key,value in (defaults or {}).items() if key in inputs})
    return {'category':category,'inputs':inputs,'outputs':outputs or {'value':'any'},'defaults':values}


REGISTRY={}
REGISTRY['string.character']=spec('Strings',{'text':'string','index':'number'},{'value':'string'})
REGISTRY['local.get']=spec('Variables',{'name':'string','default':'any'})
REGISTRY['local.set']=spec('Variables',{'exec':'execution','name':'string','value':'any'},{'exec':'execution'})
REGISTRY['local.append']=spec('Variables',{'exec':'execution','name':'string','value':'any'},{'exec':'execution'})
REGISTRY['context.scene']=spec('Events',{}, {'value':'any'})
REGISTRY['context.game']=spec('Events',{}, {'value':'any'})
REGISTRY['function.invoke']=spec('Functions',{'exec':'execution','callback':'any','arguments':'array','keywords':'dictionary'},{'exec':'execution','value':'any'})
REGISTRY['function.delegate']=spec('Functions',{'name':'string','arguments':'dictionary','parameters':'array'},{'value':'any'})
REGISTRY['function.reference']=spec('Functions',{'module':'string','name':'string'},{'value':'any'})
REGISTRY['function.method']=spec('Functions',{'receiver':'any','name':'string'},{'value':'any'})
REGISTRY['physics.surface']=spec('Physics',{'x':'number'},{'value':'any'})
REGISTRY['physics.solve_limb']=spec('Physics',{'origin':'vector','target':'vector','upper_length':'number','lower_length':'number','bend':'number'},{'knee':'vector','paw':'vector'},{'upper_length':2.4,'lower_length':2.4,'bend':1})
REGISTRY['validation.require']=spec('Logic',{'exec':'execution','condition':'boolean','message':'string'},{'exec':'execution'})
REGISTRY['draw.material']=spec('Drawing',{'exec':'execution','position':'vector','size':'vector','material':'string','pristine':'boolean','foreground':'boolean'},{'exec':'execution'},{'material':'slab','foreground':True})
REGISTRY['draw.pixel']=spec('Drawing',{'exec':'execution','position':'vector','color':'color','alpha':'number'},{'exec':'execution'},{'alpha':1})
REGISTRY['draw.text']=spec('Drawing',{'exec':'execution','text':'string','position':'vector','color':'color','scale':'number'},{'exec':'execution'},{'scale':.6})
REGISTRY['draw.tint']=spec('Drawing',{'exec':'execution','color':'color','alpha':'number'},{'exec':'execution'},{'alpha':1})
REGISTRY['draw.distort_rows']=spec('Drawing',{'exec':'execution','time':'number'},{'exec':'execution'})
REGISTRY['draw.viewport']=spec('Drawing',{}, {'position':'vector','size':'vector','pixel_size':'number'})
REGISTRY['draw.snap_to_pixel']=spec('Drawing',{'position':'vector'},{'value':'vector'})
REGISTRY['draw.sphere']=spec('Drawing',{'exec':'execution','position':'vector','radius':'number','shader':'any','arguments':'array','atmosphere':'color','halo_width':'number','glow_strength':'number'},{'exec':'execution'},{'atmosphere':[81,140,178],'halo_width':.8,'glow_strength':.18})
REGISTRY['color.mix']=spec('Drawing',{'a':'color','b':'color','factor':'number'},{'value':'color'})
REGISTRY['geometry.transform']=spec('Drawing',{'points':'geometry','origin':'vector','scale':'vector'},{'value':'geometry'},{'origin':[0,0],'scale':[1,1]})
REGISTRY['geometry.bounds']=spec('Drawing',{'points':'geometry'},{'position':'vector','size':'vector'})
REGISTRY['animation.sample_frame']=spec('Animation',{'time':'number','fps':'number','offset':'number','loop':'boolean','frames':'number'},{'value':'number'},{'fps':6,'loop':True,'frames':1})
REGISTRY['animation.rig_point']=spec('Animation',{'entity':'entity','point':'vector'},{'value':'vector'})
REGISTRY['draw.vector_asset']=spec('Drawing',{'exec':'execution','entity':'entity','asset':'string','frame':'number','position':'vector','size':'vector'},{'exec':'execution'},{'position':None,'size':None})
REGISTRY['physics.query']=spec('Physics',{'around':'entity','definition':'string','margin':'number'},{'value':'array'},{'margin':1})
REGISTRY['physics.supports']=spec('Physics',{'support':'entity','item':'entity','inset':'number','tolerance':'number'},{'value':'boolean'},{'inset':.5,'tolerance':.9})
REGISTRY['signal.any']=spec('Signals',{'names':'array'},{'value':'boolean'})

for name in ('clamp','map_range'):
    REGISTRY['math.'+name]=spec('Mathematics',{'value':'number','min':'number','max':'number',**({'out_min':'number','out_max':'number'} if name=='map_range' else {})},{'value':'number'},{'min':0,'max':1,'out_min':0,'out_max':1})
for name in ('round','degrees','radians','normalize_angle','trunc'):
    REGISTRY['math.'+name]=spec('Mathematics',{'value':'number'},{'value':'number'})
REGISTRY['math.atan2']=spec('Mathematics',{'x':'number','y':'number'},{'value':'number'})
REGISTRY['math.distance']=spec('Mathematics',{'a':'vector','b':'vector'},{'value':'number'},{'a':[0,0],'b':[0,0]})
REGISTRY['math.random']=spec('Mathematics',{'min':'number','max':'number','seed':'number'},{'value':'number'},{'min':0,'max':1,'seed':0})
REGISTRY['math.vector_x']=spec('Mathematics',{'vector':'vector'},{'value':'number'},{'vector':[0,0]})
REGISTRY['math.vector_y']=copy.deepcopy(REGISTRY['math.vector_x'])
for name in ('not_equal','contains'):
    REGISTRY['logic.'+name]=spec('Logic',{'a':'any','b':'any'},{'value':'boolean'})
for name in ('is_null','valid','changed'):
    REGISTRY['logic.'+name]=spec('Logic',{'value':'any'},{'value':'boolean'})
for name in ('length','copy','sorted'):
    REGISTRY['collection.'+name]=spec('Variables',{'collection':'any'})
for name in ('insert','remove','clear','assign'):
    REGISTRY['collection.'+name]=spec('Variables',{'exec':'execution','collection':'any','index':'number','value':'any'},{'exec':'execution'})
REGISTRY['entity.player']=spec('Entities',{}, {'value':'entity'})
REGISTRY['entity.valid']=spec('Entities',{'entity':'entity'},{'value':'boolean'})
REGISTRY['entity.enable']=spec('Entities',{'exec':'execution','entity':'entity','enabled':'boolean'},{'exec':'execution'},{'enabled':True})
for name in ('damage','heal'):
    REGISTRY['entity.'+name]=spec('Entities',{'exec':'execution','entity':'entity','amount':'number'},{'exec':'execution'},{'amount':1})
REGISTRY['camera.position']=spec('Camera',{}, {'value':'vector'})
REGISTRY['camera.move']=spec('Camera',{'exec':'execution','position':'vector'},{'exec':'execution'},{'position':[0,0]})
REGISTRY['camera.zoom']=spec('Camera',{'exec':'execution','value':'number'},{'exec':'execution'},{'value':1})
REGISTRY['camera.shake']=spec('Camera',{'exec':'execution','strength':'number'},{'exec':'execution'},{'strength':1})
REGISTRY['camera.follow']=spec('Camera',{'exec':'execution','entity':'entity','offset':'vector'},{'exec':'execution'},{'offset':[0,0]})
REGISTRY['camera.lock']=spec('Camera',{'exec':'execution','locked':'boolean'},{'exec':'execution'},{'locked':True})
REGISTRY['camera.restore']=spec('Camera',{'exec':'execution'},{'exec':'execution'})
for name in ('pressed','held','released'):
    REGISTRY['input.'+name]=spec('Input',{'action':'string'},{'value':'boolean'},{'action':'jump'})
REGISTRY['input.enable']=spec('Input',{'exec':'execution','enabled':'boolean'},{'exec':'execution'},{'enabled':True})
REGISTRY['era.current']=spec('Time travel',{}, {'value':'string'})
REGISTRY['era.change']=spec('Time travel',{'exec':'execution','era':'string'},{'exec':'execution'},{'era':'moss'})
REGISTRY['era.enable']=spec('Time travel',{'exec':'execution','enabled':'boolean'},{'exec':'execution'},{'enabled':True})
REGISTRY['time.elapsed']=spec('Time',{}, {'value':'number'})
REGISTRY['time.delta']=spec('Time',{}, {'value':'number'})
REGISTRY['timeline.control']=spec('Animation',{'exec':'execution','id':'string','command':'string','time':'number'},{'exec':'execution'},{'command':'pause','time':0})
REGISTRY['dialogue.show']=spec('Dialogue',{'exec':'execution','speaker':'string','text':'string'},{'exec':'execution'})
REGISTRY['dialogue.completed']=spec('Dialogue',{}, {'value':'boolean'})
REGISTRY['dialogue.hide']=spec('Dialogue',{'exec':'execution'},{'exec':'execution'})
REGISTRY['audio.music']=spec('Audio',{'exec':'execution','name':'string','volume':'number'},{'exec':'execution'},{'volume':.5})
REGISTRY['audio.stop_music']=spec('Audio',{'exec':'execution'},{'exec':'execution'})
PURE={name for name,definition in REGISTRY.items() if 'exec' not in definition['inputs']}


def execute(ctx,key,op,args):
    if op not in PURE and op not in ('local.set','local.append','draw.vector_asset','draw.material','draw.pixel','draw.text','draw.tint','draw.distort_rows','draw.sphere'):ctx.writable()
    get=lambda name,default=None:args.get(name,default)
    if op=='string.character':return get('text','')[int(get('index',0))]
    if op=='local.get':return ctx.locals.get(get('name'),get('default'))
    if op=='local.set':ctx.locals[get('name')]=get('value');return
    if op=='local.append':
        ctx.locals[get('name')]=list(ctx.locals.get(get('name'),[]))+[get('value')]
        return
    if op=='context.scene':return ctx.scene
    if op=='color.mix':
        from engine.helpers import mix
        return mix(get('a'),get('b'),get('factor',0))
    if op=='draw.viewport':
        return {'position':(ctx.canvas.x,ctx.canvas.y),'size':(ctx.canvas.world_width,ctx.canvas.world_height),'pixel_size':ctx.canvas.world_units_per_pixel}
    if op=='draw.snap_to_pixel':
        x,y=ctx.canvas.screen_position(*get('position'))
        return ctx.canvas.world_position(math.floor(x),math.floor(y))
    if op=='draw.sphere':
        from render.sphere import draw
        if ctx.canvas is not None:draw(ctx.canvas,get('position'),get('radius'),get('shader'),get('arguments',[]),tuple(get('atmosphere')),get('halo_width',.8),get('glow_strength',.18))
        return
    if op=='draw.pixel':ctx.draw('pixel',args);return
    if op=='draw.tint':
        if ctx.canvas is not None:ctx.canvas.tint(tuple(get('color')),get('alpha',1))
        return
    if op=='draw.distort_rows':
        if ctx.canvas is not None:ctx.canvas.distort_rows(get('time',0))
        return
    if op=='draw.text':
        from render import lettering
        if ctx.canvas is not None:lettering(ctx.canvas,get('text',''),*get('position',[0,0]),tuple(get('color',[255,255,255])),get('scale',.6))
        return
    if op=='context.game':return ctx.game
    if op=='physics.surface':return ctx.game.surface(get('x',0))
    if op=='animation.rig_point':return get('entity').transform_point(*get('point'))
    if op=='physics.solve_limb':
        from engine.rig import solve_limb
        knee,paw=solve_limb(get('origin'),get('target'),get('upper_length'),get('lower_length'),bend=get('bend'))
        return {'knee':knee,'paw':paw}
    if op=='validation.require':
        if not get('condition',False):raise ValueError(get('message','Invalid property value'))
        return
    if op=='function.invoke':
        callback=get('callback')
        if not callable(callback):raise ValueError('The callback is not callable')
        return callback(*get('arguments',[]),**get('keywords',{}))
    if op=='function.delegate':
        name,arguments,parameters=get('name'),dict(get('arguments',{})),get('parameters',[])
        if not name or name.startswith('_'):raise ValueError('Choose an authored public graph')
        def invoke(*values,**keywords):
            return ctx.call(name,{**arguments,**dict(zip(parameters,values)),**keywords})
        return invoke
    if op=='function.reference':
        import importlib
        from content.program import CAPABILITIES
        module,name=get('module',''),get('name','')
        level_module=module.startswith('levels.level') and module.rsplit('.',1)[1][5:].isdigit()
        if (module not in CAPABILITIES and not level_module) or not name.isidentifier() or name.startswith('_'):raise ValueError('Function is not an exposed engine or content function')
        return getattr(importlib.import_module(module),name)
    if op=='function.method':
        name=get('name','')
        if not name.isidentifier() or name.startswith('_'):raise ValueError('Choose a public method')
        method=getattr(get('receiver'),name)
        if not callable(method):raise ValueError('The selected property is not a method')
        return method
    if op=='draw.material':
        from render import draw_masonry,draw_dirt
        if ctx.canvas is None:return
        bounds=(*get('position',[0,0]),*get('size',[1,1]))
        if get('material','slab')=='dirt':draw_dirt(ctx.canvas,bounds)
        else:draw_masonry(ctx.canvas,bounds,bool(get('pristine',False)),foreground=get('foreground',True))
        return
    if op=='geometry.transform':
        origin,scale=get('origin',[0,0]),get('scale',[1,1])
        return [(point[0]*scale[0]+origin[0],point[1]*scale[1]+origin[1]) for point in get('points',[])]
    if op=='geometry.bounds':
        points=get('points',[])
        if not points:return {'position':(0,0),'size':(0,0)}
        xs,ys=zip(*points);left,bottom=min(xs),min(ys)
        return {'position':(left,bottom),'size':(max(xs)-left,max(ys)-bottom)}
    if op=='math.clamp':return max(get('min',0),min(get('max',1),get('value',0)))
    if op=='math.map_range':
        span=get('max',1)-get('min',0)
        if span==0:raise ValueError('Map Range input span cannot be zero')
        return get('out_min',0)+(get('value',0)-get('min',0))/span*(get('out_max',1)-get('out_min',0))
    if op in ('math.round','math.degrees','math.radians','math.trunc'):return {'math.round':round,'math.degrees':math.degrees,'math.radians':math.radians,'math.trunc':math.trunc}[op](get('value',0))
    if op=='math.normalize_angle':return (get('value',0)+180)%360-180
    if op=='math.atan2':return math.atan2(get('y',0),get('x',0))
    if op=='math.distance':return math.hypot(*(a-b for a,b in zip(get('a',[0,0]),get('b',[0,0]))))
    if op=='math.vector_x':return get('vector',[0,0])[0]
    if op=='math.vector_y':return get('vector',[0,0])[1]
    if op in ('math.random','logic.changed'):
        cache=ctx.value_cache.get(key)
        if cache is not None and cache[0]==ctx.clock:return cache[1]
        if op=='math.random':
            rng=ctx.randoms.setdefault(key,random.Random(get('seed',0)));value=rng.uniform(get('min',0),get('max',1))
        else:
            value=key in ctx.changed_values and ctx.changed_values[key]!=get('value');ctx.changed_values[key]=copy.deepcopy(get('value'))
        ctx.value_cache[key]=(ctx.clock,value);return value
    if op=='logic.not_equal':return get('a')!=get('b')
    if op=='logic.contains':return get('b') in get('a',[])
    if op=='logic.is_null':return get('value') is None
    if op=='logic.valid':return get('value') is not None and (not isinstance(get('value'),float) or math.isfinite(get('value')))
    if op=='collection.length':return len(get('collection',[]))
    if op=='collection.copy':return copy.deepcopy(get('collection'))
    if op=='collection.sorted':return sorted(get('collection',[]))
    if op=='collection.insert':get('collection').insert(int(get('index',0)),get('value'));return
    if op=='collection.remove':get('collection').remove(get('value'));return
    if op=='collection.clear':get('collection').clear();return
    if op=='collection.assign':get('collection')[int(get('index',0))]=get('value');return
    if op=='entity.player':return ctx.game.player
    if op=='entity.valid':return get('entity') is not None and not getattr(get('entity'),'dead',False)
    if op=='entity.enable':ctx.set_property(get('entity'),'enabled',get('enabled',True));return
    if op in ('entity.damage','entity.heal'):
        entity=get('entity')
        if entity is not None:
            amount=max(0,get('amount',1));ctx.set_property(entity,'health',max(0,getattr(entity,'health',0)+amount*(1 if op=='entity.heal' else -1)))
        return
    camera=getattr(ctx.game,'camera',None)
    if op=='camera.position':return [camera.x,camera.y]
    if op=='camera.move':camera.x,camera.y=get('position',[0,0]);camera.node_locked=True;return
    if op=='camera.zoom':
        value=get('value',1)
        if not math.isfinite(value) or value<=0:raise ValueError('Camera zoom must be finite and positive')
        camera.zoom=value;return
    if op=='camera.shake':camera.shake_time=max(0,get('strength',1));return
    if op=='camera.follow':camera.node_follow=get('entity');camera.node_offset=get('offset',[0,0]);camera.node_locked=False;return
    if op=='camera.lock':camera.node_locked=get('locked',True);return
    if op=='camera.restore':camera.node_locked=False;camera.node_follow=None;return
    if op.startswith('input.') and op!='input.enable':
        action=get('action','jump');bindings=getattr(ctx.game,'node_actions',{'jump':'space','left':'a','right':'d','interact':'e','time_travel':'f'})
        if action not in bindings:raise ValueError('Unknown input action: '+action)
        key=bindings[action];keyboard=ctx.game.keyboard
        if op=='input.pressed':return ctx.game.key_pressed(key)
        if op=='input.held':return keyboard.down(key)
        return key in getattr(ctx.game,'node_released_keys',set())
    if op=='input.enable':ctx.game.node_input_locked=not get('enabled',True);return
    if op=='animation.sample_frame':
        index=int(get('time',0)*get('fps',6))+get('offset',0);count=max(1,int(get('frames',1)))
        return index%count if get('loop',True) else min(count-1,max(0,index))
    if op=='draw.vector_asset':
        from content.vector_artwork import draw
        entity=get('entity');resource=getattr(entity,'_artwork_resources',{}).get(get('asset'))
        if resource is None:raise ValueError('Vector resource is not bound to this entity')
        scene=getattr(ctx.game,'dungeon',None)
        timeline=getattr(getattr(entity,'world',None),'timeline',getattr(scene,'timeline','moss'))
        if getattr(scene,'restored',False):timeline='lab'
        bounds=entity
        if get('position') is not None and get('size') is not None:
            from types import SimpleNamespace
            bounds=SimpleNamespace(x=get('position')[0],y=get('position')[1],width=get('size')[0],height=get('size')[1])
        draw(ctx.canvas,resource,get('frame',0),bounds,timeline);return
    if op=='physics.query':
        from engine.entities import Entity
        import engine.entities as entities
        from engine.collisions import nearby_solids
        anchor=get('around');kind=getattr(entities,get('definition',''),None)
        if anchor is None or not isinstance(kind,type) or not issubclass(kind,Entity):return []
        margin=max(0,min(1000,get('margin',1)))
        candidates=nearby_solids(ctx.game,anchor.x-margin,anchor.width+margin*2) if hasattr(ctx.game,'solids') else getattr(ctx.scene.puzzles,'boxes',ctx.game.entities)
        return [item for item in candidates if isinstance(item,kind) and not item.dead and item.x+item.width>anchor.x-margin and item.x<anchor.x+anchor.width+margin and item.y+item.height>anchor.y-margin and item.y<anchor.y+anchor.height+margin]
    if op=='physics.supports':
        support,item=get('support'),get('item')
        return bool(support is not None and item is not None and item.x+item.width>support.x+get('inset',.5) and item.x<support.x+support.width-get('inset',.5) and abs(item.y-support.y)<get('tolerance',.9))
    if op=='signal.any':return any(ctx.scene.puzzles.signal(name) for name in get('names',[]))
    if op=='era.current':return getattr(ctx.owner,'world',ctx.scene).timeline
    if op=='era.enable':ctx.scene.node_time_locked=not get('enabled',True);return
    if op=='era.change':
        era=get('era','moss')
        if era not in ('lab','moss'):raise ValueError('Unknown era')
        if ctx.scene.timeline!=era:ctx.scene.switch_timeline(ctx.game)
        return
    if op=='time.elapsed':return ctx.clock
    if op=='time.delta':return ctx.dt
    if op=='timeline.control':
        key=get('id') or (ctx.timeline_stack[-1] if ctx.timeline_stack else '')
        state=ctx.timelines[key];ctx.timeline_command(key,get('command','pause'),get('time',0),state.speed,state.reverse,state.loop);return
    if op=='dialogue.show':
        from engine.mechanics import Dialogue
        ctx.scene.dialogue=Dialogue([(get('speaker',''),get('text',''))]);ctx.scene.popup=True;return
    if op=='dialogue.hide':ctx.scene.dialogue=None;ctx.scene.popup=False;return
    if op=='dialogue.completed':return getattr(ctx.scene,'dialogue',None) is None
    if op=='audio.music':
        if not getattr(ctx.game,'_timecat_preview_seeking',False):ctx.audio.music(get('name',''),get('volume',.5))
        return
    if op=='audio.stop_music':ctx.audio.stop_music();return
    raise ValueError('Unimplemented operation: '+op)
