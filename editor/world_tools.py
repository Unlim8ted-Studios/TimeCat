"""Native spatial editing: terrain vertices, circuits, transforms and section map."""
import copy
import math
import uuid
import time
from engine.content.files import read,read_with_revision
from engine.content.levels import level_files,placement_graph


def base_bounds(record):
    kind=record['type'];vertices=points(record)
    if vertices:
        from editor.polygon_tools import closed
        if closed(record):return min(x for x,y in vertices),min(y for x,y in vertices),max(x for x,y in vertices)-min(x for x,y in vertices),max(y for x,y in vertices)-min(y for x,y in vertices)
        bottom=record.get('bottom',-record.get('settings',{}).get('depth',100))
        return min(x for x,y in vertices),bottom,max(x for x,y in vertices)-min(x for x,y in vertices),max(y for x,y in vertices)-bottom
    if kind=='wire' and record.get('route'):
        xs,ys=zip(*record['route']);return min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)
    if kind=='piston':
        angle=math.radians(record.get('rotation',0)+(90 if record.get('axis')=='horizontal' else 0));w=abs(14*math.cos(angle))+abs(4*math.sin(angle));h=abs(14*math.sin(angle))+abs(4*math.cos(angle))
        direction=angle-math.pi/2
        travel=record.get('travel',16 if record.get('axis')=='horizontal' else 15) if record.get('starts_extended') else 0
        return record['x']+7-w/2+math.cos(direction)*travel,record.get('floor',record['y']+2)-h/2+math.sin(direction)*travel,w,h
    defaults={'plate':(9,2),'door':(5,7),'box':(5,5),'swing':(14,5),'rat':(13,17),'fixture':(20,5),'decoration':(20,17),'particles':(5,5),'actor':(12,12)}
    if kind=='decoration' and record.get('kind') in ('plant','fern','grass'):
        defaults['decoration']=(5,5)
    if kind=='actor':
        sizes={'Grass':(5,5),'HouseProp':(2.4,2.8),'Fan':(10,6)}
        if record.get('entity_class') in sizes:defaults['actor']=sizes[record['entity_class']]
    w,h=defaults.get(kind,(8,8));settings=record.get('settings',{})
    return record.get('x',0),record.get('y',0),record.get('width',settings.get('width',w)),record.get('height',settings.get('height',h))


def bounds(record):
    x,y,w,h=base_bounds(record);sx=record.get('scale_x',1);sy=record.get('scale_y',1)
    if record['type']=='piston':x-=w*(sx-1)/2;y-=h*(sy-1)/2
    return x,y,w*sx,h*sy


def object_layer(record):
    defaults={'block':2,'color_block':1,'box':5,'plate':7,'door':2,'rat':6,'decoration':3,'wire':4}
    actors={'WarmHouse':-3,'HouseFurniture':2,'HouseProp':5,'WoodFloor':2,'HangingLamp':3,'Grass':4,'Terrain':0,'Water':4,'Waterfall':4,'Stream':4}
    return record.get('layer',record.get('settings',{}).get('layer',actors.get(record.get('entity_class'),defaults.get(record['type'],3))))


def resize_object(record,width,height):
    x,y,w,h=base_bounds(record)
    from editor.polygon_tools import vertices
    polygon=vertices(record)
    if polygon:
        field='dirt_polygon' if record['type']=='tunnel' else 'polygon_points'
        record[field]=[[x+(px-x)*width/max(.001,w),y+(py-y)*height/max(.001,h)] for px,py in polygon]
        sync_terrain(record);return
    if record['type'] in ('block','color_block','collision','tunnel','collapse','particles'):
        record.update(width=width,height=height);record.pop('scale_x',None);record.pop('scale_y',None)
    elif record.get('entity_class') in ('Effector','CameraTrigger','Water','Waterfall','Stream','DynamicRain','VineSurface'):
        record.setdefault('settings',{}).update(width=width,height=height)
        record.pop('scale_x',None);record.pop('scale_y',None)
    else:record.update(scale_x=width/(w or 1),scale_y=height/(h or 1))


def resize_handles(record):
    x,y,w,h=bounds(record)
    return [('left bottom',x,y),('right bottom',x+w,y),('left top',x,y+h),('right top',x+w,y+h),('left',x,y+h/2),('right',x+w,y+h/2),('bottom',x+w/2,y),('top',x+w/2,y+h)]


def segment_distance(point,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1];length=dx*dx+dy*dy
    t=max(0,min(1,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/length)) if length else 0
    return math.dist(point,(a[0]+t*dx,a[1]+t*dy))


def points(record):
    from editor.polygon_tools import vertices
    polygon=vertices(record)
    if polygon:return polygon
    if record["type"]=="terrain":return record["points"]
    if record["type"]=="actor" and record.get("entity_class")=="Terrain":return record.setdefault("settings",{}).get("points")
    return None


def sync_terrain(record):
    vertices=points(record)
    if not vertices:return
    from editor.polygon_tools import closed
    if closed(record):
        if record['type']=='block':
            x=min(p[0] for p in vertices);y=min(p[1] for p in vertices)
            record.update(x=x,y=y,width=max(p[0] for p in vertices)-x,height=max(p[1] for p in vertices)-y)
        return
    bottom=record.get("bottom",-record.get("settings",{}).get("depth",100))
    record.update(x=min(point[0] for point in vertices),y=bottom,width=max(point[0] for point in vertices)-min(point[0] for point in vertices),height=max(point[1] for point in vertices)-bottom)


def translate(record,dx,dy):
    record["x"]+=dx;record["y"]+=dy
    for key,value in (("floor",dy),("trigger_x",dx)):
        if key in record:record[key]+=value
    for key in ("route","points","polygon_points","dirt_polygon"):
        if key in record:record[key]=[[x+dx,y+dy] for x,y in record[key]]
    if record.get('entity_class')=='Elevator':
        settings=record.get('settings',{})
        for key,delta in [('end_x',dx),('end_y',dy)]:
            if settings.get(key) is not None:settings[key]+=delta
    if record.get('entity_class')=='CameraTrigger':
        settings=record.get('settings',{})
        for key,delta in [('target_x',dx),('target_y',dy)]:
            if settings.get(key) is not None:settings[key]+=delta
    if record.get("checkpoint"):record["checkpoint"]=[record["checkpoint"][0]+dx,record["checkpoint"][1]+dy]
    if record.get("trapped_region"):
        a,b,floor=record["trapped_region"];record["trapped_region"]=[a+dx,b+dx,floor+dy]
    if "bottom" in record:record["bottom"]+=dy
    if record.get("settings",{}).get("points"):
        record["settings"]["points"]=[[x+dx,y+dy] for x,y in record["settings"]["points"]]
        record["settings"]["depth"]=record["settings"].get("depth",100)-dy


class SpatialTools:
    def __init__(self,editor):
        self.editor=editor;self.mode="select";self.drag=None;self.wire_start=None
        self.map=False;self.map_zoom=.1;self.map_origin=[0,0];self.map_sections=[];self.map_selection=set();self._section_revisions={}

    def snap(self,value):
        step=max(.05,self.editor.snap)
        return round(round(value/step)*step,6)

    @staticmethod
    def snap_route(value):
        return round(value*2)/2

    def route_record(self,record):
        """Resolve live geometry after save/undo replaces the level snapshot."""
        return next((item for item in self.editor.project.level['objects']
                     if item['id']==record['id']),record)

    def select(self,record,extend=False):
        editor=self.editor;identifier=record['id'] if record else None
        if extend and identifier:
            if identifier in editor.selection:editor.selection.remove(identifier)
            else:editor.selection.add(identifier)
        else:editor.selection={identifier} if identifier else set()
        editor.object_id=identifier if identifier in editor.selection else next(iter(editor.selection),None)
        graph=editor.graph() if editor.nodes_visible else editor.project.data.get('graph',{})
        editor.selected=next((node for node in graph.get('nodes',[]) if node['id']==editor.object_id and node['op']=='entity.instance'),None)
        editor.focus='world'
        if record and record.get('type')=='wire':editor.status='Route: drag points; double-click a segment to add; right-click an interior point to remove.'
        if editor.ui:editor.ui.inspector_stamp=None

    def sync_routes(self, originals):
        """Move only endpoints attached to edited objects, retaining hand routing."""
        level=self.editor.project.level
        for wire in level['objects']:
            if wire['type']!='wire' or not wire.get('route') or wire['id'] in originals:continue
            for field,index in [('source',0),('target',-1)]:
                entity=next((r for r in level['objects'] if r['type']!='wire' and wire.get(field) in (r.get('name',r['id']),r['id'])),None)
                if entity and entity['id'] in originals:
                    old=originals[entity['id']]
                    x,y,w,h=bounds(entity);ox,oy,ow,oh=bounds(old)
                    # Each mouse move is measured from the drag's original
                    # snapshot, rather than accumulating its total delta again.
                    baseline=next((r for r in getattr(self,'_route_drag_baseline',[]) if r['id']==wire['id']),None)
                    if baseline is None:continue
                    px,py=baseline['route'][index]
                    wire['route'][index]=[px+x+w/2-ox-ow/2,py+y-oy]

    def pointer_down(self,event,wx,wy):
        editor=self.editor;pg=editor.pg;level=editor.project.level
        if event.button!=1:return False
        from editor.visibility import visible
        pane,timeline=editor.pane_at(event.pos)
        record=editor.selected_object()
        if record and not visible(record,timeline,level):record=None
        if record and record.get('entity_class')=='Elevator':
            from editor.elevator_route import hit
            endpoint=hit(editor,record,event.pos)
            if endpoint is not None:
                editor.project.checkpoint_level();self.drag=('elevator_endpoint',record,endpoint)
                return True
        if record and record.get('entity_class')=='CameraTrigger' and not pg.key.get_mods()&pg.KMOD_ALT:
            from editor.camera_boxes import target_bounds,handles
            rect=target_bounds(record)
            side=next((side for side,x,y in handles(rect) if math.dist(editor.world_screen(x,y),event.pos)<8),None)
            x,y,w,h=rect;tx,ty,tw,th=bounds(record)
            if math.dist(editor.world_screen(x+w/2,y+h/2),event.pos)<10:side='move'
            if side is None and x<=wx<=x+w and y<=wy<=y+h and not (tx<=wx<=tx+tw and ty<=wy<=ty+th):side='move'
            if side:
                editor.project.checkpoint_level();self.drag=('camera_target',record,rect,(wx,wy),side)
                return True
        if record and record['type']=='wire':
            for index,p in enumerate(record.get('route',[])):
                if math.dist(editor.world_screen(*p),event.pos)<8:
                    editor.project.checkpoint_level();self.drag=('wire_point',self.route_record(record),index);return True
        if record and record['type']!='wire' and not points(record) and len(editor.selection)<=1 and not pg.key.get_mods()&pg.KMOD_ALT:
            for side,x,y in resize_handles(record):
                if math.dist(editor.world_screen(x,y),event.pos)<7:
                    editor.project.checkpoint();self.drag=('resize',record,copy.deepcopy(record),side,bounds(record));return True
        for side in ('left','right'):
            if abs(editor.world_screen(level[side],wy)[0]-event.pos[0])<7:
                editor.project.checkpoint();self.drag=('bounds',side);return True
        def hits(record):
            from editor.visibility import visible
            if not visible(record,timeline,level):return False
            if record['type']=='wire':return any(segment_distance(event.pos,editor.world_screen(*a),editor.world_screen(*b))<7 for a,b in zip(record.get('route',[]),record.get('route',[])[1:]))
            from editor.polygon_tools import vertices
            polygon=vertices(record)
            if polygon:
                from engine.polygon_solids import contains
                return contains(polygon,wx,wy)
            x,y,w,h=bounds(record);cx=x+w/2;cy=y+h/2;angle=-math.radians(record.get('rotation',0))
            dx,dy=wx-cx,wy-cy;px=cx+dx*math.cos(angle)-dy*math.sin(angle);py=cy+dx*math.sin(angle)+dy*math.cos(angle)
            return x<=px<=x+w and y<=py<=y+h
        candidates=sorted(enumerate(level['objects']),key=lambda pair:(object_layer(pair[1]),pair[0]),reverse=True)
        overlapping=[r for index,r in candidates if hits(r)]
        hit=overlapping[0] if overlapping else None
        if pg.key.get_mods()&pg.KMOD_ALT and overlapping:
            selected=next((i for i,r in enumerate(overlapping) if r['id']==editor.object_id),-1)
            hit=overlapping[(selected+1)%len(overlapping)]
        elif record and record.get('entity_class')=='CameraTrigger' and hits(record):
            # Selecting a covered trigger from the object list must make it
            # draggable instead of immediately selecting its topmost neighbor.
            hit=record
        shift=bool(pg.key.get_mods()&pg.KMOD_SHIFT)
        if hit:
            # Background geometry fills much of the viewport. A click can select
            # it, but dragging its unselected surface should start a marquee.
            background=hit['type'] in ('block','terrain','color_block','collision','tunnel') or hit.get('entity_class') in ('Terrain','WarmHouse')
            if background and hit['id'] not in editor.selection and getattr(event,'clicks',1)<2:
                self.drag=('pending_selection',hit,(wx,wy),event.pos,set(editor.selection),timeline,shift)
                return True
            if hit['id'] not in editor.selection or shift:self.select(hit,shift)
            else:editor.object_id=hit['id']
            if getattr(event,'clicks',1)>1:
                if hit['type']=='wire':
                    route=hit.get('route',[])
                    if len(route)>1:
                        index=min(range(len(route)-1),key=lambda i:segment_distance((wx,wy),route[i],route[i+1]))
                        editor.project.checkpoint_level()
                        route=self.route_record(hit)['route']
                        route.insert(index+1,[self.snap_route(wx),self.snap_route(wy)])
                        editor.rebuild()
                else:editor.open_definition(hit)
                return True
            originals={r['id']:copy.deepcopy(r) for r in level['objects'] if r['id'] in editor.selection}
            self.drag=('objects',originals,(wx,wy),False);return True
        if not shift:self.select(None)
        self.drag=('marquee',(wx,wy),(wx,wy),set(editor.selection),timeline);return True

    def selection_point(self,pos,timeline):
        editor=self.editor
        if hasattr(editor,'world_panes'):
            pane=next((area for area,era in editor.world_panes() if era==timeline),editor.regions()[0])
            camera=editor.game.camera
            return camera.x+(pos[0]-pane.x)/pane.w*camera.visible_width,camera.y+(pane.bottom-pos[1])/pane.h*camera.visible_height
        return editor.pick_world(pos)

    def sections(self,force=False):
        """Cache on-disk records; always overlay live projects, including undo."""
        editor=self.editor;root=editor.project.root/'content/levels';now=time.monotonic()
        if force or getattr(self,'_section_root',None)!=root or now>=getattr(self,'_section_check',0) and not self.drag:
            self._section_root=root;self._section_check=now+1
            cached=getattr(self,'_section_cache',{});updated={}
            for path in level_files(root):
                stamp=(path.stat().st_mtime_ns,path.stat().st_size)
                previous=cached.get(path)
                canonical=path.resolve();project=editor.projects.get(canonical)
                if project:
                    if previous and previous[0]!=stamp and not project.dirty and project is not editor.project:
                        from editor.project import Project
                        replacement=Project(path);editor.projects[canonical]=replacement
                        if editor.world_owner is project:editor.world_owner=replacement
                    updated[path]=(stamp,None)
                elif previous and previous[0]==stamp and previous[1] is not None:updated[path]=previous
                else:
                    document,source_revision=read_with_revision(path)
                    updated[path]=(stamp,document['level'])
                    self._section_revisions[canonical]=source_revision
            self._section_cache=updated
            self._section_keys={path:path.resolve() for path in updated}
        return [(path,editor.projects[self._section_keys[path]].level if self._section_keys[path] in editor.projects else value[1]) for path,value in self._section_cache.items()]

    @staticmethod
    def raw_section_bounds(data):
        offset=180 if data.get('scene')=='origin' else 0
        if data.get('bounds_polygon'):
            from engine.level_regions import bounds as region_bounds
            left,bottom,right,top=region_bounds(data)
            return left,bottom+offset,right-left,top-bottom
        left,right=data['left'],data['right'];bottom,top=data['floor']-12,data['floor']+36
        for record in data['objects']:
            x,y,w,h=bounds(record);left=min(left,x);right=max(right,x+w);bottom=min(bottom,y);top=max(top,y+h)
            if record['type']=='piston':bottom=min(bottom,record.get('floor',record['y']+2)-20)
        return left,bottom+offset,right-left,top-bottom

    def map_geometry(self,data):
        key=(id(data),id(data['objects']),data['left'],data['right'],data['floor'],len(data['objects']),tuple(map(tuple,data.get('bounds_polygon',[]))))
        cache=getattr(self,'_map_geometry',{})
        previous=cache.get(data['id'])
        if previous and previous[0]==key:return previous[1]
        offset=180 if data.get('scene')=='origin' else 0;records=[]
        for record in data['objects']:
            if record['type']=='wire':records.append(('wire',tuple((x,y+offset) for x,y in record.get('route',[]))))
            else:
                x,y,w,h=bounds(record);timelines=record.get('timelines',['lab','moss'])
                color='#7b9295' if record['type']=='block' else '#c5a269' if record['type']=='box' else '#92b0a0' if len(timelines)==2 else '#80bbd1' if 'lab' in timelines else '#9ca977'
                records.append(('rect',x,y+offset,w,h,color))
        result=(self.raw_section_bounds(data),records)
        cache[data['id']]=(key,result);self._map_geometry=cache
        return result

    def section_bounds(self,data):return self.map_geometry(data)[0]

    def toggle_map(self):
        self.map=not self.map
        if self.map:
            self._map_geometry={}
            self.map_sections=self.sections(force=True);area=self.editor.regions()[0]
            boxes=[self.section_bounds(data) for _,data in self.map_sections]
            left=min(b[0] for b in boxes);right=max(b[0]+b[2] for b in boxes)
            bottom=min(b[1] for b in boxes);top=max(b[1]+b[3] for b in boxes)
            self.map_zoom=min((area.w-45)/(right-left),(area.h-45)/(top-bottom));self.map_origin=[(left+right)/2-area.w/(2*self.map_zoom),(bottom+top)/2-area.h/(2*self.map_zoom)]
        self.editor.status="World map" if self.map else "Section view"

    def map_point(self,pos):
        area=self.editor.regions()[0]
        return self.map_origin[0]+(pos[0]-area.x)/self.map_zoom,self.map_origin[1]+(area.bottom-pos[1])/self.map_zoom

    def map_screen(self,x,y):
        area=self.editor.regions()[0]
        return area.x+(x-self.map_origin[0])*self.map_zoom,area.bottom-(y-self.map_origin[1])*self.map_zoom

    def connect(self,source,target):
        editor=self.editor;editor.project.checkpoint()
        target.setdefault("inputs",[target["source"]] if target.get("source") else [])
        if source["name"] not in target["inputs"]:target["inputs"].append(source["name"])
        if target["type"] in ("piston","particles"):target["source"]=source["name"]
        existing=next((item for item in editor.project.level["objects"] if item["type"]=="wire" and item.get("source")==source["name"] and item.get("target")==target["id"]),None)
        if existing is None:
            sx,sy,sw,_=bounds(source);tx,ty,tw,_=bounds(target)
            editor.project.level["objects"].append({"id":"wire_"+uuid.uuid4().hex[:10],"type":"wire","x":sx,"y":sy-3,"source":source["name"],"target":target["id"],"timelines":list(set(source.get("timelines",["lab","moss"]))&set(target.get("timelines",["lab","moss"]))),"route":[[sx+sw/2,sy],[sx+sw/2,sy-3],[tx+tw/2,sy-3],[tx+tw/2,ty]]})
        editor.project.data["graph"]=placement_graph(editor.project.level,editor.project.graph());editor.rebuild()

    def delete(self):
        editor=self.editor
        if not editor.project.level:return
        identifiers=editor.selection or {editor.object_id}
        editor.project.checkpoint()
        removed_names={r.get('name') for r in editor.project.level['objects'] if r['id'] in identifiers}
        editor.project.level['objects']=[r for r in editor.project.level['objects'] if r['id'] not in identifiers and not (r['type']=='wire' and (r.get('target') in identifiers or r.get('source') in removed_names))]
        for record in editor.project.level['objects']:
            if 'inputs' in record:record['inputs']=[name for name in record['inputs'] if name not in removed_names]
            if record.get('source') in removed_names:record['source']=None
        editor.project.data['graph']=placement_graph(editor.project.level,editor.project.graph())
        self.select(None);editor.rebuild()

    def paste(self,records=None):
        editor=self.editor
        records=records if records is not None else getattr(editor,'clipboard',[])
        if not records or not editor.project.level:return
        identifiers={r['id']:r['type']+'_'+uuid.uuid4().hex[:10] for r in records}
        names={r['name']:identifiers[r['id']] for r in records if r['type']=='plate'}
        editor.project.checkpoint();added=[]
        for original in records:
            record=copy.deepcopy(original);record['id']=identifiers[original['id']]
            if record['type']=='plate':record['name']=names[record['name']]
            if 'inputs' in record:record['inputs']=[names.get(name,name) for name in record['inputs']]
            if record.get('source'):record['source']=names.get(record['source'],record['source'])
            if record.get('target'):record['target']=identifiers.get(record['target'],record['target'])
            translate(record,5,0);editor.project.level['objects'].append(record);added.append(record)
        editor.project.data['graph']=placement_graph(editor.project.level,editor.project.graph())
        editor.selection={r['id'] for r in added};editor.object_id=added[0]['id'];editor.selected=None;editor.rebuild()

    def duplicate(self):
        editor=self.editor
        if editor.project.level:self.paste([r for r in editor.project.level['objects'] if r['id'] in (editor.selection or {editor.object_id})])

    def place(self,entry,pos):
        editor=self.editor
        if not editor.project.level:return
        from editor.object_factory import make_object
        x,y=map(self.snap,editor.pick_world(pos))
        if entry['kind']=='wire':self.mode='wire';return
        if entry['kind']=='spawn':editor.project.checkpoint();editor.project.level['checkpoint']=[x,y];return
        record=make_object(entry,x,y,editor.preview_timeline,editor.project.level)
        editor.project.add_object(record);self.select(record)
        editor.camera=(editor.game.camera.x,editor.game.camera.y,editor.game.camera.zoom);editor.rebuild()

    def rotate(self,degrees):
        record=self.editor.selected_object()
        if record:
            self.editor.project.checkpoint()
            from editor.polygon_tools import change
            value=(record.get('rotation',0)+degrees)%360
            if not change(record,'rotation',value):record['rotation']=value
            self.editor.rebuild()

    def settings(self):
        editor=self.editor;editor.activate_world()
        if not editor.project.level:return
        if editor.ui:editor.ui.level_settings()

    def process(self,event):
        editor=self.editor;pg=editor.pg;area=editor.regions()[0]
        if editor.playing:return False
        from editor.click_order import process as order_process
        from editor.level_boundary import process as boundary_process
        if order_process(self,event) or boundary_process(self,event):return True
        if event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.place_entry=None;self.mode='select'
            if event.key==pg.K_c and event.mod&pg.KMOD_CTRL and getattr(editor,'focus','world')=='world' and editor.project.level:
                editor.clipboard=copy.deepcopy([r for r in editor.project.level['objects'] if r['id'] in (editor.selection or {editor.object_id})]);return True
            if event.key==pg.K_v and event.mod&pg.KMOD_CTRL and getattr(editor,'focus','world')=='world':self.paste();return True
            if event.key==pg.K_d and event.mod&pg.KMOD_CTRL and getattr(editor,'focus','world')=='world':self.duplicate();return True
            if event.key==pg.K_LEFTBRACKET:self.rotate(-90);return True
            if event.key==pg.K_RIGHTBRACKET:self.rotate(90);return True
        if event.type==pg.MOUSEWHEEL and self.map and area.collidepoint(pg.mouse.get_pos()):
            before=self.map_point(pg.mouse.get_pos());self.map_zoom=max(.005,min(12,self.map_zoom*1.12**event.y));after=self.map_point(pg.mouse.get_pos())
            self.map_origin[0]+=before[0]-after[0];self.map_origin[1]+=before[1]-after[1];return True
        if event.type==pg.MOUSEBUTTONDOWN and area.collidepoint(event.pos):
            editor.activate_world()
            if event.button==3 and not self.map:
                record=editor.selected_object()
                from editor.polygon_tools import vertices
                polygon=vertices(record) if record else None
                if polygon and len(polygon)>3:
                    index=next((i for i,p in enumerate(polygon) if math.dist(editor.world_screen(*p),event.pos)<9),None)
                    if index is not None:
                        editor.project.checkpoint_level();polygon.pop(index);sync_terrain(record);editor.rebuild();return True
                if record and record['type']=='wire':
                    editor.pick_world(event.pos)
                    from editor.visibility import visible
                    if not visible(record,editor.preview_timeline,editor.project.level):return False
                    route=record.get('route',[])
                    index=next((i for i in range(1,len(route)-1) if math.dist(editor.world_screen(*route[i]),event.pos)<10),None)
                    if index is not None:
                        editor.project.checkpoint_level();route.pop(index);editor.rebuild();return True
            if self.map:
                x,y=self.map_point(event.pos)
                if event.button==2:self.drag=("map_pan",);return True
                if event.button==1:
                    from editor.click_order import hit as hit_level
                    hit=hit_level(self,event.pos)
                    if hit and getattr(event,'clicks',1)>1:
                        editor.open_path(hit[0],rebuild=False);self.map=False;self.drag=None
                        if editor.ui:editor.ui.build_toolbar()
                        return True
                    checkpoint=next(((path,data) for path,data in reversed(self.sections()) if self.map_zoom>=.5 and math.dist(self.map_screen(data['checkpoint'][0],data['checkpoint'][1]+(180 if data.get('scene')=='origin' else 0)),event.pos)<6),None)
                    if checkpoint:
                        editor.open_path(checkpoint[0],rebuild=False);editor.project.checkpoint_level();self.drag=('map_checkpoint',);return True
                    shift=bool(pg.key.get_mods()&pg.KMOD_SHIFT)
                    if hit:
                        key=hit[0].resolve()
                        if shift:
                            if key in self.map_selection:self.map_selection.remove(key);return True
                            self.map_selection.add(key)
                        elif key not in self.map_selection:self.map_selection={key}
                        if len(self.map_selection)>1:
                            from editor.map_selection import begin
                            begin(self,(x,y))
                            editor.open_path(hit[0],rebuild=False)
                        else:
                            editor.open_path(hit[0],rebuild=False)
                            self.drag=("section",copy.deepcopy(editor.project.level),(x,y),False)
                        return True
                    original=set(self.map_selection) if shift else set()
                    self.map_selection=set(original)
                    self.drag=('map_marquee',(x,y),(x,y),original)
                return True
            if event.button==1 and pg.key.get_pressed()[pg.K_SPACE]:
                editor.drag=('pan_world',event.pos);return True
            if event.button==1 and editor.project.level:
                wx,wy=editor.pick_world(event.pos);editor.last_world_click=(wx,wy)
                if self.mode=='place' and getattr(self,'place_entry',None):self.place(self.place_entry,event.pos);return True
                from editor.level_boundary import down
                if down(self,event,wx,wy):return True
                checkpoint=editor.project.level['checkpoint']
                if math.dist(editor.world_screen(*checkpoint),event.pos)<12:
                    editor.project.checkpoint();self.drag=('checkpoint',);editor.object_id=None;editor.selected=None;return True
                if self.mode=="wire":
                    hit=next((record for record in reversed(editor.project.level["objects"]) if (record["type"] in ("plate","door","piston","particles") or record.get('entity_class') in ('Fan','Effector')) and editor.preview_timeline in record.get('timelines',['lab','moss']) and bounds(record)[0]-1<=wx<=bounds(record)[0]+bounds(record)[2]+1 and bounds(record)[1]-1<=wy<=bounds(record)[1]+bounds(record)[3]+1),None)
                    if hit and hit["type"]=="plate":self.wire_start=hit;editor.status="Select the destination door, piston or fan"
                    elif hit and self.wire_start:self.connect(self.wire_start,hit);self.wire_start=None
                    return True
                record=editor.selected_object();vertices=points(record) if record else None
                from editor.polygon_tools import closed
                if vertices and (self.mode=="terrain" or closed(record) or pg.key.get_mods()&pg.KMOD_ALT):
                    index=next((index for index,p in enumerate(vertices) if math.dist(editor.world_screen(*p),event.pos)<10),None)
                    if index is not None:editor.project.checkpoint();self.drag=("vertex",record,index);return True
                    if getattr(event,"clicks",1)>1:
                        index=min(range(len(vertices) if closed(record) else len(vertices)-1),key=lambda index:segment_distance(event.pos,editor.world_screen(*vertices[index]),editor.world_screen(*vertices[(index+1)%len(vertices)])))
                        if segment_distance(event.pos,editor.world_screen(*vertices[index]),editor.world_screen(*vertices[(index+1)%len(vertices)]))>12:return False
                        editor.project.checkpoint()
                        from editor.polygon_tools import snap_point
                        vertices.insert(index+1,snap_point(record,wx,wy));sync_terrain(record);editor.rebuild();return True
                if self.pointer_down(event,wx,wy):return True
        if event.type==pg.MOUSEMOTION and self.drag:
            mode=self.drag[0]
            if mode=='level_boundary':
                from editor.level_boundary import move
                move(self,event.pos);return True
            if mode=='map_marquee':
                start,_,originals=self.drag[1:];end=self.map_point(event.pos)
                self.drag=('map_marquee',start,end,originals)
                left,right=sorted((start[0],end[0]));bottom,top=sorted((start[1],end[1]))
                self.map_selection=originals|{path.resolve() for path,data in self.sections() if self.section_bounds(data)[0]<right and self.section_bounds(data)[0]+self.section_bounds(data)[2]>left and self.section_bounds(data)[1]<top and self.section_bounds(data)[1]+self.section_bounds(data)[3]>bottom}
                editor.status=f'{len(self.map_selection)} levels selected'
                return True
            if mode=='sections':
                from editor.map_selection import move
                move(self,event.pos);return True
            if mode=='pending_selection':
                hit,start,screen_start,originals,timeline,shift=self.drag[1:]
                if math.dist(screen_start,event.pos)<4:return True
                self.drag=('marquee',start,start,originals if shift else set(),timeline)
                editor.selected=None;mode='marquee'
            if mode=='elevator_endpoint':
                from editor.elevator_route import move
                move(self.drag[1],self.drag[2],tuple(map(self.snap,editor.pick_world(event.pos))))
                return True
            if mode=='camera_target':
                from editor.camera_boxes import edit
                record,rect,start,side=self.drag[1:]
                edit(self.route_record(record),rect,start,tuple(map(self.snap,editor.pick_world(event.pos))),side)
                return True
            if mode in ('objects','resize','wire_point','bounds','marquee'):
                if mode=='marquee':wx,wy=self.selection_point(event.pos,self.drag[-1])
                else:wx,wy=map(self.snap,editor.pick_world(event.pos))
                if mode=='objects':
                    originals,start,moved=self.drag[1:];dx=self.snap(wx-start[0]);dy=self.snap(wy-start[1])
                    if not moved:
                        if dx==0 and dy==0:return True
                        editor.project.checkpoint_level();self._route_drag_baseline=copy.deepcopy(editor.project.level['objects']);self.drag=('objects',originals,start,True)
                    for record in editor.project.level['objects']:
                        if record['id'] in originals:
                            original=copy.deepcopy(originals[record['id']])
                            translate(original,dx,dy)
                            record.clear();record.update(original)
                    self.sync_routes(originals)
                elif mode=='resize':
                    record,original,side,(x,y,w,h)=self.drag[1:]
                    left=min(wx,x+w-.25) if 'left' in side else x;right=max(wx,x+.25) if 'right' in side else x+w
                    bottom=min(wy,y+h-.25) if 'bottom' in side else y;top=max(wy,y+.25) if 'top' in side else y+h
                    if getattr(self,'_route_resize_token',None) is not self.drag:
                        self._route_resize_token=self.drag;self._route_drag_baseline=copy.deepcopy(editor.project.level['objects'])
                    record.clear();record.update(copy.deepcopy(original));resize_object(record,right-left,top-bottom)
                    rx,ry,_,_=bounds(record);translate(record,left-rx,bottom-ry);self.sync_routes({record['id']:original})
                    if record.get('entity_class')=='CameraTrigger':
                        from editor.camera_boxes import target_bounds
                        tx,ty,tw,th=target_bounds(original)
                        record['settings'].update(target_x=tx,target_y=ty,target_width=tw,target_height=th)
                elif mode=='wire_point':
                    # Route precision is independent of the object placement grid.
                    x,y=editor.pick_world(event.pos)
                    self.route_record(self.drag[1])['route'][self.drag[2]]=[self.snap_route(x),self.snap_route(y)]
                elif mode=='bounds':
                    side=self.drag[1];other=editor.project.level['right' if side=='left' else 'left']
                    editor.project.level[side]=min(wx,other-1) if side=='left' else max(wx,other+1)
                elif mode=='marquee':
                    start,_,originals,timeline=self.drag[1:];self.drag=('marquee',start,(wx,wy),originals,timeline)
                    left,right=sorted([start[0],wx]);bottom,top=sorted([start[1],wy])
                    from editor.visibility import visible
                    editor.selected=None
                    editor.selection=originals|{r['id'] for r in editor.project.level['objects'] if visible(r,timeline,editor.project.level) and bounds(r)[0]>=left and bounds(r)[0]+bounds(r)[2]<=right and bounds(r)[1]>=bottom and bounds(r)[1]+bounds(r)[3]<=top}
                    editor.object_id=next(iter(editor.selection),None)
                return True
            if mode=='map_checkpoint':
                x,y=self.map_point(event.pos)
                editor.project.level['checkpoint']=[self.snap(x),self.snap(y-(180 if editor.project.level.get('scene')=='origin' else 0))]
            elif mode=='checkpoint':
                editor.project.level['checkpoint']=list(map(self.snap,editor.pick_world(event.pos)))
            elif mode=="map_pan":self.map_origin[0]-=event.rel[0]/self.map_zoom;self.map_origin[1]+=event.rel[1]/self.map_zoom
            elif mode=="section":
                original,start=self.drag[1:3];x,y=self.map_point(event.pos);dx,dy=round(x-start[0]),round(y-start[1]);data=editor.project.level
                if len(self.drag)<4 or not self.drag[3]:
                    if dx==0 and dy==0:return True
                    editor.project.checkpoint_level();self.drag=('section',original,start,True)
                data.clear();data.update(copy.deepcopy(original))
                data["left"]+=dx;data["right"]+=dx;data["floor"]+=dy;data["checkpoint"]=[data["checkpoint"][0]+dx,data["checkpoint"][1]+dy]
                if "origin_x" in data:data["origin_x"]+=dx;data["origin_y"]+=dy
                if data.get('bounds_polygon'):data['bounds_polygon']=[[px+dx,py+dy] for px,py in data['bounds_polygon']]
                for record in data["objects"]:translate(record,dx,dy)
            elif mode=="vertex":
                record,index=self.drag[1:];x,y=editor.pick_world(event.pos)
                from editor.polygon_tools import snap_point
                points(record)[index]=snap_point(record,x,y);sync_terrain(record)
            return True
        if event.type==pg.MOUSEBUTTONUP and self.drag:
            if self.drag[0]=='pending_selection':
                hit,start,screen_start,originals,timeline,shift=self.drag[1:]
                self.drag=None;self.select(hit,shift);return True
            changed=self.drag[0] in ("section","sections","vertex","objects","resize","wire_point","bounds","camera_target","level_boundary","elevator_endpoint")
            if self.drag[0]=='sections':
                from editor.map_selection import finish
                finish(self)
                if not self.drag[3]:changed=False
            if self.drag[0]=='objects' and not self.drag[3]:changed=False
            if self.drag[0]=='section' and (len(self.drag)<4 or not self.drag[3]):changed=False
            self.drag=None
            if changed:
                if self.map:editor._preview_dirty=True
                else:
                    editor.camera=(editor.game.camera.x,editor.game.camera.y,editor.game.camera.zoom);editor.rebuild()
            if editor.ui and changed:editor.ui.inspector_stamp=None
            return True
        return False

    def draw(self):
        editor=self.editor;pg=editor.pg;area=getattr(editor,'_pane_area',None) or editor.regions()[0]
        previous=editor.screen.get_clip();editor.screen.set_clip(area)
        if self.map:
            editor.screen.fill((15,27,29),area)
            for path,data in self.sections():
                x,y,w,h=self.section_bounds(data);offset=180 if data.get('scene')=='origin' else 0
                a=self.map_screen(x,y+h);b=self.map_screen(x+w,y)
                rect=pg.Rect(a[0],a[1],max(1,b[0]-a[0]),max(1,b[1]-a[1]))
                if not rect.colliderect(area):continue
                from engine.level_regions import polygon
                shape=[self.map_screen(px,py+offset) for px,py in polygon(data)]
                visible_rect=rect.clip(area)
                backdrop=editor.screen.subsurface(visible_rect).copy().convert_alpha() if data.get('bounds_polygon') else None
                pg.draw.rect(editor.screen,'#30493c' if path==editor.project.path else '#1d3038',rect)
                editor.screen.set_clip(rect.clip(area))
                for item in self.map_geometry(data)[1]:
                    if item[0]=='wire':
                        if len(item[1])>1:pg.draw.lines(editor.screen,'#77a99b',False,[self.map_screen(px,py) for px,py in item[1]],1)
                    else:
                        _,ox,oy,ow,oh,color=item;px,py=self.map_screen(ox,oy+oh)
                        pg.draw.rect(editor.screen,color,(px,py,max(1,ow*self.map_zoom),max(1,oh*self.map_zoom)))
                editor.screen.set_clip(area)
                if backdrop is not None:
                    pg.draw.polygon(backdrop,(0,0,0,0),[(px-visible_rect.x,py-visible_rect.y) for px,py in shape])
                    editor.screen.blit(backdrop,visible_rect)
                chosen=path.resolve() in self.map_selection
                pg.draw.lines(editor.screen,'#80d6f0' if chosen else '#d3eab2' if path==editor.project.path else '#658c8c',True,shape,3 if chosen else 2 if path==editor.project.path else 1)
                if self.mode=='click_order' and path in self._order_clicks:
                    editor.label(str(self._order_clicks.index(path)+1),(rect.centerx,rect.centery),'#f7da81')
                if rect.w>40:editor.label(data['name'][:40],(rect.x+3,rect.y-16),small=True)
                pg.draw.circle(editor.screen,'#e9bd72',self.map_screen(data['checkpoint'][0],data['checkpoint'][1]+offset),3)
            if self.drag and self.drag[0]=='map_marquee':
                a=self.map_screen(*self.drag[1]);b=self.map_screen(*self.drag[2])
                rect=pg.Rect(min(a[0],b[0]),min(a[1],b[1]),abs(a[0]-b[0]),abs(a[1]-b[1]))
                pg.draw.rect(editor.screen,'#80d6f0',rect,1)
        elif self.mode=="terrain" or (editor.selected_object() and __import__('editor.polygon_tools',fromlist=['closed']).closed(editor.selected_object())):
            record=editor.selected_object();vertices=points(record) if record else None
            if vertices:
                for vertex in vertices:pg.draw.circle(editor.screen,(227,215,131),tuple(map(int,editor.world_screen(*vertex))),5)
        if not self.map and editor.display_level and not editor.playing and editor.game_view:
            level=editor.display_level
            for side in ('left','right'):
                x,_=editor.world_screen(level[side],editor.game.camera.y)
                pg.draw.line(editor.screen,'#dcae65',(x,area.top),(x,area.bottom),2)
                pg.draw.rect(editor.screen,'#f0c77b',(x-5,area.centery-12,10,24))
                editor.label(f'{side.title()} bound: {level[side]:g} (drag)',(x+8,area.y+22),'#f0c77b',small=True)
            for record in level['objects']:
                if record['type']!='collision' or editor.preview_timeline not in record.get('timelines',['lab','moss']):continue
                if record.get('entity_class')=='Fan':
                    from editor.fan_preview import draw as draw_fan_preview
                    draw_fan_preview(editor,record)
                x,y,w,h=bounds(record);left,top=editor.world_screen(x,y+h);right,bottom=editor.world_screen(x+w,y)
                rect=pg.Rect(left,top,max(1,right-left),max(1,bottom-top)).clip(area)
                if rect.w and rect.h:
                    overlay=pg.Surface(rect.size,pg.SRCALPHA);overlay.fill((239,143,182,34));editor.screen.blit(overlay,rect)
                    pg.draw.rect(editor.screen,'#ef8fb6',rect,1)
        if not self.map and editor.display_level and not editor.playing:
            x,y=editor.world_screen(*editor.display_level['checkpoint']);pg.draw.circle(editor.screen,(238,210,116),(round(x),round(y)),7,2)
            pg.draw.line(editor.screen,(238,210,116),(x,y-18),(x,y),2);editor.label(editor.display_level['name'],(x+10,y-19),small=True)
        if not self.map and not editor.game_view and editor.display_level:
            for wire in editor.display_level['objects']:
                from editor.visibility import visible
                if wire['type']=='wire' and visible(wire,editor.preview_timeline,editor.display_level) and len(wire.get('route',[]))>1:pg.draw.lines(editor.screen,(143,197,178),False,[editor.world_screen(x,y) for x,y in wire['route']],2)
        if not self.map and not editor.playing:
            for record in (editor.display_level or {}).get('objects',[]):
                from editor.visibility import visible
                if record['id'] not in editor.selection or not visible(record,editor.preview_timeline,editor.display_level):continue
                if record.get('entity_class')=='Fan':
                    from editor.fan_preview import draw as draw_fan_preview
                    draw_fan_preview(editor,record)
                if record.get('entity_class')=='Elevator':
                    from editor.elevator_route import draw as draw_elevator_route
                    draw_elevator_route(editor,record,selected=True)
                if record.get('entity_class')=='CameraTrigger':
                    from editor.camera_boxes import draw as draw_camera_boxes
                    draw_camera_boxes(editor,record)
                x,y,w,h=bounds(record);left,top=editor.world_screen(x,y+h);right,bottom=editor.world_screen(x+w,y)
                pg.draw.rect(editor.screen,'#e9e3a7',(left,top,max(1,right-left),max(1,bottom-top)),1)
                if record['type']=='wire':
                    route=[editor.world_screen(*point) for point in record.get('route',[])]
                    if len(route)>1:
                        pg.draw.lines(editor.screen,'#172925',False,route,5)
                        pg.draw.aalines(editor.screen,'#f2d387',False,route)
                    for index,point in enumerate(route):
                        pg.draw.circle(editor.screen,'#172925',point,7)
                        pg.draw.circle(editor.screen,'#e9e3a7',point,5,2)
                        editor.label(str(index+1),(point[0]+8,point[1]-15),'#f2d387',small=True)
                elif not points(record) and len(editor.selection)==1:
                    for side,x,y in resize_handles(record):
                        sx,sy=editor.world_screen(x,y);pg.draw.rect(editor.screen,'#e9e3a7',(sx-3,sy-3,6,6))
            if self.drag and self.drag[0]=='marquee' and self.drag[-1]==editor.preview_timeline:
                a=editor.world_screen(*self.drag[1]);b=editor.world_screen(*self.drag[2]);rect=pg.Rect(min(a[0],b[0]),min(a[1],b[1]),abs(a[0]-b[0]),abs(a[1]-b[1]));pg.draw.rect(editor.screen,'#bddaa3',rect,1)
        editor.screen.set_clip(previous)
