"""Bounded surface contacts for articulated creatures; independent of content."""
import math
from engine.level_regions import resident


def nearest_surface(game,point,radius):
    px,py=point;best=radius*radius;result=None
    from engine.collisions import date_active
    from engine.collisions import nearby_solids
    for solid in (*nearby_solids(game,px-radius,radius*2),*getattr(game,'terrain',())):
        if solid.dead or not getattr(solid,'enabled',True) or not resident(game,solid):continue
        if not date_active(game,solid) or getattr(solid,'carried',False):continue
        if px+radius<solid.x or px-radius>solid.x+solid.width or py+radius<solid.y or py-radius>solid.y+solid.height:continue
        points=getattr(solid,'polygon_points',None)
        if not points and hasattr(solid,'points') and hasattr(solid,'bottom'):
            points=list(solid.points)+[(solid.points[-1][0],solid.bottom),(solid.points[0][0],solid.bottom)]
        if not points:points=[(solid.x,solid.y),(solid.x+solid.width,solid.y),(solid.x+solid.width,solid.y+solid.height),(solid.x,solid.y+solid.height)]
        for a,b in zip(points,points[1:]+points[:1]):
            dx,dy=b[0]-a[0],b[1]-a[1];length=dx*dx+dy*dy
            fraction=max(0,min(1,((px-a[0])*dx+(py-a[1])*dy)/length)) if length else 0
            x,y=a[0]+dx*fraction,a[1]+dy*fraction;distance=(px-x)**2+(py-y)**2
            if distance<best:best=distance;result=(x,y)
    return result


def advance_feet(game,entity,offsets,dt,radius=18,stride=10,lift=3):
    """Alternate planted and swinging feet; recompute contacts only on a step.

    Offsets and all choreography are supplied by the entity graph. Feet stay in
    world coordinates while planted, so camera movement cannot make them slide.
    """
    origin=(entity.center_x,entity.center_y);state=getattr(entity,'surface_foot_state',None)
    if state is None or len(state)!=len(offsets):
        state=[]
        for ox,oy in offsets:
            target=(origin[0]+ox,origin[1]+oy)
            target=nearest_surface(game,target,radius) or target
            state.append({'point':target,'start':target,'target':target,'age':1.})
        entity.surface_foot_state=state
    dt=max(0,min(.1,dt));clock=getattr(entity,'_surface_clock',0)+dt;entity._surface_clock=clock
    for index,(foot,(ox,oy)) in enumerate(zip(state,offsets)):
        desired=(origin[0]+ox,origin[1]+oy)
        moving=foot['age']<.24
        if not moving and math.dist(foot['point'],desired)>stride and int(clock*6)%2==index%2:
            foot.update(start=foot['point'],target=nearest_surface(game,desired,radius) or desired,age=0)
            moving=True
        if moving:
            foot['age']=min(.24,foot['age']+dt);t=foot['age']/.24;s=t*t*(3-2*t)
            a,b=foot['start'],foot['target']
            # Lift toward the body, including when walking on ceilings/walls.
            mid=((a[0]+b[0])/2,(a[1]+b[1])/2);dx,dy=origin[0]-mid[0],origin[1]-mid[1];norm=max(.001,math.hypot(dx,dy));arc=math.sin(t*math.pi)*lift
            foot['point']=(a[0]+(b[0]-a[0])*s+dx/norm*arc,a[1]+(b[1]-a[1])*s+dy/norm*arc)
    return [foot['point'] for foot in state]
