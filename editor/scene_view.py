"""Editable scene presentation, matching the HTML workshop's schematic view.

This draws authored records, not simulation state. Game view remains the engine's
cell renderer; toggling it never changes content, camera or gameplay state.
"""
import math
from editor.world_tools import bounds,base_bounds,points,object_layer


def draw_scene(editor, area, *, only=None, exclude=(), background=True):
    pg=editor.pg;surface=editor.screen;camera=editor.game.camera
    past=editor.preview_timeline=='lab'
    if background:surface.fill('#1b303a' if past else '#101f1c',area)
    step=20 if area.w/camera.visible_width<2 else 10
    transform=None
    def project(point):
        px,py=point
        if transform:
            x,y,w,h,sx,sy,angle=transform;cx=x+w/2;cy=y+h/2
            dx,dy=px-cx,py-cy
            px=cx+dx*math.cos(angle)-dy*math.sin(angle);py=cy+dx*math.sin(angle)+dy*math.cos(angle)
            px=x+(px-x)*sx;py=y+(py-y)*sy
        return editor.world_screen(px,py)
    def line(vertices,color,width=1):
        if len(vertices)>1:pg.draw.lines(surface,color,False,[project(point) for point in vertices],width)
    def rect(x,y,w,h,color,border=None,alpha=1):
        polygon=[project(p) for p in [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]]
        if color:
            if alpha<1:
                extent=pg.Rect(min(p[0] for p in polygon),min(p[1] for p in polygon),max(p[0] for p in polygon)-min(p[0] for p in polygon)+2,max(p[1] for p in polygon)-min(p[1] for p in polygon)+2).clip(area)
                if extent.w and extent.h:
                    layer=pg.Surface(extent.size,pg.SRCALPHA);paint=pg.Color(color);paint.a=round(255*alpha)
                    pg.draw.polygon(layer,paint,[(px-extent.x,py-extent.y) for px,py in polygon]);surface.blit(layer,extent)
            else:pg.draw.polygon(surface,color,polygon)
        if border:pg.draw.polygon(surface,border,polygon,1)
    x0,y0=camera.x,camera.y;x1=x0+camera.visible_width;y1=y0+camera.visible_height
    if background:
        for x in range(math.floor(x0/step)*step,math.ceil(x1),step):line([(x,y0),(x,y1)],'#253b39')
        for y in range(math.floor(y0/step)*step,math.ceil(y1),step):line([(x0,y),(x1,y)],'#253b39')
    level=getattr(editor,"display_level",editor.project.level)
    if not level:return
    from editor.entity_catalog import CATALOG
    for record in sorted(level['objects'],key=object_layer):
        if record['id'] in exclude or only is not None and record['id'] not in only:continue
        from editor.visibility import visible
        if not visible(record,editor.preview_timeline,level):continue
        x,y,w,h=bounds(record);kind=record['type']
        if kind!='wire' and (x+w<x0-20 or x>x1+20):continue
        if record.get('entity_class')=='Elevator':
            from editor.elevator_route import draw as draw_elevator_route
            draw_elevator_route(editor,record)
        vertices=points(record)
        transform=None
        if record.get('entity_class') not in ('Effector','CameraTrigger','BossTrigger') and not vertices and draw_artwork(editor,area,record):continue
        x,y,w,h=base_bounds(record)
        if kind not in ('wire','piston') and not vertices:transform=(x,y,w,h,record.get('scale_x',1),record.get('scale_y',1),math.radians(record.get('rotation',0)))
        if vertices and __import__('editor.polygon_tools',fromlist=['closed']).closed(record):
            color='#59452e' if kind=='tunnel' or record.get('material')=='dirt' else '#4a7b90' if record.get('slippery') else '#bdcbd0' if past else '#667778'
            pg.draw.polygon(surface,color,[editor.world_screen(*p) for p in vertices]);line(vertices+[vertices[0]],'#a5b7ae',2)
        elif vertices:
            bottom=record.get('bottom',-record.get('settings',{}).get('depth',100))
            polygon=[[vertices[0][0],bottom],*vertices,[vertices[-1][0],bottom]]
            pg.draw.polygon(surface,'#59452e',[editor.world_screen(*p) for p in polygon]);line(vertices,'#91af69',2)
        elif kind=='wire':line(record.get('route',[]),'#8fc5b2',2)
        elif kind=='block':
            rect(x,y,w,h,'#4a7b90' if record.get('slippery') else '#bdcbd0' if past else '#667778','#c1edf3' if record.get('slippery') else '#a5b7ae')
            if record.get('slippery'):
                for offset in range(2,math.ceil(w),6):
                    span=min(2,w-offset,h)
                    if span>0:line([(x+offset,y+h-span),(x+offset+span,y+h)],'#93d1e0',2)
            for edge in range(math.ceil(x/12)*12,math.ceil(x+w),12):line([(edge,y),(edge,y+h)],'#8298a3' if past else '#34494b')
        elif kind=='plate':
            rect(x,y,9,1,'#485961','#9aada6');rect(x+.7,y+1,7.6,.55,'#d69d71')
        elif kind=='door':
            rect(x-.4,y,5.8,7.8,'#252f35','#abbcc0');rect(x+.3,y+.3,4.4,6.6,'#607c87','#859ca6')
            rect(x+1,y+4,2.8,1,'#243b43');rect(x+3.7,y+2,.4,1,'#e4c87d')
        elif kind=='box':
            rect(x,y,5,5,'#287f4a' if record.get('timebox') else '#a5753e','#82fca3' if record.get('timebox') else '#e3bf7f')
            line([(x,y),(x+5,y+5)],'#d6c78f');line([(x,y+5),(x+5,y)],'#d6c78f')
        elif kind=='color_block':rect(x,y,w,h,record.get('color',[161,126,87]),alpha=record.get('opacity',1))
        elif kind=='collision':rect(x,y,w,h,'#ef8fb6','#ef8fb6',alpha=.13)
        elif kind=='piston':
            line([(x+7,record.get('floor',y+2)),(x+w/2,y+h/2)],'#647f88',max(2,round(area.w/camera.visible_width*1.1)))
            rect(x,y,w,h,'#bd956f','#d4d8b9')
        elif kind=='tunnel':rect(x,y,w,h,'#5b4532','#a48762')
        elif kind=='decoration' and record.get('kind')=='plant':
            for i in range(4):line([(x+i,y),(x+i+math.sin(i)*.5,y+3+i)],'#75a65e',2)
        elif kind=='decoration' and record.get('kind') in ('writing','blood','sign','broken_sign'):
            editor.label(record.get('text','UNLIM8TED'),editor.world_screen(x,y+5),'#a34a48' if record.get('kind')=='blood' else '#8cb2ad',small=True)
        else:
            color=CATALOG.get(kind,{}).get('color','#9aaebb')
            rect(x,y,w,h,tuple(int(pg.Color(color)[i])//3 for i in range(3)),color)
            editor.label(record.get('entity_class',record.get('kind',kind)),editor.world_screen(x,y+h+1),'#b9c9c5',small=True)
    transform=None
    if not background:return
    for label,edge in [('Left',level['left']),('Right',level['right'])]:
        line([(edge,y0),(edge,y1)],'#dcae65',2)
        sx,sy=editor.world_screen(edge,y0+camera.visible_height/2)
        pg.draw.rect(surface,'#f0c77b',(sx-5,sy-12,10,24))
        editor.label(f'{label} bound: {edge:g} (drag)',(sx+8,area.y+22),'#f0c77b',small=True)


def draw_artwork(editor,area,record):
    """Reuse authored Draw graphs on the same world pixel grid as gameplay."""
    if record['type'] not in ('actor','rat','python_art') and not any(record.get(k) for k in ('artwork','artwork_past','artwork_present')):return False
    scene=editor.game.dungeon
    entity=getattr(getattr(scene,'puzzles',None),'level_objects',{}).get(record['id'])
    if entity is None:entity=next((e for e in editor.game.entities if getattr(e,'editor_id',None)==record['id']),None)
    if entity is None:return False
    if getattr(entity,'screen_space',False):return False
    from engine.render import draw_entity
    dx=dy=0
    drag=editor.spatial.drag
    if drag and drag[0]=='objects':
        original=drag[1].get(record['id'])
        if original:dx=record.get('x',0)-original.get('x',0);dy=record.get('y',0)-original.get('y',0)
    # Author artwork once on its world grid. Camera changes only crop/scale that
    # transparent image; they never redraw the background or rerun the graph.
    from collections import OrderedDict
    if getattr(editor,'_artwork_game',None) is not editor.game:
        editor._artwork_game=editor.game;editor._artwork_images=OrderedDict()
    width=max(entity.width,getattr(entity,'art_width',entity.width))
    height=max(entity.height,getattr(entity,'art_height',entity.height))
    radius=math.hypot(width,height)/2+8
    left=math.floor(entity.x+entity.width/2-radius)
    bottom=math.floor(entity.y+entity.height/2-radius)
    right=math.ceil(entity.x+entity.width/2+radius)
    top=math.ceil(entity.y+entity.height/2+radius)
    camera=editor.game.camera
    # Huge custom art remains bounded to the visible region.
    if (right-left)*(top-bottom)>262144:
        left=max(left,math.floor(camera.x-dx));bottom=max(bottom,math.floor(camera.y-dy))
        right=min(right,math.ceil(camera.x+camera.visible_width-dx))
        top=min(top,math.ceil(camera.y+camera.visible_height-dy))
    if right<=left or top<=bottom:return True
    key=(id(entity),editor.preview_timeline if hasattr(editor,'preview_timeline') else getattr(scene,'timeline','moss'),left,bottom,right,top)
    cache=editor._artwork_images
    image=cache.get(key)
    if image is None:
        from engine.render.canvas_layers import AlphaCanvas
        canvas=AlphaCanvas(right-left,top-bottom,left,bottom)
        draw_entity(editor.game,entity,canvas)
        image=editor.pg.image.fromstring(canvas.rgba_bytes(),(canvas.width,canvas.height),'RGBA')
        cache[key]=image
        if len(cache)>128:cache.popitem(last=False)
    else:cache.move_to_end(key)
    crop_left=max(0,math.floor(camera.x-left-dx))
    crop_right=min(image.get_width(),math.ceil(camera.x+camera.visible_width-left-dx))
    crop_top=max(0,math.floor(top+dy-camera.y-camera.visible_height))
    crop_bottom=min(image.get_height(),math.ceil(top+dy-camera.y))
    if crop_right<=crop_left or crop_bottom<=crop_top:return True
    cropped=image.subsurface((crop_left,crop_top,crop_right-crop_left,crop_bottom-crop_top))
    start=editor.world_screen(left+crop_left+dx,top-crop_top+dy)
    end=editor.world_screen(left+crop_right+dx,top-crop_bottom+dy)
    target=(max(1,round(end[0]-start[0])),max(1,round(end[1]-start[1])))
    editor.screen.blit(editor.pg.transform.scale(cropped,target),start)
    return True
