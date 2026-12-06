"""Bounded sparse grid fluid: rain, gravity, spreading, pools and drainage."""
import math
import random
from types import SimpleNamespace
from engine.water import active


def state(game,entity):
    timeline=getattr(getattr(game,'dungeon',None),'timeline','moss')
    states=getattr(entity,'_fluid_states',None)
    if states is None:states={};entity._fluid_states=states
    return states.setdefault(timeline,{'cells':{},'clock':0.,'credit':0.,'tick':0})


def room(game,entity):
    scene=getattr(game,'dungeon',None)
    layout=getattr(scene,'layout',())
    if not getattr(entity,'room_contained',True):
        if layout:
            from engine.helpers import section_bounds
            regions=[section_bounds(level) for level in layout]
            return min(r[0] for r in regions)-32,min(r[1] for r in regions)-64,max(r[2] for r in regions)+32,max(r[3] for r in regions)+32
        return min(entity.x-100,getattr(game,'world_left',entity.x-100)),entity.y-160,max(entity.x+entity.width+100,getattr(game,'world_right',entity.x+100)),entity.y+entity.height+32
    level=next((l for l in layout if l.get('id')==getattr(entity,'level_id',None)),None)
    level=level or getattr(scene,'active_data',None)
    if level and all(k in level for k in ('left','right','floor')):
        from engine.helpers import section_bounds
        return section_bounds(level)
    return entity.x-30,entity.y-80,entity.x+entity.width+30,entity.y+entity.height+10


def update(game,entity,dt):
    if not active(game,entity):return
    data=state(game,entity);data['clock']+=max(0,min(.25,dt))
    if data['clock']<.05:return
    left,bottom,right,top=room(game,entity)
    cells=data['cells'];motion=data.setdefault('motion',{});layers=max(0,min(32,float(entity.layers)))
    limit=max(1,min(4096,int(entity.max_cells)));lifetime=max(.1,float(entity.lifetime))
    from engine.collisions import overlap_depth,nearby_solids
    # Reuse occupancy while geometry is unchanged. Moving doors, boxes and
    # pistons invalidate it without rerunning collision graphs for each drop.
    query_left=min([entity.x]+[x for x,y in cells])-2
    query_right=max([entity.x+entity.width]+[x+1 for x,y in cells])+2
    solids=tuple(nearby_solids(game,query_left,query_right-query_left))
    signature=(tuple((s.x,s.y,s.width,s.height,s.dead,getattr(s,'enabled',True),getattr(s,'carried',False)) for s in solids),
               tuple((tuple(map(tuple,t.points)),t.bottom) for t in game.terrain))
    if data.get('geometry')!=signature or len(data.get('occupied',{}))>16000:
        data['geometry']=signature;data['occupied']={}
    occupied=data.setdefault('occupied',{})
    def solid(x,y):
        key=(x,y)
        if key not in occupied:occupied[key]=overlap_depth(game,x+.1,y+.1,.8,.8,0)>.05
        return occupied[key]
    def add(key,mass,age,velocity=0,phase=0):
        x,y=key
        if mass<.00001 or x<left or x>=right or y<bottom or y>top or solid(x,y):return False
        if key not in cells and len(cells)>=limit:return False
        old=cells.get(key,[0.,age]);cells[key]=[old[0]+mass,max(old[1],age)]
        previous=motion.get(key,(0,0));motion[key]=(max(previous[0],velocity),max(previous[1],phase))
        return True
    steps=min(5,int(data['clock']/.05));data['clock']-=steps*.05
    for _ in range(steps):
        data['tick']+=1
        data['credit']+=min(200,max(0,entity.rain_rate))*max(0,entity.width)*.05
        count=min(64,int(data['credit']));data['credit']-=count
        # Dither fractional arrivals rather than emitting synchronized rows.
        if count<64 and random.random()<max(0,data['credit']):count+=1;data['credit']-=1
        for i in range(count):
            add((math.floor(entity.x+random.random()*entity.width),math.floor(entity.y+random.random()*max(.1,entity.height))),random.uniform(.18,.4),0,random.uniform(1,5),random.random())
        # Bottom-up movement keeps each cell to a single downward step per tick.
        for (x,y),(amount,age) in sorted(list(cells.items()),key=lambda item:item[0][1]):
            key=(x,y)
            if key not in cells:continue
            amount,age=cells.pop(key);age+=.05
            if age>=lifetime or y<bottom or solid(x,y):continue
            velocity,phase=motion.pop(key,(0,0))
            velocity=min(45,velocity+30*.05);phase+=velocity*.05
            distance=int(phase);phase-=distance
            if not solid(x,y-1) and cells.get((x,y-1),[0])[0]<.95:
                if distance==0:
                    add(key,amount,age,velocity,phase);continue
                target=y
                for _ in range(distance):
                    if solid(x,target-1) or cells.get((x,target-1),[0])[0]>=.95:break
                    target-=1
                if target<bottom:continue
                if target!=y:
                    space=max(0,1-cells.get((x,target),[0])[0])
                    moved=min(amount,space)
                    if add((x,target),moved,age,velocity,phase):amount-=moved
                    if amount<=.001:continue
            # Supported water is collected here; a conservative flow pass
            # below transports it with persistent horizontal momentum.
            depth=0;yy=y-1
            while depth<33 and cells.get((x,yy),[0])[0]>.1:
                depth+=1;yy-=1
            cap=min(1,max(0,layers-depth)) if solid(x,yy) else 1
            if amount>.001:add(key,min(amount,cap),age)
        flows=data.setdefault('horizontal_flow',{})
        speed=max(0,min(200,float(getattr(entity,'spread_speed',60))))
        # Several cheap lateral substeps move water across multiple cells per
        # fluid tick. Edge momentum survives when local levels equalize.
        for _ in range(4):
            edges={(x,y) for x,y in cells}|{(x-1,y) for x,y in cells}
            next_flows={}
            for x,y in sorted(edges,reverse=bool(data['tick']%2)):
                a=(x,y);b=(x+1,y)
                if solid(*a) or solid(*b):continue
                supported=(solid(x,y-1) or solid(x+1,y-1)
                           or cells.get((x,y-1),[0])[0]>.5
                           or cells.get((x+1,y-1),[0])[0]>.5)
                if not supported:continue
                ma=cells.get(a,[0,0])[0];mb=cells.get(b,[0,0])[0]
                velocity=(flows.get(a,0)+(ma-mb)*speed*.0125)*.992
                velocity=max(-40,min(40,velocity))
                if abs(velocity)<.001:continue
                donor,receiver=(a,b) if velocity>0 else (b,a)
                available,age=cells.get(donor,[0,0])
                receiving=cells.get(receiver,[0,0])[0]
                amount=min(available*.8,max(0,1-receiving),abs(velocity)*.0125)
                if amount>.00001 and add(receiver,amount,age):
                    remaining=available-amount
                    if remaining>.00001:cells[donor]=[remaining,age]
                    else:cells.pop(donor,None)
                next_flows[a]=velocity
            flows=next_flows
        data['horizontal_flow']=flows
        for key in tuple(motion):
            if key not in cells:motion.pop(key,None)
    if not getattr(game,'_editor_visual_only',False):
        from engine.water import touches
        targets=[game.player]+list(getattr(getattr(getattr(game,'dungeon',None),'puzzles',None),'boxes',()))
        for body in targets:
            pool=volume_for(game,entity,body)
            if pool and touches(pool,body):
                damp=math.exp(-max(0,entity.drag)*dt)
                body.velocity_x*=damp;body.velocity_y*=damp
                if body is game.player:body.wet_amount=1.


def volume_for(game,entity,body):
    if not active(game,entity):return None
    cells=state(game,entity)['cells'];x=math.floor(body.x+body.width/2)
    # A single falling drop is not a swimming pool. Require connected depth.
    center=math.floor(body.y)
    for y in range(center,center+max(2,math.ceil(body.height))):
        if cells.get((x,y),[0])[0]<.25:continue
        low=y
        while cells.get((x,low-1),[0])[0]>.25:low-=1
        high=y
        while cells.get((x,high+1),[0])[0]>.25:high+=1
        height=high-low+min(1,cells[(x,high)][0])
        if height>=1:return SimpleNamespace(x=x,y=low,width=1,height=height,swimmable=True)
    return None


def draw(canvas,game,entity):
    if not active(game,entity):return
    cells=state(game,entity)['cells'];color=tuple(entity.color)
    for (x,y),(mass,age) in cells.items():
        if x+1<canvas.x or x>canvas.x+canvas.world_width or y+1<canvas.y or y>canvas.y+canvas.world_height:continue
        height=min(1,mass)
        velocity,phase=state(game,entity).get('motion',{}).get((x,y),(0,0))
        if velocity>1 and (x,y-1) not in cells:
            offset=min(.95,phase+velocity*state(game,entity)['clock'])
            width=min(.85,.25+mass*.7)
            length=min(1.8,.35+velocity*.025)
            canvas.rectangle(x+(1-width)/2,y-offset,width,length,color,.62)
        else:
            canvas.rectangle(x,y,1,height,color,.55)
