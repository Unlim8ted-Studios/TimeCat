"""pygame_gui widgets around the engine viewport and node canvas."""

from engine.render.display import set_mode
import json
import io
from editor.search import matches,object_matches
from editor.inspector_fields import fields as inspector_fields, label as field_label, assign as assign_field
from pathlib import Path


class Widgets:
    def __init__(self,editor):
        import pygame_gui
        import pygame.freetype
        pygame.freetype.init()
        self.gui=pygame_gui;self.editor=editor;self.pg=editor.pg
        self.manager=pygame_gui.UIManager(editor.screen.get_size())
        from editor.theme import apply_theme
        apply_theme(self.pg,self.manager)
        self.modal=None;self.apply=None;self.entry=None;self.callback=None;self.file_callback=None
        self.modal_actions={}
        self.panel_widgets=[];self.inspector_widgets=[];self.panel_stamp=None;self.inspector_stamp=None;self.field_actions={};self.object_drag=None;self.entity_drag=None;self.art=None
        self.docs=None;self.publishing=None
        from editor.reference_fields import ReferenceFields
        self.references=ReferenceFields(self)
        self.node_widgets=[];self.node_stamp=None;self.node_actions={}
        self.entity_filter="";self.object_filter="";self.palette_mode="Thumbnails"
        self.palette_widgets=[];self.palette_tiles={};self.thumbnail_images=[]
        from editor.thumbnails import Thumbnails
        self.thumbnails=Thumbnails(editor)
        self.buttons={};self.build_toolbar()

    def refresh_panels(self,force=False):
        editor=self.editor;pg=self.pg;gui=self.gui
        if not force and editor.spatial.map and editor.spatial.drag:return
        if editor.palette is not None and self.modal is None:self.open_palette()
        w,h=editor.screen.get_size();level=editor.project.level
        owner=editor.project if level else editor.world_owner or next((project for project,_,_ in reversed(editor.stack) if project.level),None)
        if owner:level=owner.level
        if level:
            from engine.content.ids import ensure_object_ids
            ensure_object_ids(level)
        panel_y=editor.toolbar_bottom+7
        stamp=(str(editor.project.path),w,h,tuple((record["id"],record.get("name"),record.get("type")) for record in (level or {}).get("objects",[])))
        if stamp!=self.panel_stamp or force:
            for item in self.panel_widgets:item.kill()
            self.panel_widgets=[];self.panel_stamp=stamp
            def keep(item):self.panel_widgets.append(item);return item
            keep(gui.elements.UIPanel(pg.Rect(0,panel_y,editor.sidebar_width,h-panel_y-29),manager=self.manager,starting_layer_height=0))
            keep(gui.elements.UIPanel(pg.Rect(w-editor.inspector_width,panel_y,editor.inspector_width,h-panel_y-29),manager=self.manager,starting_layer_height=0))
            keep(gui.elements.UILabel(pg.Rect(10,panel_y+6,editor.sidebar_width-20,23),"ADD OBJECTS",self.manager))
            self.palette_views={}
            for index,label in enumerate(('Thumbnails','List')):
                button=keep(gui.elements.UIButton(pg.Rect(10+index*99,panel_y+32,94,24),label,self.manager));self.palette_views[button]=label
                if self.palette_mode==label:button.select()
            self.entity_search=keep(gui.elements.UITextEntryLine(pg.Rect(10,panel_y+62,editor.sidebar_width-20,27),self.manager))
            self.entity_search.set_text(self.entity_filter);self.entity_search.set_text_length_limit(120)
            from editor.entity_catalog import catalog
            catalog_key=(editor.project.path.parent.parent,getattr(editor,'_entity_stamp',None))
            if getattr(self,'_catalog_key',None)!=catalog_key:
                self.thumbnails.cache.clear()
                self.entity_catalog=catalog();self._catalog_key=catalog_key
            palette_height=min(180,max(80,(h-panel_y)*.25))
            self.palette_rect=pg.Rect(8,panel_y+95,editor.sidebar_width-16,palette_height)
            self.rebuild_entity_palette()
            objects_y=panel_y+103+palette_height
            keep(gui.elements.UILabel(pg.Rect(10,objects_y,editor.sidebar_width-20,23),"OBJECTS",self.manager))
            self.object_search=keep(gui.elements.UITextEntryLine(pg.Rect(10,objects_y+28,editor.sidebar_width-20,27),self.manager))
            self.object_search.set_text(self.object_filter)
            records=[record for record in (level or {}).get('objects',[]) if object_matches(self.object_filter,record)]
            labels=[record.get("name",record["id"])+" / "+record.get("type","object") for record in records]
            self.object_labels={label:record['id'] for label,record in zip(labels,records)}
            self.objects=keep(gui.elements.UISelectionList(pg.Rect(8,objects_y+61,editor.sidebar_width-16,max(45,h-objects_y-223)),labels,self.manager))
            keep(gui.elements.UILabel(pg.Rect(10,h-155,editor.sidebar_width-20,23),"PLAYTEST",self.manager))
            self.play_mode_menu=keep(gui.elements.UIDropDownMenu(['Pygame / terminal pixels','Terminal'],editor.play_mode,pg.Rect(10,h-128,editor.sidebar_width-20,27),self.manager))
            self.cursor_button=keep(gui.elements.UIButton(pg.Rect(10,h-95,editor.sidebar_width-20,27),('On: ' if editor.play_from_cursor else 'Off: ')+'Start at clicked point',self.manager))
            keep(gui.elements.UILabel(pg.Rect(8,h-62,editor.sidebar_width-16,27),"Double-click: definition",self.manager))
            keep(gui.elements.UILabel(pg.Rect(w-editor.inspector_width+10,panel_y+6,editor.inspector_width-20,25),"INSPECTOR",self.manager))
            from engine.content.levels import level_files
            self.level_paths={data['name']:path for path,data in editor.spatial.sections()}
            if self.level_paths:
                current=next((name for name,path in self.level_paths.items() if path==(owner.path if owner else editor.project.path)),next(iter(self.level_paths)))
                self.level_menu=keep(gui.elements.UIDropDownMenu(list(self.level_paths),current,pg.Rect(editor.sidebar_width+8,panel_y-1,min(320,editor.regions()[0].w-16),27),self.manager))
            nav_x=editor.sidebar_width+8+min(320,editor.regions()[0].w-16)+7
            self.timeline_menu=keep(gui.elements.UIDropDownMenu(['Present above / past below','Present','Past'],{'stacked':'Present above / past below','moss':'Present','lab':'Past'}[editor.timeline_view],pg.Rect(nav_x,panel_y-1,min(210,max(105,editor.regions()[0].w-345)),27),self.manager))
            snap_x=nav_x+min(210,max(105,editor.regions()[0].w-345))+8
            if snap_x+90<w-editor.inspector_width:
                keep(gui.elements.UILabel(pg.Rect(snap_x,panel_y,36,25),'Snap',self.manager))
                self.snap_entry=keep(gui.elements.UITextEntryLine(pg.Rect(snap_x+38,panel_y,48,25),self.manager));self.snap_entry.set_text(str(editor.snap))
            self.inspector_stamp=None
        self.refresh_node_toolbar()
        selection=(str(editor.project.path),editor.group,editor.object_id,editor.selected["id"] if editor.selected else None,editor.nodes_visible,tuple(editor.regions()[1]))
        if selection!=self.inspector_stamp or force:
            self.inspector_stamp=selection;self.refresh_inspector()

    def rebuild_entity_palette(self):
        for widget in getattr(self,'palette_tile_widgets',[]):widget.kill()
        self.palette_scroll=None
        for widget in self.palette_widgets:widget.kill()
        self.palette_widgets=[];self.palette_tiles={};self.thumbnail_images=[];self.entity_list=None
        gui=self.gui;pg=self.pg
        entries=[entry for entry in self.entity_catalog if matches(self.entity_filter,*(entry.get(key) for key in ('label','kind','class','entity_class','category')))]
        if self.palette_mode=='List':
            self.entity_list=gui.elements.UISelectionList(self.palette_rect,[entry['label'] for entry in entries],self.manager)
            self.palette_widgets.append(self.entity_list);return
        scroll=gui.elements.UIScrollingContainer(self.palette_rect,self.manager)
        self.palette_widgets.append(scroll)
        self.palette_scroll=scroll;self.palette_entries=entries;self.palette_range=None;self.palette_tile_widgets=[]
        scroll.set_scrollable_area_dimensions((180,max(77,((len(entries)+1)//2)*77)))
        self.update_palette_rows()

    def update_palette_rows(self):
        if self.palette_mode!='Thumbnails' or not getattr(self,'palette_scroll',None):return
        offset=max(0,-self.palette_scroll.scrollable_container.relative_rect.y)
        start=max(0,(int(offset)//77-1)*2)
        end=min(len(self.palette_entries),start+2*(int(self.palette_rect.h)//77+4))
        if (start,end)==self.palette_range:return
        self.palette_range=(start,end)
        for widget in self.palette_tile_widgets:widget.kill()
        self.palette_tile_widgets=[];self.palette_tiles={};self.thumbnail_images=[]
        gui=self.gui;pg=self.pg
        for index in range(start,end):
            entry=self.palette_entries[index]
            x=(index%2)*90;y=(index//2)*77
            button=gui.elements.UIButton(pg.Rect(x,y,86,73),entry['label'][:14],self.manager,container=self.palette_scroll)
            button.tool_tip_text=entry['label'];self.palette_tiles[button]=entry
            placeholder=pg.Surface((82,48));placeholder.fill('#101f1c')
            image=gui.elements.UIImage(pg.Rect(x+2,y+2,82,48),placeholder,self.manager,container=self.palette_scroll)
            self.thumbnail_images.append([image,entry,False])
            caption=entry['label']
            while self.editor.font.size(caption)[0]>76 and len(caption)>3:caption=caption[:-2]+'?'
            label=gui.elements.UILabel(pg.Rect(x+1,y+49,84,23),caption,self.manager,container=self.palette_scroll)
            self.palette_tile_widgets.extend((button,image,label))

    def select_palette_entry(self,entry):
        self.editor.spatial.place_entry=entry
        self.editor.spatial.mode='wire' if entry['kind']=='wire' else 'place'
        self.editor.status='Click a timeline to place '+entry['label']

    def open_palette(self):
        editor=self.editor;pg=self.pg;gui=self.gui
        kind=editor.palette
        self.close();editor.palette=kind
        w,h=editor.screen.get_size();width=min(440,w-80);height=min(480,h-100)
        self.modal=gui.elements.UIWindow(pg.Rect((w-width)//2,(h-height)//2,width,height),self.manager,window_display_title={'objects':'Add objects','nodes':'Add node','groups':'Graph groups','scripts':'Shared libraries'}.get(kind,kind))
        self.palette_window=self.modal
        self.palette_search=gui.elements.UITextEntryLine(pg.Rect(10,10,width-50,29),self.manager,container=self.modal)
        self.palette_list=gui.elements.UISelectionList(pg.Rect(10,48,width-50,height-100),editor.palette_items(),self.manager,container=self.modal)
        self.palette_search.focus()

    def refresh_node_toolbar(self):
        editor=self.editor;pg=self.pg;gui=self.gui
        world,area=editor.regions()
        stamp=(editor.screen.get_size(),world.bottom,editor.nodes_visible,str(editor.project.path),editor.group,editor.syntax_root)
        if stamp==self.node_stamp:return
        for widget in self.node_widgets:widget.kill()
        self.node_widgets=[];self.node_actions={};self.node_stamp=stamp
        if not editor.nodes_visible or editor.spatial.map:return
        graph=editor.graph()
        groups=graph.get('groups',{})
        self.node_groups={'Level graph' if editor.project.level else editor.group:None,**groups}
        self.node_group=gui.elements.UIDropDownMenu(list(self.node_groups),next((name for name,key in self.node_groups.items() if key==editor.syntax_root),next(iter(self.node_groups))),pg.Rect(area.x+6,world.bottom+4,min(185,world.w//3),26),self.manager)
        self.node_widgets.append(self.node_group)
        x=area.x+min(185,world.w//3)+12;y=world.bottom+4
        actions=[('+ Node',lambda:self.palette('nodes'),58),('+ Event',self.new_event,60),
                 ('Libraries',lambda:self.palette('scripts'),63),('Back',self.node_back,43),
                 ('Fit',self.fit_nodes,33),('Arrange',editor.arrange_nodes,59),('Save',self.save,43),('Close',self.toggle_nodes,44)]
        for label,action,width in actions:
            if x+width>world.right-5:x=area.x+6;y+=30
            item=gui.elements.UIButton(pg.Rect(x,y,width,26),label,self.manager)
            self.node_widgets.append(item);self.node_actions[item]=action;x+=width+4

    def fit_nodes(self):
        editor=self.editor;visible=editor.visible_nodes()
        if not visible:return
        boxes=[editor.node_rect(node,index) for index,node in enumerate(visible)]
        left=min(box.left for box in boxes);top=min(box.top for box in boxes)
        right=max(box.right for box in boxes);bottom=max(box.bottom for box in boxes)
        area=editor.regions()[1];factor=min((area.w-40)/max(1,right-left),(area.h-40)/max(1,bottom-top))
        editor.zoom=max(.12,min(1.5,editor.zoom*factor))
        editor.pan[0]+=(area.x+20-left)/max(.01,editor.zoom/factor)
        editor.pan[1]+=(area.y+20-top)/max(.01,editor.zoom/factor)

    def node_back(self):
        editor=self.editor
        if editor.syntax_root:
            node=next((node for node in editor.graph()['nodes'] if node['id']==editor.syntax_root),{})
            scope=node.get('scope')
            editor.syntax_root=next((n['id'] for n in editor.graph()['nodes'] if scope and n.get('body_scope')==scope),None)
        elif editor.stack:editor.project,editor.group,editor.syntax_root=editor.stack.pop()
        editor.selected=None;editor.pan=[20,20];self.refresh_panels(force=True)

    def new_event(self):
        self.prompt('New event name','custom_event',self.choose_group)

    def refresh_inspector(self):
        from editor.scroll_state import offset,restore
        positions=getattr(self,'_inspector_positions',{})
        previous_key=getattr(self,'_inspector_position_key',None)
        if previous_key is not None:
            for pane in ('properties','nodes'):
                container=getattr(self,'_inspector_'+pane,None)
                if container is not None:positions[(previous_key,pane)]=offset(container)
        self._inspector_positions=positions
        self.flush_fields()
        editor=self.editor;gui=self.gui;pg=self.pg
        for item in self.inspector_widgets:item.kill()
        self.references.rows=[];self.references.menus={}
        self.inspector_widgets=[];self.field_actions={};self.boolean_fields=set();self.choice_fields=set();self.timeline_fields={};self.timeline_buttons={};self.node_detail_actions={}
        w,h=editor.screen.get_size();x=w-editor.inspector_width+12;width=editor.inspector_width-26
        record=editor.selected_object();node=editor.selected
        position_key=(str(editor.project.path),editor.group,record['id'] if record else node['id'] if node else 'level')
        self._inspector_position_key=position_key
        self._inspector_properties=self._inspector_nodes=None
        level_target=editor.project.level if record is None and node is None else None
        self.level_target=level_target
        title=record["id"] if record else "Level settings" if editor.display_level else node["op"] if node else "Select an object or node"
        self.inspector_widgets.append(gui.elements.UILabel(pg.Rect(x,editor.toolbar_bottom+45,width,30),title,self.manager))
        self.inspector_actions={}
        offset=0
        for index,(label,action) in enumerate([('Duplicate',editor.spatial.duplicate),('Delete',editor.spatial.delete)]):
            span=round(width*.5)
            button=gui.elements.UIButton(pg.Rect(x+offset,editor.toolbar_bottom+77,span-3,25),label,self.manager);offset+=span
            self.inspector_widgets.append(button);self.inspector_actions[button]=action
            if record is None:button.disable()

        values=record if record else (node.get("fields",{}) if editor.syntax() else node.setdefault("inputs",{})) if node else {}
        if record:
            from editor.world_tools import object_layer
            values={'rotation':0,'scale_x':1,'scale_y':1,'opacity':1,**({'slippery':False,'polygon_mode':False,'timelines':['lab','moss']} if record.get('type')=='block' else {}),**({'timelines':['lab','moss']} if record.get('type')=='collapse' else {}),**record,'layer':object_layer(record)}
            if record.get('type')=='particles':
                from engine.particles import inspector_values
                values=inspector_values(values)
        if level_target:
            from editor.level_settings import values as level_values
            values=level_values(level_target)
        if node and node["op"]=="literal":values={"value":node["value"]}
        if node and not editor.syntax() and not record:
            from engine.content.graph import ports,NODES
            fallback={"number":0,"boolean":False,"string":"","vector":[0,0],"color":[255,255,255],"geometry":[],"array":[],"dictionary":{}}
            defaults=NODES.get(node['op'],{}).get('defaults',{})
            values={name:values.get(name,defaults.get(name,fallback.get(kind))) for name,kind in ports(node).items() if kind not in ("execution","entity")}
            metadata={'timeline':{'name':'Timeline','duration':1,'restart_on_start':False,'autostart':False},
                      'timeline.event':{'name':'Event','time':0},
                      'timeline.interpolate':{'name':'Track','clamp':False,'shortest_path':True}}
            values={**{key:node.get(key,default) for key,default in metadata.get(node['op'],{}).items()},**values}
        scroll=gui.elements.UIScrollingContainer(pg.Rect(x-4,editor.toolbar_bottom+110,width+8,max(80,h-editor.toolbar_bottom-178)),self.manager)
        self.inspector_widgets.append(scroll)
        self._inspector_properties=scroll
        node_values=values if node and not record else node.get('inputs',{}) if node else {}
        if node and editor.nodes_visible:
            if record:
                from editor.world_tools import object_layer
                values={'rotation':0,'scale_x':1,'scale_y':1,'opacity':1,**({'slippery':False,'polygon_mode':False,'timelines':['lab','moss']} if record.get('type')=='block' else {}),**({'timelines':['lab','moss']} if record.get('type')=='collapse' else {}),**record,'layer':object_layer(record)}
                if record.get('type')=='particles':
                    from engine.particles import inspector_values
                    values=inspector_values(values)
            elif editor.display_level:
                from editor.level_settings import values as level_values
                self.level_target=editor.display_level;values=level_values(editor.display_level)
            else:values={}
        if record and record.get('entity_class')=='CameraTrigger':
            values={**values,'settings':{'affect_x':True,'affect_y':True,'disable_after':0,**values.get('settings',{})}}
        if record and record.get('type')=='tunnel':values={**values,'dirt_polygon':record.get('dirt_polygon',[]),'fill_polygon':record.get('fill_polygon',False)}
        if record:
            from editor.world_tools import points
            if points(record) or record.get('type')=='tunnel':values={**values,'snap_points':record.get('snap_points',True)}
        top=0
        for key,value in inspector_fields(values):
            if key in ("id","type","op"):continue
            field_name=key[-1] if isinstance(key,tuple) else key
            label=gui.elements.UILabel(pg.Rect(2,top,width-18,21),field_label(key),self.manager,container=scroll)
            if 'color' in str(key).lower() and isinstance(value,(list,tuple)) and len(value) in (3,4) and all(isinstance(c,(int,float)) for c in value):
                entry=gui.elements.UIButton(pg.Rect(2,top+23,width-18,29),'Choose color  #'+''.join(f'{max(0,min(255,round(c))):02X}' for c in value[:3]),self.manager,container=scroll)
                self.field_actions[entry]=(key,value,record,None if node and editor.nodes_visible else node)
                self.inspector_actions[entry]=lambda entry=entry:self.pick_color(entry)
                self.inspector_widgets.extend((label,entry));top+=61
                continue
            if record is not None and key in ('polygon_points','dirt_polygon'):
                entry=gui.elements.UIButton(pg.Rect(2,top+23,width-18,29),'Edit polygon in viewport',self.manager,container=scroll)
                from editor.polygon_tools import edit
                self.inspector_actions[entry]=lambda:edit(self)
                self.inspector_widgets.extend((label,entry));top+=61;continue
            if key=='inputs' and record is not None and isinstance(value,(list,tuple)):
                self.inspector_widgets.append(label)
                top=self.references.build(record,key,value,scroll,top+23,width)
                continue
            if key=='route' and record is not None and isinstance(value,list):
                entry=gui.elements.UIButton(pg.Rect(2,top+23,width-18,29),f'Edit route: {len(value)} points',self.manager,container=scroll)
                self.inspector_actions[entry]=lambda:self.edit_route()
                self.inspector_widgets.extend((label,entry));top+=61
                continue
            if record is not None and record.get('entity_class')=='BossTrigger' and key in ('action',('settings','action')):
                from engine.mechanisms.boss_triggers import BOSS_ACTIONS
                entry=gui.elements.UIDropDownMenu(list(BOSS_ACTIONS),value,pg.Rect(2,top+23,width-18,29),self.manager,container=scroll)
                self.choice_fields.add(entry)
            elif field_name in ('timeline','exit_timeline') and value in ('lab','moss'):
                entry=self.timeline_field(pg.Rect(2,top+23,width-18,29),scroll,value)
            elif field_name in ('timelines','active_timelines','editor_timelines') and isinstance(value,(list,tuple)):
                entry=self.timeline_field(pg.Rect(2,top+23,width-18,29),scroll,value)
            elif isinstance(value,bool):
                label.set_text(field_label(key)+':')
                label.set_dimensions((width-58,25))
                entry=gui.elements.UIButton(pg.Rect(width-52,top,30,25),'',self.manager,container=scroll);self.boolean_fields.add(entry)
                if value:entry.select()
            else:
                entry=gui.elements.UITextEntryLine(pg.Rect(2,top+23,width-18,29),self.manager,container=scroll)
                entry.set_text("" if value is None else "No items" if isinstance(value,(dict,list,tuple)) else str(value))
                if isinstance(value,(dict,list,tuple)):entry.disable()
            self.inspector_widgets.extend((label,entry));self.field_actions[entry]=(key,value,record,None if node and editor.nodes_visible else node)
            top+=32 if isinstance(value,bool) else 61
            if key=='rotation' and record is not None:
                for index,angle in enumerate((-90,90)):
                    button=gui.elements.UIButton(pg.Rect(2+index*(width-18)//2,top-5,(width-24)//2,25),f'{angle:+d}',self.manager,container=scroll)
                    self.inspector_actions[button]=lambda angle=angle:editor.spatial.rotate(angle)
                    self.inspector_widgets.append(button)
                top+=29
        scroll.set_scrollable_area_dimensions((width-14,max(top,80)))
        restore(scroll,positions.get((position_key,'properties'),0))
        button=gui.elements.UIButton(pg.Rect(x,h-63,width,32),"Properties are edited above",self.manager);button.disable()
        self.inspector_widgets.append(button);self.full_properties=button
        if editor.nodes_visible:
            world,area=editor.regions();node_width=world.right-area.right
            panel=gui.elements.UIPanel(pg.Rect(area.right,area.y,node_width,area.h),manager=self.manager,starting_layer_height=0)
            self.inspector_widgets.append(panel)
            title=gui.elements.UILabel(pg.Rect(area.right+8,area.y+5,node_width-16,25),node.get('name',node['op']) if node else 'Node inspector',self.manager)
            self.inspector_widgets.append(title)
            fields=gui.elements.UIScrollingContainer(pg.Rect(area.right+5,area.y+35,node_width-10,max(35,area.h-40)),self.manager)
            self.inspector_widgets.append(fields);top=0
            self._inspector_nodes=fields
            for key,value in inspector_fields(node_values):
                field_name=key[-1] if isinstance(key,tuple) else key
                label=gui.elements.UILabel(pg.Rect(1,top,node_width-32,21),node.get('socket_labels',{}).get(key,field_label(key)),self.manager,container=fields)
                if field_name in ('timeline','exit_timeline') and value in ('lab','moss'):
                    entry=self.timeline_field(pg.Rect(1,top+23,node_width-32,28),fields,value)
                elif field_name in ('timelines','active_timelines','editor_timelines') and isinstance(value,(list,tuple)):
                    entry=self.timeline_field(pg.Rect(1,top+23,node_width-32,28),fields,value)
                elif isinstance(value,bool):
                    label.set_text(node.get('socket_labels',{}).get(key,field_label(key))+':')
                    label.set_dimensions((node_width-67,25))
                    entry=gui.elements.UIButton(pg.Rect(node_width-62,top,30,25),'',self.manager,container=fields);self.boolean_fields.add(entry)
                    if value:entry.select()
                else:
                    entry=gui.elements.UITextEntryLine(pg.Rect(1,top+23,node_width-32,28),self.manager,container=fields)
                    entry.set_text("" if value is None else "No items" if isinstance(value,(dict,list,tuple)) else str(value))
                    if isinstance(value,(dict,list,tuple)):entry.disable()
                self.inspector_widgets.extend((label,entry));self.field_actions[entry]=(key,value,None,node);top+=32 if isinstance(value,bool) else 59
            self.output_type_menu=None
            if node:
                actions=[]
                if node['op'] in ('entity.get','variable.get','function.parameter'):
                    from editor.native import COLORS
                    label=gui.elements.UILabel(pg.Rect(1,top,node_width-32,21),'Output type',self.manager,container=fields)
                    self.output_type_menu=gui.elements.UIDropDownMenu(list(COLORS),node.get('output_type','any'),pg.Rect(1,top+23,node_width-32,28),self.manager,container=fields)
                    self.inspector_widgets.extend((label,self.output_type_menu));top+=59
                if node['op']=='entity.instance' and record:
                    actions += [('Select in world',lambda:editor.spatial.select(record)),('Open shared definition',lambda:editor.open_definition(record)),('Make instance unique',self.make_unique)]
                if node.get('body_scope'):actions.append(('Open this group',lambda:self.open_node_group(node)))
                if node['op']=='control.switch':actions.append(('Edit named cases',lambda:self.edit_switch_cases(node)))
                if node['op'] in ('logic.greater','logic.less','logic.greater_equal','logic.less_equal'):actions.append(('Edit threshold in world',lambda:editor.project.set_spatial_threshold(node,'x',node.get('inputs',{}).get('b',0))))
                for link in editor.graph().get('links',[]):
                    if link['to'][0]==node['id']:actions.append(('Disconnect '+link['to'][1],lambda link=link:self.disconnect_node_link(link)))
                if not editor.syntax():actions.append(('Delete node',self.delete_node))
                for label,action in actions:
                    item=gui.elements.UIButton(pg.Rect(1,top,node_width-32,28),label,self.manager,container=fields)
                    self.inspector_widgets.append(item);self.node_detail_actions[item]=action;top+=33
            fields.set_scrollable_area_dimensions((node_width-32,max(35,top)))
            restore(fields,positions.get((position_key,'nodes'),0))

    def edit_switch_cases(self,node):
        def apply(text):
            from engine.content.graph import ports
            cases=[part.strip() for part in text.split(',') if part.strip()]
            ports({**node,'cases':cases},True)
            connected={link['from'][1] for link in self.editor.graph().get('links',[]) if link['from'][0]==node['id']}
            missing=connected-set(cases)-{'default'}
            if missing:raise ValueError('Disconnect these cases before removing them: '+', '.join(sorted(missing)))
            self.editor.project.checkpoint();node['cases']=cases
            self.refresh_panels(force=True)
        self.prompt('Named cases, separated by commas',', '.join(node.get('cases',[])),apply)

    def delete_node(self):
        self.editor.focus='nodes'
        if self.editor.selected and not self.editor.node_selection:self.editor.node_selection={self.editor.selected['id']}
        self.editor.handle(self.pg.event.Event(self.pg.KEYDOWN,key=self.pg.K_DELETE,mod=0))

    def open_node_group(self,node):
        self.editor.syntax_root=node['id'];self.editor.pan=[20,20];self.fit_nodes();self.refresh_panels(force=True)

    def disconnect_node_link(self,link):
        editor=self.editor;editor.project.checkpoint();graph=editor.graph()
        for identifier in (link['from'][0],link['to'][0]):
            node=next((node for node in graph['nodes'] if node['id']==identifier),None)
            if node and node['op']=='entity.instance':node.setdefault('editor',{})['in_graph']=True
        graph['links']=[item for item in graph['links'] if item is not link]
        if link.get('binding')=='circuit' and editor.project.level:
            source=next((r for r in editor.project.level['objects'] if r['id']==link['from'][0]),None)
            target=next((r for r in editor.project.level['objects'] if r['id']==link['to'][0]),None)
            if source and target:
                target['inputs']=[name for name in target.get('inputs',[target.get('source')]) if name!=source.get('name')]
                if target['type']=='piston' and target.get('source')==source.get('name'):target['source']=next(iter(target['inputs']),None)
        self.refresh_inspector()

    def timeline_field(self,rect,container,value):
        choices={'Both timelines':['lab','moss'],'Past (November 11)':['lab'],
                 'Present (November 12)':['moss'],'Neither timeline':[]}
        if isinstance(value,str):choices={label:eras[0] for label,eras in choices.items() if len(eras)==1}
        entry=self.gui.elements.UIPanel(rect,manager=self.manager,container=container,starting_layer_height=1)
        inner_width,inner_height=entry.get_container().get_size()
        for index,(era,label,date) in enumerate((('lab','Past','November 11'),('moss','Present','November 12'))):
            button=self.gui.elements.UIButton(self.pg.Rect(index*inner_width//2,0,inner_width//2-2,inner_height),label,self.manager,container=entry,tool_tip_text=date)
            if era==value or isinstance(value,(list,tuple)) and era in value:button.select()
            self.timeline_buttons[button]=(entry,era)
        self.timeline_fields[entry]=choices
        return entry

    def edit_route(self):
        self.editor.focus='world';self.editor.spatial.mode='select'
        record=self.editor.selected_object()
        if record and record.get('route'):
            from editor.world_tools import bounds
            x,y,w,h=bounds(record);camera=self.editor.game.camera
            camera.zoom=max(camera.zoom,w/max(1,camera.viewport_width*.8),h/max(1,camera.viewport_height*.7))
            camera.x=x+w/2-camera.visible_width/2;camera.y=y+h/2-camera.visible_height/2
            self.editor.camera=(camera.x,camera.y,camera.zoom)
        self.editor.status='Drag route points. Double-click a segment to add a point. Right-click an interior point to remove it.'

    def pick_color(self,entry):
        self.flush_fields()
        value=self.field_actions[entry][1]
        color=self.pg.Color(*[max(0,min(255,round(c))) for c in value])
        self.close();self.color_target=entry
        rect=self.pg.Rect(0,0,420,400);rect.center=self.editor.screen.get_rect().center
        self.modal=self.gui.windows.UIColourPickerDialog(rect,self.manager,initial_colour=color,window_title='Particle / artwork color')

    def flush_fields(self,strict=False):
        """Read widget text before queued GUI events or selection changes lose it."""
        if getattr(self,'_flushing_fields',False):return
        self._flushing_fields=True
        try:self._flush_fields(strict)
        finally:self._flushing_fields=False

    def _flush_fields(self,strict=False):
        from types import SimpleNamespace
        for entry,(key,original,record,node) in list(self.field_actions.items()):
            if entry not in self.field_actions:continue
            if entry in getattr(self,'boolean_fields',set()) or entry in getattr(self,'timeline_fields',{}):continue
            if isinstance(original,(dict,list,tuple,bool)) or not hasattr(entry,'get_text'):continue
            text=entry.get_text()
            if text==('' if original is None else str(original)):continue
            try:self.apply_field(SimpleNamespace(ui_element=entry,text=text))
            except (ValueError,TypeError) as error:
                self.editor.status='Invalid '+field_label(key)+': '+str(error)
                if strict:raise

    def apply_field(self,event):
        key,original,record,node=self.field_actions[event.ui_element];text=event.text
        value=(None if not text.strip() else json.loads(text)) if isinstance(original,(dict,list,tuple,bool)) or original is None else float(text) if isinstance(original,(int,float)) else text
        if isinstance(original,int) and not isinstance(original,bool) and isinstance(value,float) and value.is_integer():value=int(value)
        if value==original and not (record is not None and len(self.editor.selection)>1):return
        owner=self.editor.world_owner if record is None and node is None and self.level_target else self.editor.project
        field=key[0] if isinstance(key,tuple) else key
        geometry_fields={'x','y','width','height','rotation','scale_x','scale_y','layer','opacity','color','timelines','active_timelines','route','polygon_points','dirt_polygon','fill_polygon','settings'}
        if owner.level and ((record is not None and field in geometry_fields) or (record is None and node is None and self.level_target)):
            owner.checkpoint_level()
        else:owner.checkpoint()
        # Rebuilding refreshes the inspector synchronously. Mark this text as
        # committed before that refresh can attempt to flush it again.
        self.field_actions[event.ui_element]=(key,value,record,node)
        if record is None and node is None and self.level_target:
            from editor.level_settings import apply
            if isinstance(key,tuple):
                import copy
                from editor.level_settings import values
                settings=copy.deepcopy(values(self.level_target));assign_field(settings,key,value)
                apply(self.level_target,{key[0]:settings[key[0]]})
            else:apply(self.level_target,{key:value})
            if isinstance(key,str) and key.startswith('ref:'):
                self.inspector_stamp=None;self.refresh_inspector()
            else:
                self.editor.camera=(self.editor.game.camera.x,self.editor.game.camera.y,self.editor.game.camera.zoom);self.editor.rebuild()
        elif record is not None:
            from editor.multi_edit import apply
            apply(self.editor,record,key,value)
            self.editor.camera=(self.editor.game.camera.x,self.editor.game.camera.y,self.editor.game.camera.zoom);self.editor.rebuild()
        elif node["op"]=="literal":node["value"]=value
        elif self.editor.syntax():assign_field(node['fields'],key,value)
        elif key in {'timeline':('name','duration','restart_on_start','autostart'),'timeline.event':('name','time'),'timeline.interpolate':('name','clamp','shortest_path')}.get(node['op'],()):node[key]=value
        else:assign_field(node.setdefault("inputs",{}),key,value)
        if self.editor.timeline_panel and self.editor.group==self.editor.timeline_panel.path:self.editor.timeline_panel.changed()
        self.editor.status="Edited "+field_label(key)

    def build_toolbar(self):
        """Project actions above viewport tools, matching the HTML workshop."""
        for button in self.buttons:button.kill()
        for widget in getattr(self,'toolbar_widgets',[]):widget.kill()
        self.buttons={};self.toolbar_widgets=[]
        pg=self.pg;gui=self.gui;editor=self.editor;w=editor.screen.get_width()
        def button(label,action,x,y,width):
            item=gui.elements.UIButton(pg.Rect(x,y,width,29),label,self.manager)
            self.buttons[item]=action
            return item
        header=[('Main menu',editor.main_menu,93),('Open',self.open,60),('Save .timecat',self.save,104),
                ('Save & playtest',self.play,119),('Stop test',self.stop,77),('Docs F1',self.open_docs,75),('Publish',self.open_publish,70)]
        x=max(228,w-sum(width+6 for _,_,width in header)-16)
        for label,action,width in header:
            button(label,action,x,10,width);x+=width+6
        self.more_actions={
            'Reload .timecat':editor.rebuild,'Import SVG':self.import_svg,
            'Export HTML':lambda:__import__('editor.web_export',fromlist=['open_dialog']).open_dialog(self),
            'Open content':self.open,'New entity':self.new_entity,'Artwork':self.open_art,
            'Entity properties':self.values,'Graph groups':self.groups,'Helper graphs':self.entity_helpers,
            'Add node':lambda:self.palette('nodes'),'Shared scripts':lambda:self.palette('scripts'),
            'Timeline':self.timeline,'Arrange nodes':editor.arrange_nodes,
            'Append statement':editor.append_statement,'Audio on/off':self.toggle_audio,
            'Make instance unique':self.make_unique,'Campaign order':self.campaign_order,'Auto level outline':self.auto_level_outline,'Edit level boundary':self.level_boundary,'Click levels in order':self.click_level_order,'Merge selected levels':self.merge_levels,'Undo level merge':self.undo_level_merge}
        tools=[('World map',self.show_map,86),('Edit section',self.show_section,89),
               ('+ Level',editor.new_level,88),('Fit',self.fit,39),
               ('Select',lambda:self.tool('select'),55),('+ Add objects',lambda:self.palette('objects'),103),
               ('Edit terrain',lambda:self.tool('terrain'),88),
               ('Game view: '+('on' if editor.game_view else 'off'),self.toggle_game_view,112),
               ('Connect circuit',lambda:self.tool('wire'),110),
               ('Undo',self.undo,49),('Redo',self.redo,49),
               ('Nodes: '+('on' if editor.nodes_visible else 'off'),self.toggle_nodes,84),
               ('Level settings',editor.spatial.settings,103)]
        x=12;y=49
        for label,action,width in tools:
            if x+width>w-12:x=12;y+=35
            item=button(label,action,x,y,width)
            active=(label=='World map' and editor.spatial.map or label=='Edit section' and not editor.spatial.map
                    or label=='Select' and editor.spatial.mode=='select'
                    or label=='Edit terrain' and editor.spatial.mode=='terrain'
                    or label=='Connect circuit' and editor.spatial.mode=='wire')
            if active:item.select()
            x+=width+6
        if x+145>w-12:x=12;y+=35
        self.more_menu=gui.elements.UIDropDownMenu(['More tools']+list(self.more_actions),'More tools',pg.Rect(x,y,145,29),self.manager)
        self.toolbar_widgets.append(self.more_menu)
        editor.toolbar_bottom=y+35
        # Fixed-height navigation row; it never overlaps world or node controls.
        self.panel_stamp=None

    def undo(self):
        from editor.map_selection import history
        if history(self.editor.spatial):return
        self.editor.project.undo();self.editor.rebuild();self.refresh_panels(force=True)

    def redo(self):
        from editor.map_selection import history
        if history(self.editor.spatial,redo=True):return
        self.editor.project.redo();self.editor.rebuild();self.refresh_panels(force=True)

    def stop(self):
        process=getattr(self,'terminal_test',None)
        if process is not None and process.poll() is None:process.terminate()
        self.editor.playing=False;self.editor.rebuild()

    def show_map(self):
        if not self.editor.spatial.map:self.editor.spatial.toggle_map()
        self.build_toolbar()

    def show_section(self):
        if self.editor.spatial.map:self.editor.spatial.toggle_map()
        self.build_toolbar()

    def fit(self):
        if self.editor.spatial.map:
            self.editor.spatial.map=False;self.editor.spatial.toggle_map();return
        level=self.editor.project.level
        if level:
            camera=self.editor.game.camera;area=self.editor.regions()[0]
            width=level['right']-level['left'];camera.zoom=(width+20)/max(30,area.w//6)
            camera.x=level['left']-10;camera.y=level['floor']-camera.visible_height*.25

    def merge_levels(self):
        from editor.merge_levels import MergeLevels
        self.merge_dialog=MergeLevels(self)

    def undo_level_merge(self):
        from editor.merge_levels import undo_merge
        undo_merge(self.editor)

    def auto_level_outline(self):
        from editor.level_boundary import regenerate
        regenerate(self.editor)

    def level_boundary(self):
        from editor.level_boundary import begin
        begin(self.editor)

    def click_level_order(self):
        from editor.click_order import begin
        begin(self.editor)

    def campaign_order(self):
        from editor.level_order import LevelOrder
        self.level_order=LevelOrder(self)

    def make_unique(self):
        record=self.editor.selected_object()
        if record:self.prompt('New definition name','CustomEntity',lambda name:self.editor.open_path(self.editor.project.unique(record,name)))

    def toggle_game_view(self):self.editor.game_view=not self.editor.game_view;self.build_toolbar()
    def toggle_nodes(self):self.editor.nodes_visible=not self.editor.nodes_visible;self.build_toolbar()
    def toggle_audio(self):
        from engine.scene_audio import SceneAudio
        self.editor.preview_audio=not self.editor.preview_audio;self.editor.game._editor_muted=not self.editor.preview_audio
        if not self.editor.preview_audio:
            SceneAudio.stop_music()
            if self.pg.mixer.get_init():self.pg.mixer.stop()
        self.build_toolbar()

    def tool(self,name):
        self.editor.spatial.mode=name;self.editor.status=name.title()+" tool";self.build_toolbar()

    def open_publish(self):
        from editor.publish_dialog import PublishDialog
        self.editor.playing=False
        self.publishing=PublishDialog(self)

    def open_docs(self):
        from editor.docs_viewer import DocsViewer
        if self.docs is None or self.docs.closed:self.docs=DocsViewer(self)
        self.editor.playing=False
        if self.editor.timeline_panel:self.editor.timeline_panel.playing=False

    def palette(self,name):
        self.editor.palette=name;self.editor.palette_filter="";self.editor.palette_scroll=0

    def open(self):self.file_dialog("Open TimeCat content",{".timecat"},self.editor.open_path)
    def save(self):self.editor.save_all()
    def play(self):
        self.save()
        editor=self.editor;level=editor.project.level
        spawn=editor.last_world_click if editor.play_from_cursor else None
        if editor.play_mode=='Terminal' and level:
            from editor.playtest import launch_terminal
            previous=getattr(self,'terminal_test',None)
            if previous is not None and previous.poll() is None:previous.terminate()
            self.terminal_test=launch_terminal(editor.project,level,editor.preview_timeline,spawn);return
        editor.rebuild()
        editor.game.camera.zoom=.72 if level and level.get('scene')=='origin' else 1
        viewport,_=editor.regions()
        editor.game.camera.viewport_height=36
        editor.game.camera.viewport_width=max(1,round(36*viewport.w/max(1,viewport.h)))
        if level:
            from editor.playtest import apply_editor_checkpoint
            apply_editor_checkpoint(editor.game,level['id'],editor.preview_timeline,spawn)
        editor.playing=True
    def values(self):
        self.refresh_inspector()
    def groups(self):
        if self.editor.syntax() or self.editor.program():self.palette("groups")
        else:
            choices=["graph"] if self.editor.project.level else list(self.editor.project.data.get("graphs",{}))
            if self.editor.group.startswith('class:'):
                choices=list(self.editor.project.data['classes'][self.editor.group.split(':')[1]]['graphs'])
            elif self.editor.group.startswith('module:'):
                choices=list(self.editor.project.data['functions'])
            if self.editor.group.startswith('cutscene:'):
                identifier=self.editor.group.split(':')[1]
                definition=next(node['implementation'] for node in self.editor.project.data['graph']['nodes'] if node['id']==identifier)
                if definition.get('blueprint'):choices=list(definition['graphs'])
            if self.editor.group.startswith('library:'):
                library=self.editor.project.data['libraries'][self.editor.group.split(':')[1]]
                choices=[*library.get('functions',{}),*(name+'.'+method for name,definition in library.get('classes',{}).items() for method in definition['graphs'])]
            self.prompt("Open graph: "+', '.join(choices),choices[0] if choices else 'graph',lambda text:self.choose_group(text),False)

    def entity_helpers(self):
        libraries=self.editor.project.data.get('libraries',{})
        if not libraries:self.editor.status='This entity has no additional helper graphs.';return
        def choose(name):
            if name not in libraries:raise ValueError('Choose one of: '+', '.join(libraries))
            self.editor.group='library:'+name;self.editor.syntax_root=None;self.editor.pan=[20,20];self.editor.nodes_visible=True;self.refresh_panels(force=True)
        self.prompt('Open entity helper graph: '+', '.join(libraries),next(iter(libraries)),choose)
    def choose_group(self,name):
        if not name.isidentifier() and not (self.editor.group.startswith('library:') and len(name.split('.'))==2 and all(part.isidentifier() for part in name.split('.'))):raise ValueError("Use an identifier for the event")
        editor=self.editor
        if editor.group.startswith('class:'):
            component=editor.group.split(':')[1]
            choices=editor.project.data['classes'][component]['graphs']
            if name not in choices:raise ValueError('Choose one of: '+', '.join(choices))
            editor.group='class:'+component+':'+name
        elif editor.group.startswith('module:'):
            if name not in editor.project.data['functions']:raise ValueError('Choose an existing level function')
            editor.group='module:'+name
        elif editor.group.startswith('library:'):
            library=editor.group.split(':')[1]
            functions=editor.project.data['libraries'][library].get('functions',{})
            classes=editor.project.data['libraries'][library].get('classes',{})
            choices=[*functions,*(component+'.'+method for component,definition in classes.items() for method in definition['graphs'])]
            if name not in choices:raise ValueError('Choose one of: '+', '.join(choices))
            editor.group='library:'+library+':'+name
        elif editor.group.startswith('cutscene:'):
            identifier=editor.group.split(':')[1]
            implementation=next(node['implementation'] for node in editor.project.data['graph']['nodes'] if node['id']==identifier)
            if implementation.get('blueprint'):
                if name not in implementation['graphs']:raise ValueError('Choose one of: '+', '.join(implementation['graphs']))
                editor.group='cutscene:'+identifier+':'+name
            else:editor.group='graph'
        else:editor.group=name if not editor.project.level else "graph"
        graph=editor.graph()
        if not graph.get("nodes"):
            editor.project.checkpoint()
            from engine.content.graph import NODES
            op="event."+name if "event."+name in NODES else "event.custom"
            graph["nodes"]=[{"id":"entry","op":op,"inputs":{"name":name},"editor":{"x":0,"y":0}}]
        elif editor.project.level and editor.group=='graph':
            from engine.content.ids import new_id
            editor.project.checkpoint()
            node={'id':new_id('event'),'op':'event.custom','inputs':{'name':name},'editor':{'x':30-editor.pan[0],'y':30-editor.pan[1]}}
            graph['nodes'].append(node);editor.selected=node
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
            from tools.artwork.convert_svg import convert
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

    def cancel_exit(self):
        self.editor.exit_to_menu=False
        self.close()

    def confirm_unsaved(self,projects):
        self.close();self.editor.playing=False;pg=self.pg;w,h=self.editor.screen.get_size()
        self.modal=self.gui.elements.UIWindow(pg.Rect((w-480)//2,(h-215)//2,480,215),self.manager,window_display_title='Unsaved changes')
        self.modal.set_blocking(True)
        self.gui.elements.UITextBox('Save changes before closing? Your level and node edits will be kept if you cancel.',pg.Rect(10,8,430,82),self.manager,container=self.modal)
        def finish(save):
            if save:
                for project in projects:project.save()
            self.close();self.editor.running=False
        for index,(label,action) in enumerate((('Save and exit',lambda:finish(True)),('Discard',lambda:finish(False)),('Cancel',self.cancel_exit))):
            button=self.gui.elements.UIButton(pg.Rect(10+index*145,105,135,34),label,self.manager,container=self.modal);self.modal_actions[button]=action

    def remove_level_reference(self,name):
        self.flush_fields()
        editor=self.editor;owner=editor.world_owner if editor.world_owner and editor.world_owner.level else editor.project
        if not owner.level:return
        owner.checkpoint_level();owner.level.setdefault('refs',{}).pop(name,None)
        # Metadata edits can be saved even while the gameplay graph is unfinished.
        self.inspector_stamp=None;self.refresh_inspector()
        editor.status='Removed reference: '+name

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
            if key in ('width','auto_bounds'):continue
            gui.elements.UILabel(pg.Rect(4,top,170,28),('Checkpoint name' if key=='name' else key.replace('_',' ').replace('ref:','Reference: ')),self.manager,container=scroll)
            entry=gui.elements.UITextEntryLine(pg.Rect(180,top,max(120,width-250),28),self.manager,container=scroll);entry.set_text(str(value));fields[key]=(entry,value)
            if key.startswith('ref:'):
                entry.set_dimensions((max(80,width-325),28))
                remove=gui.elements.UIButton(pg.Rect(width-135,top,75,28),'Clear',self.manager,container=scroll)
                self.modal_actions[remove]=lambda entry=entry:entry.set_text('')
            top+=36
        scroll.set_scrollable_area_dimensions((width-60,top+10))
        def commit():
            changes={key:float(entry.get_text()) if isinstance(value,(float,int)) else entry.get_text() for key,(entry,value) in fields.items()}
            candidate=dict(level)
            import copy
            candidate=copy.deepcopy(level);apply(candidate,changes)
            self.editor.project.checkpoint();level.clear();level.update(candidate);self.close();self.editor.rebuild()
        button=gui.elements.UIButton(pg.Rect(8,height-85,130,32),'Apply',self.manager,container=self.modal);self.modal_actions[button]=commit
        button=gui.elements.UIButton(pg.Rect(150,height-85,130,32),'Cancel',self.manager,container=self.modal);self.modal_actions[button]=self.close
        button=gui.elements.UIButton(pg.Rect(292,height-85,170,32),'Edit level shape',self.manager,container=self.modal)
        self.modal_actions[button]=lambda:(self.close(),self.level_boundary())

    def close(self):
        if self.modal is getattr(self,'palette_window',None):self.editor.palette=None
        if self.modal is not None:self.modal.kill()
        self.modal=self.entry=self.apply=self.callback=self.file_callback=None
        self.modal_actions={}

    def process(self,event):
        gui=self.gui
        if getattr(self,'level_order',None) and self.level_order.process(event):return True
        if self.references.process(event):return True
        if event.type==gui.UI_COLOUR_PICKER_COLOUR_PICKED and event.ui_element is self.modal:
            from types import SimpleNamespace
            entry=self.color_target;original=self.field_actions[entry][1]
            color=list(event.colour)[:len(original)]
            self.apply_field(SimpleNamespace(ui_element=entry,text=json.dumps(color)))
            self.close();self.refresh_inspector();return True
        if event.type==self.pg.MOUSEWHEEL:
            position=getattr(event,'pos',self.pg.mouse.get_pos())
            lists=([getattr(self,'palette_list',None)] if self.modal is not None else
                   [getattr(self,'entity_list',None),getattr(self,'objects',None)])
            for listing in lists:
                if listing is None or not listing.rect.collidepoint(position):continue
                bar=listing.scroll_bar
                if bar is not None:
                    offset=bar.start_percentage*listing.total_height_of_list
                    offset=max(0,min(listing.lowest_list_pos,offset-event.y*listing.list_item_height*2))
                    bar.set_scroll_from_start_percentage(offset/max(1,listing.total_height_of_list))
                return True
        # Route wheel input by the actual viewport, including when the pointer
        # is over a thumbnail's image/label rather than its underlying button.
        if event.type==self.pg.MOUSEWHEEL and self.modal is None and getattr(self,'palette_scroll',None):
            position=getattr(event,'pos',self.pg.mouse.get_pos())
            if self.palette_rect.collidepoint(position):
                scroll=self.palette_scroll;bar=scroll.vert_scroll_bar
                if bar is not None:
                    height=scroll.scrollable_container.rect.height
                    offset=max(0,-scroll.scrollable_container.relative_rect.y)
                    maximum=max(0,height-scroll._view_container.rect.height)
                    offset=max(0,min(maximum,offset-event.y*46))
                    bar.set_scroll_from_start_percentage(offset/max(1,height))
                    scroll.scrollable_container.set_relative_position((0,-round(offset)))
                    self.update_palette_rows()
                return True
        if event.type==self.pg.VIDEORESIZE:
            size=(max(900,event.w),max(600,event.h))
            self.editor.screen=set_mode(self.pg,size,self.pg.RESIZABLE)
            self.manager.set_window_resolution(size);self.build_toolbar();self.refresh_panels(force=True)
            return True
        # pygame_gui posts FINISHED to the next event batch. Commit before this
        # click can deselect the object and destroy its inspector widgets.
        if event.type in (self.pg.MOUSEBUTTONDOWN,self.pg.QUIT) or (
            event.type==self.pg.KEYDOWN and (event.key in (self.pg.K_RETURN,self.pg.K_TAB,self.pg.K_F5) or
            event.key==self.pg.K_s and event.mod&self.pg.KMOD_CTRL)):
            self.flush_fields()
        consumed=self.manager.process_events(event)
        if event.type==self.pg.KEYDOWN and event.key==self.pg.K_F1:self.open_docs();return True
        if self.publishing is not None and not self.publishing.closed:return self.publishing.process(event)
        if self.docs is not None and not self.docs.closed:
            if event.type==self.pg.QUIT:self.docs.close();self.editor.close();return True
            return self.docs.process(event)
        if self.art is not None and not self.art.closed:
            if event.type==self.pg.QUIT:self.art.close();self.editor.close();return True
            return self.art.process(event)
        if event.type==self.pg.MOUSEBUTTONDOWN and event.button==1 and self.palette_tiles:
            for button,entry in self.palette_tiles.items():
                if button.rect.collidepoint(event.pos) and self.palette_rect.collidepoint(event.pos):
                    self.entity_drag={'entry':entry,'start':event.pos,'dragging':False};break
        if event.type==self.pg.MOUSEBUTTONDOWN and event.button==1 and getattr(self,'entity_list',None) is not None:
            for item in self.entity_list.item_list:
                button=item.get('button_element')
                if button and button.rect.collidepoint(event.pos):
                    entry=next((entry for entry in self.entity_catalog if entry['label']==item['text']),None)
                    if entry:self.entity_drag={'entry':entry,'start':event.pos,'dragging':False}
                    break
        if event.type==self.pg.MOUSEMOTION and self.entity_drag and event.buttons[0]:
            import math
            if math.dist(event.pos,self.entity_drag['start'])>7:self.entity_drag['dragging']=True
            if self.entity_drag['dragging']:return True
        if event.type==self.pg.MOUSEBUTTONUP and event.button==1 and self.entity_drag:
            drag=self.entity_drag;self.entity_drag=None
            if drag['dragging'] and self.editor.regions()[0].collidepoint(event.pos):
                self.editor.spatial.place(drag['entry'],event.pos);self.ignore_palette_selection=drag['entry']['label'];return True
        if event.type==self.pg.MOUSEBUTTONDOWN and event.button==1 and hasattr(self,"objects"):
            for item in self.objects.item_list:
                button=item.get("button_element")
                if button and button.rect.collidepoint(event.pos):
                    identifier=self.object_labels.get(item["text"])
                    record=next((r for r in (self.editor.project.level or {}).get("objects",[]) if r["id"]==identifier),None)
                    if record:self.object_drag={"record":record,"start":event.pos,"dragging":False,"reference_slots":self.references.drop_slots()}
                    break
        if event.type==self.pg.MOUSEMOTION and self.object_drag and event.buttons[0]:
            import math
            if math.dist(event.pos,self.object_drag["start"])>7:self.object_drag["dragging"]=True
            if self.object_drag["dragging"]:return True
        if event.type==self.pg.MOUSEBUTTONUP and event.button==1 and self.object_drag:
            drag=self.object_drag;self.object_drag=None
            if drag['dragging']:
                for rect,slot in drag.get('reference_slots',[]):
                    if rect.collidepoint(event.pos):
                        record=drag['record'];self.references.set_slot(slot,record.get('name') or record['id']);return True
            area=self.editor.regions()[1]
            if drag["dragging"] and area.collidepoint(event.pos):
                self.editor.group="graph";graph=self.editor.graph();record=drag["record"]
                self.editor.project.checkpoint()
                node=next((n for n in graph["nodes"] if n["id"]==record["id"]),None)
                if node is None:
                    node={"id":record["id"],"op":"entity.instance","entity":record["id"],"definition":record.get("entity_class",record["type"])};graph["nodes"].append(node)
                node.setdefault("editor",{}).update(x=(event.pos[0]-area.x)/self.editor.zoom-self.editor.pan[0],y=(event.pos[1]-area.y)/self.editor.zoom-self.editor.pan[1],in_graph=True,native_layout=True)
                self.editor.selected=node;self.editor.object_id=record["id"];self.refresh_panels();return True
        if event.type==gui.UI_TEXT_ENTRY_CHANGED and event.ui_element==getattr(self,"palette_search",None) and self.modal is getattr(self,'palette_window',None):
            self.editor.palette_filter=event.text;self.palette_list.set_item_list(self.editor.palette_items());return True
        if event.type==gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==getattr(self,"palette_list",None) and self.modal is getattr(self,'palette_window',None):
            self.editor.choose_palette(event.text);self.close();self.refresh_panels(force=True);return True
        if event.type==gui.UI_TEXT_ENTRY_CHANGED and event.ui_element==getattr(self,"entity_search",None):
            self.entity_filter=event.text
            self.rebuild_entity_palette();return True
        if event.type==gui.UI_TEXT_ENTRY_CHANGED and event.ui_element==getattr(self,"object_search",None):
            self.object_filter=event.text
            records=[r for r in (self.editor.project.level or {}).get('objects',[]) if object_matches(event.text,r)]
            labels=[r.get('name',r['id'])+' / '+r['type'] for r in records]
            self.object_labels={label:r['id'] for label,r in zip(labels,records)};self.objects.set_item_list(labels);return True
        if event.type==gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==getattr(self,"entity_list",None):
            if getattr(self,'ignore_palette_selection',None)==event.text:self.ignore_palette_selection=None;return True
            self.select_palette_entry(next(entry for entry in self.entity_catalog if entry['label']==event.text))
            return True
        if event.type==gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==getattr(self,"objects",None):
            self.editor.activate_world()
            self.editor.object_id=self.object_labels.get(event.text);self.editor.selection={self.editor.object_id};self.editor.focus='world';self.editor.selected=None
            graph=self.editor.graph()
            linked={key for link in graph.get("links",[]) for key in (link["from"][0],link["to"][0])}
            node=next((node for node in graph.get("nodes",[]) if node["id"]==self.editor.object_id and (node.get("editor",{}).get("in_graph") or node["id"] in linked)),None)
            if node:self.editor.selected=node
            self.refresh_panels();return True
        if event.type==gui.UI_SELECTION_LIST_DOUBLE_CLICKED_SELECTION and event.ui_element==getattr(self,"objects",None):
            record=self.editor.selected_object()
            if record:self.editor.open_definition(record);self.refresh_panels(force=True)
            return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==getattr(self,'output_type_menu',None):
            self.editor.project.checkpoint();self.editor.selected['output_type']=event.text;self.refresh_inspector();return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==getattr(self,'play_mode_menu',None):
            self.editor.play_mode=event.text;return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==getattr(self,"node_group",None):
            self.editor.syntax_root=self.node_groups[event.text];self.editor.selected=None;self.editor.pan=[20,20];self.fit_nodes();return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==getattr(self,"timeline_menu",None):
            self.editor.timeline_view={'Present above / past below':'stacked','Present':'moss','Past':'lab'}[event.text]
            if self.editor.timeline_view!='stacked':
                self.editor.preview_timeline=self.editor.timeline_view
                self.editor.camera=(self.editor.game.camera.x,self.editor.game.camera.y,self.editor.game.camera.zoom);self.editor.rebuild()
            return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==getattr(self,"more_menu",None):
            action=self.more_actions.get(event.text)
            if action:action()
            self.build_toolbar();return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==getattr(self,"level_menu",None):
            self.editor.open_path(self.level_paths[event.text]);self.refresh_panels(force=True);return True
        if event.type==gui.UI_TEXT_ENTRY_FINISHED and event.ui_element==getattr(self,'snap_entry',None):
            import math
            step=float(event.text)
            if not math.isfinite(step) or step<.05:raise ValueError('Snap must be at least 0.05')
            self.editor.snap=step;return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element in getattr(self,'timeline_fields',{}):
            from types import SimpleNamespace
            value=self.timeline_fields[event.ui_element][event.text]
            self.apply_field(SimpleNamespace(ui_element=event.ui_element,text=json.dumps(value)))
            self.refresh_inspector();return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element in getattr(self,'choice_fields',set()):
            self.apply_field(event);return True
        if event.type==gui.UI_TEXT_ENTRY_FINISHED and event.ui_element in self.field_actions:
            from types import SimpleNamespace
            self.apply_field(SimpleNamespace(ui_element=event.ui_element,text=event.ui_element.get_text()));return True
        if event.type==gui.UI_BUTTON_PRESSED:
            if event.ui_element in getattr(self,'timeline_buttons',{}):
                from types import SimpleNamespace
                entry,era=self.timeline_buttons[event.ui_element]
                original=self.field_actions[entry][1]
                if isinstance(original,str):value=era
                else:value=[item for item in ('lab','moss') if (item in original) != (item==era)]
                self.apply_field(SimpleNamespace(ui_element=entry,text=json.dumps(value) if not isinstance(original,str) else value))
                self.refresh_inspector();return True
            if event.ui_element in self.boolean_fields:
                from types import SimpleNamespace
                original=self.field_actions[event.ui_element][1]
                self.apply_field(SimpleNamespace(ui_element=event.ui_element,text=json.dumps(not original)));self.refresh_inspector();return True
            if event.ui_element in self.node_detail_actions:self.node_detail_actions[event.ui_element]();self.refresh_panels(force=True);return True
            if event.ui_element==getattr(self,'cursor_button',None):
                self.editor.play_from_cursor=not self.editor.play_from_cursor;self.refresh_panels(force=True);return True
            if event.ui_element in self.palette_views:
                self.palette_mode=self.palette_views[event.ui_element];self.refresh_panels(force=True);return True
            if event.ui_element in self.palette_tiles:
                entry=self.palette_tiles[event.ui_element]
                if getattr(self,'ignore_palette_selection',None)==entry['label']:self.ignore_palette_selection=None
                else:self.select_palette_entry(entry)
                return True
            if event.ui_element in self.inspector_actions:self.inspector_actions[event.ui_element]();return True
            if event.ui_element in self.node_actions:self.node_actions[event.ui_element]();return True
            if event.ui_element in self.modal_actions:self.modal_actions[event.ui_element]();return True
            if event.ui_element in self.buttons:self.buttons[event.ui_element]();return True
            if event.ui_element==self.apply:
                text=self.entry.get_text();callback=self.callback
                # Keep the form open after validation errors.
                callback(text);self.close();return True
            if event.ui_element==getattr(self,"full_properties",None):
                self.editor.spatial.settings() if self.level_target and not self.editor.selected_object() else self.values()
                return True
        if event.type==gui.UI_FILE_DIALOG_PATH_PICKED and event.ui_element==self.modal:
            callback=self.file_callback;self.close();callback(event.text);return True
        if event.type==gui.UI_WINDOW_CLOSE and event.ui_element==self.modal:
            self.cancel_exit() if self.editor.exit_to_menu else self.close();return True
        if self.modal is not None:
            if event.type==self.pg.KEYDOWN and event.key==self.pg.K_ESCAPE:
                self.cancel_exit() if self.editor.exit_to_menu else self.close()
            if event.type==self.pg.QUIT:self.close();self.editor.close()
            return True
        if event.type in (self.pg.KEYDOWN,self.pg.TEXTINPUT) and any(getattr(entry,"is_focused",False) for entry in [*self.field_actions,getattr(self,"entity_search",None),getattr(self,"object_search",None),getattr(self,"snap_entry",None)]):
            if event.type==self.pg.TEXTINPUT or (event.key not in (self.pg.K_F5,self.pg.K_F6,self.pg.K_ESCAPE) and not(event.mod&self.pg.KMOD_CTRL and event.key==self.pg.K_s)):return True
        if self.editor.spatial.drag and event.type in (self.pg.MOUSEBUTTONUP,self.pg.MOUSEMOTION):return False
        if event.type in (self.pg.MOUSEBUTTONDOWN,self.pg.MOUSEBUTTONUP,self.pg.MOUSEMOTION) and event.pos[1]<self.editor.toolbar_bottom+5:return True
        if event.type in (self.pg.MOUSEBUTTONDOWN,self.pg.MOUSEBUTTONUP,self.pg.MOUSEMOTION):
            if self.editor.spatial.drag or self.editor.regions()[0].collidepoint(event.pos):return False
        return bool(consumed)

    def update(self,elapsed):
        from editor.web_export import poll
        poll(self)
        from editor.theme import update_windows
        update_windows(self.manager)
        if self.docs is not None and not self.docs.closed:self.docs.layout()
        self.manager.update(elapsed)
        self.update_palette_rows()
        # Render only visible thumbnail cells, bounded to keep editing responsive.
        count=0
        for item in self.thumbnail_images:
            image,entry,ready=item
            if not ready and image.rect.colliderect(self.palette_rect):
                image.set_image(self.thumbnails.get(entry));item[2]=True;count+=1
                if count>=2:break
    def draw(self):
        self.manager.draw_ui(self.editor.screen)
        from editor.reference_fields import draw_checkboxes
        draw_checkboxes(self)
        if self.art is not None and not self.art.closed:self.art.draw()
        if self.entity_drag and self.entity_drag['dragging']:
            x,y=self.pg.mouse.get_pos();self.editor.label(self.entity_drag['entry']['label'],(x+14,y+12),(224,233,181))
        if self.object_drag and self.object_drag["dragging"]:
            x,y=self.pg.mouse.get_pos();self.editor.label(self.object_drag["record"]["id"],(x+14,y+12),(224,233,181))


def read_level_name(path):
    from engine.content.files import read
    return read(path)["level"]["name"]
