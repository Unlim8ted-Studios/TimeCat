"""Deterministic, non-colliding laboratory aging controlled by level properties."""
import math
import random
from functools import lru_cache


@lru_cache(maxsize=256)
def weathering(surfaces,decay,vegetation,seed):
    rng=random.Random(seed);commands=[];layer='damage'
    def line(a,b,color):commands.append((layer,'line',(*a,*b,color)))
    def polygon(points,color):commands.append((layer,'polygon',(points,color)))
    for left,y,width,ceiling in surfaces:
        spacing=max(8,29-19*decay)
        for x in range(math.floor(left/spacing),math.ceil((left+width)/spacing)):
            px=x*spacing+rng.uniform(1,5)
            if not left+1<px<left+width-2:continue
            layer='damage'
            if rng.random()<decay:
                sign=1 if ceiling else -1
                a=(px,y);b=(px+1.1,y+sign*(1+decay));c=(px-.7,y+sign*(2+decay*2))
                line(a,b,(35,48,44));line(b,c,(35,48,44))
                if decay>.45:line(b,(px+3,y+sign*.7),(48,61,54))
                polygon(((px-.7,y),(px+.9,y),(px+.4,y+sign*.7)),(47,62,53))
            if rng.random()<vegetation:
                layer='vegetation'
                green=(57+rng.randrange(13),87+rng.randrange(22),48+rng.randrange(15))
                if ceiling:
                    length=3+vegetation*rng.uniform(7,20)
                    last=(px,y)
                    for step in range(1,max(3,round(length))):
                        point=(px+math.sin(step*.6+x)*(.5+vegetation),y-step)
                        line(last,point,(40,66,44));last=point
                        if step%3==0:
                            direction=-1 if step%2 else 1
                            polygon((point,(point[0]+direction*2,point[1]+.7),(point[0]+direction,point[1]-1)),green)
                else:
                    line((px-2,y+.1),(px+3,y+.1),(49,76,43))
                    for stem in range(2+round(vegetation*3)):
                        height=rng.uniform(1.5,3+vegetation*4)
                        top=(px+(stem-2)*.6,y+height)
                        line((px,y),top,(51,81,43))
                        polygon((top,(top[0]+1.2,top[1]-.5),(top[0]+.2,top[1]-1.4)),green)
            if not ceiling and decay>.4 and rng.random()<decay*.6:
                layer='damage'
                polygon(((px+3,y+.1),(px+4.1,y+1),(px+5.7,y+.2)),(89,102,94))
    return tuple(commands)


def draw_decay(scene,game,canvas,layer='damage'):
    if scene.timeline!='moss' or getattr(scene,'restored',False):return
    for room in scene.layout:
        style=room.get('visuals',{});decay=style.get('decay',0);vegetation=style.get('vegetation',0)
        if not (decay or vegetation) or room['right']<canvas.x-8 or room['left']>canvas.x+canvas.world_width+8:continue
        origin_x,origin_y=room['left'],room['floor']
        surfaces=[]
        objects=getattr(getattr(scene,'puzzles',None),'level_objects',{})
        for record in room['objects']:
            if record['type']!='block' or 'moss' not in record.get('timelines',('lab','moss')):continue
            item=objects.get(record['id'])
            if item is not None and (item.dead or not item.enabled):continue
            x,y,w,h=(getattr(item,key,record.get(key,0)) for key in ('x','y','width','height'))
            if w<12:continue
            if abs(y+h-room['floor'])<3:surfaces.append((x-origin_x,y+h-origin_y,w,False))
            elif y>=room['floor']+16:surfaces.append((x-origin_x,y-origin_y,w,True))
        for command_layer,operation,args in weathering(tuple(surfaces),decay,vegetation,int(style.get('seed',0))):
            if command_layer!=layer:continue
            if operation=='polygon':args=(tuple((x+origin_x,y+origin_y) for x,y in args[0]),args[1])
            else:args=(args[0]+origin_x,args[1]+origin_y,args[2]+origin_x,args[3]+origin_y,args[4])
            points=args[0] if operation=='polygon' else ((args[0],args[1]),(args[2],args[3]))
            if max(p[0] for p in points)<canvas.x or min(p[0] for p in points)>canvas.x+canvas.world_width:continue
            if max(p[1] for p in points)<canvas.y or min(p[1] for p in points)>canvas.y+canvas.world_height:continue
            getattr(canvas,operation)(*args)
