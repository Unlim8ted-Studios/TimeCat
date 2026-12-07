"""Closed polygon surfaces shared by block rendering and collision queries."""
import math
from types import MethodType


def spans(points,value,vertical=False):
    points=[(y,x) for x,y in points] if vertical else points
    crossings=[]
    for a,b in zip(points,points[1:]+points[:1]):
        if (a[1]<=value<b[1]) or (b[1]<=value<a[1]):
            crossings.append(a[0]+(value-a[1])*(b[0]-a[0])/(b[1]-a[1]))
    crossings.sort()
    return list(zip(crossings[::2],crossings[1::2]))


def contains(points,x,y):
    return any(left<=x<=right for left,right in spans(points,y))


def clip(points,rect):
    x,y,w,h=rect;out=list(map(tuple,points))
    for axis,edge,sign in ((0,x,1),(0,x+w,-1),(1,y,1),(1,y+h,-1)):
        source=out;out=[]
        if not source:break
        a=source[-1]
        for b in source:
            ia=(a[axis]-edge)*sign>=0;ib=(b[axis]-edge)*sign>=0
            if ia!=ib:
                t=(edge-a[axis])/(b[axis]-a[axis])
                out.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
            if ib:out.append(b)
            a=b
    return out


def area(points):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1])))/2


def surface_height(self,x,maximum_y=None):
    heights=[top for bottom,top in spans(self.polygon_points,x,True) if maximum_y is None or top<=maximum_y+.001]
    return max(heights,default=None)


def body_overlap(self,x,y,w,h,clearance=0):
    polygon=clip(self.polygon_points,(x,y+clearance,w,max(0,h-clearance-.02)))
    if len(polygon)<3 or area(polygon)<1e-8:return 0
    return max(p[0] for p in polygon)-min(p[0] for p in polygon)


def ceiling_height(self,x,width,head,maximum):
    candidates=[]
    for px in (x+.05,x+width/2,x+width-.05):
        candidates.extend(bottom for bottom,top in spans(self.polygon_points,px,True) if head-.001<=bottom<=maximum+.001)
    return min(candidates,default=None)


def attach(entity,points):
    entity.polygon_points=[tuple(p) for p in points]
    entity.x=min(x for x,y in points);entity.y=min(y for x,y in points)
    entity.width=max(x for x,y in points)-entity.x;entity.height=max(y for x,y in points)-entity.y
    entity.surface_height=MethodType(surface_height,entity)
    entity.body_overlap=MethodType(body_overlap,entity)
    entity.ceiling_height=MethodType(ceiling_height,entity)
    return entity


def draw(canvas,entity,laboratory=False):
    points=entity.polygon_points
    dirt=getattr(entity,'material','slab')=='dirt';slip=getattr(entity,'slippery',False)
    face=(74,123,144) if slip else (89,67,45) if dirt else (201,218,225) if laboratory else (103,115,116)
    edge=(193,237,243) if slip else (116,91,61) if dirt else (126,150,164) if laboratory else (54,69,73)
    canvas.polygon(points,face)
    if dirt:
        from engine.render.dirt_texture import color_at
        unit=canvas.world_units_per_pixel
        low=max(entity.y,canvas.y);high=min(entity.y+entity.height,canvas.y+canvas.world_height)
        for row in range(max(0,math.floor((low-canvas.y)/unit)),min(canvas.height,math.ceil((high-canvas.y)/unit))):
            wy=canvas.y+(row+.5)*unit
            for left,right in spans(points,wy):
                start=max(0,math.ceil((left-canvas.x)/unit-.5));end=min(canvas.width,math.ceil((right-canvas.x)/unit-.5))
                for column in range(start,end):canvas.screen_pixel(column,row,color_at(canvas.x+(column+.5)*unit,wy))
        return
    bottom=max(entity.y,canvas.y);top=min(entity.y+entity.height,canvas.y+canvas.world_height)
    spacing=3 if dirt else 6
    for y in range(math.ceil(bottom/spacing)*spacing,math.ceil(top),spacing):
        for left,right in spans(points,y):
            left=max(left,canvas.x);right=min(right,canvas.x+canvas.world_width)
            if left>=right:continue
            if dirt:
                for x in range(math.ceil(left/5)*5,math.ceil(right),5):
                    if (x*13+y*7)%5<2:canvas.line(x,y,min(right,x+1),y,edge)
            else:canvas.line(left,y,right,y,edge)
    if not dirt:
        left=max(entity.x,canvas.x);right=min(entity.x+entity.width,canvas.x+canvas.world_width)
        for x in range(math.ceil(left/12)*12,math.ceil(right),12):
            for low,high in spans(points,x,True):
                low=max(low,canvas.y);high=min(high,canvas.y+canvas.world_height)
                if low<high:canvas.line(x,low,x,high,edge)
    for a,b in zip(points,points[1:]+points[:1]):canvas.line(*a,*b,edge)


def segment_hit(points,start,end):
    if contains(points,*start):return 0.
    x,y=start;dx=end[0]-x;dy=end[1]-y;hits=[]
    for a,b in zip(points,points[1:]+points[:1]):
        ex,ey=b[0]-a[0],b[1]-a[1];den=dx*ey-dy*ex
        if abs(den)<1e-10:continue
        ax,ay=a[0]-x,a[1]-y
        t=(ax*ey-ay*ex)/den;u=(ax*dy-ay*dx)/den
        if 0<=t<=1 and 0<=u<=1:hits.append(t)
    return min(hits,default=None)
