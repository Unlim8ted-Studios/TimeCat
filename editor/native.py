"""Native Python world and typed-node editor using the actual game renderer."""

from engine.render.display import set_mode
import argparse
import copy
import json
import math
from pathlib import Path
import sys

from engine.content.files import ROOT, read, write, user_root
from engine.content.graph import NODES, ports
from engine.content.ir import unpack_literal
from editor.project import Project, definition_path, create_entity
from engine.content.ids import new_id
from engine.timing import STEP

COLORS={"execution":(230,237,232),"number":(164,212,129),"boolean":(236,129,148),"string":(204,155,229),
        "color":(142,185,245),"vector":(230,203,123),"entity":(122,209,215),"geometry":(233,169,113),
        "any":(179,191,196),"array":(159,183,231),"dictionary":(189,166,223)}


class Editor:
    def __init__(self, pygame, path, size=(1600,1000), screen=None):
        self.pg=pygame;pygame.display.init();pygame.font.init()
        self.screen=screen if screen is not None else set_mode(pygame,size,pygame.RESIZABLE)
        pygame.display.set_caption("TimeCat | Editor")
        from engine.content.assets import set_window_icon
        set_window_icon(pygame)
        self.font=pygame.font.SysFont('segoeui',14);self.small=pygame.font.SysFont('segoeui',12)
        path=Path(path)
        from engine.content.files import project_root
        root=project_root(path)
        if root:
            from editor.project_library import ensure_editable
            ensure_editable(root)
        if root and root!=ROOT:
            from engine.content.projects import activate
            activate(root)
        self.project=Project(path);self.projects={self.project.path.resolve():self.project};self.stack=[];self.group='graph' if self.project.level else 'logic' if self.project.data.get('logic') else next(iter(self.project.data.get('graphs',{})),'update');self.syntax_root=None
        self.world_owner=self.project if self.project.level else None
        self.preview_timeline="moss"
        self.game_view=False;self.preview_audio=False;self.exit_to_menu=False;self.nodes_visible=False
        self.snap=1.;self.selection=set();self.node_selection=set();self.play_from_cursor=False;self.play_mode="Pygame / terminal pixels";self.last_world_click=None;self.timeline_view="stacked"
        self.node_ratio=.52;self.sidebar_width=215;self.inspector_width=295
        self.toolbar_bottom=68
        self.pan=[20,20];self.zoom=1.;self.node_scroll=0;self.selected=None;self.object_id=None
        self.drag=None;self.wire=None;self.playing=False;self.status="Ready";self.running=True
        self.palette=None;self.palette_filter="";self.palette_scroll=0
        self.timeline_panel=None
        self.input_text=None;self.input_callback=None;self.input_label="";self.input_multiline=False
        self.clock=pygame.time.Clock();self.accumulator=0;self.watch_elapsed=0
        from editor.world_tools import SpatialTools
        self.spatial=SpatialTools(self)
        self.ui=None
        try:
            from editor.widgets import Widgets
            self.ui=Widgets(self)
        except ImportError:pass
        from engine.render.render_pygame import PygameInput, PygameRenderer
        self.keyboard=PygameInput(pygame);self.renderer=PygameRenderer(pygame,self.screen)
        self.camera=None;self._frame_level_pending=True;self.rebuild()
        if self.project.level and self.project.level['id']=='rat_chase_6':self.open_path(path)

    @property
    def display_level(self):
        return self.project.level or (self.world_owner.level if self.world_owner else None)

    def activate_world(self):
        if self.project.level or not self.world_owner:return
        self.stack.append((self.project,self.group,self.syntax_root))
        self.project=self.world_owner;self.group='graph';self.syntax_root=None;self.selected=None
        if self.ui and not self.spatial.map:self.ui.refresh_panels(force=True)

    def regions(self):
        w,h=self.screen.get_size()
        left=self.sidebar_width;right=w-self.inspector_width
        top=self.toolbar_bottom+33;width=max(250,right-left);height=h-top-35;split=top+int(height*(1-self.node_ratio))
        if not self.nodes_visible:return self.pg.Rect(left,top,width,max(120,height)),self.pg.Rect(left,h-32,width,0)
        reserve=235 if self.timeline_panel and self.group==self.timeline_panel.path else 0
        node_inspector=175 if w<1150 else 220
        return self.pg.Rect(left,top,width,max(120,split-top)),self.pg.Rect(left,split+(68 if width<760 else 36),max(150,width-node_inspector),max(60,h-split-(100 if width<760 else 68)-reserve))

    def rebuild(self):
        self._game_images={};self._scene_images={};self._drag_backgrounds={}
        self._preview_dirty=False
        from engine.level_regions import refresh_outline
        for project in self.projects.values():
            if project.level and (project.dirty or project is self.project):refresh_outline(project.level)
        from engine.scene_audio import SceneAudio
        SceneAudio.stop_music()
        if self.pg.mixer.get_init():self.pg.mixer.stop()
        with SceneAudio.silenced():self._rebuild()
        self.game._editor_muted=not self.preview_audio

    def _rebuild(self):
        """Preview buffers through the game engine, reloading definitions as needed."""
        import importlib
        import engine.entities as entities
        from engine.game import Game
        from engine.content.files import ROOT as current_root
        from engine.content.levels import read_document
        from engine.content.native import release_manifest
        from engine.content.modules import load_entities
        from engine.scene_audio import SceneAudio
        SceneAudio.stop_music()
        stamp=tuple((str(path),path.stat().st_mtime_ns) for path in sorted((current_root/'content/entities').rglob('*.timecat')))
        if hasattr(self,"_entity_stamp") and self._entity_stamp!=stamp:
            load_entities(vars(entities))
            if not release_manifest():
                for name in ("engine.particles","engine.effects","engine.mechanics","editor.level_data","engine.game"):
                    if name in sys.modules:importlib.reload(sys.modules[name])
                Game=sys.modules["engine.game"].Game
        self._entity_stamp=stamp
        for name,module in list(sys.modules.items()):
            source=getattr(module,"__timecat__",None)
            if source:
                stat=Path(source).stat()
                if getattr(module,'__timecat_revision__',None)!=(stat.st_mtime_ns,stat.st_size):importlib.reload(module)
        document=read_document(current_root/'content/levels')
        for project in self.projects.values():
            if project.level and project.path.parent.resolve()==(current_root/'content/levels').resolve():
                document["levels"]=[copy.deepcopy(project.level) if level["id"]==project.level["id"] else level for level in document["levels"]]
        level=self.project.level
        definition=None
        if level is None:
            definition=self.project.data.get("id")
            parent=next((project for project,_,_ in reversed(self.stack) if project.level),None) or self.world_owner
            if parent:level=parent.level
            else:
                from editor.entity_catalog import CATALOG
                level=next((level for level in document["levels"] if any(record.get("entity_class",CATALOG.get(record["type"],{}).get("class"))==definition for record in level["objects"])),document["levels"][0])
        custom=document.get('campaign')=='custom'
        self.game=Game(self.keyboard,100,54,level_builder=lambda game:None)
        if custom:
            from engine.content.campaign import CampaignSession
            self.game.dungeon=CampaignSession(self.game,document);self.game.enter_stage('dungeon')
            self.game.dungeon.puzzles.respawn(self.game,tuple(level['checkpoint']));self.game.dungeon.locate(self.game)
            self.game.dungeon.timeline=self.preview_timeline;self.apply_preview_timeline(self.preview_timeline)
        elif level.get("scene")=="origin":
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
        if level.get('scene')=='origin':self.game.player.sleep_amount=0;self.game.enter_stage('hike')
        from editor.debugging import has_breakpoints
        self._armed_breakpoints=any(has_breakpoints(project.data) for project in self.projects.values())
        self.game._timecat_debug_enabled=self.nodes_visible or self._armed_breakpoints
        self.game.camera.x=level["checkpoint"][0]-30;self.game.camera.y=level["checkpoint"][1]-10
        if self.camera:self.game.camera.x,self.game.camera.y,self.game.camera.zoom=self.camera
        self.status="Engine preview rebuilt"
        if self.selected:self.selected=next((node for node in self.graph().get('nodes',[]) if node['id']==self.selected['id']),None)
        if self.ui:self.ui.inspector_stamp=None;self.ui.refresh_panels()

    def follow_game(self,game):
        """Keep the workshop on the room currently being played without dropping drafts."""
        from engine.content.files import ROOT as root
        level=getattr(getattr(game,'dungeon',None),'active_data',None)
        identifier=level['id'] if level else 'origin'
        if self.display_level and self.display_level['id']==identifier:return
        from engine.content.levels import level_files
        path=next((path for path in level_files(root/'content/levels') if read(path)['level']['id']==identifier),None)
        if path:self.open_path(path)

    def watch_files(self,elapsed):
        self.watch_elapsed+=elapsed
        blocked=self.ui and (self.ui.modal is not None or self.ui.art is not None and not self.ui.art.closed)
        if self.watch_elapsed<1 or self.playing or blocked:return
        self.watch_elapsed=0
        from engine.content.files import revision
        projects=[self.project]
        if self.world_owner and self.world_owner is not self.project:projects.append(self.world_owner)
        for project in projects:
            stamp=revision(project.path)
            if stamp==project.revision:continue
            if project.dirty:
                self.status='External .timecat edits detected; Save merges independent changes.'
                continue
            replacement=Project(project.path);self.projects[project.path.resolve()]=replacement
            if project is self.project:self.project=replacement
            if project is self.world_owner:self.world_owner=replacement
            self.camera=(self.game.camera.x,self.game.camera.y,self.game.camera.zoom)
            if self.spatial.map:
                self._preview_dirty=True
                if self.ui:self.ui.refresh_panels(force=True)
            else:self.rebuild()
            if self.selected:self.selected=next((node for node in self.graph()['nodes'] if node['id']==self.selected['id']),None)
            self.status='Reloaded external changes: '+project.path.name

    def save_all(self):
        if self.ui:self.ui.flush_fields(strict=True)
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

    def program(self):return self.graph().get('format')=='timecat.program'

    def visible_nodes(self):
        graph=self.graph();nodes=graph.get("nodes",[])
        if self.program():
            from engine.content.organization import view_nodes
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
                from engine.content.graph import ENTITY_PORTS
                signature=getattr(self,'_entity_stamp',None)
                if getattr(self,'_port_stamp',None)!=signature:
                    from editor.node_api import catalog
                    from types import SimpleNamespace
                    self._port_definitions={item['id']:item for item in catalog(SimpleNamespace(art_path=self.project.root/'content/entities'))}
                    self._port_stamp=signature
                definition=self._port_definitions.get(node.get('definition'),{})
                edited=next((project.data for project in self.projects.values() if project.data.get('id')==node.get('definition')),None)
                if edited:definition={**definition,'properties':edited.get('properties',edited.get('public',{}).get('properties',{}))}
                result={'entity':'entity','position':'vector','x':'number','y':'number'}
                for name,property in {**definition.get('properties',{}),**node.get('sockets',{})}.items():
                    if name not in ('game','world','encounter','player'):
                        result[name]=ENTITY_PORTS.get(name,property if isinstance(property,str) else property.get('type','any'))
                base=definition.get('base_definition') or node.get('definition')
                if base in ('plate','PressurePlate','ExampleButton'):result['pressed']='boolean'
                if base in ('door','Door','ExampleDoor'):result['open']='boolean'
                if base in ('piston','Piston'):result['powered' if output else 'signal']='boolean'
                for link in self.graph().get('links',[]):
                    endpoint=link['from' if output else 'to']
                    if endpoint[0]==node['id']:result[endpoint[1]]=ENTITY_PORTS.get(endpoint[1],'any')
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
            x,y=pos.get("x",0),pos.get("web_y",pos.get("y",0))
        height=max(92,58+max(len(self.node_ports(node)),len(self.node_ports(node,True)))*22)
        return self.pg.Rect(area.x+(x+self.pan[0])*self.zoom,area.y+(y+self.pan[1])*self.zoom,250*self.zoom,height*self.zoom)

    def socket_positions(self,node,rect,output):
        return {name:(rect.right if output else rect.left,rect.y+(49+index*22)*self.zoom)
                for index,name in enumerate(self.node_ports(node,output))}

    def copy_nodes(self):
        graph=self.graph();identifiers=set(self.node_selection or ({self.selected['id']} if self.selected else set()))
        chosen=[n for n in graph['nodes'] if n['id'] in identifiers]
        scopes={n['body_scope'] for n in chosen if 'body_scope' in n}
        while scopes:
            added=[n for n in graph['nodes'] if n.get('scope') in scopes and n['id'] not in identifiers]
            if not added:break
            chosen.extend(added);identifiers.update(n['id'] for n in added);scopes.update(n['body_scope'] for n in added if 'body_scope' in n)
        self.node_clipboard=copy.deepcopy({'nodes':chosen,'links':[edge for edge in graph.get('links',[]) if edge['from'][0] in identifiers and edge['to'][0] in identifiers],'program':self.program()})

    def paste_nodes(self):
        clipboard=getattr(self,'node_clipboard',None)
        if not clipboard or clipboard['program']!=self.program():return
        nodes=copy.deepcopy(clipboard['nodes']);identifiers={n['id']:new_id('node') for n in nodes}
        identifiers.update({n['body_scope']:new_id('scope') for n in nodes if 'body_scope' in n})
        def remap(value):
            if isinstance(value,dict):return {k:remap(v) for k,v in value.items()}
            if isinstance(value,list):return [remap(v) for v in value]
            if isinstance(value,str):return identifiers.get(value,value)
            return value
        nodes=remap(nodes);self.project.checkpoint()
        for node in nodes:
            position=node.setdefault('editor',{});position['x']=position.get('x',0)+30;position['y']=position.get('web_y',position.get('y',0))+30
            position['web_y']=position['y'];position['in_graph']=True
        self.graph()['nodes'].extend(nodes);self.graph().setdefault('links',[]).extend(remap(clipboard['links']))
        self.node_selection={n['id'] for n in nodes};self.selected=nodes[0] if nodes else None

    def draw_link(self,start,end,color):
        distance=max(45,abs(end[0]-start[0])*.5)
        a=(start[0]+distance,start[1]);b=(end[0]-distance,end[1])
        vertices=[]
        for index in range(25):
            t=index/24;u=1-t
            vertices.append((u**3*start[0]+3*u*u*t*a[0]+3*u*t*t*b[0]+t**3*end[0],u**3*start[1]+3*u*u*t*a[1]+3*u*t*t*b[1]+t**3*end[1]))
        self.pg.draw.lines(self.screen,color,False,vertices,2)

    def label(self,text,pos,color=(210,218,225),small=False,scale=1):
        cache=getattr(self,'_label_cache',{})
        key=(str(text),str(color),small,round(scale,3))
        image=cache.get(key)
        if image is None:
            image=(self.small if small else self.font).render(str(text),True,color)
            if scale!=1:image=self.pg.transform.smoothscale(image,(max(1,round(image.get_width()*scale)),max(1,round(image.get_height()*scale))))
            if len(cache)>4096:cache.clear()
            cache[key]=image;self._label_cache=cache
        self.screen.blit(image,pos)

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
        heights={node["id"]:max(92,58+max(len(self.node_ports(node)),len(self.node_ports(node,True)))*22) for node in visible}
        arrange_graph(graph,heights=heights)
        if self.syntax():
            for node in visible:node["editor"].update(native_x=node["editor"]["x"],native_y=node["editor"]["y"])
        area=self.regions()[1]
        right=max(node["editor"]["x"]+250 for node in visible);top=max(node["editor"]["y"]+heights[node["id"]] for node in visible)
        self.zoom=max(.65,min(1,(area.w-50)/max(1,right),(area.h-45)/max(1,top)))
        self.pan=[20/self.zoom,20/self.zoom]

    def prompt(self,label,value,callback,multiline=False):
        if self.ui:
            self.ui.prompt(label,value,callback,multiline);return
        self.input_label=label;self.input_text=value;self.input_callback=callback;self.input_multiline=multiline
        self.pg.key.start_text_input()

    def properties(self,node):
        if self.ui:
            self.ui.refresh_inspector();return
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
        if self.ui:
            self.ui.refresh_inspector();return
        def apply(text):
            value=json.loads(text);self.project.checkpoint();record.clear();record.update(value);self.rebuild()
        self.prompt("Instance properties (JSON)",json.dumps(record,ensure_ascii=False),apply,True)

    def selected_object(self):
        return next((record for record in (self.display_level or {}).get("objects",[]) if record["id"]==self.object_id),None)

    def open_definition(self,record):
        from editor.entity_catalog import CATALOG
        name=record.get("definition",record.get("entity_class",CATALOG.get(record["type"],{}).get("class",record["type"])))
        path=definition_path(name,self.project.root)
        if path is None:raise ValueError("No editable definition for "+str(name))
        self.stack.append((self.project,self.group,self.syntax_root))
        self.projects[self.project.path.resolve()]=self.project
        if self.project.level:self.world_owner=self.project
        canonical=path.resolve()
        if canonical not in self.projects:self.projects[canonical]=Project(path)
        self.project=self.projects[canonical];
        if self.project.level:self.world_owner=self.project
        self.group=next(iter(self.project.data.get("graphs",{})),"logic" if self.project.data.get("logic") else "update")
        self.syntax_root=None;self.pan=[20,20];self.selected=None

    def pick_world(self,pos):
        area,timeline=self.pane_at(pos);camera=self.game.camera
        self.preview_timeline=timeline
        return camera.x+(pos[0]-area.x)/area.w*camera.visible_width,camera.y+(area.bottom-pos[1])/area.h*camera.visible_height

    def world_screen(self,x,y):
        area=getattr(self,'_pane_area',None) or self.pane_at(self.pg.mouse.get_pos())[0];camera=self.game.camera
        return area.x+(x-camera.x)/camera.visible_width*area.w,area.bottom-(y-camera.y)/camera.visible_height*area.h

    def handle(self,event):
        pg=self.pg
        if event.type==pg.QUIT:self.close();return
        if event.type==pg.VIDEORESIZE:self.screen=set_mode(pg,(max(900,event.w),max(540,event.h)),pg.RESIZABLE);return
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
        if getattr(self.spatial,'drag',None) and event.type in (pg.MOUSEMOTION,pg.MOUSEBUTTONUP):
            if self.spatial.process(event):return
        if self.timeline_panel and self.group==self.timeline_panel.path and self.timeline_panel.process(event):return
        if self.spatial.process(event):return
        if event.type==pg.KEYDOWN:
            ctrl=event.mod&pg.KMOD_CTRL
            if ctrl and event.key==pg.K_c and getattr(self,'focus','world')=='nodes':self.copy_nodes()
            elif ctrl and event.key==pg.K_v and getattr(self,'focus','world')=='nodes':self.paste_nodes()
            elif ctrl and event.key==pg.K_a and getattr(self,'focus','world')=='nodes':self.node_selection={n['id'] for n in self.visible_nodes()}
            elif ctrl and event.key==pg.K_a and self.project.level:
                self.selection={r['id'] for r in self.project.level['objects']};self.object_id=next(iter(self.selection),None)
            elif ctrl and event.key==pg.K_s:self.save_all()
            elif ctrl and event.key==pg.K_b and self.selected and not self.syntax():
                self.project.checkpoint();self.selected['breakpoint']=not self.selected.get('breakpoint',False);self.status='Breakpoint '+('enabled' if self.selected['breakpoint'] else 'disabled')+'; F5 saves and starts debugging'
            elif ctrl and event.key==pg.K_z:
                from editor.map_selection import history
                if not history(self.spatial):self.project.undo()
                self.camera=(self.game.camera.x,self.game.camera.y,self.game.camera.zoom)
                self.rebuild()
            elif ctrl and event.key==pg.K_y:
                from editor.map_selection import history
                if not history(self.spatial,redo=True):self.project.redo()
                self.camera=(self.game.camera.x,self.game.camera.y,self.game.camera.zoom)
                self.rebuild()
            elif ctrl and event.key==pg.K_o:
                self.prompt("Open .timecat path",str(self.project.path),lambda text:self.open_path(text))
            elif event.key==pg.K_F5:
                if self.ui:self.ui.stop() if self.playing else self.ui.play()
                else:self.project.save();self.rebuild();self.playing=not self.playing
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
                if self.object_id and getattr(self,'focus','world')=='world':self.spatial.delete()
                elif self.selected:
                    self.project.checkpoint();graph=self.graph();identifier=self.selected["id"]
                    identifiers=self.node_selection or {identifier}
                    graph["nodes"]=[node for node in graph["nodes"] if node["id"] not in identifiers]
                    graph["links"]=[link for link in graph["links"] if not identifiers.intersection((link["from"][0],link["to"][0]))];self.selected=None;self.node_selection=set()
                elif self.object_id:
                    self.project.checkpoint();self.project.level["objects"]=[r for r in self.project.level["objects"] if r["id"]!=self.object_id]
                    from engine.content.levels import placement_graph
                    self.project.data["graph"]=placement_graph(self.project.level,self.graph());self.object_id=None;self.rebuild()
            elif event.key==pg.K_ESCAPE:
                self.wire=None;self.drag=None
                if self.stack:self.project,self.group,self.syntax_root=self.stack.pop();self.pan=[20,20];self.selected=None
                else:self.playing=False
        if self.playing:
            if event.type==pg.MOUSEWHEEL:
                world,_=self.regions()
                if world.collidepoint(getattr(event,'pos',pg.mouse.get_pos())):
                    self.game.camera.zoom=max(.25,min(12,self.game.camera.zoom*(.9**event.y)))
            return
        world,graph_area=self.regions()
        if event.type==pg.MOUSEWHEEL:
            mouse=pg.mouse.get_pos()
            if graph_area.collidepoint(mouse):
                before=self.zoom;self.zoom=max(.12,min(2,self.zoom*(1.1**event.y)))
                self.pan[0]+=(mouse[0]-graph_area.x)*(1/self.zoom-1/before)
                self.pan[1]+=(mouse[1]-graph_area.y)*(1/self.zoom-1/before)
            elif world.collidepoint(mouse):
                before=self.pick_world(mouse);self.game.camera.zoom=max(.1,min(12,self.game.camera.zoom*(.9**event.y)));after=self.pick_world(mouse)
                self.game.camera.x+=before[0]-after[0];self.game.camera.y+=before[1]-after[1]
        if event.type==pg.MOUSEBUTTONDOWN:
            if self.nodes_visible and event.button==1 and world.bottom<=event.pos[1]<=graph_area.top and world.left<=event.pos[0]<=world.right:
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
                                    if self.ui:
                                        for link in list(self.graph().get('links',[])):
                                            if link['to']==[node['id'],socket]:self.ui.disconnect_node_link(link)
                                    else:
                                        self.project.checkpoint()
                                        self.graph()['links']=[link for link in self.graph().get('links',[]) if link['to']!=[node['id'],socket]]
                                return
                    if rect.collidepoint(event.pos):
                        self.focus='nodes'
                        if pg.key.get_mods()&pg.KMOD_SHIFT:
                            if node['id'] in self.node_selection:self.node_selection.remove(node['id'])
                            else:self.node_selection.add(node['id'])
                        elif node['id'] not in self.node_selection:self.node_selection={node['id']}
                        self.selected=node;self.object_id=node.get("entity",node["id"]) if node["op"]=="entity.instance" else None
                        if getattr(event,"clicks",1)>=2:
                            if self.syntax() or self.program() and 'body_scope' in node:self.syntax_root=node["id"];self.pan=[20,20];self.arrange_nodes(False)
                            elif node["op"]=="entity.instance":
                                self.object_id=node.get("entity",node["id"]);record=self.selected_object()
                                if record:self.open_definition(record)
                            elif node['op']=='cutscene.definition':
                                self.stack.append((self.project,self.group,self.syntax_root))
                                self.group='cutscene:'+node['id'];self.syntax_root=None;self.selected=None;self.arrange_nodes(False)
                                sequence=node['implementation'].get('cutscene')
                                if sequence:
                                    self.group='cutscene:'+node['id']+':'+sequence['graph']
                                    self.open_timeline(next(item for item in self.graph()['nodes'] if item['id']==sequence['timeline']))
                            elif node['op']=='story.reference':
                                self.open_story_source(node)
                            elif node['op']=='timeline':self.open_timeline(node)
                            else:self.properties(node)
                        else:self.project.checkpoint();self.drag=("node",node,event.pos)
                        return
                self.focus='nodes';self.selected=None
                if not pg.key.get_mods()&pg.KMOD_SHIFT:self.node_selection=set()
                self.drag=('node_marquee',event.pos,event.pos,set(self.node_selection))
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
                for item in self.visible_nodes():
                    if item['id'] not in self.node_selection:continue
                    pos=item.setdefault('editor',{});xkey,ykey=('native_x','native_y') if self.syntax() else ('x','y')
                    pos[xkey]=pos.get(xkey,0)+event.rel[0]/self.zoom;pos[ykey]=pos.get('web_y',pos.get(ykey,0))+event.rel[1]/self.zoom
                    if not self.syntax():pos['web_y']=pos[ykey]
            elif mode=='node_marquee':
                start,_,originals=self.drag[1:];self.drag=('node_marquee',start,event.pos,originals)
                rectangle=pg.Rect(min(start[0],event.pos[0]),min(start[1],event.pos[1]),abs(start[0]-event.pos[0]),abs(start[1]-event.pos[1]))
                self.node_selection=originals|{node['id'] for index,node in enumerate(self.visible_nodes()) if rectangle.contains(self.node_rect(node,index))}
            elif mode=="object":
                wx,wy=self.pick_world(event.pos);self.drag[1]["x"]=round(wx-self.drag[2],2);self.drag[1]["y"]=round(wy-self.drag[3],2)
            elif mode=="boundary":
                wx,wy=self.pick_world(event.pos);axis=self.selected["editor"]["spatial"]["axis"]
                self.selected["inputs"]["b"]=round(wx if axis=="x" else wy,3)
        if event.type==pg.MOUSEBUTTONUP:
            if self.wire and event.button==1 and graph_area.collidepoint(event.pos):
                for index,node in enumerate(self.visible_nodes()):
                    for socket,point in self.socket_positions(node,self.node_rect(node,index),False).items():
                        if math.dist(point,event.pos)<10:
                            if self.syntax():self.syntax_connect(node,socket,self.wire[0])
                            else:self.project.connect(self.wire,(node['id'],socket),self.group)
                            self.wire=None;self.drag=None;return
            if self.drag and self.drag[0]=="object":self.camera=(self.game.camera.x,self.game.camera.y,self.game.camera.zoom);self.rebuild()
            self.drag=None

    def syntax_connect(self,node,socket,identifier):
        graph=self.graph();self.project.checkpoint();parts=socket.split("/");target=node["fields"]
        for part in parts[:-1]:target=target[int(part)] if isinstance(target,list) else target[part]
        key=int(parts[-1]) if isinstance(target,list) else parts[-1];old=target[key];target[key]={"node":identifier}
        try:
            from engine.content.ir import decode
            decode(graph)
        except Exception:
            target[key]=old;raise

    def palette_items(self):
        if self.palette=='scripts':
            from engine.content.ownership import sources
            owner=self.project if self.project.level else next((p for p,_,_ in reversed(self.stack) if p.level),None)
            self.script_sources=sources(owner.level,owner.path.parent) if owner else []
            items=[source['group'] for source in self.script_sources]
        elif self.palette=="groups":items=sorted(self.graph().get("groups",{}))
        elif self.palette=="objects":
            from editor.entity_catalog import catalog
            self.catalog=catalog();items=[entry["label"] for entry in self.catalog]
        elif self.program():
            from engine.content.program import templates
            items=sorted(templates())
        elif self.syntax():
            from editor.node_api import syntax_templates
            items=sorted(syntax_templates())
        else:items=sorted((key for key in NODES if key not in ("story.reference","cutscene.definition")),key=lambda key:(NODES[key]["category"],key))
        from editor.search import matches
        return [item for item in items if matches(self.palette_filter,item)]

    def open_story_source(self,source):
        self.stack.append((self.project,self.group,self.syntax_root))
        path=Path(source['path']) if source.get('path') else self.project.path.parent/source['source']
        if self.project.path.resolve()!=path.resolve():self.open_path(path)
        cutscene=source.get('cutscene') or source.get('source_cutscene')
        group=source.get('group') or source.get('source_group')
        component,_,method=(group or '').partition('.')
        if component in self.project.data.get('classes',{}) and method in self.project.data['classes'][component]['graphs']:
            self.group='class:'+component+':'+method;self.syntax_root=None
            self.selected=None;self.arrange_nodes(False);return
        if group in self.project.data.get('functions',{}):
            self.group='module:'+group;self.syntax_root=None
            self.selected=None;self.arrange_nodes(False);return
        self.group='cutscene:'+cutscene if cutscene else 'logic'
        if cutscene:
            definition=next(node['implementation'] for node in self.project.data['graph']['nodes'] if node['id']==cutscene)
            if definition.get('blueprint'):
                method=source.get('method') or group.rsplit('.',1)[-1]
                if method not in definition['graphs']:raise ValueError('Unknown authored cutscene graph: '+method)
                self.group+=':'+method;self.syntax_root=None
            else:self.syntax_root=self.graph()['groups'][group]
        else:self.syntax_root=self.graph()['groups'][group]
        self.selected=None;self.arrange_nodes(False)

    def choose_palette(self,item):
        if self.palette=='scripts':
            source=next(s for s in self.script_sources if s['group']==item)
            self.open_story_source(source)
        elif self.palette=="groups":self.syntax_root=self.graph()["groups"][item];self.pan=[20,20]
        elif self.palette=="objects":
            entry=next(e for e in self.catalog if e["label"]==item)
            x,y=getattr(self,"place_at",self.project.level["checkpoint"])
            if entry['kind']=='spawn':self.project.checkpoint();self.project.level['checkpoint']=[x,y];return
            from editor.object_factory import make_object
            record=make_object(entry,self.spatial.snap(x),self.spatial.snap(y),self.preview_timeline,self.project.level)
            self.project.add_object(record);self.spatial.select(record);self.rebuild()
        elif self.program():
            from engine.content.program import templates,insert_template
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
            from engine.content.program import append_statement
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
        root=self.project.root
        path=root/'content/entities'/(name.lower()+".timecat")
        if path.exists():raise ValueError("Definition exists")
        self.stack.append((self.project,self.group,self.syntax_root));self.project=create_entity(path,name);self.group="update";self.syntax_root=None;self.pan=[20,20]

    def new_level(self):
        from engine.content.levels import level_files
        root=self.project.root;files=level_files(root/'content/levels');number=max(int(f.stem[5:]) for f in files)+1
        previous=max((read(f)["level"] for f in files if read(f)["level"].get("scene")!="origin"),key=lambda item:item["right"])
        left=previous["right"];identifier="custom_level_"+str(number)
        level={"id":identifier,"name":"New level","left":left,"right":left+200,"floor":previous["floor"],"checkpoint":[left+12,previous["floor"]+2],"objects":[{"id":identifier+"_floor","type":"block","x":left,"y":previous["floor"]-8,"width":200,"height":8,"timelines":["lab","moss"]}]}
        from engine.level_regions import defaults
        level['section']=defaults(level)
        path=root/'content/levels'/("level"+str(number)+".timecat")
        write(path,{"format":"timecat","version":1,"kind":"level","module":"levels."+path.stem,"level":level,"graph":{"nodes":[],"links":[]},"editor":{}})
        self.open_path(path)

    def open_path(self,path,rebuild=True):
        path=Path(path)
        self._frame_level_pending=True
        if not rebuild and path.resolve()==self.project.path.resolve():return
        from engine.content.files import project_root
        root=project_root(path)
        if root:
            from editor.project_library import ensure_editable
            ensure_editable(root)
        canonical=path.resolve()
        if canonical not in self.projects:self.projects[canonical]=Project(path,geometry_only=not rebuild)
        self.project=self.projects[canonical];
        if self.project.level:self.world_owner=self.project
        self.group="graph" if self.project.level else "logic" if self.project.data.get("logic") else next(iter(self.project.data.get("graphs",{})),"update")
        self.syntax_root=None;self.selected=None;self.object_id=None;self.selection=set();self.pan=[20,20]
        if rebuild:self.camera=None;self.rebuild()
        else:
            self._preview_dirty=True
            if self.ui and not self.spatial.map:self.ui.refresh_panels(force=True)

    def main_menu(self):
        self.exit_to_menu=True
        self.close()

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

    def world_panes(self):
        area=self.regions()[0]
        if self.timeline_view=='stacked' and not self.playing:
            half=area.h//2
            return [(self.pg.Rect(area.x,area.y,area.w,half-1),'moss'),
                    (self.pg.Rect(area.x,area.y+half+1,area.w,area.h-half-1),'lab')]
        return [(area,self.preview_timeline)]

    def pane_at(self,pos):
        return next(((area,timeline) for area,timeline in self.world_panes() if area.collidepoint(pos)),self.world_panes()[0])

    def apply_preview_timeline(self,timeline):
        if self.playing:return
        scene=self.game.dungeon
        if scene is None:return
        from editor.visibility import apply_preview
        apply_preview(self.game,timeline)
        for block in scene.puzzles.blocks:block.enabled=timeline in block.timelines
        for box in scene.puzzles.boxes:box.enabled=not box.timebox or box.timeline==timeline
        for piston in scene.puzzles.pistons:
            piston.enabled=timeline in piston.timelines;piston.x,piston.y=piston.target_pose()
        scene.puzzles.refresh()

    def draw_viewport(self,world,timeline):
        pg=self.pg
        oldclip=self.screen.get_clip();self.screen.set_clip(world)
        self._pane_area=world;self.preview_timeline=timeline
        if self.playing:
            self.game.camera.viewport_height=36
            self.game.camera.viewport_width=max(1,round(36*world.w/max(1,world.h)))
        else:
            self.game.camera.viewport_width=max(30,world.w//6)
            self.game.camera.viewport_height=max(18,world.h//6)
        if not self.playing and getattr(self,"_frame_level_pending",False):
            from editor.framing import frame_level
            if self.display_level:frame_level(self.game.camera,self.display_level)
            self._frame_level_pending=False
        if not self.playing:
            from engine.level_regions import update as update_sections
            update_sections(self.game,editor_preview=True)
            self.apply_preview_timeline(timeline)
            from editor.preview_effects import advance
            now=pg.time.get_ticks();clock=getattr(self,'_effects_preview_clock',{})
            tick=clock.get((id(self.game),timeline),now-100)
            advance(self.game,min(.25,max(0,(now-tick)/1000)),timeline)
            self._effects_preview_clock={(id(self.game),timeline):now,**{key:value for key,value in clock.items() if key[0]==id(self.game) and key[1]!=timeline}}
        if self.game_view or self.playing:
            # HTML refreshes the live engine preview at 180 ms intervals. Keep
            # expensive scene lighting out of ordinary UI-only redraws here too.
            key=(id(self.game),timeline,self.game.camera.x,self.game.camera.y,self.game.camera.zoom,self.game.camera.viewport_width,self.game.camera.viewport_height)
            cache=getattr(self,'_game_images',{})
            previous=cache.get(timeline);now=pg.time.get_ticks()
            if not self.playing and previous and previous[0]==key and now-previous[1]<(33 if self.game.particle_systems else 180):
                image=previous[2]
            else:
                elapsed=self.game.elapsed_time
                tracing=self.game._timecat_debug_enabled
                if self.playing and not getattr(self,'_armed_breakpoints',False) and 'draw' not in self.group:
                    self.game._timecat_debug_enabled=False
                if not self.playing:self.game.elapsed_time=now/1000
                try:
                    self.apply_preview_timeline(timeline)
                    canvas,hint=self.renderer.frame(self.game,size=world.size);image=self.renderer.pixel_surface(canvas)
                finally:
                    self.game._timecat_debug_enabled=tracing
                    if not self.playing:self.game.elapsed_time=elapsed
                cache[timeline]=(key,now,image);self._game_images=cache
            self.screen.blit(pg.transform.scale(image,world.size),world)
        else:
            from editor.scene_view import draw_scene
            key=(id(self.game),timeline,world.size,self.game.camera.x,self.game.camera.y,self.game.camera.zoom,self.game.camera.viewport_width,self.game.camera.viewport_height,self.project.edit_version)
            cache=getattr(self,'_scene_images',{})
            cached=cache.get(timeline)
            spatial_drag=self.spatial.drag
            moving_geometry=(self.drag and self.drag[0] in ('object','boundary')) or (spatial_drag and spatial_drag[0] in ('objects','resize','wire_point','vertex','bounds'))
            if spatial_drag and spatial_drag[0]=='objects':
                # The room is static while selected objects move. Rasterize it
                # once without those objects, then paint only the moving layer.
                moving=set(spatial_drag[1]);drag_key=(key,id(spatial_drag[1]))
                backgrounds=getattr(self,'_drag_backgrounds',{})
                previous=backgrounds.get(timeline)
                if not previous or previous[0]!=drag_key:
                    self.apply_preview_timeline(timeline)
                    draw_scene(self,world,exclude=moving)
                    previous=(drag_key,self.screen.subsurface(world).copy())
                    backgrounds[timeline]=previous;self._drag_backgrounds=backgrounds
                self.screen.blit(previous[1],world)
                draw_scene(self,world,only=moving,background=False)
            elif moving_geometry or not cached or cached[0]!=key:
                self.apply_preview_timeline(timeline)
                draw_scene(self,world)
                cache[timeline]=(key,self.screen.subsurface(world).copy());self._scene_images=cache
            else:self.screen.blit(cached[1],world)
        if not self.game_view and not self.playing:
            from editor.preview_effects import draw_particles
            draw_particles(self,timeline)
        if not self.playing and self.display_level:
            for record in self.display_level["objects"]:
                from editor.visibility import visible
                if "x" not in record or not visible(record,self.preview_timeline,self.display_level):continue
                x,y=self.world_screen(record["x"],record["y"]+record.get("height",5));right,bottom=self.world_screen(record["x"]+record.get("width",5),record["y"])
                rect=pg.Rect(x,y,max(3,right-x),max(3,bottom-y))
                if record['id']==self.object_id:pg.draw.rect(self.screen,(255,211,113) if record["id"]==self.object_id else (81,130,151),rect,2 if record["id"]==self.object_id else 1)
                if record["id"]==self.object_id:self.label(record["id"],(rect.x,rect.y-17),small=True)
        if self.selected and self.selected.get("editor",{}).get("spatial"):
            axis=self.selected["editor"]["spatial"]["axis"];value=self.selected.get("inputs",{}).get("b",0);point=self.world_screen(value if axis=="x" else 0,value if axis=="y" else 0)
            pg.draw.line(self.screen,(100,185,255),(point[0],world.top) if axis=="x" else (world.left,point[1]),(point[0],world.bottom) if axis=="x" else (world.right,point[1]),3)
        self.screen.set_clip(oldclip)
        self.spatial.draw()
        if not self.playing:
            from editor.level_boundary import draw as draw_sections
            draw_sections(self)
        if self.playing:
            self.renderer.screen=self.screen;self.renderer.viewport=world;self.renderer._popup(self.game)
        self.screen.set_clip(world)
        if not self.playing:
            self.label('November 11 / Past' if timeline=='lab' else 'November 12 / Present',(world.x+10,world.y+8),(217,231,223),small=True)
        self.screen.set_clip(oldclip)
        self._pane_area=None

    def draw(self):
        if self.display_level and not self.playing:
            from engine.level_regions import refresh_outline
            refresh_outline(self.display_level)
        pg=self.pg;world,area=self.regions();oldclip=self.screen.get_clip();self.screen.fill((17,27,29))
        self.label("TimeCat / Level workshop",(16,16),(217,231,223))
        if not self.ui:self.label("Ctrl+S save | Ctrl+O open | Tab graph | G groups | A nodes | E values | F5 play | F6 rebuild | Esc back",(12,30),small=True)
        if self.spatial.map:
            self.spatial.draw()
        else:
            if getattr(self,'_preview_dirty',False):self.rebuild()
            active=self.preview_timeline
            for pane,timeline in self.world_panes():self.draw_viewport(pane,timeline)
            self.preview_timeline=active
        moving_room=self.spatial.map
        if self.nodes_visible and moving_room:
            cached=getattr(self,'_last_node_image',None)
            if cached is not None:self.screen.blit(pg.transform.scale(cached,area.size),area)
        if self.nodes_visible and not moving_room:
            self.screen.set_clip(area);self.screen.fill((16,27,32),area)
            if self.nodes_visible:
                step=max(5,round(24*self.zoom))
                grid_key=(area.size,step)
                if getattr(self,'_grid_key',None)!=grid_key:
                    grid=pg.Surface((area.w+step,area.h+step));grid.fill((16,27,32))
                    for x in range(0,grid.get_width(),step):
                        for y in range(0,grid.get_height(),step):grid.set_at((x,y),(40,57,64))
                    self._grid_image=grid;self._grid_key=grid_key
                self.screen.blit(self._grid_image,(area.x+round(self.pan[0]*self.zoom)%step-step,area.y+round(self.pan[1]*self.zoom)%step-step))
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
                        self.draw_link(start,end,color)
            debug_active,debug_values=self.graph_debug()
            for node in visible:
                rect=rects[node["id"]]
                if not rect.colliderect(area):continue
                pg.draw.rect(self.screen,(41,63,69) if node is self.selected or node['id'] in self.node_selection else (29,46,52),rect,border_radius=7)
                pg.draw.rect(self.screen,(213,220,164) if node is self.selected or node['id'] in self.node_selection else (128,223,156) if node['id'] in debug_active else (65,88,94),rect,2 if node is self.selected else 1,border_radius=7)
                if node.get('breakpoint'):pg.draw.circle(self.screen,(235,105,113),(rect.right-12,rect.top+12),5)
                category=node.get('category',node.get('definition',node['op'].split('.')[0]))
                self.label(str(category).upper()[:31],(rect.x+12*self.zoom,rect.y+6*self.zoom),(135,183,176),small=True,scale=self.zoom)
                self.label(node.get('name',node["id"] if node["op"]=="entity.instance" else node["op"]).replace("syntax.","")[:31],(rect.x+12*self.zoom,rect.y+22*self.zoom),(228,238,231),small=True,scale=self.zoom)
                for output in (False,True):
                    for socket,point in self.socket_positions(node,rect,output).items():
                        pg.draw.circle(self.screen,COLORS.get(self.node_ports(node,output)[socket],COLORS["any"]),(int(point[0]),int(point[1])),max(2,round(5*self.zoom)))
                        text=node.get('socket_labels',{}).get(socket,socket)[:18]
                        if output and (node['id'],socket) in debug_values:text=str(debug_values[(node['id'],socket)])[:18]
                        self.label(text,(point[0]-(self.small.size(text)[0]+11)*self.zoom if output else point[0]+11*self.zoom,point[1]-7*self.zoom),(189,207,200),small=True,scale=self.zoom)
            if self.drag and self.drag[0]=='node_marquee':
                a,b=self.drag[1:3];pg.draw.rect(self.screen,(189,218,163),(min(a[0],b[0]),min(a[1],b[1]),abs(a[0]-b[0]),abs(a[1]-b[1])),1)
            self.screen.set_clip(oldclip)
            if self.nodes_visible:
                self.pg.draw.rect(self.screen,(26,43,48),(area.x,world.bottom,world.w,(68 if world.w<760 else 36)))
                if not self.ui:self.label("Level graph / "+self.group,(area.x+10,world.bottom+5),small=True)
                self.pg.draw.line(self.screen,(144,181,165),(area.centerx-25,world.bottom+2),(area.centerx+25,world.bottom+2),3)
            if self.wire and self.wire[0] in rects:
                start=self.socket_positions(byid[self.wire[0]],rects[self.wire[0]],True).get(self.wire[1])
                if start:pg.draw.line(self.screen,(235,210,140),start,pg.mouse.get_pos(),2)
        if self.nodes_visible and self.spatial.map and not moving_room and area.w and area.h:self._last_node_image=self.screen.subsurface(area).copy()
        self.label(self.project.path.name+(" * | " if self.project.dirty else " | ")+("PLAY | " if self.playing else "EDIT | ")+self.status,(12,self.screen.get_height()-26),small=True)
        if self.palette is not None and not self.ui:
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
        # Input devices can enqueue hundreds of motions between displayed frames.
        # Preserve button/key ordering and accumulated deltas, using the last pose.
        compact=[]
        for event in events:
            if (compact and event.type==self.pg.MOUSEMOTION and compact[-1].type==event.type
                    and getattr(event,'buttons',None)==getattr(compact[-1],'buttons',None)):
                previous=compact.pop();fields=dict(event.dict)
                fields['rel']=tuple(a+b for a,b in zip(previous.rel,event.rel))
                event=self.pg.event.Event(event.type,fields)
            compact.append(event)
        events=compact
        from editor.shortcuts import ClipboardKeys
        if not hasattr(self,'_clipboard_keys'):self._clipboard_keys=ClipboardKeys()
        for event in events:
            if not self._clipboard_keys.accept(self.pg,event):continue
            if event.type==self.pg.MOUSEBUTTONDOWN and event.button==1:
                previous=getattr(self,"_last_click",None);now=self.pg.time.get_ticks()
                event.clicks=max(getattr(event,'clicks',1),2 if previous and now-previous[0]<500 and math.dist(event.pos,previous[1])<7 else 1)
                self._last_click=(now,event.pos)
            try:
                if not self.ui or not self.ui.process(event):self.handle(event)
            except Exception as error:self.status=type(error).__name__+": "+str(error)
        self.watch_files(elapsed)
        if self.ui:self.ui.update(elapsed)
        if self.timeline_panel:
            if self.group!=self.timeline_panel.path:
                if self.timeline_panel.preview:self.timeline_panel.preview.close();self.rebuild()
                self.timeline_panel=None
            elif not self.ui or self.ui.modal is None:
                try:self.timeline_panel.tick(elapsed)
                except Exception as error:self.timeline_panel.playing=False;self.status='Timeline: '+str(error)
        self.keyboard.update(events if self.playing and self.input_text is None and (not self.ui or self.ui.modal is None) else [])
        breakpoints=getattr(self,'_armed_breakpoints',False)
        trace_due=self.pg.time.get_ticks()-getattr(self,'_last_trace_sample',-1000)>=100
        self.game._timecat_debug_enabled=breakpoints or (self.nodes_visible and trace_due)
        if self.game._timecat_debug_enabled:self._last_trace_sample=self.pg.time.get_ticks()
        from editor.debugging import trace_owners
        self.game._timecat_debug_owner_ids=trace_owners(self)
        if self.playing and self.input_text is None and (not self.ui or self.ui.modal is None):
            self.accumulator+=elapsed
            # Keep elapsed game time on slow frames. Use at most 1/30 s per
            # update; movement still performs its own swept collision substeps.
            # Normal frames retain the standard 1/60 s simulation tick.
            while self.accumulator>=STEP:
                step=min(STEP*2,self.accumulator) if self.accumulator>=STEP*2 else STEP
                try:self.game.update(step,self.keyboard.pressed_keys)
                except Exception as error:
                    self.playing=False;self.status='Graph paused: '+str(error);self.accumulator=0;break
                self.keyboard.pressed_keys.clear();self.accumulator-=step
        else:self.accumulator=0
        if self.ui:self.ui.refresh_panels()
        if self.playing and self.regions()[0].collidepoint(self.pg.mouse.get_pos()):self.keyboard.mouse_world=self.pick_world(self.pg.mouse.get_pos())
        else:self.keyboard.mouse_world=None
        # Static authoring views do not need a full-window repaint at 60 Hz.
        # Keep processing input and UI timers; repaint immediately on any change.
        now=self.pg.time.get_ticks()
        if events:self._input_animation_until=now+180
        camera=self.game.camera
        ui=self.ui
        key=(id(self.game),id(self.project),self.project.edit_version,self.status,self.game_view,
             self.spatial.map,self.nodes_visible,self.group,self.syntax_root,self.object_id,
             self.selected['id'] if self.selected else None,tuple(self.pan),self.zoom,
             camera.x,camera.y,camera.zoom,self.screen.get_size(),self.preview_timeline,
             id(getattr(ui,'entity_search',None)),getattr(ui,'inspector_stamp',None),
             id(getattr(ui,'modal',None)),getattr(getattr(ui,'docs',None),'closed',True))
        selected_record=self.selected_object()
        from editor.preview_effects import animated as effects_animated
        particle_animation=not self.playing and not self.spatial.map and effects_animated(self.game,tuple(timeline for pane,timeline in self.world_panes()))
        animated=particle_animation or self.playing or self.game_view or self.drag or (self.timeline_panel and self.timeline_panel.playing) or (selected_record is not None and (selected_record.get('entity_class') in ('Fan','Effector') or selected_record.get('type')=='particles'))
        if animated or events or key!=getattr(self,'_frame_key',None) or now<getattr(self,'_input_animation_until',0) or now-getattr(self,'_last_paint',0)>=250:
            self.draw();self._frame_key=key;self._last_paint=now


def run_in_window(pygame, screen, path=None):
    """Open the native workshop on the existing display, including from the title."""
    if path is None:
        from editor.project_picker import select_project
        path=select_project(pygame,screen)
        if path is False:return False
        if path is None:return None
    path=Path(path)
    app=Editor(pygame,path,screen=screen)
    while app.running:app.tick()
    return None if app.exit_to_menu else app


def main(arguments=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",nargs="?",help="Optional .timecat level or project folder; otherwise show Projects")
    parser.add_argument("--smoke-frames",type=int,default=0,help="Run a bounded native UI smoke test")
    options=parser.parse_args(arguments)
    try:import pygame
    except ImportError:raise SystemExit("The native editor needs pygame: python -m pip install pygame")
    try:
        if options.path:
            path=Path(options.path)
            if path.is_dir():
                from editor.project_library import resolve_level
                path=resolve_level(path)
            app=Editor(pygame,path)
        else:
            pygame.display.init();pygame.font.init()
            screen=set_mode(pygame,(1280,800),pygame.RESIZABLE)
            if options.smoke_frames:
                from editor.project_picker import ProjectPicker
                picker=ProjectPicker(pygame,screen)
                for _ in range(options.smoke_frames):picker.tick([],1/60)
                return
            from editor.project_picker import select_project
            path=select_project(pygame,screen)
            if not path:return
            app=Editor(pygame,path,screen=pygame.display.get_surface())
        count=0
        while app.running:
            app.tick();count+=1
            if options.smoke_frames and count>=options.smoke_frames:break
        if app.exit_to_menu:
            from engine.render.render_pygame import run_preview
            run_preview(show_title=True)
    finally:pygame.quit()


if __name__=="__main__":main()
