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
        self.panel_widgets=[];self.inspector_widgets=[];self.panel_stamp=None;self.inspector_stamp=None;self.field_actions={};self.object_drag=None
        self.buttons={};self.build_toolbar()

    def refresh_panels(self,force=False):
        editor=self.editor;pg=self.pg;gui=self.gui
        w,h=editor.screen.get_size();level=editor.project.level
        stamp=(str(editor.project.path),w,h,tuple((record["id"],record.get("name"),record.get("type")) for record in (level or {}).get("objects",[])))
        if stamp!=self.panel_stamp or force:
            for item in self.panel_widgets:item.kill()
            self.panel_widgets=[];self.panel_stamp=stamp
            def keep(item):self.panel_widgets.append(item);return item
            keep(gui.elements.UIPanel(pg.Rect(0,73,editor.sidebar_width,h-102),manager=self.manager))
            keep(gui.elements.UIPanel(pg.Rect(w-editor.inspector_width,73,editor.inspector_width,h-102),manager=self.manager))
            keep(gui.elements.UILabel(pg.Rect(10,79,editor.sidebar_width-20,25),"WORLD OBJECTS",self.manager))
            labels=[record.get("name",record["id"])+" / "+record["type"] for record in (level or {}).get("objects",[])]
            self.object_labels={label:record["id"] for label,record in zip(labels,(level or {}).get("objects",[]))}
            self.objects=keep(gui.elements.UISelectionList(pg.Rect(8,112,editor.sidebar_width-16,h-245),labels,self.manager))
            keep(gui.elements.UILabel(pg.Rect(8,h-126,editor.sidebar_width-16,45),"Double-click: definition",self.manager))
            keep(gui.elements.UILabel(pg.Rect(w-editor.inspector_width+10,79,editor.inspector_width-20,25),"INSPECTOR",self.manager))
            from content.levels import level_files
            self.level_paths={read_level_name(path):path for path in level_files(editor.project.path.parent if level else editor.project.path.parent.parent/"levels")}
            if self.level_paths:
                current=next((name for name,path in self.level_paths.items() if path==editor.project.path),next(iter(self.level_paths)))
                self.level_menu=keep(gui.elements.UIDropDownMenu(list(self.level_paths),current,pg.Rect(editor.sidebar_width+8,72,320,27),self.manager))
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
        title=record["id"] if record else node["op"] if node else "Select an object or node"
        self.inspector_widgets.append(gui.elements.UILabel(pg.Rect(x,111,width,30),title,self.manager))
        values=record if record else (node.get("fields",{}) if editor.syntax() else node.setdefault("inputs",{})) if node else {}
        if node and node["op"]=="literal":values={"value":node["value"]}
        if node and not editor.syntax() and not record:
            from content.graph import ports
            fallback={"number":0,"boolean":False,"string":"","vector":[0,0],"color":[255,255,255],"geometry":[],"array":[],"dictionary":{}}
            values={name:values.get(name,fallback.get(kind)) for name,kind in ports(node).items() if kind not in ("execution","entity")}
        top=148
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
        if record is not None:record[key]=value;self.editor.camera=(self.editor.game.camera.x,self.editor.game.camera.y,self.editor.game.camera.zoom);self.editor.rebuild()
        elif node["op"]=="literal":node["value"]=value
        elif self.editor.syntax():node["fields"][key]=value
        else:node.setdefault("inputs",{})[key]=value
        self.editor.status="Edited "+key

    def build_toolbar(self):
        for button in self.buttons:button.kill()
        self.buttons={}
        actions={"Open":self.open,"Save":self.save,"Play F5":self.play,"Rebuild":self.editor.rebuild,
                 "Entities":lambda:self.palette("objects"),"Nodes":lambda:self.palette("nodes"),
                 "Values":self.values,"Groups":self.groups,"Timeline":self.timeline,"Import SVG":self.import_svg,
                 "New level":self.editor.new_level,"New entity":self.new_entity,"Arrange":self.editor.arrange_nodes}
        width=max(68,min(98,(self.editor.screen.get_width()-20)//len(actions)))
        for index,(label,action) in enumerate(actions.items()):
            button=self.gui.elements.UIButton(self.pg.Rect(10+index*width,35,width-3,30),label,self.manager)
            self.buttons[button]=action

    def palette(self,name):
        self.editor.palette=name;self.editor.palette_filter="";self.editor.palette_scroll=0

    def open(self):self.file_dialog("Open TimeCat content",{".timecat"},self.editor.open_path)
    def save(self):self.editor.save_all()
    def play(self):self.save();self.editor.rebuild();self.editor.playing=not self.editor.playing
    def values(self):
        if self.editor.selected:self.editor.properties(self.editor.selected)
        else:self.editor.edit_object()
    def groups(self):
        if self.editor.syntax():self.palette("groups")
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
        scene=self.editor.game.dungeon
        if scene:
            scene.timeline="lab" if scene.timeline=="moss" else "moss"
            scene.puzzles.refresh();self.editor.status="November 11" if scene.timeline=="lab" else "November 12"
    def new_entity(self):self.editor.prompt("New entity name","CustomEntity",self.editor.new_entity)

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
        self.close();width=min(1000,self.editor.screen.get_width()-60);height=min(650,self.editor.screen.get_height()-100)
        self.modal=self.gui.elements.UIWindow(self.pg.Rect(30,80,width,height),self.manager,window_display_title=label,resizable=True)
        self.gui.elements.UILabel(self.pg.Rect(8,4,width-55,28),"Edit values below. Apply validates changes before saving.",self.manager,container=self.modal)
        if multiline:
            try:value=json.dumps(json.loads(value),indent=2,ensure_ascii=False)
            except (ValueError,TypeError):pass
        self.entry=self.gui.elements.UITextEntryBox(self.pg.Rect(8,40,width-55,height-150),value,self.manager,container=self.modal)
        self.apply=self.gui.elements.UIButton(self.pg.Rect(8,height-100,140,34),"Apply",self.manager,container=self.modal)
        self.callback=callback
        self.entry.focus()

    def close(self):
        if self.modal is not None:self.modal.kill()
        self.modal=self.entry=self.apply=self.callback=self.file_callback=None

    def process(self,event):
        gui=self.gui
        if event.type==self.pg.VIDEORESIZE:
            self.manager.set_window_resolution((max(900,event.w),max(540,event.h)));self.build_toolbar()
        self.manager.process_events(event)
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
        if event.type in (self.pg.MOUSEBUTTONDOWN,self.pg.MOUSEBUTTONUP,self.pg.MOUSEMOTION) and event.pos[1]<70:return True
        return False

    def update(self,elapsed):self.manager.update(elapsed)
    def draw(self):
        self.manager.draw_ui(self.editor.screen)
        if self.object_drag and self.object_drag["dragging"]:
            x,y=self.pg.mouse.get_pos();self.editor.label(self.object_drag["record"]["id"],(x+14,y+12),(224,233,181))


def read_level_name(path):
    from content.files import read
    return read(path)["level"]["name"]
