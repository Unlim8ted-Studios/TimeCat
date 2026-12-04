"""Small, reusable world-aligned light stamps for the pixel renderer."""
import math
from functools import lru_cache


def falloff(dx,dy,radius,vertical,power,facing):
    distance=math.hypot(dx,dy*vertical)
    if facing:
        ahead=dx*facing
        if ahead<=0 or abs(dy)>=ahead*.6+2 or distance>=65:return 0
        return max(0,1-distance/70)
    return max(0,1-distance/radius)**power


@lru_cache(maxsize=24)
def stamp(radius,scale,fx,fy,vertical,power,facing):
    extent=math.ceil(radius/scale)
    return tuple(tuple(falloff((x-extent+.5-fx)*scale,(y-extent+.5-fy)*scale,radius,vertical,power,facing)
        for x in range(extent*2+1)) for y in range(extent*2+1))


def apply_archive(canvas,scene,game,sources,past):
    width,height=canvas.width,canvas.height;scale=canvas.world_units_per_pixel
    threshold=scene.return_rat.x-42 if scene.lights_on else math.inf
    if scene.lights_on and canvas.x+scale*.5>threshold:return
    illumination=[[.30 if past else .065]*width for _ in range(height)]
    def add(cx,cy,radius,strength,vertical=1,power=1,facing=0):
        extent=math.ceil(radius/scale)
        if extent>96:
            for y,row in enumerate(illumination):
                dy=canvas.y+(y+.5)*scale-cy
                for x in range(width):
                    value=falloff(canvas.x+(x+.5)*scale-cx,dy,radius,vertical,power,facing)*strength
                    if value>row[x]:row[x]=value
            return
        ix,iy=math.floor(cx/scale),math.floor(cy/scale)
        field=stamp(radius,scale,cx/scale-ix,cy/scale-iy,vertical,power,facing)
        offset_x=round(canvas.x/scale)-ix+extent;offset_y=round(canvas.y/scale)-iy+extent
        x0=max(0,-offset_x);x1=min(width,len(field)-offset_x)
        for y in range(max(0,-offset_y),min(height,len(field)-offset_y)):
            light=field[y+offset_y];row=illumination[y]
            for x in range(x0,x1):
                value=light[x+offset_x]*strength
                if value>row[x]:row[x]=value
    for x,y,radius,strength in sources:add(x,y,radius,strength,1.2,1.5)
    player=game.player
    add(player.x+2,player.y+2,9,.32)
    if scene.flashlight_swallow>0:add(player.x+2,player.y+2,12,.8)
    if scene.flashlight and scene.flashlight_on:add(player.x+2,player.y+3,65,.95,facing=player.facing_direction)
    stop=min(width,max(0,math.floor((threshold-canvas.x)/scale-.5)+1)) if scene.lights_on else width
    for y,row in enumerate(canvas.pixels):
        light=illumination[y]
        for x in range(stop):
            color=row[x];factor=min(1,light[x])
            row[x]=(int(color[0]*factor),int(color[1]*factor),int(color[2]*factor))
