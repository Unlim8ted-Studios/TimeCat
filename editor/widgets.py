"""pygame_gui widgets around the engine viewport and node canvas."""
import json
import io
from pathlib import Path


class Widgets:
    def __init__(self,editor):
        import pygame_gui
        import pygame.freetype
        pygame.freetype.init()
        self.gui=pygame_gui;self.editor=editor;self.pg=editor.pg
        self.manager=pygame_gui.UIManager(editor.screen.get_size())
        self.manager.get_theme().load_theme(io.StringIO(json.dumps({"defaults":{"colours":{
            "normal_bg":"#1a2b30","hovered_bg":"#324d47","disabled_bg":"#172326",
            "selected_bg":"#486457","active_bg":"#3b5d4d","normal_text":"#d9e7df",
            "hovered_text":"#f0f6e5","normal_border":"#405b59","hovered_border":"#99baa1"}},
            "button":{"misc":{"shape":"rounded_rectangle","shape_corner_radius":"4","border_width":"1"}}})))
        self.modal=None;self.apply=None;self.entry=None;self.callback=None;self.file_callback=None
        self.modal_actions={}
        self.panel_widgets=[];self.inspector_widgets=[];self.panel_stamp=None;self.inspector_stamp=None;self.field_actions={};self.object_drag=None;self.art=None
        self.docs=None
        self.buttons={};self.build_toolbar()

    def refresh_panels(self,force=False):
        editor=self.editor;pg=self.pg;gui=self.gui
        w,h=editor.screen.get_size();level=editor.project.level
        owner=editor.project if level else next((project for project,_,_ in reversed(editor.stack) if project.level),None)
        if owner:level=owner.level
        panel_y=editor.toolbar_bottom+7
        stamp=(str(editor.project.path),w,h,tuple((record["id"],record.get("name"),record.get("type")) for record in (level or {}).get("objects",[])))
        if stamp!=self.panel_stamp or force:
            for item in self.panel_widgets:item.kill()
            self.panel_widgets=[];self.panel_stamp=stamp
            def keep(item):self.panel_widgets.append(item);return item
            keep(gui.elements.UIPanel(pg.Rect(0,panel_y,editor.sidebar_width,h-panel_y-29),manager=self.manager))
            keep(gui.elements.UIPanel(pg.Rect(w-editor.inspector_width,panel_y,editor.inspector_width,h-panel_y-29),manager=self.manager))
            keep(gui.elements.UILabel(pg.Rect(10,panel_y+6,editor.sidebar_width-20,25),"WORLD OBJECTS",self.manager))
            labels=[record.get("name",record["id"])+" / "+record["type"] for record in (level or {}).get("objects",[])]
            self.object_labels={label:record["id"] for label,record in zip(labels,(level or {}).get("objects",[]))}
            self.objects=keep(gui.elements.UISelectionList(pg.Rect(8,panel_y+39,editor.sidebar_width-16,max(80,h-panel_y-172)),labels,self.manager))
            keep(gui.elements.UILabel(pg.Rect(8,h-126,editor.sidebar_width-16,45),"Double-click: definition",self.manager))
            keep(gui.elements.UILabel(pg.Rect(w-editor.inspector_width+10,panel_y+6,editor.inspector_width-20,25),"INSPECTOR",self.manager))
            from content.levels import level_files
            self.level_paths={read_level_name(path):path for path in level_files(owner.path.parent if owner else editor.project.path.parent.parent/'levels')}
            if self.level_paths:
                current=next((name for name,path in self.level_paths.items() if path==(owner.path if owner else editor.project.path)),next(iter(self.level_paths)))
                self.level_menu=keep(gui.elements.UIDropDownMenu(list(self.level_paths),current,pg.Rect(editor.sidebar_width+8,panel_y-1,min(320,editor.regions()[0].w-16),27),self.manager))
            self.inspector_stamp=None
        selection=(str(editor.project.path),editor.group,editor.object_id,editor.selected["id"] if editor.selected else None)
        if selection!=self.inspector_stamp or force:
            self.inspector_stamp=selection;self.refresh_inspector()

    def refresh_inspector(self):
        editor=self.editor;gui=self.gui;pg=self.pg
        for item in self.inspector_widgets:item.kill()
        self.inspector_widgets=[];self.field_actions={}
        w,h=editor.screen.get_size();x=w-editor.inspector_width+12;width=editor.inspector_width-26
        record=editor.selected_object();node=editor.selected
        level_target=editor.project.level if record is None and node is None else None
        self.level_target=level_target
        title=record["id"] if record else node["op"] if node else "Select an object or node"
        self.inspector_widgets.append(gui.elements.UILabel(pg.Rect(x,editor.toolbar_bottom+45,width,30),title,self.manager))
        values=record if record else (node.get("fields",{}) if editor.syntax() else node.setdefault("inputs",{})) if node else {}
        if level_target:
            from editor.level_settings import values as level_values
            values=level_values(level_target)
        if node and node["op"]=="literal":values={"value":node["value"]}
        if node and not editor.syntax() and not record:
            from content.graph import ports
            fallback={"number":0,"boolean":False,"string":"","vector":[0,0],"color":[255,255,255],"geometry":[],"array":[],"dictionary":{}}
            values={name:values.get(name,fallback.get(kind)) for name,kind in ports(node).items() if kind not in ("execution","entity")}
            metadata={'timeline':{'name':'Timeline','duration':1,'restart_on_start':False},
                      'timeline.event':{'name':'Event','time':0},
                      'timeline.interpolate':{'name':'Track','clamp':False,'shortest_path':True}}
            values={**{key:node.get(key,default) for key,default in metadata.get(node['op'],{}).items()},**values}
        top=editor.toolbar_bottom+82
        for key,value in values.items():
            if key in ("id","type","op") or top>h-165:continue
            label=gui.elements.UILabel(pg.Rect(x,top,width,21),key.replace("_"," "),self.manager)
            entry=gui.elements.UITextEntryLine(pg.Rect(x,top+23,width,29),self.manager)
            entry.set_text(json.dumps(value) if isinstance(value,(dict,list,tuple,bool)) or value is None else str(value))
            self.inspector_widgets.extend((label,entry));self.field_actions[entry]=(key,value,record,node)
            top+=61
        button=gui.elements.UIButton(pg.Rect(x,h-128,width,32),"Edit all properties…",self.manager)
        self.inspector_widgets.append(button);self.full_properties=button

    def apply_field(self,event):
        key,original,record,node=self.field_actions[event.ui_element];text=event.text
        value=json.loads(text) if isinstance(original,(dict,list,tuple,bool)) or original is None else float(text) if isinstance(original,(int,float)) else text
        if isinstance(original,int) and not isinstance(original,bool) and isinstance(value,float) and value.is_integer():value=int(value)
        self.editor.project.checkpoint()
        if record is None and node is None and self.level_target:
            from editor.level_settings import apply
            apply(self.level_target,{key:value});self.editor.camera=(self.editor.game.camera.x,self.editor.game.camera.y,self.editor.game.camera.zoom);self.editor.rebuild()
        elif record is not None:record[key]=value;self.editor.camera=(self.editor.game.camera.x,self.editor.game.camera.y,self.editor.game.camera.zoom);self.editor.rebuild()
        elif node["op"]=="literal":node["value"]=value
        elif self.editor.syntax():node["fields"][key]=value
        elif key in {'timeline':('name','duration','restart_on_start'),'timeline.event':('name','time'),'timeline.interpolate':('name','clamp','shortest_path')}.get(node['op'],()):node[key]=value
        else:node.setdefault("inputs",{})[key]=value
        if self.editor.timeline_panel and self.editor.group==self.editor.timeline_panel.path:self.editor.timeline_panel.changed()
        self.editor.status="Edited "+key

    def build_toolbar(self):
        for button in self.buttons:button.kill()
        self.buttons={}
        actions={"Open":self.open,"Save":self.save,"Play F5":self.play,"Rebuild":self.editor.rebuild,
                 "Entities":lambda:self.palette("objects"),"Nodes":lambda:self.palette("nodes"),
                 "Values":self.values,"Groups":self.groups,"Timeline":self.timeline,"Import SVG":self.import_svg,
                 "New level":self.editor.new_level,"New entity":self.new_entity,"Arrange":self.editor.arrange_nodes,"World map":self.editor.spatial.toggle_map,
                 "Terrain":lambda:self.tool("terrain"),"Wire":lambda:self.tool("wire"),"Select":lambda:self.tool("select"),"Settings":self.editor.spatial.settings,"Append":self.editor.append_statement,"Artwork":self.open_art,"Docs F1":self.open_docs,"Scripts":lambda:self.palette('scripts')}
        actions.update({'Game view '+('✓' if self.editor.game_view else 'off'):self.toggle_game_view,'Audio '+('on' if self.editor.preview_audio else 'off'):self.toggle_audio,'Node panel':self.toggle_nodes})
        width=96;columns=max(1,(self.editor.screen.get_width()-20)//width)
        self.editor.toolbar_bottom=35+((len(actions)+columns-1)//columns)*34
        for index,(label,action) in enumerate(actions.items()):
            button=self.gui.elements.UIButton(self.pg.Rect(10+(index%columns)*width,35+(index//columns)*34,width-3,30),label,self.manager)
            self.buttons[button]=action

    def toggle_game_view(self):self.editor.game_view=not self.editor.game_view;self.build_toolbar()
    def toggle_nodes(self):self.editor.nodes_visible=not self.editor.nodes_visible;self.build_toolbar()
    def toggle_audio(self):
        from scene_audio import SceneAudio
        self.editor.preview_audio=not self.editor.preview_audio;self.editor.game._editor_muted=not self.editor.preview_audio
        if not self.editor.preview_audio:
            SceneAudio.stop_music()
            if self.pg.mixer.get_init():self.pg.mixer.stop()
        self.build_toolbar()

    def tool(self,name):
        self.editor.spatial.mode=name;self.editor.status=name.title()+" tool"

    def open_docs(self):
        from editor.docs_viewer import DocsViewer
        if self.docs is None or self.docs.closed:self.docs=DocsViewer(self)
        self.editor.playing=False
        if self.editor.timeline_panel:self.editor.timeline_panel.playing=False

    def palette(self,name):
        self.editor.palette=name;self.editor.palette_filter="";self.editor.palette_scroll=0

    def open(self):self.file_dialog("Open TimeCat content",{".timecat"},self.editor.open_path)
    def save(self):self.editor.save_all()
    def play(self):self.save();self.editor.rebuild();self.editor.playing=not self.editor.playing
    def values(self):
        if self.editor.selected:self.editor.properties(self.editor.selected)
        else:self.editor.edit_object()
    def groups(self):
        if self.editor.syntax() or self.editor.program():self.palette("groups")
        else:
            choices=["graph"] if self.editor.project.level else list(self.editor.project.data.get("graphs",{}))
            self.prompt("Open graph (initialize, update, draw, collision, death, time_travel or a custom event)",self.editor.group,lambda text:self.choose_group(text),False)
    def choose_group(self,name):
        if not name.isidentifier():raise ValueError("Use an identifier for the event")
        editor=self.editor
        editor.group=name if not editor.project.level else "graph"
        graph=editor.graph()
        if not graph.get("nodes"):
            editor.project.checkpoint()
            from content.graph import NODES
            op="event."+name if "event."+name in NODES else "event.custom"
            graph["nodes"]=[{"id":"entry","op":op,"inputs":{"name":name},"editor":{"x":0,"y":0}}]
        editor.pan=[20,20];editor.syntax_root=None
    def timeline(self):
        editor=self.editor;scene=editor.game.dungeon
        if scene:
            if editor.playing:scene.switch_timeline(editor.game);editor.preview_timeline=scene.timeline
            else:
                editor.preview_timeline="lab" if scene.timeline=="moss" else "moss"
                editor.camera=(editor.game.camera.x,editor.game.camera.y,editor.game.camera.zoom);editor.rebuild()
            editor.status="November 11" if editor.preview_timeline=="lab" else "November 12"
    def new_entity(self):self.editor.prompt("New entity name","CustomEntity",self.editor.new_entity)

    def open_art(self):
        record=self.editor.selected_object()
        if record is None:raise ValueError("Select an object to edit its artwork")
        from editor.art_canvas import ArtCanvas
        self.editor.playing=False
        self.art=ArtCanvas(self,record)

    def import_svg(self):
        def load(path):
            from tools.convert_svg import convert
            from editor.python_artwork import save_artwork
            name=Path(path).stem.title().replace(" ","").replace("-","")+"Artwork"
            result=convert(Path(path).read_text(encoding="utf-8"),"draw_"+name)
            save_artwork({name:result})
            self.editor.status="Imported vector artwork as "+name+".timecat"
        self.file_dialog("Import vector artwork",{".svg"},load)

    def file_dialog(self,title,suffixes,callback):
        self.close()
        self.modal=self.gui.windows.UIFileDialog(self.pg.Rect(80,100,740,570),self.manager,window_title=title,
                allowed_suffixes=suffixes,initial_file_path=str(self.editor.project.path.parent),allow_existing_files_only=True)
        self.file_callback=callback

    def prompt(self,label,value,callback,multiline=False):
        self.close();width=min(760 if multiline else 520,self.editor.screen.get_width()-60);height=min(460,self.editor.screen.get_height()-100) if multiline else 210
        self.modal=self.gui.elements.UIWindow(self.pg.Rect((self.editor.screen.get_width()-width)//2,(self.editor.screen.get_height()-height)//2,width,height),self.manager,window_display_title=label,resizable=multiline)
        self.modal.set_blocking(True)
        self.gui.elements.UILabel(self.pg.Rect(8,4,width-55,28),"Edit values below. Apply validates changes before saving.",self.manager,container=self.modal)
        if multiline:
            try:value=json.dumps(json.loads(value),indent=2,ensure_ascii=False)
            except (ValueError,TypeError):pass
        self.entry=self.gui.elements.UITextEntryBox(self.pg.Rect(8,40,width-55,height-150),value,self.manager,container=self.modal) if multiline else self.gui.elements.UITextEntryLine(self.pg.Rect(8,40,width-55,32),self.manager,container=self.modal)
        if not multiline:self.entry.set_text(value)
        self.apply=self.gui.elements.UIButton(self.pg.Rect(8,height-100,140,34),"Apply",self.manager,container=self.modal)
        self.callback=callback
        self.entry.focus()

    def confirm_unsaved(self,projects):
        self.close();self.editor.playing=False;pg=self.pg;w,h=self.editor.screen.get_size()
        self.modal=self.gui.elements.UIWindow(pg.Rect((w-480)//2,(h-215)//2,480,215),self.manager,window_display_title='Unsaved changes')
        self.modal.set_blocking(True)
        self.gui.elements.UITextBox('Save changes before closing? Your level and node edits will be kept if you cancel.',pg.Rect(10,8,430,82),self.manager,container=self.modal)
        def finish(save):
            if save:
                for project in projects:project.save()
            self.close();self.editor.running=False
        for index,(label,action) in enumerate((('Save and exit',lambda:finish(True)),('Discard',lambda:finish(False)),('Cancel',self.close))):
            button=self.gui.elements.UIButton(pg.Rect(10+index*145,105,135,34),label,self.manager,container=self.modal);self.modal_actions[button]=action

    def level_settings(self):
        from editor.level_settings import values,apply
        level=self.editor.project.level
        if level is None:return
        self.close();pg=self.pg;gui=self.gui;w,h=self.editor.screen.get_size()
        width=min(600,w-50);height=min(580,h-70)
        self.modal=gui.elements.UIWindow(pg.Rect((w-width)//2,(h-height)//2,width,height),self.manager,window_display_title='Level settings',resizable=True);self.modal.set_blocking(True)
        scroll=gui.elements.UIScrollingContainer(pg.Rect(8,8,width-40,height-110),self.manager,container=self.modal)
        fields={};top=4
        for key,value in values(level).items():
            if key=='width':continue
            gui.elements.UILabel(pg.Rect(4,top,170,28),key.replace('_',' ').replace('ref:','Reference: '),self.manager,container=scroll)
            entry=gui.elements.UITextEntryLine(pg.Rect(180,top,max(120,width-250),28),self.manager,container=scroll);entry.set_text(str(value));fields[key]=(entry,value);top+=36
        scroll.set_scrollable_area_dimensions((width-60,top+10))
        def commit():
            changes={key:float(entry.get_text()) if isinstance(value,(float,int)) else entry.get_text() for key,(entry,value) in fields.items()}
            candidate=dict(level)
            import copy
            candidate=copy.deepcopy(level);apply(candidate,changes)
            self.editor.project.checkpoint();level.clear();level.update(candidate);self.close();self.editor.rebuild()
        button=gui.elements.UIButton(pg.Rect(8,height-85,130,32),'Apply',self.manager,container=self.modal);self.modal_actions[button]=commit
        button=gui.elements.UIButton(pg.Rect(150,height-85,130,32),'Cancel',self.manager,container=self.modal);self.modal_actions[button]=self.close

    def close(self):
        if self.modal is not None:self.modal.kill()
        self.modal=self.entry=self.apply=self.callback=self.file_callback=None
        self.modal_actions={}

    def process(self,event):
        gui=self.gui
        if event.type==self.pg.VIDEORESIZE:
            self.manager.set_window_resolution((max(900,event.w),max(540,event.h)));self.build_toolbar()
        self.manager.process_events(event)
        if event.type==self.pg.KEYDOWN and event.key==self.pg.K_F1:self.open_docs();return True
        if self.docs is not None and not self.docs.closed:
            if event.type==self.pg.QUIT:self.docs.close();self.editor.close();return True
            return self.docs.process(event)
        if self.art is not None and not self.art.closed:
            if event.type==self.pg.QUIT:self.art.close();self.editor.close();return True
            return self.art.process(event)
        if event.type==self.pg.MOUSEBUTTONDOWN and event.button==1 and hasattr(self,"objects"):
            for item in self.objects.item_list:
                button=item.get("button_element")
                if button and button.rect.collidepoint(event.pos):
                    identifier=self.object_labels.get(item["text"])
                    record=next((r for r in (self.editor.project.level or {}).get("objects",[]) if r["id"]==identifier),None)
                    if record:self.object_drag={"record":record,"start":event.pos,"dragging":False}
                    break
        if event.type==self.pg.MOUSEMOTION and self.object_drag and event.buttons[0]:
            import math
            if math.dist(event.pos,self.object_drag["start"])>7:self.object_drag["dragging"]=True
            if self.object_drag["dragging"]:return True
        if event.type==self.pg.MOUSEBUTTONUP and event.button==1 and self.object_drag:
            drag=self.object_drag;self.object_drag=None
            area=self.editor.regions()[1]
            if drag["dragging"] and area.collidepoint(event.pos):
                self.editor.group="graph";graph=self.editor.graph();record=drag["record"]
                self.editor.project.checkpoint()
                node=next((n for n in graph["nodes"] if n["id"]==record["id"]),None)
                if node is None:
                    node={"id":record["id"],"op":"entity.instance","entity":record["id"],"definition":record.get("entity_class",record["type"])};graph["nodes"].append(node)
                node.setdefault("editor",{}).update(x=(event.pos[0]-area.x)/self.editor.zoom-self.editor.pan[0],y=(event.pos[1]-area.y)/self.editor.zoom-self.editor.pan[1],in_graph=True,native_layout=True)
                self.editor.selected=node;self.editor.object_id=record["id"];self.refresh_panels();return True
        if event.type==gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==getattr(self,"objects",None):
            self.editor.object_id=self.object_labels.get(event.text);self.editor.selected=None
            graph=self.editor.graph()
            linked={key for link in graph.get("links",[]) for key in (link["from"][0],link["to"][0])}
            node=next((node for node in graph.get("nodes",[]) if node["id"]==self.editor.object_id and (node.get("editor",{}).get("in_graph") or node["id"] in linked)),None)
            if node:self.editor.selected=node
            self.refresh_panels();return True
        if event.type==gui.UI_SELECTION_LIST_DOUBLE_CLICKED_SELECTION and event.ui_element==getattr(self,"objects",None):
            record=self.editor.selected_object()
            if record:self.editor.open_definition(record);self.refresh_panels(force=True)
            return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==getattr(self,"level_menu",None):
            self.editor.open_path(self.level_paths[event.text]);self.refresh_panels(force=True);return True
        if event.type==gui.UI_TEXT_ENTRY_FINISHED and event.ui_element in self.field_actions:self.apply_field(event);return True
        if event.type==gui.UI_BUTTON_PRESSED:
            if event.ui_element in self.modal_actions:self.modal_actions[event.ui_element]();return True
            if event.ui_element in self.buttons:self.buttons[event.ui_element]();return True
            if event.ui_element==self.apply:
                text=self.entry.get_text();callback=self.callback
                # Keep the form open after validation errors.
                callback(text);self.close();return True
            if event.ui_element==getattr(self,"full_properties",None):self.values();return True
        if event.type==gui.UI_FILE_DIALOG_PATH_PICKED and event.ui_element==self.modal:
            callback=self.file_callback;self.close();callback(event.text);return True
        if event.type==gui.UI_WINDOW_CLOSE and event.ui_element==self.modal:self.close();return True
        if self.modal is not None:
            if event.type==self.pg.KEYDOWN and event.key==self.pg.K_ESCAPE:self.close()
            if event.type==self.pg.QUIT:self.close();self.editor.close()
            return True
        if event.type in (self.pg.KEYDOWN,self.pg.TEXTINPUT) and any(getattr(entry,"is_focused",False) for entry in self.field_actions):
            if event.type==self.pg.TEXTINPUT or (event.key not in (self.pg.K_F5,self.pg.K_F6,self.pg.K_ESCAPE) and not(event.mod&self.pg.KMOD_CTRL and event.key==self.pg.K_s)):return True
        if event.type in (self.pg.MOUSEBUTTONDOWN,self.pg.MOUSEBUTTONUP,self.pg.MOUSEMOTION) and event.pos[1]<self.editor.toolbar_bottom+5:return True
        return False

    def update(self,elapsed):self.manager.update(elapsed)
    def draw(self):
        self.manager.draw_ui(self.editor.screen)
        if self.art is not None and not self.art.closed:self.art.draw()
        if self.object_drag and self.object_drag["dragging"]:
            x,y=self.pg.mouse.get_pos();self.editor.label(self.object_drag["record"]["id"],(x+14,y+12),(224,233,181))


def read_level_name(path):
    from content.files import read
    return read(path)["level"]["name"]
