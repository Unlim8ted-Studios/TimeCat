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
REGISTRY['physics.integrate']=spec('Physics',{'exec':'execution','entity':'entity','dt':'number','acceleration':'vector','angular_velocity':'number'},{'exec':'execution'},{'acceleration':[0,0],'angular_velocity':0})
REGISTRY['animation.surface_feet']=spec('Animation',{'exec':'execution','entity':'entity','offsets':'array','dt':'number','radius':'number','stride':'number','lift':'number'},{'exec':'execution','value':'array'},{'radius':18,'stride':10,'lift':3})
REGISTRY['animation.spring']=spec('Animation',{'exec':'execution','entity':'entity','value_property':'string','speed_property':'string','target':'number','stiffness':'number','damping':'number','dt':'number'},{'exec':'execution'},{'value_property':'value','speed_property':'speed','stiffness':35,'damping':7})
REGISTRY['physics.force_field']=spec('Physics',{'exec':'execution','entity':'entity','force_x':'number','force_y':'number','dt':'number','affect_player':'boolean','affect_boxes':'boolean','affect_particles':'boolean'},{'exec':'execution','value':'number'},{'force_x':0,'force_y':40,'affect_player':True,'affect_boxes':True,'affect_particles':True})
REGISTRY['physics.wind']=spec('Physics',{'exec':'execution','entity':'entity','direction':'number','power':'number','distance':'number','width':'number','dt':'number'},{'exec':'execution','value':'number'},{'direction':90,'power':120,'distance':40,'width':10})
REGISTRY['draw.procedural_forest']=spec('Drawing',{'exec':'execution','seed':'number','camera_scale':'number','wind_speed':'number','storm':'number','collapse':'number','impact':'vector'},{'exec':'execution'},{'seed':612,'camera_scale':.01,'wind_speed':1,'storm':0,'collapse':0,'impact':[0,0]})
REGISTRY['draw.painterly_house']=spec('Drawing',{'exec':'execution','entity':'entity','seed':'number','wall_color':'color','roof_color':'color'},{'exec':'execution','value':'boolean'},{'seed':53,'wall_color':[139,111,63],'roof_color':[43,66,55]})
REGISTRY['entity.is_type']=spec('Entities',{'entity':'any','type':'any'},{'value':'boolean'})
REGISTRY['string.format']=spec('Strings',{'template':'string','values':'dictionary'},{'value':'string'})
REGISTRY['string.character']=spec('Strings',{'text':'string','index':'number'},{'value':'string'})
REGISTRY['string.starts_with']=spec('Strings',{'text':'any','prefix':'string'},{'value':'boolean'})
REGISTRY['string.slice']=spec('Strings',{'text':'string','start':'number','stop':'number'},{'value':'string'},{'stop':None})
REGISTRY['collection.map_tree']=spec('Variables',{'exec':'execution','value':'any','callback':'any'},{'exec':'execution','value':'any'})
REGISTRY['local.get']=spec('Variables',{'name':'string','default':'any'})
REGISTRY['local.set']=spec('Variables',{'exec':'execution','name':'string','value':'any'},{'exec':'execution'})
REGISTRY['local.append']=spec('Variables',{'exec':'execution','name':'string','value':'any'},{'exec':'execution'})
REGISTRY['local.assign']=spec('Variables',{'exec':'execution','name':'string','index':'number','value':'any'},{'exec':'execution'})
REGISTRY['context.scene']=spec('Events',{}, {'value':'any'})
REGISTRY['context.game']=spec('Events',{}, {'value':'any'})
REGISTRY['function.invoke']=spec('Functions',{'exec':'execution','callback':'any','arguments':'array','keywords':'dictionary'},{'exec':'execution','value':'any'})
REGISTRY['function.delegate']=spec('Functions',{'name':'string','arguments':'dictionary','parameters':'array'},{'value':'any'})
REGISTRY['function.reference']=spec('Functions',{'module':'string','name':'string'},{'value':'any'})
REGISTRY['function.method']=spec('Functions',{'receiver':'any','name':'string'},{'value':'any'})
REGISTRY['function.evaluate']=spec('Functions',{'receiver':'any','name':'string','arguments':'dictionary'})
REGISTRY['physics.surface']=spec('Physics',{'x':'number','width':'number','maximum_y':'any'},{'value':'any'},{'width':0,'maximum_y':None})
REGISTRY['physics.solve_limb']=spec('Physics',{'origin':'vector','target':'vector','upper_length':'number','lower_length':'number','bend':'number'},{'knee':'vector','paw':'vector'},{'upper_length':2.4,'lower_length':2.4,'bend':1})
REGISTRY['validation.require']=spec('Logic',{'exec':'execution','condition':'boolean','message':'string'},{'exec':'execution'})
REGISTRY['draw.material']=spec('Drawing',{'exec':'execution','position':'vector','size':'vector','material':'string','pristine':'boolean','foreground':'boolean'},{'exec':'execution'},{'material':'slab','foreground':True})
REGISTRY['draw.pixel']=spec('Drawing',{'exec':'execution','position':'vector','color':'color','alpha':'number'},{'exec':'execution'},{'alpha':1})
REGISTRY['draw.text']=spec('Drawing',{'exec':'execution','text':'string','position':'vector','color':'color','scale':'number'},{'exec':'execution'},{'scale':.6})
REGISTRY['draw.tint']=spec('Drawing',{'exec':'execution','color':'color','alpha':'number'},{'exec':'execution'},{'alpha':1})
REGISTRY['draw.distort_rows']=spec('Drawing',{'exec':'execution','time':'number','strength':'number'},{'exec':'execution'},{'strength':1})
REGISTRY['draw.viewport']=spec('Drawing',{}, {'position':'vector','size':'vector','pixel_size':'number'})
REGISTRY['draw.viewport']['outputs']['pixels']='vector'
REGISTRY['draw.world_position']=spec('Drawing',{'pixel':'vector'},{'value':'vector'})
REGISTRY['draw.screen_pixel']=spec('Drawing',{'exec':'execution','position':'vector','color':'color','alpha':'number'},{'exec':'execution'},{'alpha':1})
REGISTRY['draw.terrain']=spec('Drawing',{'exec':'execution','entity':'entity'},{'exec':'execution','value':'boolean'})
REGISTRY['draw.monitor']=spec('Drawing',{'exec':'execution','entity':'entity'},{'exec':'execution','value':'boolean'})
REGISTRY['draw.archive_lighting']=spec('Drawing',{'exec':'execution','scene':'entity'},{'exec':'execution'})
REGISTRY['draw.snap_to_pixel']=spec('Drawing',{'position':'vector'},{'value':'vector'})
REGISTRY['draw.sphere']=spec('Drawing',{'exec':'execution','position':'vector','radius':'number','shader':'any','arguments':'array','atmosphere':'color','halo_width':'number','glow_strength':'number'},{'exec':'execution'},{'atmosphere':[81,140,178],'halo_width':.8,'glow_strength':.18})
REGISTRY['draw.polyline']=spec('Drawing',{'exec':'execution','points':'geometry','color':'color','alpha':'number'},{'exec':'execution'},{'alpha':1})
REGISTRY['color.mix']=spec('Drawing',{'a':'color','b':'color','factor':'number'},{'value':'color'})
REGISTRY['geometry.transform']=spec('Drawing',{'points':'geometry','origin':'vector','scale':'vector'},{'value':'geometry'},{'origin':[0,0],'scale':[1,1]})
REGISTRY['geometry.bounds']=spec('Drawing',{'points':'geometry'},{'position':'vector','size':'vector'})
REGISTRY['geometry.quadratic_curve']=spec('Geometry',{'start':'vector','control':'vector','end':'vector','samples':'number'},{'value':'geometry'},{'samples':5})
REGISTRY['geometry.profile_height']=spec('Geometry',{'points':'geometry','x':'number'},{'value':'any'})
REGISTRY['geometry.profile_spans']=spec('Geometry',{'points':'geometry','y':'number','bottom':'number'},{'value':'array'})
REGISTRY['animation.sample_frame']=spec('Animation',{'time':'number','fps':'number','offset':'number','loop':'boolean','frames':'number'},{'value':'number'},{'fps':6,'loop':True,'frames':1})
REGISTRY['animation.rig_point']=spec('Animation',{'entity':'entity','point':'vector'},{'value':'vector'})
REGISTRY['animation.rig_points']=spec('Animation',{'entity':'entity','points':'geometry'},{'value':'geometry'})
REGISTRY['animation.pose']=spec('Animation',{'exec':'execution','entity':'entity','scale':'vector','bob':'number'},{'exec':'execution'},{'scale':[1,1]})
REGISTRY['physics.verlet_chain']=spec('Physics',{'exec':'execution','nodes':'array','previous':'array','anchor':'vector','count':'number','length':'number','damping':'number','iterations':'number','dt':'number','initialize':'any','force':'any','reset_distance':'number','clearance':'number'},{'exec':'execution','value':'dictionary'},{'nodes':None,'previous':None,'count':7,'length':1.2,'damping':.94,'iterations':7,'reset_distance':12,'clearance':.5})
REGISTRY['draw.vector_asset']=spec('Drawing',{'exec':'execution','entity':'entity','asset':'string','frame':'number','position':'vector','size':'vector'},{'exec':'execution'},{'position':None,'size':None})
REGISTRY['draw.actor']=spec('Drawing',{'exec':'execution','entity':'entity','properties':'dictionary','frame':'any','bounds':'any'},{'exec':'execution'})
REGISTRY['draw.view']=spec('Drawing',{'canvas':'any','position':'vector','scale':'vector'},{'value':'any'},{'scale':[1,1]})
REGISTRY['draw.world']=spec('Drawing',{'exec':'execution','include_particles':'boolean'},{'exec':'execution'})
REGISTRY['physics.dynamic_fluid']=spec('Physics',{'exec':'execution','entity':'entity','dt':'number'},{'exec':'execution'})
REGISTRY['draw.vine_surface']=spec('Drawing',{'exec':'execution','entity':'entity'},{'exec':'execution'})
REGISTRY['draw.dynamic_fluid']=spec('Drawing',{'exec':'execution','entity':'entity'},{'exec':'execution'})
REGISTRY['physics.water_region']=spec('Physics',{'exec':'execution','entity':'entity','dt':'number'},{'exec':'execution'})
REGISTRY['draw.water_region']=spec('Drawing',{'exec':'execution','entity':'entity'},{'exec':'execution'})
REGISTRY['effects.advance_visuals']=spec('Effects',{'exec':'execution','dt':'number'},{'exec':'execution'})
REGISTRY['draw.water']=spec('Drawing',{'exec':'execution'},{'exec':'execution','value':'boolean'})
REGISTRY['physics.query']=spec('Physics',{'around':'entity','definition':'string','margin':'number'},{'value':'array'},{'margin':1})
REGISTRY['physics.supports']=spec('Physics',{'support':'entity','item':'entity','inset':'number','tolerance':'number'},{'value':'boolean'},{'inset':.5,'tolerance':.9})
REGISTRY['signal.any']=spec('Signals',{'names':'array'},{'value':'boolean'})

for name in ('clamp','map_range'):
    REGISTRY['math.'+name]=spec('Mathematics',{'value':'number','min':'number','max':'number',**({'out_min':'number','out_max':'number'} if name=='map_range' else {})},{'value':'number'},{'min':0,'max':1,'out_min':0,'out_max':1})
for name in ('round','degrees','radians','normalize_angle','trunc'):
    REGISTRY['math.'+name]=spec('Mathematics',{'value':'number'},{'value':'number'})
REGISTRY['math.round']['inputs']['digits']='number'
REGISTRY['math.round']['defaults']['digits']=0
REGISTRY['math.atan2']=spec('Mathematics',{'x':'number','y':'number'},{'value':'number'})
REGISTRY['math.distance']=spec('Mathematics',{'a':'vector','b':'vector'},{'value':'number'},{'a':[0,0],'b':[0,0]})
REGISTRY['math.random']=spec('Mathematics',{'min':'number','max':'number','seed':'number'},{'value':'number'},{'min':0,'max':1,'seed':0})
REGISTRY['random.generator']=spec('Mathematics',{'seed':'number'},{'value':'any'})
REGISTRY['random.sample']=spec('Mathematics',{'exec':'execution','generator':'any','distribution':'string','min':'number','max':'number','choices':'array'},{'exec':'execution','value':'any'},{'distribution':'uniform','min':0,'max':1})
REGISTRY['math.vector_x']=spec('Mathematics',{'vector':'vector'},{'value':'number'},{'vector':[0,0]})
REGISTRY['math.vector_y']=copy.deepcopy(REGISTRY['math.vector_x'])
for name in ('not_equal','contains'):
    REGISTRY['logic.'+name]=spec('Logic',{'a':'any','b':'any'},{'value':'boolean'})
for name in ('is_null','valid','changed'):
    REGISTRY['logic.'+name]=spec('Logic',{'value':'any'},{'value':'boolean'})
for name in ('length','copy','sorted'):
    REGISTRY['collection.'+name]=spec('Variables',{'collection':'any'})
REGISTRY['collection.slice']=spec('Variables',{'collection':'array','start':'number','stop':'number'},{'value':'array'},{'start':0,'stop':None})
REGISTRY['collection.to_set']=spec('Variables',{'collection':'any'},{'value':'any'})
REGISTRY['collection.to_tuple']=spec('Variables',{'collection':'any'},{'value':'array'})
REGISTRY['geometry.text_strokes']=spec('Geometry',{'text':'string','position':'vector','scale':'number'},{'value':'geometry'},{'scale':.3})
REGISTRY['geometry.sample_strokes']=spec('Geometry',{'strokes':'geometry','progress':'number'},{'value':'vector'})
REGISTRY['collection.updated']=spec('Variables',{'collection':'array','index':'number','value':'any'},{'value':'array'})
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
REGISTRY['input.key_pressed']=spec('Input',{'key':'string'},{'value':'boolean'},{'key':'enter'})
REGISTRY['input.enable']=spec('Input',{'exec':'execution','enabled':'boolean'},{'exec':'execution'},{'enabled':True})
REGISTRY['era.current']=spec('Time travel',{}, {'value':'string'})
REGISTRY['era.change']=spec('Time travel',{'exec':'execution','era':'string'},{'exec':'execution'},{'era':'moss'})
REGISTRY['era.enable']=spec('Time travel',{'exec':'execution','enabled':'boolean'},{'exec':'execution'},{'enabled':True})
REGISTRY['time.elapsed']=spec('Time',{}, {'value':'number'})
REGISTRY['time.delta']=spec('Time',{}, {'value':'number'})
REGISTRY['timeline.control']=spec('Animation',{'exec':'execution','id':'string','command':'string','time':'number'},{'exec':'execution'},{'command':'pause','time':0})
REGISTRY['timeline.marker_time']=spec('Animation',{'timeline':'string','marker':'string','default':'number'},{'value':'number'})
REGISTRY['dialogue.show']=spec('Dialogue',{'exec':'execution','speaker':'string','text':'string'},{'exec':'execution'})
REGISTRY['dialogue.completed']=spec('Dialogue',{}, {'value':'boolean'})
REGISTRY['dialogue.hide']=spec('Dialogue',{'exec':'execution'},{'exec':'execution'})
REGISTRY['draw.ballistic_tiles']=spec('Drawing',{'exec':'execution','tiles':'array','age':'number'},{'exec':'execution'})
REGISTRY['audio.music']=spec('Audio',{'exec':'execution','name':'string','volume':'number'},{'exec':'execution'},{'volume':.5})
REGISTRY['audio.stop_music']=spec('Audio',{'exec':'execution'},{'exec':'execution'})
REGISTRY['effects.clear']=spec('Effects',{'exec':'execution'},{'exec':'execution'})
REGISTRY['save.invalidate']=spec('Saves',{'exec':'execution'},{'exec':'execution'})
PURE={name for name,definition in REGISTRY.items() if 'exec' not in definition['inputs']}


def execute(ctx,key,op,args):
    get=lambda name,default=None:args.get(name,default)
    if op not in PURE and op not in ('local.set','local.append','local.assign','random.sample','animation.pose','draw.procedural_forest','draw.painterly_house','draw.actor','draw.world','draw.vine_surface','draw.dynamic_fluid','draw.water_region','draw.water','draw.vector_asset','draw.material','draw.pixel','draw.screen_pixel','draw.ballistic_tiles','draw.terrain','draw.monitor','draw.archive_lighting','draw.text','draw.tint','draw.distort_rows','draw.sphere','draw.polyline'):ctx.writable()
    if op=='animation.surface_feet':
        from engine.surface_rig import advance_feet
        return advance_feet(ctx.game,get('entity'),get('offsets',[]),get('dt',0),get('radius',18),get('stride',10),get('lift',3))
    if op=='physics.integrate':
        entity=get('entity');dt=max(0,get('dt',0));ax,ay=get('acceleration',[0,0])
        vx,vy=entity.velocity_x,entity.velocity_y;squared=dt*dt
        ctx.set_property(entity,'x',entity.x+vx*dt+.5*ax*squared)
        ctx.set_property(entity,'y',entity.y+vy*dt+.5*ay*squared)
        ctx.set_property(entity,'velocity_x',vx+ax*dt)
        ctx.set_property(entity,'velocity_y',vy+ay*dt)
        ctx.set_property(entity,'angle',getattr(entity,'angle',0)+get('angular_velocity',0)*dt)
        return
    if op=='animation.spring':
        entity=get('entity');dt=max(0,get('dt',0));field=get('value_property');speed_field=get('speed_property')
        if field.startswith('_') or speed_field.startswith('_'):raise ValueError('Private engine properties are not exposed')
        value=ctx.get_property(entity,field);speed=ctx.get_property(entity,speed_field)
        speed=(speed+(get('target')-value)*get('stiffness')*dt)*math.exp(-get('damping')*dt)
        ctx.set_property(entity,speed_field,speed);ctx.set_property(entity,field,value+speed*dt)
        return
    if op=='physics.force_field':
        from engine.force_fields import apply
        return apply(ctx.game,get('entity'),get('force_x',0),get('force_y',40),get('dt',ctx.dt),get('affect_player',True),get('affect_boxes',True),get('affect_particles',True))
    if op=='physics.wind':
        from engine.wind import apply_wind
        return apply_wind(ctx.game,get('entity'),get('direction'),get('power'),get('distance'),get('width'),get('dt'))
    if op=='draw.procedural_forest':
        try:
            from tools.artwork.art_studies.forest.adapter import draw
            draw(ctx.canvas,ctx.game,ctx.owner,seed=get('seed'),camera_scale=get('camera_scale'),wind_speed=get('wind_speed'),storm=get('storm'),collapse=get('collapse'),impact=get('impact'))
        except ImportError:return
        return
    if op=='draw.painterly_house':
        try:
            from tools.artwork.art_studies.forest.adapter import draw_house
            return draw_house(ctx.canvas,ctx.game,get('entity'),seed=get('seed'),wall_color=get('wall_color'),roof_color=get('roof_color'))
        except ImportError:return False
    if op=='entity.is_type':return isinstance(get('entity'),get('type'))
    if op=='string.format':
        import string
        template=get('template','')
        for _,field,format_spec,_ in string.Formatter().parse(template):
            if field is not None and (not field.isidentifier() or '{' in format_spec or '}' in format_spec):raise ValueError('Format fields must be simple variable names')
        return template.format_map(get('values',{}))
    if op=='string.starts_with':return isinstance(get('text'),str) and get('text').startswith(get('prefix',''))
    if op=='string.slice':return get('text','')[int(get('start',0)):None if get('stop') is None else int(get('stop'))]
    if op=='collection.map_tree':
        callback=get('callback')
        if not callable(callback):raise ValueError('Choose an authored value mapper')
        def visit(value,depth=0):
            ctx.guard()
            if depth>128:raise ValueError('Collection nesting limit exceeded')
            if isinstance(value,list):return [visit(item,depth+1) for item in value]
            if isinstance(value,dict):return {key:visit(item,depth+1) for key,item in value.items()}
            return callback(value)
        return visit(get('value'))
    if op=='collection.updated':
        original=get('collection',[]);result=list(original);result[int(get('index',0))]=get('value')
        return tuple(result) if isinstance(original,tuple) else result
    if op=='draw.view':
        canvas=get('canvas') or ctx.canvas
        return canvas.local(*get('position',[0,0]),*get('scale',[1,1]))
    if op=='draw.world':
        if ctx.canvas is not None:ctx.game._draw_entities(ctx.canvas,get('include_particles',False))
        return
    if op=='physics.dynamic_fluid':
        from engine.dynamic_rain import update
        update(ctx.game,get('entity'),get('dt'));return
    if op=='draw.vine_surface':
        from engine.vines import draw
        if ctx.canvas is not None:draw(ctx.canvas,ctx.game,get('entity'))
        return
    if op=='draw.dynamic_fluid':
        from engine.dynamic_rain import draw
        if ctx.canvas is not None:draw(ctx.canvas,ctx.game,get('entity'))
        return
    if op=='physics.water_region':
        from engine.water import update
        update(ctx.game,get('entity'),get('dt'));return
    if op=='draw.water_region':
        from engine.water import draw
        if ctx.canvas is not None:draw(ctx.canvas,ctx.game,get('entity'))
        return
    if op=='draw.water':
        if ctx.canvas is None or not hasattr(ctx.canvas,'water'):return False
        ctx.canvas.water(ctx.game)
        return True
    if op=='function.evaluate':
        from engine.content.graph import evaluate_pure
        return evaluate_pure(get('receiver'),get('name'),get('arguments',{}),getattr(ctx,'game',None))
    if op=='draw.actor':
        from engine.entities import Entity
        actor=get('entity')
        if not isinstance(actor,Entity) or actor is getattr(ctx.game,'player',None) or any(actor is entity for entity in getattr(ctx.game,'entities',[])):
            raise RuntimeError('Draw actors must be separate from gameplay entities')
        allowed={'x','y','tilt','grounded','velocity_x','velocity_y','sleep_amount','eating_time','facing_direction','color'}
        for name,value in get('properties',{}).items():
            if name not in allowed:raise ValueError('This property is not part of an actor pose: '+name)
            setattr(actor,name,value)
        if ctx.canvas is not None:
            if get('frame') is None and get('bounds') is None:actor.draw(ctx.game,ctx.canvas)
            else:actor.draw(ctx.game,ctx.canvas,frame=get('frame'),bounds=get('bounds'))
        return
    if op=='save.invalidate':
        ctx.game._last_saved_checkpoint=None
        return
    if op=='collection.to_set':return set(get('collection',[]))
    if op=='collection.to_tuple':return tuple(get('collection',[]))
    if op=='geometry.text_strokes':
        from engine.rig import text_strokes
        return text_strokes(get('text',''),*get('position',[0,0]),get('scale',.3))
    if op=='geometry.sample_strokes':
        from engine.rig import writing_target
        return writing_target(get('strokes',[]),get('progress',0))
    if op=='effects.advance_visuals':
        from engine.effects import advance_visuals
        advance_visuals(ctx.game,get('dt',0));return
    if op=='effects.clear':
        for system in ctx.game.particle_systems:system.clear()
        ctx.game.particle_systems=[];ctx.game._effect_groups={}
        return
    if op=='draw.archive_lighting':
        from engine.render import dark_archive
        if ctx.canvas is not None:dark_archive(get('scene'),ctx.game,ctx.canvas)
        return
    if op=='string.character':return get('text','')[int(get('index',0))]
    if op=='local.get':return ctx.locals.get(get('name'),get('default'))
    if op=='random.generator':return ctx.new_random(get('seed',0))
    if op=='random.sample':return ctx.sample_random(get('generator'),get('distribution'),get('min'),get('max'),get('choices',[]))
    if op=='local.set':ctx.locals[get('name')]=get('value');return
    if op=='local.append':
        ctx.locals[get('name')]=list(ctx.locals.get(get('name'),[]))+[get('value')]
        return
    if op=='local.assign':
        values=list(ctx.locals.get(get('name'),[]));values[int(get('index',0))]=get('value');ctx.locals[get('name')]=values
        return
    if op=='context.scene':return ctx.scene
    if op=='color.mix':
        from engine.helpers import mix
        return mix(get('a'),get('b'),get('factor',0))
    if op=='draw.viewport':
        return {'position':(ctx.canvas.x,ctx.canvas.y),'size':(ctx.canvas.world_width,ctx.canvas.world_height),'pixel_size':ctx.canvas.world_units_per_pixel,'pixels':(ctx.canvas.width,ctx.canvas.height)}
    if op=='draw.world_position':return ctx.canvas.world_position(*get('pixel'))
    if op=='draw.terrain':
        if ctx.canvas is not None and hasattr(ctx.canvas,'terrain'):ctx.canvas.terrain(get('entity'));return True
        return False
    if op=='draw.monitor':
        if ctx.canvas is not None and hasattr(ctx.canvas,'monitor'):ctx.canvas.monitor(get('entity'),ctx.game);return True
        return False
    if op=='draw.snap_to_pixel':
        x,y=ctx.canvas.screen_position(*get('position'))
        return ctx.canvas.world_position(math.floor(x),math.floor(y))
    if op=='draw.sphere':
        from engine.render.sphere import draw
        if ctx.canvas is not None:draw(ctx.canvas,get('position'),get('radius'),get('shader'),get('arguments',[]),tuple(get('atmosphere')),get('halo_width',.8),get('glow_strength',.18))
        return
    if op=='draw.pixel':ctx.draw('pixel',args);return
    if op=='draw.screen_pixel':ctx.draw('screen_pixel',args);return
    if op=='draw.polyline':
        from engine.render import silk_thread
        if ctx.canvas is not None:silk_thread(ctx.canvas,get('points',[]),tuple(get('color')),get('alpha',1))
        return
    if op=='draw.tint':
        if ctx.canvas is not None:ctx.canvas.tint(tuple(get('color')),get('alpha',1))
        return
    if op=='draw.distort_rows':
        if ctx.canvas is not None:ctx.canvas.distort_rows(get('time',0),strength=get('strength',1))
        return
    if op=='draw.text':
        from engine.render import lettering
        if ctx.canvas is not None:lettering(ctx.canvas,get('text',''),*get('position',[0,0]),tuple(get('color',[255,255,255])),get('scale',.6))
        return
    if op=='context.game':return ctx.game
    if op=='physics.surface':
        if get('width',0)>0:
            from engine.collisions import support_height
            return support_height(ctx.game,get('x',0),get('width'),get('maximum_y'))
        return ctx.game.surface(get('x',0))
    if op=='animation.rig_point':return get('entity').transform_point(*get('point'))
    if op=='animation.rig_points':return [get('entity').transform_point(*point) for point in get('points',[])]
    if op=='animation.pose':
        entity=get('entity')
        if entity is not ctx.owner:raise ValueError('A pose belongs to the entity drawing it')
        entity.pose_scale_x,entity.pose_scale_y=get('scale',[1,1])
        entity.pose_bob=get('bob',0)
        return
    if op=='physics.verlet_chain':
        from engine.rig import verlet_chain
        return verlet_chain(get('nodes'),get('previous'),get('anchor'),get('count'),get('length'),get('damping'),get('iterations'),get('dt'),get('initialize'),get('force'),ctx.game.surface,get('reset_distance'),get('clearance'))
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
        from engine.content.program import CAPABILITIES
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
        from engine.render import draw_masonry,draw_dirt
        if ctx.canvas is None:return
        bounds=(*get('position',[0,0]),*get('size',[1,1]))
        if get('material','slab')=='dirt':draw_dirt(ctx.canvas,bounds)
        else:draw_masonry(ctx.canvas,bounds,bool(get('pristine',False)),foreground=get('foreground',True))
        return
    if op=='geometry.transform':
        origin,scale=get('origin',[0,0]),get('scale',[1,1])
        return [(point[0]*scale[0]+origin[0],point[1]*scale[1]+origin[1]) for point in get('points',[])]
    if op=='geometry.quadratic_curve':
        from engine.render.curves import quadratic
        return quadratic(tuple(get('start')),tuple(get('control')),tuple(get('end')),get('samples',5))
    if op=='geometry.profile_height':
        points,x=get('points',[]),get('x',0)
        for (sx,sy),(ex,ey) in zip(points,points[1:]):
            if sx<=x<=ex:return sy+(ey-sy)*(x-sx)/(ex-sx)
        return None
    if op=='geometry.profile_spans':
        points,y=get('points',[]),get('y',0)
        if y<get('bottom',0):return []
        spans=[]
        for (sx,sy),(ex,ey) in zip(points,points[1:]):
            if y>=max(sy,ey):continue
            left,right=sx,ex
            if y>min(sy,ey):
                crossing=sx+(y-sy)*(ex-sx)/(ey-sy)
                if sy<ey:left=crossing
                else:right=crossing
            if spans and left<=spans[-1][1]+1e-6:spans[-1]=(spans[-1][0],right)
            else:spans.append((left,right))
        return spans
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
    if op=='math.round':
        digits=max(-308,min(308,int(get('digits',0))))
        return round(get('value',0),digits) if digits else round(get('value',0))
    if op in ('math.degrees','math.radians','math.trunc'):return {'math.degrees':math.degrees,'math.radians':math.radians,'math.trunc':math.trunc}[op](get('value',0))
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
    if op=='collection.slice':return get('collection',[])[int(get('start',0)):None if get('stop') is None else int(get('stop'))]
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
    if op=='input.key_pressed':return ctx.game.key_pressed(get('key','enter'))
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
        from engine.content.vector_artwork import draw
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
    if op=='physics.query':return ctx.query_physics(get('around'),get('definition',''),get('margin',1))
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
        state=ctx.ensure_timeline(key);ctx.timeline_command(key,get('command','pause'),get('time',0),state.speed,state.reverse,state.loop);return
    if op=='timeline.marker_time':
        key=get('timeline') or (ctx.timeline_stack[-1] if ctx.timeline_stack else '')
        playback=ctx.timelines.get(key)
        if playback is not None:
            for marker in playback.definition.get('graph',{}).get('nodes',[]):
                if marker['op']=='timeline.event' and marker['id']==get('marker'):return marker['time']
        return get('default',0)
    if op=='dialogue.show':
        from engine.mechanics import Dialogue
        ctx.scene.dialogue=Dialogue([(get('speaker',''),get('text',''))]);ctx.scene.popup=True;return
    if op=='dialogue.hide':ctx.scene.dialogue=None;ctx.scene.popup=False;return
    if op=='dialogue.completed':return getattr(ctx.scene,'dialogue',None) is None
    if op=='draw.ballistic_tiles':
        if ctx.canvas is not None:ctx.canvas.ballistic_tiles(get('tiles',[]),get('age',0))
        return
    if op=='audio.music':
        if not getattr(ctx.game,'_timecat_preview_seeking',False):ctx.audio.music(get('name',''),get('volume',.5))
        return
    if op=='audio.stop_music':ctx.audio.stop_music();return
    raise ValueError('Unimplemented operation: '+op)
