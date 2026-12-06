"""Frame authored room content when entering a level."""
from editor.world_tools import base_bounds, points


def frame_level(camera, level):
    boxes=[]
    for record in level.get('objects',[]):
        if record.get('type')=='wire':
            continue
        vertices=points(record)
        if vertices:
            xs,ys=zip(*vertices)
            boxes.append((min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)))
        else:
            boxes.append(base_bounds(record))
    if not boxes:
        left=level.get('left',0);right=level.get('right',left+120);floor=level.get('floor',0)
        boxes=[(left,floor-8,right-left,32)]
    left=min(x for x,y,w,h in boxes);right=max(x+w for x,y,w,h in boxes)
    bottom=min(y for x,y,w,h in boxes);top=max(y+h for x,y,w,h in boxes)
    camera.zoom=max(.1, (right-left+16)/camera.viewport_width, (top-bottom+16)/camera.viewport_height)
    camera.x=(left+right-camera.visible_width)/2
    camera.y=(bottom+top-camera.visible_height)/2
