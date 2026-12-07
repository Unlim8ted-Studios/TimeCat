"""One undo transaction applies inspector values to the current selection."""
import copy
from editor.inspector_fields import assign


def targets(editor,primary,key):
    primary=next((r for r in editor.project.level['objects'] if r['id']==primary['id']),primary)
    selected=getattr(editor,'selection',set())
    if primary['id'] not in selected or len(selected)<2:return [primary]
    path=key if isinstance(key,tuple) else (key,)
    if path[0] in ('id','name'):raise ValueError('Rename one object at a time so names remain unique')
    result=[]
    common={'x','y','rotation','layer','opacity','scale_x','scale_y','timelines'}
    for record in editor.project.level['objects']:
        if record['id'] not in selected:continue
        value=record
        for part in path:
            if isinstance(value,dict) and part in value:value=value[part]
            elif record.get('type')==primary.get('type') and record.get('entity_class')==primary.get('entity_class'):break
            elif len(path)==1 and part in common:break
            else:value=None;break
        if value is not None:result.append(record)
    return result


def apply(editor,primary,key,value):
    from editor.polygon_tools import initialize,change
    from editor.world_tools import translate,resize_object,bounds
    records=targets(editor,primary,key)
    originals={r['id']:copy.deepcopy(r) for r in records}
    editor.spatial._route_drag_baseline=copy.deepcopy(editor.project.level['objects'])
    for record in records:
        item=copy.deepcopy(value)
        if key=='polygon_mode' and item:initialize(record)
        if change(record,key,item):continue
        if key in ('x','y'):
            translate(record,item-record.get(key,0) if key=='x' else 0,item-record.get(key,0) if key=='y' else 0)
        elif key in ('width','height'):
            x,y,w,h=bounds(record);resize_object(record,item if key=='width' else w,item if key=='height' else h)
        else:
            path=key if isinstance(key,tuple) else (key,)
            cursor=record
            for part in path[:-1]:
                if isinstance(cursor,dict):cursor=cursor.setdefault(part,{})
                else:cursor=cursor[part]
            assign(record,key,item)
    if key in ('x','y','width','height','rotation'):editor.spatial.sync_routes(originals)
    return len(records)
