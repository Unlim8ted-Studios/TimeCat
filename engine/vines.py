"""Deterministic, cached vine surfaces built from the engine's vector primitives."""
import math
import random


def geometry(entity):
    keys=('width','height','density','min_length','max_length','direction','fill_surface',
          'branch_chance','branch_length','leaf_density','leaf_size','curl','variation','seed')
    stamp=tuple(getattr(entity,key) for key in keys)
    cached=getattr(entity,'_vine_geometry',None)
    if cached and cached[0]==stamp:return cached[1]
    rng=random.Random(entity.seed);w=max(.1,entity.width);h=max(.1,entity.height)
    density=max(0,min(20,entity.density));area=w*h/100 if entity.fill_surface else w/10
    count=min(80,max(0,round(area*density)));stems=[];leaves=[]
    def clip(x,y):return max(0,min(w,x)),max(0,min(h,y))
    def grow(root,length,angle,branches):
        count=max(3,min(24,math.ceil(length)))
        phase=rng.random()*math.tau;curve=[];variation=max(0,min(2,entity.variation))
        for i in range(count+1):
            t=i/count;offset=math.sin(t*math.tau+phase)*entity.curl*t+math.sin(t*9+phase)*variation*t*.4
            curve.append(clip(root[0]+math.cos(angle)*length*t-math.sin(angle)*offset,
                              root[1]+math.sin(angle)*length*t+math.cos(angle)*offset))
        stems.append(curve)
        leaf_count=min(80,max(0,round(length*max(0,min(8,entity.leaf_density)))))
        for i in range(leaf_count):
            if len(leaves)>=1600:break
            t=(i+.5)/max(1,leaf_count)*(len(curve)-1);index=min(len(curve)-2,int(t));fraction=t-index
            a,b=curve[index:index+2];x=a[0]+(b[0]-a[0])*fraction;y=a[1]+(b[1]-a[1])*fraction
            side=1 if i%2 else -1;leaf_angle=math.atan2(b[1]-a[1],b[0]-a[0])+side*rng.uniform(.6,1.2)
            size=max(.05,min(6,entity.leaf_size))*rng.uniform(.65,1.2)
            ux,uy=math.cos(leaf_angle)*size,math.sin(leaf_angle)*size
            leaves.append(([clip(x,y),clip(x+ux*.45-uy*.22,y+uy*.45+ux*.22),
                            clip(x+ux,y+uy),clip(x+ux*.45+uy*.22,y+uy*.45-ux*.22)],rng.random()))
        if branches and rng.random()<max(0,min(1,entity.branch_chance)):
            for i in range(rng.randint(1,2)):
                root=curve[rng.randrange(1,len(curve)-1)]
                grow(root,min(length*.65,max(.1,entity.branch_length)),angle+rng.choice((-1,1))*rng.uniform(.5,1.1),False)
    low=max(.1,min(entity.min_length,entity.max_length));high=max(low,min(200,entity.max_length))
    for i in range(count):
        root=(rng.uniform(0,w),rng.uniform(0,h) if entity.fill_surface else h)
        angle=math.radians(entity.direction)+rng.uniform(-.22,.22)*max(0,min(2,entity.variation))
        grow(root,rng.uniform(low,high),angle,True)
    result=(stems,leaves);entity._vine_geometry=(stamp,result)
    return result


def draw(canvas,game,entity):
    timeline=getattr(getattr(game,'dungeon',None),'timeline','moss')
    if timeline not in getattr(entity,'editor_timelines',entity.timelines):return
    stems,leaves=geometry(entity);alpha=max(0,min(1,entity.opacity))
    sway=max(0,min(3,entity.sway));phase=game.elapsed_time*entity.sway_speed+entity.seed
    def point(p):
        # Root-weighted motion leaves attachment points fixed.
        weight=(entity.height-p[1])/max(.1,entity.height)
        return entity.x+p[0]+math.sin(phase+p[1]*.18)*sway*weight,entity.y+p[1]
    thickness=max(.1,min(4,entity.thickness))
    for stem in stems:
        points=[point(p) for p in stem]
        for a,b in zip(points,points[1:]):
            dx=b[0]-a[0];dy=b[1]-a[1];length=math.hypot(dx,dy)
            if length<.01:continue
            nx=-dy/length*thickness/2;ny=dx/length*thickness/2
            canvas.polygon([(a[0]+nx,a[1]+ny),(b[0]+nx,b[1]+ny),(b[0]-nx,b[1]-ny),(a[0]-nx,a[1]-ny)],tuple(entity.stem_color),alpha)
    for polygon,tint in leaves:
        color=tuple(round(a+(b-a)*tint) for a,b in zip(entity.leaf_color,entity.secondary_color))
        canvas.polygon([point(p) for p in polygon],color,alpha)
