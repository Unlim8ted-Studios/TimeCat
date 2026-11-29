"""Native spatial editing: terrain vertices, circuits, transforms and section map."""
import copy
import math
import uuid
from content.files import read
from content.levels import level_files,placement_graph


def bounds(record):
    defaults={"box":(5,5),"door":(5,7),"plate":(9,2),"rat":(13,17),"piston":(14,4)}
    w,h=defaults.get(record["type"],(5,5))
    return record.get("x",0),record.get("y",0),record.get("art_width",record.get("width",w)),record.get("art_height",record.get("height",h))


def points(record):
    if record["type"]=="terrain":return record["points"]
    if record["type"]=="actor" and record.get("entity_class")=="Terrain":return record.setdefault("settings",{}).get("points")
    return None


def sync_terrain(record):
    vertices=points(record)
    if not vertices:return
    bottom=record.get("bottom",-record.get("settings",{}).get("depth",100))
    record.update(x=min(point[0] for point in vertices),y=bottom,width=max(point[0] for point in vertices)-min(point[0] for point in vertices),height=max(point[1] for point in vertices)-bottom)


def translate(record,dx,dy):
    record["x"]+=dx;record["y"]+=dy
    for key,value in (("floor",dy),("trigger_x",dx)):
        if key in record:record[key]+=value
    for key in ("route","points"):
        if key in record:record[key]=[[x+dx,y+dy] for x,y in record[key]]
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
        self.map=False;self.map_zoom=.1;self.map_origin=[0,0];self.map_sections=[]

    def sections(self):
        editor=self.editor;root=editor.project.path.parent.parent
        result=[]
        for path in level_files(root/"levels"):
            project=editor.projects.get(path.resolve())
            result.append((path,project.level if project else read(path)["level"]))
        return result

    def toggle_map(self):
        self.map=not self.map
        if self.map:
            self.map_sections=self.sections();area=self.editor.regions()[0]
            left=min(data["left"] for _,data in self.map_sections);right=max(data["right"] for _,data in self.map_sections)
            bottom=min(data["floor"]-25 for _,data in self.map_sections);top=max(data["floor"]+45 for _,data in self.map_sections)
            self.map_zoom=min((area.w-45)/(right-left),(area.h-45)/(top-bottom));self.map_origin=[left-20/self.map_zoom,bottom-20/self.map_zoom]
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
        if target["type"]=="piston":target["source"]=source["name"]
        existing=next((item for item in editor.project.level["objects"] if item["type"]=="wire" and item.get("source")==source["name"] and item.get("target")==target["id"]),None)
        if existing is None:
            sx,sy,sw,_=bounds(source);tx,ty,tw,_=bounds(target)
            editor.project.level["objects"].append({"id":"wire_"+uuid.uuid4().hex[:10],"type":"wire","x":sx,"y":sy-3,"source":source["name"],"target":target["id"],"timelines":list(set(source.get("timelines",["lab","moss"]))&set(target.get("timelines",["lab","moss"]))),"route":[[sx+sw/2,sy],[sx+sw/2,sy-3],[tx+tw/2,sy-3],[tx+tw/2,ty]]})
        editor.project.data["graph"]=placement_graph(editor.project.level,editor.project.graph());editor.rebuild()

    def duplicate(self):
        editor=self.editor;record=editor.selected_object()
        if record is None:return
        new=copy.deepcopy(record);new["id"]=record["type"]+"_"+uuid.uuid4().hex[:10]
        if new["type"]=="plate":new["name"]=new["id"]
        translate(new,5,0);editor.project.add_object(new);editor.object_id=new["id"];editor.rebuild()

    def rotate(self,degrees):
        record=self.editor.selected_object()
        if record:
            self.editor.project.checkpoint();record["rotation"]=(record.get("rotation",0)+degrees)%360;self.editor.rebuild()

    def settings(self):
        editor=self.editor
        if not editor.project.level:return
        if editor.ui:editor.ui.level_settings()

    def process(self,event):
        editor=self.editor;pg=editor.pg;area=editor.regions()[0]
        if editor.playing:return False
        if event.type==pg.KEYDOWN:
            if event.key==pg.K_d and event.mod&pg.KMOD_CTRL:self.duplicate();return True
            if event.key==pg.K_LEFTBRACKET:self.rotate(-90);return True
            if event.key==pg.K_RIGHTBRACKET:self.rotate(90);return True
        if event.type==pg.MOUSEWHEEL and self.map and area.collidepoint(pg.mouse.get_pos()):
            before=self.map_point(pg.mouse.get_pos());self.map_zoom=max(.005,min(12,self.map_zoom*1.12**event.y));after=self.map_point(pg.mouse.get_pos())
            self.map_origin[0]+=before[0]-after[0];self.map_origin[1]+=before[1]-after[1];return True
        if event.type==pg.MOUSEBUTTONDOWN and area.collidepoint(event.pos):
            if self.map:
                x,y=self.map_point(event.pos)
                if event.button==2:self.drag=("map_pan",);return True
                if event.button==1:
                    hit=next(((path,data) for path,data in reversed(self.sections()) if data["left"]<=x<=data["right"] and data["floor"]-20<=y<=data["floor"]+40),None)
                    if hit:
                        editor.open_path(hit[0])
                        if getattr(event,"clicks",1)>1:self.map=False;return True
                        editor.project.checkpoint();self.drag=("section",copy.deepcopy(editor.project.level),(x,y));return True
                return True
            if event.button==1 and editor.project.level:
                wx,wy=editor.pick_world(event.pos)
                checkpoint=editor.project.level['checkpoint']
                if math.dist(editor.world_screen(*checkpoint),event.pos)<12:
                    editor.project.checkpoint();self.drag=('checkpoint',);editor.object_id=None;editor.selected=None;return True
                if self.mode=="wire":
                    hit=next((record for record in reversed(editor.project.level["objects"]) if record["type"] in ("plate","door","piston") and bounds(record)[0]-1<=wx<=bounds(record)[0]+bounds(record)[2]+1 and bounds(record)[1]-1<=wy<=bounds(record)[1]+bounds(record)[3]+1),None)
                    if hit and hit["type"]=="plate":self.wire_start=hit;editor.status="Select the destination door or piston"
                    elif hit and self.wire_start:self.connect(self.wire_start,hit);self.wire_start=None
                    return True
                record=editor.selected_object();vertices=points(record) if record else None
                if vertices and (self.mode=="terrain" or pg.key.get_mods()&pg.KMOD_ALT):
                    index=next((index for index,p in enumerate(vertices) if math.dist(editor.world_screen(*p),event.pos)<10),None)
                    if index is not None:editor.project.checkpoint();self.drag=("vertex",record,index);return True
                    if getattr(event,"clicks",1)>1:
                        editor.project.checkpoint();index=min(range(len(vertices)-1),key=lambda index:math.dist(((vertices[index][0]+vertices[index+1][0])/2,(vertices[index][1]+vertices[index+1][1])/2),(wx,wy)))
                        vertices.insert(index+1,[wx,wy]);sync_terrain(record);editor.rebuild();return True
        if event.type==pg.MOUSEMOTION and self.drag:
            mode=self.drag[0]
            if mode=='checkpoint':
                editor.project.level['checkpoint']=list(map(lambda n:round(n,2),editor.pick_world(event.pos)))
                if editor.ui:editor.ui.inspector_stamp=None
            elif mode=="map_pan":self.map_origin[0]-=event.rel[0]/self.map_zoom;self.map_origin[1]+=event.rel[1]/self.map_zoom
            elif mode=="section":
                original,start=self.drag[1:];x,y=self.map_point(event.pos);dx,dy=round(x-start[0]),round(y-start[1]);data=editor.project.level
                data.clear();data.update(copy.deepcopy(original))
                data["left"]+=dx;data["right"]+=dx;data["floor"]+=dy;data["checkpoint"]=[data["checkpoint"][0]+dx,data["checkpoint"][1]+dy]
                if "origin_x" in data:data["origin_x"]+=dx;data["origin_y"]+=dy
                for record in data["objects"]:translate(record,dx,dy)
            elif mode=="vertex":
                record,index=self.drag[1:];x,y=editor.pick_world(event.pos);points(record)[index]=[round(x,2),round(y,2)];sync_terrain(record)
            return True
        if event.type==pg.MOUSEBUTTONUP and self.drag:
            changed=self.drag[0] in ("section","vertex");self.drag=None
            if changed:editor.rebuild()
            return True
        return False

    def draw(self):
        editor=self.editor;pg=editor.pg;area=editor.regions()[0]
        previous=editor.screen.get_clip();editor.screen.set_clip(area)
        if self.map:
            editor.screen.fill((15,27,29),area)
            for path,data in self.sections():
                a=self.map_screen(data["left"],data["floor"]+40);b=self.map_screen(data["right"],data["floor"]-20)
                rect=pg.Rect(a[0],a[1],max(5,b[0]-a[0]),max(8,b[1]-a[1]))
                pg.draw.rect(editor.screen,(29,54,49),rect);pg.draw.rect(editor.screen,(221,218,153) if path==editor.project.path else (83,128,111),rect,2)
                if rect.w>55:editor.label(data["name"][:30],(rect.x+5,rect.y+6),small=True)
        elif self.mode=="terrain":
            record=editor.selected_object();vertices=points(record) if record else None
            if vertices:
                for vertex in vertices:pg.draw.circle(editor.screen,(227,215,131),tuple(map(int,editor.world_screen(*vertex))),5)
        if not self.map and editor.project.level and not editor.playing:
            x,y=editor.world_screen(*editor.project.level['checkpoint']);pg.draw.circle(editor.screen,(238,210,116),(round(x),round(y)),7,2)
            pg.draw.line(editor.screen,(238,210,116),(x,y-18),(x,y),2);editor.label('Checkpoint',(x+10,y-19),small=True)
        if not self.map and not editor.game_view and editor.project.level:
            for wire in editor.project.level['objects']:
                if wire['type']=='wire' and len(wire.get('route',[]))>1:pg.draw.lines(editor.screen,(143,197,178),False,[editor.world_screen(x,y) for x,y in wire['route']],2)
        editor.screen.set_clip(previous)
