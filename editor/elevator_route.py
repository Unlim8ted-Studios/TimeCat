"""World-space elevator endpoints and track editing."""
import math


def endpoints(record):
    s=record.get('settings',{});x,y=record['x'],record['y']
    return (x,y),(s.get('end_x') if s.get('end_x') is not None else x,s.get('end_y') if s.get('end_y') is not None else y+30)


def draw(editor,record,selected=False):
    pg=editor.pg;a,b=endpoints(record);w=record.get('width',14);h=record.get('height',18)
    centers=[editor.world_screen(x+w/2,y+h/2) for x,y in (a,b)]
    pg.draw.line(editor.screen,'#607d88',*centers,2)
    if selected:
        for i,(x,y) in enumerate((a,b)):
            point=centers[i];pg.draw.circle(editor.screen,'#162b30',point,8);pg.draw.circle(editor.screen,'#e9d994' if i==0 else '#89d7f2',point,7,2)
            editor.label('Start' if i==0 else 'End',(point[0]+10,point[1]-17),small=True)
            left,top=editor.world_screen(x,y+h);right,bottom=editor.world_screen(x+w,y)
            pg.draw.rect(editor.screen,'#89d7f2',(left,top,right-left,bottom-top),1)


def hit(editor,record,pos):
    w=record.get('width',14);h=record.get('height',18)
    return next((i for i,(x,y) in enumerate(endpoints(record)) if math.dist(editor.world_screen(x+w/2,y+h/2),pos)<10),None)


def move(record,index,point):
    w=record.get('width',14);h=record.get('height',18);x,y=point[0]-w/2,point[1]-h/2
    if index==0:record.update(x=x,y=y)
    else:record.setdefault('settings',{}).update(end_x=x,end_y=y)
