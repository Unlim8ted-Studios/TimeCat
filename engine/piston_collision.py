"""Collision pieces for piston shafts, separate from their moving heads."""
import math
from types import SimpleNamespace


def body_parts(piston):
    angle=math.radians(getattr(piston,'rotation',0)+(90 if piston.axis=='horizontal' else 0))
    cx,cy=piston.x+piston.width/2,piston.y+piston.height/2
    past=piston.world.timeline=='lab'
    key=(cx,cy,angle,piston.anchor_x,piston.floor,past,piston.enabled,piston.dead)
    cached=getattr(piston,'_body_collision_cache',None)
    if cached and cached[0]==key:return cached[1]
    if past:
        bx,by=cx+math.sin(angle)*23.55,cy-math.cos(angle)*23.55
    else:
        bx=piston.anchor_x+7+math.sin(angle)*19
        by=piston.floor-math.cos(angle)*19
    dx,dy=cx-bx,cy-by;length=math.hypot(dx,dy)
    parts=[]
    if length>.001:
        ux,uy=dx/length,dy/length
        # Fine slices keep rotated shafts solid without filling their bounding box.
        count=1 if min(abs(ux),abs(uy))<1e-7 else max(1,math.ceil(length/.5))
        for i in range(count):
            a,b=length*i/count,length*(i+1)/count
            half_width=1.7 if past or i/count>.29 else 2.7
            corners=[(bx+ux*t-uy*w,by+uy*t+ux*w) for t in (a,b) for w in (-half_width,half_width)]
            left=min(x for x,y in corners);bottom=min(y for x,y in corners)
            parts.append(SimpleNamespace(x=left,y=bottom,width=max(x for x,y in corners)-left,
                height=max(y for x,y in corners)-bottom,enabled=piston.enabled,dead=piston.dead,solid=True,owner=piston))
    piston._body_collision_cache=(key,tuple(parts))
    return piston._body_collision_cache[1]


def collision_parts(solid):
    yield solid
    if type(solid).__name__=='Piston':
        yield from body_parts(solid)
