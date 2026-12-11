"""World-anchored ragged silhouettes for authored dirt blocks, not tunnel strips."""
import math
from functools import lru_cache
from engine.render.dirt_texture import noise,color_at
from engine.polygon_solids import spans


@lru_cache(maxsize=512)
def outline(points):
    signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))
    sign=1 if signed>0 else -1;result=[]
    perimeter=sum(math.dist(a,b) for a,b in zip(points,points[1:]+points[:1]))
    spacing=max(1.5,perimeter/512)
    for a,b in zip(points,points[1:]+points[:1]):
        dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
        if not length:continue
        nx,ny=sign*dy/length,-sign*dx/length
        count=max(1,math.ceil(length/spacing));result.append(a)
        for i in range(1,count):
            t=i/count;x,y=a[0]+dx*t,a[1]+dy*t
            seed=noise(round(x*3),round(y*3));amount=.15+(seed%75)/100
            result.append((x+nx*amount,y+ny*amount))
    return tuple(result)


@lru_cache(maxsize=16384)
def scanline(points,y):return tuple(spans(list(points),y))


@lru_cache(maxsize=8192)
def grain_row(x,y,count,unit):return tuple(color_at(x+i*unit,y) for i in range(count))


def draw(canvas,entity):
    original=getattr(entity,'polygon_points',None) or [(entity.x,entity.y),(entity.x+entity.width,entity.y),(entity.x+entity.width,entity.y+entity.height),(entity.x,entity.y+entity.height)]
    points=outline(tuple(map(tuple,original)));unit=canvas.world_units_per_pixel
    low=max(0,math.floor((entity.y-1-canvas.y)/unit));high=min(canvas.height,math.ceil((entity.y+entity.height+1-canvas.y)/unit))
    pixels=getattr(canvas,'pixels',None)
    for row in range(low,high):
        y=canvas.y+(row+.5)*unit
        for left,right in scanline(points,y):
            start=max(0,math.ceil((left-canvas.x)/unit-.5));end=min(canvas.width,math.ceil((right-canvas.x)/unit-.5))
            if end<=start:continue
            colors=grain_row(canvas.x+(start+.5)*unit,y,end-start,unit)
            if pixels is not None:pixels[row][start:end]=colors
            else:
                for x,color in enumerate(colors,start):canvas.screen_pixel(x,row,color)
