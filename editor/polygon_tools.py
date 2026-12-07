"""Closed polygon authoring for solids and rough-tunnel dirt envelopes."""
import math


def closed(record):return record.get('type')=='tunnel' and bool(record.get('dirt_polygon')) or record.get('type')=='block' and record.get('polygon_mode',False)


def vertices(record):
    if record.get('type')=='tunnel':return record.get('dirt_polygon')
    if record.get('type')=='block' and record.get('polygon_mode'):return record.get('polygon_points')


def initialize(record):
    x,y=record['x'],record['y'];w,h=record['width'],record['height']
    field='dirt_polygon' if record['type']=='tunnel' else 'polygon_points'
    if not record.get(field):
        bottom=y-12 if record['type']=='tunnel' else y
        top=y+h+48 if record['type']=='tunnel' else y+h
        record[field]=[[x,bottom],[x+w,bottom],[x+w,top],[x,top]]
    if record['type']=='block':record['polygon_mode']=True
    return record[field]


def edit(ui):
    editor=ui.editor;record=editor.selected_object()
    if not record:return
    editor.project.checkpoint_level();initialize(record)
    editor.spatial.mode='terrain';editor.focus='world'
    editor.status='Polygon: drag vertices; double-click an edge to add; right-click a vertex to remove.'
    editor.rebuild()


def change(record,key,value):
    polygon=vertices(record)
    if not polygon or record['type']!='block':return False
    x,y=record['x'],record['y'];w,h=record['width'],record['height']
    if key in ('x','y'):
        dx=value-x if key=='x' else 0;dy=value-y if key=='y' else 0
        record['polygon_points']=[[px+dx,py+dy] for px,py in polygon]
        record[key]=value;return True
    if key in ('width','height'):
        if value<=0:raise ValueError('Polygon dimensions must be positive')
        sx=value/w if key=='width' else 1;sy=value/h if key=='height' else 1
        record['polygon_points']=[[x+(px-x)*sx,y+(py-y)*sy] for px,py in polygon]
        record[key]=value;return True
    if key=='rotation':
        angle=math.radians(value-record.get('rotation',0));c,s=math.cos(angle),math.sin(angle);cx=x+w/2;cy=y+h/2
        record['polygon_points']=[[cx+(px-cx)*c-(py-cy)*s,cy+(px-cx)*s+(py-cy)*c] for px,py in polygon]
        record[key]=value
        from editor.world_tools import sync_terrain
        sync_terrain(record);return True
    return False


def snap_point(record,x,y):
    if record.get('snap_points',True):return [round(x*2)/2,round(y*2)/2]
    return [round(x,6),round(y,6)]
