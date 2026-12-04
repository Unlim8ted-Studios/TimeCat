"""Antialiased pixel-grid sphere geometry with an authored surface shader."""
import math
from engine.helpers import clamp


def draw(canvas,position,radius,shader,arguments=(),atmosphere=(81,140,178),halo_width=.8,glow_strength=.18):
    if radius<=0:return
    x,y=position;pixel=canvas.world_units_per_pixel
    halo=max(halo_width,pixel*.5);extent=radius+halo+pixel/2
    left,bottom=canvas.screen_position(x-extent,y-extent)
    right,top=canvas.screen_position(x+extent,y+extent)
    for sy in range(max(0,math.floor(bottom)),min(canvas.height,math.ceil(top))):
        for sx in range(max(0,math.floor(left)),min(canvas.width,math.ceil(right))):
            wx,wy=canvas.world_position(sx+.5,sy+.5)
            dx,dy=wx-x,wy-y;distance=math.hypot(dx,dy)
            if distance>extent:continue
            coverage=clamp((radius-distance)/pixel+.5,0,1)
            if distance>radius:
                glow=clamp(1-(distance-radius)/halo,0,1)
                if glow:canvas.screen_pixel(sx,sy,atmosphere,glow*glow_strength)
            if coverage<=0:continue
            normal_scale=max(radius,distance)
            nx,ny=dx/normal_scale,dy/normal_scale
            nz=math.sqrt(max(0,1-nx**2-ny**2))
            canvas.screen_pixel(sx,sy,shader(nx,ny,nz,*arguments),coverage)
