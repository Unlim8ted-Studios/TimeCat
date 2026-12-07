"""World-anchored dirt grain and irregular, sparsely scattered stones."""
import math
from functools import lru_cache


def noise(x,y):
    n=(int(x)*0x45d9f3b+int(y)*0x119de1f3)&0xffffffff
    n=((n^(n>>16))*0x45d9f3b)&0xffffffff
    return (n^(n>>16))&0xffffffff


@lru_cache(maxsize=4096)
def site(x,y):
    seed=noise(x,y)
    return (x*6+1.7+(seed%250)/100,y*6+1.7+((seed>>8)%250)/100,
            .35+((seed>>16)%115)/100,.45+((seed>>20)%110)/100,seed)


@lru_cache(maxsize=65536)
def color_at(x,y):
    grain=noise(math.floor(x),math.floor(y))
    color=(57+grain%11,41+(grain>>5)%7,29+(grain>>10)%5)
    cx,cy,rx,ry,seed=site(math.floor(x/6),math.floor(y/6))
    if seed%5>1:return color
    dx,dy=(x-cx)/rx,(y-cy)/ry
    angle=math.atan2(dy,dx)
    edge=.85+.13*math.sin(angle*3+(seed%19))+.08*math.sin(angle*5)
    if dx*dx+dy*dy<edge:
        shade=(seed>>12)%21
        return (72+shade,65+shade,48+shade//2)
    return color
