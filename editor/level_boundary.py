"""Closed polygon boundaries for authored level regions."""
import math
from engine.level_regions import polygon
from editor.world_tools import segment_distance


def begin(editor):
    editor.activate_world();editor.spatial.map=False;editor.object_id=None;editor.selected=None;editor.selection=set()
    editor.spatial.mode='level_boundary'
    editor.status='Level boundary: drag vertices; double-click edges to add; right-click vertices to remove. Esc finishes.'


def down(spatial,event,wx,wy):
    editor=spatial.editor
    if spatial.mode!='level_boundary' or event.button!=1:return False
    points=polygon(editor.project.level)
    index=next((i for i,p in enumerate(points) if math.dist(editor.world_screen(*p),event.pos)<9),None)
    if index is not None:
        editor.project.checkpoint_level();editor.project.level['auto_bounds']=False;editor.project.level['bounds_polygon']=[list(p) for p in points]
        spatial.drag=('level_boundary',index);return True
    if getattr(event,'clicks',1)>1:
        index=min(range(len(points)),key=lambda i:segment_distance(event.pos,editor.world_screen(*points[i]),editor.world_screen(*points[(i+1)%len(points)])))
        if segment_distance(event.pos,editor.world_screen(*points[index]),editor.world_screen(*points[(index+1)%len(points)]))<12:
            editor.project.checkpoint_level();editor.project.level['auto_bounds']=False;points.insert(index+1,(round(wx*2)/2,round(wy*2)/2))
            editor.project.level['bounds_polygon']=[list(p) for p in points];editor.rebuild()
    return True


def move(spatial,pos):
    editor=spatial.editor;x,y=editor.pick_world(pos)
    editor.project.level['bounds_polygon'][spatial.drag[1]]=[round(x*2)/2,round(y*2)/2]


def process(spatial,event):
    editor=spatial.editor;pg=editor.pg
    if spatial.mode!='level_boundary':return False
    if event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE:spatial.mode='select';return True
    if event.type==pg.MOUSEBUTTONDOWN and event.button==3 and editor.regions()[0].collidepoint(event.pos):
        points=polygon(editor.project.level)
        index=next((i for i,p in enumerate(points) if math.dist(editor.world_screen(*p),event.pos)<9),None)
        if index is not None and len(points)>3:
            editor.project.checkpoint_level();editor.project.level['auto_bounds']=False;points.pop(index);editor.project.level['bounds_polygon']=[list(p) for p in points];editor.rebuild()
        return True
    return False


def draw(editor):
    if editor.playing or not editor.display_level or editor.spatial.map:return
    if editor.object_id is not None and editor.spatial.mode!='level_boundary':return
    points=polygon(editor.display_level);pg=editor.pg
    pg.draw.lines(editor.screen,'#80b9d4',True,[editor.world_screen(*p) for p in points],2)
    if editor.spatial.mode=='level_boundary':
        for p in points:
            x,y=editor.world_screen(*p);pg.draw.rect(editor.screen,'#cde6a4',(x-4,y-4,8,8))


def regenerate(editor):
    editor.activate_world();editor.project.checkpoint_level()
    from engine.level_regions import refresh_outline
    editor.project.level['auto_bounds']=True;refresh_outline(editor.project.level)
    editor.rebuild();editor.status='Automatic outer level outline enabled'
