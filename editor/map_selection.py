"""Marquee selection and grouped level movement in the campaign world map."""

def move(spatial,pos):
    from editor.world_tools import translate
    editor=spatial.editor;mode,originals,start,started=spatial.drag
    x,y=spatial.map_point(pos);dx,dy=round(x-start[0]),round(y-start[1])
    if not started:
        if dx==0 and dy==0:return
        for project,original in originals:project.checkpoint_level()
        spatial.drag=(mode,originals,start,True)
    previous=getattr(spatial,'_group_delta',(0,0))
    step_x,step_y=dx-previous[0],dy-previous[1]
    if not step_x and not step_y:return
    for project,original in originals:
        data=project.level
        data['left']+=step_x;data['right']+=step_x;data['floor']+=step_y
        data['checkpoint']=[data['checkpoint'][0]+step_x,data['checkpoint'][1]+step_y]
        if data.get('bounds_polygon'):data['bounds_polygon']=[[x+step_x,y+step_y] for x,y in data['bounds_polygon']]
        if 'origin_x' in data:data['origin_x']+=step_x;data['origin_y']+=step_y
        for record in data['objects']:translate(record,step_x,step_y)
    spatial._group_delta=(dx,dy)


def begin(spatial,start):
    from editor.project import Project
    editor=spatial.editor;originals=[]
    levels={path.resolve():data for path,data in spatial.sections()}
    spatial._group_delta=(0,0)
    for path in sorted(spatial.map_selection):
        project=editor.projects.get(path)
        if project is None:project=Project.from_geometry(path,levels[path],getattr(spatial,'_section_revisions',{}).get(path));editor.projects[path]=project
        originals.append((project,None))
    spatial.drag=('sections',originals,start,False)

def finish(spatial):
    if spatial.drag[0]!='sections' or not spatial.drag[3]:return
    originals=spatial.drag[1]
    spatial._map_group_history={'projects':[p for p,_ in originals],'versions':[p.edit_version for p,_ in originals],'undone':False}

def history(spatial,redo=False):
    item=getattr(spatial,'_map_group_history',None)
    if not spatial.map or not item or item['undone']!=redo:return False
    if any(p.edit_version!=v for p,v in zip(item['projects'],item['versions'])):return False
    for project in item['projects']:project.redo() if redo else project.undo()
    item['undone']=not redo;item['versions']=[p.edit_version for p in item['projects']]
    spatial.editor._preview_dirty=True
    return True
