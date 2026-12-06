"""Selection overlay for fan airflow: editable volume and moving wind marks."""
import math

def draw(editor,record):
    pg=editor.pg;settings=record.get('settings',{})
    width=max(0,float(settings.get('wind_width',10)))
    distance=max(0,float(settings.get('wind_distance',40)))
    power=max(0,float(settings.get('wind_power',120)))
    angle=math.radians(settings.get('direction',90));dx,dy=math.cos(angle),math.sin(angle)
    sx=record.get('scale_x',1);sy=record.get('scale_y',1)
    ox=record.get('x',0)+5*sx;oy=record.get('y',0)+1.5*sy
    def point(along,across):return editor.world_screen(ox+dx*along-dy*across,oy+dy*along+dx*across)
    if not distance:return
    corners=[point(along,across) for along,across in ((0,-width/2),(distance,-width/2),(distance,width/2),(0,width/2))]
    pg.draw.lines(editor.screen,'#688f91',True,corners,1)
    active=settings.get('initially_on',True)
    scene=getattr(editor.game,'dungeon',None)
    entity=getattr(getattr(scene,'puzzles',None),'level_objects',{}).get(record['id'])
    if entity is not None:active=getattr(entity,'active',active)
    if active and power>0:
        clock=pg.time.get_ticks()/1000
        speed=max(10,power*.25)
        # Bounded samples: changing dimensions cannot allocate huge previews.
        for lane in range(5):
            across=(lane/4-.5)*width
            for index in range(7):
                along=(index*distance/7+clock*speed+lane*1.7)%distance
                start=point(along,across);end=point(min(distance,along+1.3),across)
                pg.draw.aaline(editor.screen,'#a2c6c1',start,end)
    editor.label(f'Airflow: {width:g} wide / {distance:g} reach',point(distance,width/2),small=True)
