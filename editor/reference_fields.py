"""Entity reference list controls, picking and object-list drop targets."""
import copy
from editor.inspector_fields import assign


class ReferenceFields:
    def __init__(self,ui):
        self.ui=ui;self.rows=[];self.menus={};self.pick=None

    def records(self):return (self.ui.editor.display_level or {}).get('objects',[])

    def commit(self,owner,key,values):
        editor=self.ui.editor
        record=next((r for r in self.records() if r['id']==owner),None)
        if record is None:return
        editor.project.checkpoint_level()
        from editor.multi_edit import apply,targets
        affected=targets(editor,record,key)
        apply(editor,record,key,list(values))
        if key=='inputs':
            for target in affected:
                if target.get('type')=='piston':target['source']=next((v for v in values if v),'')
            from engine.content.levels import placement_graph
            editor.project.data['graph']=placement_graph(editor.project.level,editor.project.graph())
        editor.camera=(editor.game.camera.x,editor.game.camera.y,editor.game.camera.zoom)
        editor.object_id=owner
        if owner not in editor.selection:editor.selection={owner}
        editor.rebuild()
        self.ui.inspector_stamp=None;self.ui.refresh_inspector()

    def build(self,record,key,values,scroll,top,width):
        ui=self.ui;pg=ui.pg;gui=ui.gui
        owner=record['id'];values=list(values)
        options={'None':None}
        for r in self.records():
            if r['id']!=owner and r.get('type')!='wire':
                label=str(r.get('name') or r['id'])
                if label in options:label+=' ('+r['id']+')'
                options[label]=r.get('name') or r['id']
        for index,value in enumerate(values):
            choices=dict(options)
            selected=next((label for label,v in choices.items() if v==value),None)
            if selected is None:selected=str(value);choices[selected]=value
            menu=gui.elements.UIDropDownMenu(list(choices),selected,pg.Rect(2,top,width-22,29),ui.manager,container=scroll)
            pick=gui.elements.UIButton(pg.Rect(2,top+32,92,28),'Pick object',ui.manager,container=scroll)
            remove=gui.elements.UIButton(pg.Rect(100,top+32,width-120,28),'Remove',ui.manager,container=scroll)
            slot=(owner,key,copy.deepcopy(values),index)
            self.menus[menu]=(slot,choices);self.rows.append((menu,slot,scroll))
            ui.inspector_actions[pick]=lambda slot=slot:self.start_pick(slot)
            ui.inspector_actions[remove]=lambda slot=slot:self.remove(slot)
            ui.inspector_widgets.extend((menu,pick,remove));top+=66
        add=gui.elements.UIButton(pg.Rect(2,top,width-19,27),'+ Add input / drop object',ui.manager,container=scroll)
        slot=(owner,key,copy.deepcopy(values),len(values));self.rows.append((add,slot,scroll))
        ui.inspector_actions[add]=lambda slot=slot:self.set_slot(slot,None)
        ui.inspector_widgets.append(add)
        return top+34

    def set_slot(self,slot,value):
        owner,key,values,index=slot;values=list(values)
        if index==len(values):values.append(value)
        else:values[index]=value
        self.commit(owner,key,values)

    def remove(self,slot):
        owner,key,values,index=slot;values=list(values);values.pop(index);self.commit(owner,key,values)

    def start_pick(self,slot):
        self.pick=slot;self.ui.editor.status='Click an object in the viewport to assign it. Esc cancels.'

    def drop_slots(self):
        return [(widget.rect.clip(scroll.rect),slot) for widget,slot,scroll in self.rows]

    def process(self,event):
        ui=self.ui;editor=ui.editor;pg=ui.pg
        if event.type==ui.gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element in self.menus:
            slot,options=self.menus[event.ui_element];self.set_slot(slot,options[event.text]);return True
        if self.pick is not None:
            if event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE:self.pick=None;return True
            if event.type==pg.MOUSEBUTTONDOWN and event.button==1 and editor.regions()[0].collidepoint(event.pos):
                from editor.world_tools import bounds,object_layer
                from editor.visibility import visible
                x,y=editor.pick_world(event.pos);timeline=editor.pane_at(event.pos)[1]
                for record in sorted(self.records(),key=object_layer,reverse=True):
                    if record['id']==self.pick[0] or record.get('type')=='wire' or not visible(record,timeline,editor.display_level):continue
                    rx,ry,w,h=bounds(record)
                    if rx<=x<=rx+w and ry<=y<=ry+h:
                        slot=self.pick;self.pick=None;self.set_slot(slot,record.get('name') or record['id']);return True
                editor.status='No object here. Click an object or press Esc.';return True
        return False


def draw_checkboxes(ui):
    pg=ui.pg;screen=ui.editor.screen
    for button in getattr(ui,'boolean_fields',()):
        if not button.alive():continue
        rect=button.rect;box=pg.Rect(rect.x+7,rect.centery-8,16,16)
        old=screen.get_clip();container=getattr(button,'ui_container',None)
        if container is not None:screen.set_clip(old.clip(container.rect))
        pg.draw.rect(screen,'#13272d',box);pg.draw.rect(screen,'#9bbdb7',box,1)
        checked=ui.field_actions.get(button,(None,False))[1]
        if checked:pg.draw.lines(screen,'#a8e8d0',False,[(box.x+3,box.y+8),(box.x+7,box.y+12),(box.x+13,box.y+4)],2)
        screen.set_clip(old)
