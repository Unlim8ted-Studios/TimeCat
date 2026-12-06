"""Transparent grid layers for editor artwork, without resampling the world behind it."""
import math
from functools import lru_cache
from engine.render.render import Canvas


@lru_cache(maxsize=16384)
def composite(previous,color,alpha):
    alpha=max(0.,min(1.,alpha))
    old=previous[3]/255
    total=alpha+old*(1-alpha)
    if total<=0:return (0,0,0,0)
    return tuple(round((color[i]*alpha+previous[i]*old*(1-alpha))/total) for i in range(3))+(round(total*255),)


class AlphaCanvas(Canvas):
    def __init__(self,width,height,x,y):
        super().__init__(width,height,x,y,(0,0,0,0))

    def screen_pixel(self,x,y,color,alpha=1):
        x,y=math.floor(x),math.floor(y)
        if 0<=x<self.width and 0<=y<self.height and alpha>0:
            self.pixels[y][x]=tuple(color[:3])+(255,) if alpha>=1 else composite(self.pixels[y][x],tuple(color[:3]),alpha)

    def _screen_rectangle(self,x,y,width,height,color,alpha):
        left,bottom=max(0,math.floor(x)),max(0,math.floor(y))
        right=min(self.width,max(math.floor(x)+(width>0),math.floor(x+width)))
        top=min(self.height,max(math.floor(y)+(height>0),math.floor(y+height)))
        if alpha<=0 or right<=left or top<=bottom:return
        color=tuple(color[:3])
        if alpha>=1:
            fill=[color+(255,)]*(right-left)
            for row in self.pixels[bottom:top]:row[left:right]=fill
        else:
            for row in self.pixels[bottom:top]:
                for i in range(left,right):row[i]=composite(row[i],color,alpha)

    def rgba_bytes(self):
        return bytes(channel for row in reversed(self.pixels) for pixel in row for channel in pixel)
