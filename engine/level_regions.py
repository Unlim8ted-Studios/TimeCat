"""Polygon level regions with conservative nearby-level residency.

Entities retain authored ownership; overlapping rectangles never steal content.
Dormant sections keep their state but do not simulate, draw, or collide.
"""

def polygon(data):
    explicit=data.get('bounds_polygon')
    if explicit:return [tuple(p) for p in explicit]
    left,bottom,right,top=legacy_bounds(data)
    return [(left,bottom),(right,bottom),(right,top),(left,top)]


def legacy_bounds(data):
    return data['left'],data['floor']-12,data['right'],data['floor']+36


def bounds(data,kind=None):
    points=polygon(data)
    return min(x for x,y in points),min(y for x,y in points),max(x for x,y in points),max(y for x,y in points)


def contains_level(data,x,y):
    from engine.polygon_solids import contains
    points=polygon(data)
    if contains(points,x,y):return True
    # Include the polygon boundary itself, where a checkpoint may sit.
    for a,b in zip(points,points[1:]+points[:1]):
        dx,dy=b[0]-a[0],b[1]-a[1];length=dx*dx+dy*dy
        t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/length)) if length else 0
        if (x-a[0]-t*dx)**2+(y-a[1]-t*dy)**2<1e-6:return True
    return False


def record_box(record):
    """Maximum authored extents, excluding invisible camera/force helpers."""
    import math
    kind=record.get('type');settings=record.get('settings',{})
    if record.get('entity_class') in ('CameraTrigger','Effector','BossTrigger'):return None
    points=record.get('dirt_polygon') if kind=='tunnel' else record.get('polygon_points') if record.get('polygon_mode') else None
    if points:
        return min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)
    terrain=record.get('points') if kind=='terrain' else settings.get('points') if record.get('entity_class')=='Terrain' else None
    if terrain:
        return min(p[0] for p in terrain),record.get('bottom',-settings.get('depth',100)),max(p[0] for p in terrain),max(p[1] for p in terrain)
    if kind=='wire' and record.get('route'):
        return min(p[0] for p in record['route']),min(p[1] for p in record['route']),max(p[0] for p in record['route']),max(p[1] for p in record['route'])
    defaults={'plate':(9,2),'door':(5,7),'box':(5,5),'swing':(14,5),'rat':(13,17),'fixture':(20,5),'decoration':(20,17),'particles':(5,5),'actor':(12,12)}
    w,h=defaults.get(kind,(8,8));x,y=record['x'],record['y']
    w=record.get('width',settings.get('width',record.get('art_width',w)))*record.get('scale_x',1)
    h=record.get('height',settings.get('height',record.get('art_height',h)))*record.get('scale_y',1)
    if kind=='tunnel':return x,y-12,x+w,y+h+48
    if kind=='piston':
        angle=math.radians(record.get('rotation',0)+(90 if record.get('axis')=='horizontal' else 0))
        dx,dy=math.sin(angle),-math.cos(angle);cx=x+7;cy=record.get('floor',y+2)
        travel=record.get('travel',16 if record.get('axis')=='horizontal' else 15)
        corners=[(cx+dx*t+math.cos(angle)*side,cy+dy*t+math.sin(angle)*side) for t in (-2,19,travel+2) for side in (-7,7)]
        return min(p[0] for p in corners),min(p[1] for p in corners),max(p[0] for p in corners),max(p[1] for p in corners)
    angle=math.radians(record.get('rotation',0));cx=x+w/2;cy=y+h/2
    rw=abs(w*math.cos(angle))+abs(h*math.sin(angle));rh=abs(w*math.sin(angle))+abs(h*math.cos(angle))
    return cx-rw/2,cy-rh/2,cx+rw/2,cy+rh/2


def derive_polygon(data):
    """Trace the outer envelope of all authored content, filling room interiors."""
    boxes=[box for r in data.get('objects',[]) if (box:=record_box(r)) is not None]
    px,py=data['checkpoint'];boxes.append((px-2,py-1,px+4,py+6))
    if len(boxes)==1:
        left,bottom,right,top=legacy_bounds(data);return [[left,bottom],[right,bottom],[right,top],[left,top]]
    left=min(box[0] for box in boxes);right=max(box[2] for box in boxes)
    if right-left<.001:return [[left,py-3],[left+1,py-3],[left+1,py+6],[left,py+6]]
    edges=sorted({box[i] for box in boxes for i in (0,2)})
    # Avoid near-identical edges introduced by floating point rotation.
    edges=sorted(set(round(x,5) for x in edges))
    lower=[];upper=[]
    global_bottom=min(box[1] for box in boxes);global_top=max(box[3] for box in boxes)
    for a,b in zip(edges,edges[1:]):
        if b-a<.00001:continue
        x=(a+b)/2;overlapping=[box for box in boxes if box[0]-.0001<=x<=box[2]+.0001]
        bottom=min((box[1] for box in overlapping),default=global_bottom)
        top=max((box[3] for box in overlapping),default=global_top)
        if top-bottom<.001:top=bottom+1
        lower.extend([[a,bottom],[b,bottom]]);upper.extend([[a,top],[b,top]])
    points=lower+list(reversed(upper));result=[]
    for point in points:
        if not result or point!=result[-1]:result.append(point)
    changed=True
    while changed and len(result)>3:
        changed=False
        for i in range(len(result)):
            a,b,c=result[i-1],result[i],result[(i+1)%len(result)]
            if abs((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))<1e-8:
                result.pop(i);changed=True;break
    return result


_outline_cache={}

def refresh_outline(data):
    if data.get('auto_bounds',True):
        stamp=(data['id'],tuple(data['checkpoint']),tuple(record_box(r) for r in data.get('objects',[])))
        points=_outline_cache.get(stamp)
        if points is None:
            points=tuple(map(tuple,derive_polygon(data)))
            if len(_outline_cache)>128:_outline_cache.clear()
            _outline_cache[stamp]=points
        if tuple(map(tuple,data.get('bounds_polygon',[])))!=points:
            data['bounds_polygon']=[list(p) for p in points]
    return data.get('bounds_polygon')


def locate(scene,game):
    previous=scene.active_data
    hits=[d for d in scene.layout if contains_level(d,game.player.x,game.player.y)]
    if hits:
        # Explicitly overlapping triggers prefer the smaller region, then retain
        # the current checkpoint instead of flickering between stacked rooms.
        scene.active_data=min(hits,key=lambda d:(d is not previous,abs(game.player.y-d['checkpoint'][1])))
    return scene.active_data


def update(game,editor_preview=False):
    scene=getattr(game,'dungeon',None)
    if scene is None or not hasattr(scene,'layout'):game.loaded_sections=None;return
    current=scene.active_data;loaded={current['id']}
    camera=game.camera
    view=(camera.x,camera.y,camera.x+camera.visible_width,camera.y+camera.visible_height)
    for data in scene.layout:
        if data['id']==current['id']:continue
        left,bottom,right,top=bounds(data)
        margin=max(0,data.get('load_margin',16))
        if (left<view[2]+margin and right>view[0]-margin and bottom<view[3]+margin and top>view[1]-margin):loaded.add(data['id'])
    # A carried object remains active as the player crosses load boundaries.
    carried=getattr(getattr(scene,'puzzles',None),'carried',None)
    if carried is not None:loaded.add(getattr(carried,'level_id',current['id']))
    # Explicit cross-section references are residency dependencies.
    owners=getattr(scene,'_section_owners',None)
    if owners is None:
        owners={}
        for data in scene.layout:
            for record in data.get('objects',[]):
                owners[record['id']]=data['id']
                if record.get('name'):owners[record['name']]=data['id']
        scene._section_owners=owners
    changed=True
    while changed:
        changed=False
        for data in scene.layout:
            if data['id'] not in loaded:continue
            refs=list(data.get('refs',{}).values())
            for record in data.get('objects',[]):
                refs.extend(record.get('inputs',[]));refs.extend(record.get('latch_inputs',[]))
                refs.extend([record.get('source'),record.get('target')])
            for ref in refs:
                if isinstance(ref,str) and ref in owners and owners[ref] not in loaded:
                    loaded.add(owners[ref]);changed=True
    game.loaded_sections=loaded


def resident(game,entity):
    loaded=getattr(game,'loaded_sections',None)
    owner=getattr(entity,'level_id',None)
    return loaded is None or owner is None or owner in loaded


def resident_entities(game):
    """Reuse the active-room snapshot until entities or residency change.

    Spawn/death and editor rebuilds invalidate it; animation and camera movement
    inside the same set of rooms do not require scanning the entire campaign.
    """
    entities=game.entities;loaded=getattr(game,'loaded_sections',None)
    key=None if loaded is None else frozenset(loaded)
    cache=getattr(game,'_resident_entities_cache',None)
    if cache is None or cache[0] is not entities or cache[1]!=len(entities) or cache[2]!=key:
        result=tuple(entities) if loaded is None else tuple(e for e in entities if getattr(e,'level_id',None) is None or e.level_id in loaded)
        cache=(entities,len(entities),key,result);game._resident_entities_cache=cache
    return cache[3]
