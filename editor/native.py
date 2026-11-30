"""Native Python world and typed-node editor using the actual game renderer."""
import argparse
import copy
import json
import math
from pathlib import Path
import sys

from content.files import ROOT, read, write, user_root
from content.graph import NODES, ports
from content.ir import unpack_literal
from editor.project import Project, definition_path, create_entity
from content.ids import new_id

COLORS={"execution":(235,235,235),"number":(119,213,142),"boolean":(220,95,106),"string":(204,128,211),
        "vector":(227,203,101),"color":(132,174,241),"entity":(96,196,220),"geometry":(232,155,93),"any":(160,169,180)}


class Editor:
    def __init__(self, pygame, path, size=(1600,1000), screen=None):
        self.pg=pygame;pygame.display.init();pygame.font.init()
        self.screen=screen if screen is not None else pygame.display.set_mode(size,pygame.RESIZABLE)
        pygame.display.set_caption("TimeCat | World + Nodes")
        self.font=pygame.font.SysFont('segoeui',14);self.small=pygame.font.SysFont('segoeui',12)
        path=Path(path)
        if path.is_file() and path.parent.name=="levels" and path.parent.parent.resolve()!=ROOT:
            from content.projects import activate
            activate(path.parent.parent)
        self.project=Project(path);self.projects={self.project.path.resolve():self.project};self.stack=[];self.group='graph' if self.project.level else 'logic' if self.project.data.get('logic') else 'update';self.syntax_root=None
        self.preview_timeline="moss"
        self.game_view=True;self.preview_audio=False;self.nodes_visible=True
        self.node_ratio=.46;self.sidebar_width=220;self.inspector_width=280
        self.toolbar_bottom=68
        self.pan=[20,20];self.zoom=1.;self.node_scroll=0;self.selected=None;self.object_id=None
        self.drag=None;self.wire=None;self.playing=False;self.status="Ready";self.running=True
        self.palette=None;self.palette_filter="";self.palette_scroll=0
        self.timeline_panel=None
        self.input_text=None;self.input_callback=None;self.input_label="";self.input_multiline=False
        self.clock=pygame.time.Clock();self.accumulator=0
        from editor.world_tools import SpatialTools
        self.spatial=SpatialTools(self)
        self.ui=None
        try:
            from editor.widgets import Widgets
            self.ui=Widgets(self)
        except ImportError:pass
        from render.render_pygame import PygameInput, PygameRenderer
        self.keyboard=PygameInput(pygame);self.renderer=PygameRenderer(pygame,self.screen)
        self.camera=None;self.rebuild()
        if self.project.level and self.project.level['id']=='rat_chase_6':self.open_path(path)

    def regions(self):
        w,h=self.screen.get_size()
        left=self.sidebar_width;right=w-self.inspector_width
        top=self.toolbar_bottom+33;width=max(250,right-left);height=h-top-35;split=top+int(height*(1-self.node_ratio))
        if not self.nodes_visible:return self.pg.Rect(left,top,width,max(120,height)),self.pg.Rect(left,h-32,width,0)
        reserve=235 if self.timeline_panel and self.group==self.timeline_panel.path else 0
        return self.pg.Rect(left,top,width,max(120,split-top)),self.pg.Rect(left,split+26,width,max(60,h-split-58-reserve))

    def rebuild(self):
        from scene_audio import SceneAudio
        SceneAudio.stop_music()
        if self.pg.mixer.get_init():self.pg.mixer.stop()
        with SceneAudio.silenced():self._rebuild()
        self.game._editor_muted=not self.preview_audio

    def _rebuild(self):
        """Preview buffers through the game engine, reloading definitions as needed."""
        import importlib
        import entities
        from game import Game
        from content.files import ROOT as current_root
        from content.levels import read_document
        from content.native import release_manifest
        from content.modules import load_entities
        from scene_audio import SceneAudio
        SceneAudio.stop_music()
        stamp=tuple((str(path),path.stat().st_mtime_ns) for path in sorted((current_root/"entities").glob("*.timecat")))
        if hasattr(self,"_entity_stamp") and self._entity_stamp!=stamp:
            load_entities(vars(entities))
            if not release_manifest():
                for name in ("particles","effects","mechanics","editor.level_data","game"):
                    if name in sys.modules:importlib.reload(sys.modules[name])
                Game=sys.modules["game"].Game
        self._entity_stamp=stamp
        for name,module in list(sys.modules.items()):
            if getattr(module,"__timecat__",None):importlib.reload(module)
        document=read_document(current_root/"levels")
        for project in self.projects.values():
            if project.level and project.path.parent.resolve()==(current_root/"levels").resolve():
                document["levels"]=[copy.deepcopy(project.level) if level["id"]==project.level["id"] else level for level in document["levels"]]
        level=self.project.level
        definition=None
        if level is None:
            definition=self.project.data.get("id")
            parent=next((project for project,_,_ in reversed(self.stack) if project.level),None)
            if parent:level=parent.level
            else:
                from editor.entity_catalog import CATALOG
                level=next((level for level in document["levels"] if any(record.get("entity_class",CATALOG.get(record["type"],{}).get("class"))==definition for record in level["objects"])),document["levels"][0])
        self.game=Game(self.keyboard,100,54)
        if level.get("scene")=="origin":
            from levels.level1 import initialize
            self.game=Game(self.keyboard,100,54,level_builder=lambda game:initialize(game,document))
        else:
            from levels import create_session
            self.game.dungeon=create_session(self.game,document=document)
            self.game.enter_stage("dungeon")
            scene=self.game.dungeon
            scene.button_eaten=scene.button.eaten=scene.time_unlocked=scene.gap_seen=scene.rat_spoken=True
            scene.puzzles.respawn(self.game,tuple(level["checkpoint"]))
            scene.locate(self.game)
            scene.timeline=self.preview_timeline
            for block in scene.puzzles.blocks:block.enabled=scene.timeline in block.timelines
            for box in scene.puzzles.boxes:box.enabled=not box.timebox or box.timeline==scene.timeline
            scene.puzzles.refresh()
            for piston in scene.puzzles.pistons:piston.enabled=scene.timeline in piston.timelines;piston.x,piston.y=piston.target_pose()
            if definition and getattr(getattr(entities,definition,None),"__timecat_graph_entity__",False):
                from editor.entity_catalog import create_actor
                actor=create_actor(scene.puzzles,{"entity_class":definition,"x":level["checkpoint"][0]+10,"y":level["floor"],"settings":{}})
                actor.editor_id="entity_preview";actor.level_id=level["id"];scene.puzzles.level_objects[actor.editor_id]=actor
        self.game.cutscene=None
        self.game._timecat_debug_enabled=True
        self.game.camera.x=level["checkpoint"][0]-30;self.game.camera.y=level["checkpoint"][1]-10
        if self.camera:self.game.camera.x,self.game.camera.y,self.game.camera.zoom=self.camera
        self.status="Engine preview rebuilt"
        if self.ui:self.ui.refresh_panels(force=True)

    def save_all(self):
        self.projects[self.project.path.resolve()]=self.project
        for project in self.projects.values():
            if project.dirty or project is self.project:project.save()
        if self.selected:self.selected=next((node for node in self.graph().get('nodes',[]) if node['id']==self.selected['id']),None)
        if self.ui:self.ui.refresh_panels(force=True)
        self.status="Saved .timecat content"

    def graph(self):return self.project.graph(self.group)

    def graph_debug(self):
        hosts=[getattr(self.game,'dungeon',None)]+list(self.game.entities)
        active=set();values={}
        for host in hosts:
            for ctx in getattr(host,'_timecat_contexts',{}).values():
                active.update(key for time,key,op in ctx.debug_execution if ctx.clock-time<.15)
                values.update({key:value for key,(time,value) in ctx.debug_values.items() if ctx.clock-time<.15})
        return active,values

    def open_timeline(self,node):
        self.nodes_visible=True
        from editor.timeline_panel import TimelinePanel
        self.stack.append((self.project,self.group,self.syntax_root))
        path=self.group+':'+node['id'] if self.group.startswith('timeline:') else 'timeline:'+self.group+':'+node['id']
        self.group=path;self.syntax_root=None;self.selected=None;self.pan=[20,20];self.playing=False
        if self.timeline_panel and self.timeline_panel.preview:self.timeline_panel.preview.close()
        self.timeline_panel=TimelinePanel(self,path)

    def syntax(self):return self.group=='logic' and self.graph().get('format')!='timecat.program'

    def program(self):return self.group=='logic' and self.graph().get('format')=='timecat.program'

    def visible_nodes(self):
        graph=self.graph();nodes=graph.get("nodes",[])
        if self.program():
            from content.organization import view_nodes
            return view_nodes(graph,self.syntax_root)
        if not self.syntax():
            linked={key for link in graph.get("links",[]) for key in (link["from"][0],link["to"][0])}
            return [node for node in nodes if node["op"]!="entity.instance" or node.get("editor",{}).get("in_graph") or node["id"] in linked]
        records={node["id"]:node for node in nodes};root=self.syntax_root or graph["root"]
        visible=[];seen=set()
        def visit(identifier,depth=0):
            if identifier in seen or identifier not in records or depth>2:return
            seen.add(identifier);visible.append(records[identifier])
            def refs(value):
                if isinstance(value,dict) and set(value)=={"node"}:visit(value["node"],depth+1)
                elif isinstance(value,list):
                    for item in value:refs(item)
            for field in records[identifier].get("fields",{}).values():refs(field)
        visit(root)
        return visible

    def node_ports(self,node,output=False):
        if not self.syntax():
            result=ports(node,output)
            if node.get("op")=="entity.instance":
                keep={"entity","position","x","y"}
                definition=node.get("definition","")
                if definition in ("plate","PressurePlate","ExampleButton"):keep.add("pressed")
                if definition in ("door","Door","ExampleDoor"):keep.add("open")
                if definition in ("piston","Piston"):keep.add("powered" if output else "signal")
                for link in self.graph().get("links",[]):
                    endpoint=link["from" if output else "to"]
                    if endpoint[0]==node["id"]:keep.add(endpoint[1])
                result={key:value for key,value in result.items() if key in keep}
            return result
        if output:return {"value":node.get("output_type","any")}
        result={}
        def visit(value,path):
            if isinstance(value,dict) and set(value)=={"node"}:result[path]="any"
            elif isinstance(value,list):
                for index,item in enumerate(value):visit(item,path+"/"+str(index))
        for key,value in node.get("fields",{}).items():visit(value,key)
        return result

    def node_rect(self,node,index=0):
        area=self.regions()[1]
        pos=node.setdefault("editor",{})
        if self.syntax():
            x,y=(index%3)*255,(index//3)*210
            x,y=pos.get("native_x",x),pos.get("native_y",y)
        else:
            if node.get("op")=="entity.instance" and not pos.get("native_layout"):
                pos["y"]=pos.get("y",0)*1.5;pos["x"]=pos.get("x",0)*1.1;pos["native_layout"]=True
            x,y=pos.get("x",0),pos.get("y",0)
        height=max(84,46+max(len(self.node_ports(node)),len(self.node_ports(node,True)))*19)
        return self.pg.Rect(area.x+(x+self.pan[0])*self.zoom,area.y+(y+self.pan[1])*self.zoom,230*self.zoom,height*self.zoom)

    def socket_positions(self,node,rect,output):
        return {name:(rect.right if output else rect.left,rect.y+(43+index*19)*self.zoom)
                for index,name in enumerate(self.node_ports(node,output))}

    def label(self,text,pos,color=(210,218,225),small=False):
        self.screen.blit((self.small if small else self.font).render(str(text),True,color),pos)

    def arrange_nodes(self,record=True):
        from editor.project import arrange_graph
        if record:self.project.checkpoint()
        visible=self.visible_nodes()
        if not visible:return
        graph={"nodes":visible,"links":self.graph().get("links",[])}
        if self.syntax():
            graph["links"]=[]
            for node in visible:
                for socket in self.node_ports(node):
                    value=node["fields"]
                    for part in socket.split("/"):value=value[int(part)] if isinstance(value,list) else value[part]
                    graph["links"].append({"from":[value["node"],"value"],"to":[node["id"],socket]})
        heights={node["id"]:max(84,46+max(len(self.node_ports(node)),len(self.node_ports(node,True)))*19) for node in visible}
        arrange_graph(graph,heights=heights)
        if self.syntax():
            for node in visible:node["editor"].update(native_x=node["editor"]["x"],native_y=node["editor"]["y"])
        area=self.regions()[1]
        right=max(node["editor"]["x"]+230 for node in visible);top=max(node["editor"]["y"]+heights[node["id"]] for node in visible)
        self.zoom=max(.12,min(1,(area.w-50)/max(1,right),(area.h-45)/max(1,top)))
        self.pan=[20/self.zoom,20/self.zoom]

    def prompt(self,label,value,callback,multiline=False):
        if self.ui:
            self.ui.prompt(label,value,callback,multiline);return
        self.input_label=label;self.input_text=value;self.input_callback=callback;self.input_multiline=multiline
        self.pg.key.start_text_input()

    def properties(self,node):
        if self.syntax():
            value=copy.deepcopy(node.get("fields",{}))
            if node["op"]=="literal":value={"value":node["value"]}
            def apply(text):
                changes=json.loads(text);self.project.checkpoint()
                if node["op"]=="literal":node["value"]=changes["value"]
                else:node["fields"].update(changes)
            self.prompt("Node values (JSON)",json.dumps(value,ensure_ascii=False),apply,True)
        else:
            def apply(text):
                value=json.loads(text);self.project.checkpoint();node["inputs"]=value
            self.prompt("Inputs (JSON); connected sockets override constants",json.dumps(node.get("inputs",{})),apply,True)

    def edit_object(self):
        record=self.selected_object()
        if not record:return
        def apply(text):
            value=json.loads(text);self.project.checkpoint();record.clear();record.update(value);self.rebuild()
        self.prompt("Instance properties (JSON)",json.dumps(record,ensure_ascii=False),apply,True)

    def selected_object(self):
        return next((record for record in (self.project.level or {}).get("objects",[]) if record["id"]==self.object_id),None)

    def open_definition(self,record):
        from editor.entity_catalog import CATALOG
        name=record.get("definition",record.get("entity_class",CATALOG.get(record["type"],{}).get("class",record["type"])))
        path=definition_path(name,self.project.path.parent.parent)
        if path is None:raise ValueError("No editable definition for "+str(name))
        self.stack.append((self.project,self.group,self.syntax_root))
        self.projects[self.project.path.resolve()]=self.project
        self.project=self.projects.setdefault(path.resolve(),Project(path));self.group="logic" if self.project.data.get("logic") else "update"
        self.syntax_root=None;self.pan=[20,20];self.selected=None

    def pick_world(self,pos):
        area=self.regions()[0];camera=self.game.camera
        return camera.x+(pos[0]-area.x)/area.w*camera.visible_width,camera.y+(area.bottom-pos[1])/area.h*camera.visible_height

    def world_screen(self,x,y):
        area=self.regions()[0];camera=self.game.camera
        return area.x+(x-camera.x)/camera.visible_width*area.w,area.bottom-(y-camera.y)/camera.visible_height*area.h

    def handle(self,event):
        pg=self.pg
        if event.type==pg.QUIT:self.close();return
        if event.type==pg.VIDEORESIZE:self.screen=pg.display.set_mode((max(900,event.w),max(540,event.h)),pg.RESIZABLE);return
        if self.input_text is not None:
            if event.type==pg.TEXTINPUT:self.input_text+=event.text
            if event.type==pg.KEYDOWN:
                if event.key==pg.K_ESCAPE:self.input_text=None
                elif event.key==pg.K_BACKSPACE:self.input_text=self.input_text[:-1]
                elif event.key==pg.K_a and event.mod&pg.KMOD_CTRL:self.input_text=""
                elif event.key==pg.K_RETURN:
                    callback,text=self.input_callback,self.input_text;self.input_text=None;callback(text)
            return
        if self.palette is not None:
            if event.type==pg.TEXTINPUT:self.palette_filter+=event.text;self.palette_scroll=0
            if event.type==pg.KEYDOWN:
                if event.key==pg.K_ESCAPE:self.palette=None
                if event.key==pg.K_BACKSPACE:self.palette_filter=self.palette_filter[:-1]
            if event.type==pg.MOUSEWHEEL:self.palette_scroll=max(0,self.palette_scroll-event.y*3)
            if event.type==pg.MOUSEBUTTONDOWN and event.button==1:
                index=(event.pos[1]-140)//24+self.palette_scroll
                items=self.palette_items()
                if 0<=index<len(items):self.choose_palette(items[index]);self.palette=None
            return
        if self.timeline_panel and self.group==self.timeline_panel.path and self.timeline_panel.process(event):return
        if self.spatial.process(event):return
        if event.type==pg.KEYDOWN:
            ctrl=event.mod&pg.KMOD_CTRL
            if ctrl and event.key==pg.K_s:self.save_all()
            elif ctrl and event.key==pg.K_b and self.selected and not self.syntax():
                self.project.checkpoint();self.selected['breakpoint']=not self.selected.get('breakpoint',False);self.status='Breakpoint '+('enabled' if self.selected['breakpoint'] else 'disabled')+'; F5 saves and starts debugging'
            elif ctrl and event.key==pg.K_z:self.project.undo()
            elif ctrl and event.key==pg.K_y:self.project.redo()
            elif ctrl and event.key==pg.K_o:
                self.prompt("Open .timecat path",str(self.project.path),lambda text:self.open_path(text))
            elif event.key==pg.K_F5:self.project.save();self.rebuild();self.playing=not self.playing
            elif event.key==pg.K_F6:self.rebuild()
            elif event.key==pg.K_TAB:
                choices=(["graph"] if self.project.level else list(self.project.data.get("graphs",{})))+(["logic"] if self.project.data.get("logic") else [])
                host=self.project.data if not self.project.level else self.project.data.get("graph",{})
                choices += ["function:"+name for name in host.get("functions",{})]
                self.group=choices[(choices.index(self.group)+1)%len(choices)] if self.group in choices else choices[0]
                self.pan=[20,20];self.selected=None
            elif ctrl and event.key==pg.K_f:self.prompt("New reusable function name","custom_function",self.new_function)
            elif event.key==pg.K_g and self.syntax():self.palette="groups";self.palette_filter="";self.palette_scroll=0
            elif event.key==pg.K_a and not self.playing:
                self.palette="nodes";self.palette_filter="";self.palette_scroll=0
            elif event.key==pg.K_e and not self.playing:
                if self.selected:self.properties(self.selected)
                else:self.edit_object()
            elif event.key==pg.K_p and self.project.data["kind"]=="entity":
                def apply(text):self.project.checkpoint();self.project.data["properties"]=json.loads(text)
                self.prompt("Exposed properties and defaults (JSON)",json.dumps(self.project.data.get("properties",{})),apply,True)
            elif event.key==pg.K_i and self.selected_object():
                record=self.selected_object()
                self.prompt("Make instance unique: new definition name","CustomEntity",lambda text:self.open_path(self.project.unique(record,text)))
            elif event.key==pg.K_b and self.selected and self.selected["op"].startswith("logic."):
                self.project.set_spatial_threshold(self.selected,"x",self.selected.get("inputs",{}).get("b",0))
            elif event.key==pg.K_n and ctrl:self.prompt("New entity name","CustomEntity",self.new_entity)
            elif event.key==pg.K_l and ctrl:self.new_level()
            elif event.key==pg.K_DELETE and not self.syntax():
                if self.selected:
                    self.project.checkpoint();graph=self.graph();identifier=self.selected["id"]
                    graph["nodes"]=[node for node in graph["nodes"] if node["id"]!=identifier]
                    graph["links"]=[link for link in graph["links"] if identifier not in (link["from"][0],link["to"][0])];self.selected=None
                elif self.object_id:
                    self.project.checkpoint();self.project.level["objects"]=[r for r in self.project.level["objects"] if r["id"]!=self.object_id]
                    from content.levels import placement_graph
                    self.project.data["graph"]=placement_graph(self.project.level,self.graph());self.object_id=None;self.rebuild()
            elif event.key==pg.K_ESCAPE:
                if self.stack:self.project,self.group,self.syntax_root=self.stack.pop();self.pan=[20,20];self.selected=None
                else:self.playing=False
        if self.playing:return
        world,graph_area=self.regions()
        if event.type==pg.MOUSEWHEEL:
            if graph_area.collidepoint(pg.mouse.get_pos()):self.zoom=max(.3,min(1.5,self.zoom*(1.1**event.y)))
            elif world.collidepoint(pg.mouse.get_pos()):self.game.camera.zoom=max(.1,min(12,self.game.camera.zoom*(.9**event.y)))
        if event.type==pg.MOUSEBUTTONDOWN:
            if event.button==1 and world.bottom<=event.pos[1]<=graph_area.top and world.left<=event.pos[0]<=world.right:
                self.drag=("split",);return
            if event.button==3:
                self.palette="objects" if world.collidepoint(event.pos) else "nodes";self.palette_filter="";self.palette_scroll=0;self.place_at=self.pick_world(event.pos);return
            if event.button==2:self.drag=("pan_world" if world.collidepoint(event.pos) else "pan",event.pos);return
            if event.button!=1:return
            if graph_area.collidepoint(event.pos):
                for index,node in reversed(list(enumerate(self.visible_nodes()))):
                    rect=self.node_rect(node,index)
                    for output in (True,False):
                        for socket,point in self.socket_positions(node,rect,output).items():
                            if math.dist(point,event.pos)<10:
                                if output:self.wire=(node["id"],socket)
                                elif self.wire:
                                    if self.syntax():self.syntax_connect(node,socket,self.wire[0])
                                    else:self.project.connect(self.wire,(node["id"],socket),self.group)
                                    self.wire=None
                                elif not output and not self.syntax():
                                    self.project.checkpoint()
                                    for link in self.graph().get('links',[]):
                                        if link['to']==[node['id'],socket]:
                                            for endpoint in (link['from'][0],link['to'][0]):
                                                item=next((n for n in self.graph()['nodes'] if n['id']==endpoint),None)
                                                if item and item['op']=='entity.instance':item.setdefault('editor',{})['in_graph']=True
                                    self.graph()["links"]=[link for link in self.graph().get("links",[]) if link["to"]!=[node["id"],socket]]
                                return
                    if rect.collidepoint(event.pos):
                        self.selected=node;self.object_id=node.get("entity",node["id"]) if node["op"]=="entity.instance" else None
                        if getattr(event,"clicks",1)>=2:
                            if self.syntax() or self.program() and 'body_scope' in node:self.syntax_root=node["id"];self.pan=[20,20];self.arrange_nodes(False)
                            elif node["op"]=="entity.instance":
                                self.object_id=node.get("entity",node["id"]);record=self.selected_object()
                                if record:self.open_definition(record)
                            elif node['op']=='timeline':self.open_timeline(node)
                            else:self.properties(node)
                        else:self.project.checkpoint();self.drag=("node",node,event.pos)
                        return
                self.selected=None
            elif world.collidepoint(event.pos):
                wx,wy=self.pick_world(event.pos)
                if self.selected and self.selected.get("editor",{}).get("spatial"):
                    axis=self.selected["editor"]["spatial"]["axis"]
                    self.project.set_spatial_threshold(self.selected,axis,wx if axis=="x" else wy);self.drag=("boundary",);return
                objects=(self.project.level or {}).get("objects",[])
                record=next((r for r in reversed(objects) if r.get("x",0)-1<=wx<=r.get("x",0)+r.get("width",5)+1 and r.get("y",0)-1<=wy<=r.get("y",0)+r.get("height",5)+1),None)
                if record:
                    self.object_id=record["id"];self.selected=None
                    if getattr(event,"clicks",1)>=2:self.open_definition(record)
                    else:self.project.checkpoint();self.drag=("object",record,wx-record.get("x",0),wy-record.get("y",0))
                else:self.object_id=None
        if event.type==pg.MOUSEMOTION and self.drag:
            mode=self.drag[0]
            if mode=="split":self.node_ratio=max(.2,min(.8,(self.screen.get_height()-event.pos[1])/(self.screen.get_height()-135)))
            elif mode=="pan":self.pan[0]+=event.rel[0]/self.zoom;self.pan[1]+=event.rel[1]/self.zoom
            elif mode=="pan_world":
                self.game.camera.x-=event.rel[0]/world.w*self.game.camera.visible_width
                self.game.camera.y+=event.rel[1]/world.h*self.game.camera.visible_height
            elif mode=="node":
                pos=self.drag[1].setdefault("editor",{});xkey,ykey=("native_x","native_y") if self.syntax() else ("x","y")
                if xkey not in pos:
                    index=self.visible_nodes().index(self.drag[1]);pos[xkey]=(index%3)*255;pos[ykey]=(index//3)*210
                pos[xkey]+=event.rel[0]/self.zoom;pos[ykey]+=event.rel[1]/self.zoom
            elif mode=="object":
                wx,wy=self.pick_world(event.pos);self.drag[1]["x"]=round(wx-self.drag[2],2);self.drag[1]["y"]=round(wy-self.drag[3],2)
            elif mode=="boundary":
                wx,wy=self.pick_world(event.pos);axis=self.selected["editor"]["spatial"]["axis"]
                self.selected["inputs"]["b"]=round(wx if axis=="x" else wy,3)
        if event.type==pg.MOUSEBUTTONUP:
            if self.drag and self.drag[0]=="object":self.camera=(self.game.camera.x,self.game.camera.y,self.game.camera.zoom);self.rebuild()
            self.drag=None

    def syntax_connect(self,node,socket,identifier):
        graph=self.graph();self.project.checkpoint();parts=socket.split("/");target=node["fields"]
        for part in parts[:-1]:target=target[int(part)] if isinstance(target,list) else target[part]
        key=int(parts[-1]) if isinstance(target,list) else parts[-1];old=target[key];target[key]={"node":identifier}
        try:
            from content.ir import decode
            decode(graph)
        except Exception:
            target[key]=old;raise

    def palette_items(self):
        if self.palette=='scripts':
            from content.ownership import sources
            owner=self.project if self.project.level else next((p for p,_,_ in reversed(self.stack) if p.level),None)
            self.script_sources=sources(owner.level,owner.path.parent) if owner else []
            items=[source['group'] for source in self.script_sources]
        elif self.palette=="groups":items=sorted(self.graph().get("groups",{}))
        elif self.palette=="objects":
            from editor.entity_catalog import catalog
            self.catalog=catalog();items=[entry["label"] for entry in self.catalog]
        elif self.program():
            from content.program import templates
            items=sorted(templates())
        elif self.syntax():
            from editor.node_api import syntax_templates
            items=sorted(syntax_templates())
        else:items=sorted(NODES,key=lambda key:(NODES[key]["category"],key))
        return [item for item in items if self.palette_filter.lower() in item.lower()]

    def choose_palette(self,item):
        if self.palette=='scripts':
            source=next(s for s in self.script_sources if s['group']==item)
            self.stack.append((self.project,self.group,self.syntax_root))
            if self.project.path.resolve()!=Path(source['path']).resolve():self.open_path(source['path'])
            self.group='logic';self.syntax_root=self.project.data['logic']['groups'][item];self.selected=None;self.arrange_nodes(False)
        elif self.palette=="groups":self.syntax_root=self.graph()["groups"][item];self.pan=[20,20]
        elif self.palette=="objects":
            entry=next(e for e in self.catalog if e["label"]==item)
            x,y=getattr(self,"place_at",self.project.level["checkpoint"])
            record={"id":new_id('entity'),"type":entry["kind"],"x":round(x,2),"y":round(y,2),"width":8,"height":8,"timelines":["lab","moss"]}
            if record["type"]=="spawn":self.project.checkpoint();self.project.level["checkpoint"]=[x,y];return
            if record["type"]=="actor":record.update(entity_class=entry["class"],settings=copy.deepcopy(entry.get("defaults",{})))
            if record["type"]=="plate":record["name"]=record["id"]
            if record["type"]=="door":record.update(inputs=[],mode="any")
            self.project.add_object(record);self.object_id=record["id"];self.rebuild()
        elif self.program():
            from content.program import templates,insert_template
            self.project.checkpoint();root=next((n for n in self.graph()['nodes'] if n['id']==self.syntax_root),None)
            self.selected=insert_template(self.graph(),templates()[item],root.get('body_scope','') if root else '',(-self.pan[0]+30,-self.pan[1]+30))
        elif self.syntax():
            from editor.node_api import syntax_templates
            import uuid
            self.project.checkpoint();template=copy.deepcopy(syntax_templates()[item]);graph=self.graph()
            names={node["id"]:"syntax_"+uuid.uuid4().hex[:10] for node in template["nodes"]}
            def remap(value):
                if isinstance(value,list):return [remap(item) for item in value]
                if isinstance(value,dict):
                    if set(value)=={"node"}:return {"node":names[value["node"]]}
                    return {key:remap(item) for key,item in value.items()}
                return value
            for node in template["nodes"]:
                node["id"]=names[node["id"]];node["fields"]=remap(node["fields"]);node["editor"]={"native_x":30-self.pan[0],"native_y":30-self.pan[1]};graph["nodes"].append(node)
            graph.setdefault("groups",{}).update({name:names[key] for name,key in template.get("groups",{}).items()})
            self.selected=next(node for node in graph["nodes"] if node["id"]==names[template["root"]])
        elif not self.syntax():
            self.selected=self.project.add_node(item,(-self.pan[0]+30,-self.pan[1]+30),self.group)

    def append_statement(self):
        if self.program() and self.selected:
            from content.program import append_statement
            self.project.checkpoint();self.selected=append_statement(self.graph(),self.selected['id'],self.syntax_root);return
        if not self.syntax() or self.selected is None:return
        root=next(node for node in self.graph()["nodes"] if node["id"]==(self.syntax_root or self.graph()["root"]))
        if not isinstance(root.get("fields",{}).get("body"),list):raise ValueError("Open a function, class or module group")
        self.project.checkpoint();root["fields"]["body"].append({"node":self.selected["id"]})

    def new_function(self,name):
        if not name.isidentifier():raise ValueError("Use a valid function identifier")
        self.project.checkpoint();self.group="function:"+name
        graph=self.graph()
        if not graph["nodes"]:graph["nodes"]=[{"id":"entry","op":"event.function","editor":{"x":0,"y":0}}]
        self.syntax_root=None;self.pan=[20,20]

    def new_entity(self,name):
        if not name.isidentifier():raise ValueError("Use a valid identifier")
        root=self.project.path.parent.parent
        path=root/"entities"/(name.lower()+".timecat")
        if path.exists():raise ValueError("Definition exists")
        self.stack.append((self.project,self.group,self.syntax_root));self.project=create_entity(path,name);self.group="update";self.syntax_root=None;self.pan=[20,20]

    def new_level(self):
        from content.levels import level_files
        root=self.project.path.parent.parent;files=level_files(root/"levels");number=max(int(f.stem[5:]) for f in files)+1
        previous=max((read(f)["level"] for f in files if read(f)["level"].get("scene")!="origin"),key=lambda item:item["right"])
        left=previous["right"];identifier="custom_level_"+str(number)
        level={"id":identifier,"name":"New chamber","left":left,"right":left+200,"floor":previous["floor"],"checkpoint":[left+12,previous["floor"]+2],"objects":[{"id":identifier+"_floor","type":"block","x":left,"y":previous["floor"]-8,"width":200,"height":8,"timelines":["lab","moss"]}]}
        path=root/"levels"/("level"+str(number)+".timecat")
        write(path,{"format":"timecat","version":1,"kind":"level","module":"levels."+path.stem,"level":level,"graph":{"nodes":[],"links":[]},"editor":{}})
        self.open_path(path)

    def open_path(self,path):
        path=Path(path)
        if path.parent.name in ("levels","entities"):
            from content.files import ROOT as current_root
            if path.parent.parent.resolve()!=current_root:
                from content.projects import activate
                activate(path.parent.parent)
        self.projects[self.project.path.resolve()]=self.project
        self.project=self.projects.setdefault(path.resolve(),Project(path));self.group="graph" if self.project.level else "logic" if self.project.data.get("logic") else "update"
        self.syntax_root=None;self.selected=None;self.object_id=None;self.pan=[20,20];self.camera=None;self.rebuild()
        if self.project.level and self.project.level['id']=='rat_chase_6':
            from content.ownership import sources
            related=sources(self.project.level,self.project.path.parent)
            if related:
                source=related[0];self.stack.append((self.project,self.group,self.syntax_root));self.open_path(source['path']);self.group='logic';self.syntax_root=self.project.data['logic']['groups'][source['group']];self.arrange_nodes(False)

    def close(self):
        dirty=[project for project in self.projects.values() if project.dirty]
        if self.project.dirty and self.project not in dirty:dirty.append(self.project)
        if dirty:
            if self.ui:self.ui.confirm_unsaved(dirty)
            else:
                def finish(text):
                    if text.lower()=='save':
                        for project in dirty:project.save()
                    elif text.lower()!='discard':return
                    self.running=False
                self.prompt('Unsaved changes: save or discard','',finish)
        else:self.running=False

    def draw(self):
        pg=self.pg;world,area=self.regions();self.screen.fill((19,24,32))
        self.label("TimeCat  |  "+self.project.path.name+(" *" if self.project.dirty else "")+"  |  "+self.group,(12,7))
        if not self.ui:self.label("Ctrl+S save | Ctrl+O open | Tab graph | G groups | A nodes | E values | F5 play | F6 rebuild | Esc back",(12,30),small=True)
        oldclip=self.screen.get_clip();self.screen.set_clip(world)
        self.game.camera.viewport_width=max(30,world.w//6)
        self.game.camera.viewport_height=max(18,world.h//6)
        if self.game_view or self.playing:
            canvas,hint=self.game.render_frame();image=self.renderer.pixel_surface(canvas)
            self.screen.blit(pg.transform.scale(image,world.size),world)
        else:
            self.screen.fill((17,31,35),world)
            for x in range(world.x,world.right,24):pg.draw.line(self.screen,(29,45,49),(x,world.y),(x,world.bottom))
            for y in range(world.y,world.bottom,24):pg.draw.line(self.screen,(29,45,49),(world.x,y),(world.right,y))
        if not self.playing and self.project.level:
            for record in self.project.level["objects"]:
                if "x" not in record:continue
                x,y=self.world_screen(record["x"],record["y"]+record.get("height",5));right,bottom=self.world_screen(record["x"]+record.get("width",5),record["y"])
                rect=pg.Rect(x,y,max(3,right-x),max(3,bottom-y))
                if not self.game_view or record['id']==self.object_id:pg.draw.rect(self.screen,(255,211,113) if record["id"]==self.object_id else (81,130,151),rect,2 if record["id"]==self.object_id else 1)
                if record["id"]==self.object_id:self.label(record["id"],(rect.x,rect.y-17),small=True)
        if self.selected and self.selected.get("editor",{}).get("spatial"):
            axis=self.selected["editor"]["spatial"]["axis"];value=self.selected.get("inputs",{}).get("b",0);point=self.world_screen(value if axis=="x" else 0,value if axis=="y" else 0)
            pg.draw.line(self.screen,(100,185,255),(point[0],world.top) if axis=="x" else (world.left,point[1]),(point[0],world.bottom) if axis=="x" else (world.right,point[1]),3)
        self.screen.set_clip(oldclip)
        self.spatial.draw()
        if self.playing or self.timeline_panel and self.timeline_panel.preview and getattr(self.timeline_panel.preview.scene,'dialogue',None) is not None:
            self.renderer.screen=self.screen;self.renderer.viewport=world;self.renderer._popup(self.game)
        self.screen.set_clip(area);self.screen.fill((18,30,36),area)
        if not self.visible_nodes():self.label("Drag a world object here, or press A to add a node",(area.x+20,area.y+25),(140,172,159))
        visible=self.visible_nodes();rects={node["id"]:self.node_rect(node,index) for index,node in enumerate(visible)}
        links=self.graph().get("links",[])
        if self.syntax():
            links=[]
            for node in visible:
                for socket in self.node_ports(node):
                    value=node["fields"]
                    for part in socket.split("/"):value=value[int(part)] if isinstance(value,list) else value[part]
                    links.append({"from":[value["node"],"value"],"to":[node["id"],socket]})
        byid={node["id"]:node for node in visible}
        for link in links:
            a,b=link["from"][0],link["to"][0]
            if a in rects and b in rects:
                start=self.socket_positions(byid[a],rects[a],True).get(link["from"][1]);end=self.socket_positions(byid[b],rects[b],False).get(link["to"][1])
                if start and end:
                    color=COLORS.get(self.node_ports(byid[a],True).get(link["from"][1]),COLORS["any"])
                    mid=(start[0]+end[0])/2;pg.draw.lines(self.screen,color,False,[start,(mid,start[1]),(mid,end[1]),end],2)
        debug_active,debug_values=self.graph_debug()
        for node in visible:
            rect=rects[node["id"]]
            if not rect.colliderect(area):continue
            pg.draw.rect(self.screen,(48,56,71),rect,border_radius=5)
            pg.draw.rect(self.screen,(242,200,100) if node is self.selected else (128,223,156) if node['id'] in debug_active else (88,103,122),rect,2,border_radius=5)
            if node.get('breakpoint'):pg.draw.circle(self.screen,(235,105,113),(rect.right-12,rect.top+12),5)
            self.label(node.get('name',node["id"] if node["op"]=="entity.instance" else node["op"]).replace("syntax.","")[:27],(rect.x+8,rect.y+7),small=True)
            for output in (False,True):
                for socket,point in self.socket_positions(node,rect,output).items():
                    pg.draw.circle(self.screen,COLORS.get(self.node_ports(node,output)[socket],COLORS["any"]),(int(point[0]),int(point[1])),5)
                    text=socket[:18]
                    if output and (node['id'],socket) in debug_values:text=str(debug_values[(node['id'],socket)])[:18]
                    self.label(text,(point[0]-min(110,len(text)*7)-7 if output else point[0]+8,point[1]-7),small=True)
        self.screen.set_clip(oldclip)
        self.pg.draw.rect(self.screen,(31,48,52),(area.x,world.bottom,area.w,26))
        self.label("NODES  /  "+self.group,(area.x+10,world.bottom+5),small=True)
        self.pg.draw.line(self.screen,(97,132,118),(area.centerx-25,world.bottom+2),(area.centerx+25,world.bottom+2),3)
        if self.wire and self.wire[0] in rects:
            start=self.socket_positions(byid[self.wire[0]],rects[self.wire[0]],True).get(self.wire[1])
            if start:pg.draw.line(self.screen,(235,210,140),start,pg.mouse.get_pos(),2)
        self.label(("PLAY | " if self.playing else "EDIT | ")+self.status,(12,self.screen.get_height()-26),small=True)
        if self.palette is not None:
            panel=pg.Rect(70,88,self.screen.get_width()-140,self.screen.get_height()-150);pg.draw.rect(self.screen,(32,40,52),panel)
            self.label(self.palette+" > "+self.palette_filter,(90,102))
            for index,item in enumerate(self.palette_items()[self.palette_scroll:self.palette_scroll+(panel.h-55)//24]):self.label(item,(90,140+index*24))
        if self.input_text is not None:
            panel=pg.Rect(35,100,self.screen.get_width()-70,self.screen.get_height()-200);pg.draw.rect(self.screen,(34,43,56),panel)
            self.label(self.input_label,(50,113));self.label("Enter applies | Esc cancels | Ctrl+A clears | JSON values; edits stay in .timecat",(50,138),small=True)
            width=max(20,(panel.w-35)//9)
            for index in range(min((panel.h-65)//21,len(self.input_text)//width+1)):self.label(self.input_text[index*width:(index+1)*width],(50,170+index*21))
        if self.timeline_panel and self.group==self.timeline_panel.path:self.timeline_panel.draw()
        if self.ui:self.ui.draw()
        pg.display.flip()

    def tick(self, events=None, elapsed=None):
        if elapsed is None:elapsed=min(.1,self.clock.tick(60)/1000)
        if events is None:events=self.pg.event.get()
        for event in events:
            if event.type==self.pg.MOUSEBUTTONDOWN and event.button==1:
                previous=getattr(self,"_last_click",None);now=self.pg.time.get_ticks()
                event.clicks=2 if previous and now-previous[0]<350 and math.dist(event.pos,previous[1])<7 else 1
                self._last_click=(now,event.pos)
            try:
                if not self.ui or not self.ui.process(event):self.handle(event)
            except Exception as error:self.status=type(error).__name__+": "+str(error)
        if self.ui:self.ui.update(elapsed)
        if self.timeline_panel:
            if self.group!=self.timeline_panel.path:
                if self.timeline_panel.preview:self.timeline_panel.preview.close();self.rebuild()
                self.timeline_panel=None
            elif not self.ui or self.ui.modal is None:
                try:self.timeline_panel.tick(elapsed)
                except Exception as error:self.timeline_panel.playing=False;self.status='Timeline: '+str(error)
        self.keyboard.update(events if self.playing and self.input_text is None and (not self.ui or self.ui.modal is None) else [])
        if self.playing and self.input_text is None and (not self.ui or self.ui.modal is None):
            self.accumulator+=elapsed
            while self.accumulator>=1/120:
                try:self.game.update(1/120,self.keyboard.pressed_keys)
                except Exception as error:
                    self.playing=False;self.status='Graph paused: '+str(error);self.accumulator=0;break
                self.keyboard.pressed_keys.clear();self.accumulator-=1/120
        else:self.accumulator=0
        if self.ui:self.ui.refresh_panels()
        if self.playing and self.regions()[0].collidepoint(self.pg.mouse.get_pos()):self.keyboard.mouse_world=self.pick_world(self.pg.mouse.get_pos())
        else:self.keyboard.mouse_world=None
        self.draw()


def main(arguments=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",nargs="?",default=str(ROOT/"levels/level2.timecat"))
    parser.add_argument("--smoke-frames",type=int,default=0,help="Run a bounded native UI smoke test")
    options=parser.parse_args(arguments)
    try:import pygame
    except ImportError:raise SystemExit("The native editor needs pygame: python -m pip install pygame")
    path=Path(options.path)
    if not path.exists():
        from content.projects import release_project,activate
        root=release_project()
        if root:
            activate(root);path=root/"levels/level2.timecat"
    app=Editor(pygame,path)
    try:
        count=0
        while app.running:
            app.tick();count+=1
            if options.smoke_frames and count>=options.smoke_frames:break
    finally:pygame.quit()


if __name__=="__main__":main()
