"""Native vector artwork editing using the same capture/compiler as the HTML engine.ui."""
import copy
import math
import uuid


def vertices(shape):
    if shape["kind"] in ("polygon","line"):return [("points",i,None,tuple(point)) for i,point in enumerate(shape["points"])]
    if shape["kind"]=="path":return [("commands",i,j,(command[j],command[j+1])) for i,command in enumerate(shape["commands"]) for j in range(1,len(command),2)]
    center=shape["center"]
    return [("center",0,None,tuple(center)),("axis_x",0,None,(center[0]+shape["axis_x"][0],center[1]+shape["axis_x"][1])),("axis_y",0,None,(center[0]+shape["axis_y"][0],center[1]+shape["axis_y"][1]))]


def transform(shape,function,vector=lambda point:point):
    if shape["kind"] in ("polygon","line"):shape["points"]=[list(function(point)) for point in shape["points"]]
    elif shape["kind"]=="path":
        commands=[]
        for command in shape["commands"]:
            result=[command[0]]
            for index in range(1,len(command),2):result.extend(function(command[index:index+2]))
            commands.append(result)
        shape["commands"]=commands
    else:
        shape["center"]=list(function(shape["center"]));shape["axis_x"]=list(vector(shape["axis_x"]));shape["axis_y"]=list(vector(shape["axis_y"]))


class ArtCanvas:
    def __init__(self,widgets,record):
        self.widgets=widgets;self.editor=widgets.editor;self.pg=widgets.pg;self.gui=widgets.gui;self.record=record
        from editor.object_art import ArtCapture
        from engine.render import draw_entity
        actor=next(item for item in self.editor.game.entities if getattr(item,"editor_id",None)==record["id"])
        self.initial_timeline=self.editor.preview_timeline;self.active_timeline=self.initial_timeline;self.drafts={};self.base_class=type(actor).__name__
        self.width,self.height=max(.1,actor.width),max(.1,actor.height);self.aspect=self.width/self.height
        capture=ArtCapture(actor.x,actor.y,self.width,self.height);draw_entity(self.editor.game,actor,capture)
        self.shapes=copy.deepcopy(capture.shapes);self.selected=set();self.history=[];self.future=[];self.drag=None
        self.zoom=1;self.pan=[0,0];self.compiled=None;self.changed=True;self.closed=False
        pg=self.pg;gui=self.gui;w,h=self.editor.screen.get_size()
        self.window=gui.elements.UIWindow(pg.Rect(35,75,w-70,h-145),widgets.manager,window_display_title="Vector artwork / "+record["id"],resizable=True)
        self.buttons={};names=("Rectangle","Polygon","Ellipse","Curve","Delete","Raise","Lower","Undo","Redo","Fit","Apply","Cancel")
        for index,name in enumerate(names):
            button=gui.elements.UIButton(pg.Rect(8+index*min(92,(w-110)//len(names)),8,min(89,(w-110)//len(names)-3),30),name,widgets.manager,container=self.window)
            self.buttons[button]=name
        self.color=gui.elements.UITextEntryLine(pg.Rect(8,44,120,28),widgets.manager,container=self.window);self.color.set_text("#b4cc91")
        self.opacity=gui.elements.UITextEntryLine(pg.Rect(136,44,65,28),widgets.manager,container=self.window);self.opacity.set_text("1")
        self.caption=gui.elements.UILabel(pg.Rect(210,45,max(100,w-365),26),"Shift: multi-select | Alt: vertices | Wheel: zoom | Middle-drag: pan",widgets.manager,container=self.window)
        self.shader=gui.elements.UISelectionList(pg.Rect(max(50,w-330),85,205,max(120,h-370)),[],widgets.manager,container=self.window)
        self.update_list();self.function=None;self.fit_bounds=None
        records=[item for item in (self.editor.display_level or {}).get('objects',[]) if any(getattr(actor,'editor_id',None)==item['id'] for actor in self.editor.game.entities)]
        self.object_choices={item.get('name',item.get('entity_class',item['id']))+' / '+item['id']:item for item in records}
        selected=next(label for label,item in self.object_choices.items() if item['id']==record['id'])
        self.object_menu=gui.elements.UIDropDownMenu(list(self.object_choices),selected,pg.Rect(8,80,220,27),widgets.manager,container=self.window)
        self.timeline_menu=gui.elements.UIDropDownMenu(['Past','Present'],'Past' if self.active_timeline=='lab' else 'Present',pg.Rect(235,80,110,27),widgets.manager,container=self.window)
        self.save_mode=gui.elements.UIDropDownMenu(['This object only (new class)','Replace original class drawing'],'This object only (new class)',pg.Rect(352,80,245,27),widgets.manager,container=self.window)
        self.outline=gui.elements.UITextEntryLine(pg.Rect(210,44,120,28),widgets.manager,container=self.window);self.outline.set_text('#000000')
        self.outline.tool_tip_text='Outline color';self.color.tool_tip_text='Shape color';self.opacity.tool_tip_text='Opacity'
        self.caption.set_text('Shift: multi-select | Alt: vertices | Wheel: zoom')
        self.caption.set_relative_position((340,45));self.caption.set_dimensions((max(100,w-495),26))
        self.window.set_blocking(True)

    def update_list(self):
        self.shader.set_item_list([str(index+1)+" / "+shape["kind"] for index,shape in enumerate(self.shapes)])

    def remember(self):self.history.append(copy.deepcopy(self.shapes));self.history=self.history[-50:];self.future=[]

    def undo(self,redo=False):
        source=self.future if redo else self.history;target=self.history if redo else self.future
        if source:target.append(self.shapes);self.shapes=source.pop();self.selected.clear();self.changed=True;self.update_list()

    def area(self):
        rect=self.window.rect
        return self.pg.Rect(rect.x+18,rect.y+125,max(100,rect.w-255),max(100,rect.h-155))

    def geometry(self):
        area=self.area()
        if self.fit_bounds is None:self.fit_bounds=self.bbox(range(len(self.shapes)))
        left,top,right,bottom=self.fit_bounds
        scale=min(area.w/max(.1,(right-left)*self.aspect+ .15),area.h/max(.1,bottom-top+.15))*self.zoom
        cx=(left+right)/2*self.aspect+self.pan[0];cy=1-(top+bottom)/2+self.pan[1]
        return scale,cx-area.w/scale/2,cy-area.h/scale/2

    def point(self,pos):
        scale,x,y=self.geometry();area=self.area()
        return (x+(pos[0]-area.x)/scale)/self.aspect,1-(y+(area.bottom-pos[1])/scale)

    def screen_point(self,point):
        scale,x,y=self.geometry();area=self.area()
        return area.x+(point[0]*self.aspect-x)*scale,area.bottom-((1-point[1])-y)*scale

    def bbox(self,indices):
        values=[]
        for index in indices:
            shape=self.shapes[index]
            if shape["kind"]=="ellipse":
                x,y=shape["center"];a,b=shape["axis_x"],shape["axis_y"];rx,ry=math.hypot(a[0],b[0]),math.hypot(a[1],b[1]);values.extend(((x-rx,y-ry),(x+rx,y+ry)))
            else:values.extend(entry[-1] for entry in vertices(shape))
        if not values:return (0,0,1,1)
        return min(p[0] for p in values),min(p[1] for p in values),max(p[0] for p in values),max(p[1] for p in values)

    def add(self,kind):
        self.remember();shape={"kind":kind,"color":[180,204,145],"opacity":1}
        if kind=="polygon":shape["points"]=[[.25,.25],[.75,.25],[.75,.75],[.25,.75]]
        elif kind=="ellipse":shape.update(center=[.5,.5],axis_x=[.22,0],axis_y=[0,.22])
        else:shape.update(commands=[["M",.2,.6],["C",.3,.2,.7,.9,.8,.3]],fill=False,stroke_width=.006)
        self.shapes.append(shape);self.selected={len(self.shapes)-1};self.changed=True;self.update_list()

    def stash(self):
        self.drafts[(self.record['id'],self.active_timeline)]={'record':self.record,'class':self.base_class,'shapes':copy.deepcopy(self.shapes),'aspect':self.aspect,'width':self.width,'height':self.height}

    def switch_artwork(self,record,timeline):
        self.stash();self.record=record;self.active_timeline=timeline
        self.editor.preview_timeline=timeline;self.editor.apply_preview_timeline(timeline)
        actor=next(actor for actor in self.editor.game.entities if getattr(actor,'editor_id',None)==record['id'])
        self.base_class=type(actor).__name__
        draft=self.drafts.get((record['id'],timeline))
        if draft:
            self.width,self.height,self.aspect=draft['width'],draft['height'],draft['aspect'];self.shapes=copy.deepcopy(draft['shapes'])
        else:
            from editor.object_art import ArtCapture
            from engine.render import draw_entity
            self.width,self.height=max(.1,actor.width),max(.1,actor.height);self.aspect=self.width/self.height
            capture=ArtCapture(actor.x,actor.y,self.width,self.height);draw_entity(self.editor.game,actor,capture);self.shapes=copy.deepcopy(capture.shapes)
        self.selected=set();self.history=[];self.future=[];self.zoom=1;self.pan=[0,0];self.fit_bounds=None;self.changed=True;self.update_list()

    def apply(self):
        from editor.object_art import compile_art
        from editor.python_artwork import save_artwork,replace_class_artwork
        from engine.content.files import ROOT
        self.stash();owner=self.editor.world_owner or self.editor.project;owner.checkpoint()
        for (identifier,timeline),draft in self.drafts.items():
            result=compile_art({'shapes':draft['shapes'],'aspect':draft['aspect']})
            name='ArtEdited'+uuid.uuid4().hex[:10]
            if self.save_mode.selected_option=='Replace original class drawing':
                result.update(replace_class=draft['class'],timeline=timeline)
                replace_class_artwork({name:result},ROOT/'content/entities')
            else:
                save_artwork({name:result},ROOT/'content/entities')
                draft['record']['artwork_past' if timeline=='lab' else 'artwork_present']=name
                draft['record']['art_width']=draft['width'];draft['record']['art_height']=draft['height']
        self.close();self.editor.rebuild()

    def close(self):
        self.window.kill();self.closed=True
        self.editor.preview_timeline=self.initial_timeline;self.editor.apply_preview_timeline(self.initial_timeline)

    def process(self,event):
        pg=self.pg;gui=self.gui
        if event.type==gui.UI_WINDOW_CLOSE and event.ui_element==self.window:self.close();return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==self.object_menu:self.switch_artwork(self.object_choices[event.text],self.active_timeline);return True
        if event.type==gui.UI_DROP_DOWN_MENU_CHANGED and event.ui_element==self.timeline_menu:self.switch_artwork(self.record,'lab' if event.text=='Past' else 'moss');return True
        if event.type==gui.UI_BUTTON_PRESSED and event.ui_element in self.buttons:
            action=self.buttons[event.ui_element]
            if action in ("Rectangle","Polygon","Ellipse","Curve"):
                self.add({"Rectangle":"polygon","Polygon":"polygon","Ellipse":"ellipse","Curve":"path"}[action])
                if action=="Polygon":self.shapes[-1]["points"]=[[.2,.8],[.5,.2],[.8,.8]]
            elif action=="Undo":self.undo()
            elif action=="Redo":self.undo(True)
            elif action=="Fit":self.zoom=1;self.pan=[0,0];self.fit_bounds=None
            elif action=="Apply":self.apply()
            elif action=="Cancel":self.close()
            elif action=="Delete":
                self.remember();self.shapes=[shape for index,shape in enumerate(self.shapes) if index not in self.selected];self.selected.clear();self.changed=True;self.update_list()
            elif self.selected:
                self.remember();index=min(self.selected);target=max(0,min(len(self.shapes)-1,index+(1 if action=="Raise" else -1)))
                self.shapes[index],self.shapes[target]=self.shapes[target],self.shapes[index];self.selected={target};self.changed=True;self.update_list()
            return True
        if event.type==gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==self.shader:self.selected={int(event.text.split(" /")[0])-1};return True
        if event.type==gui.UI_TEXT_ENTRY_FINISHED and event.ui_element in (self.color,self.outline,self.opacity):
            if event.ui_element in (self.color,self.outline):
                value=event.text.lstrip("#")
                if len(value)!=6:raise ValueError("Enter a six-digit RGB color, such as #b4cc91")
                replacement=[int(value[part:part+2],16) for part in (0,2,4)]
            else:
                replacement=float(event.text)
                if not math.isfinite(replacement):raise ValueError("Opacity must be a finite number")
                replacement=max(0,min(1,replacement))
            self.remember()
            for index in self.selected:
                if event.ui_element==self.color:self.shapes[index]["color"]=replacement[:]
                elif event.ui_element==self.outline:
                    if self.shapes[index].get('stroke') is not None:self.shapes[index]['stroke']=replacement[:]
                else:self.shapes[index]["opacity"]=replacement
            self.changed=True;return True
        if event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE:self.close();return True
        area=self.area()
        if event.type==pg.MOUSEWHEEL and area.collidepoint(pg.mouse.get_pos()):self.zoom=max(.1,min(20,self.zoom*1.12**event.y));return True
        if event.type==pg.MOUSEBUTTONDOWN and area.collidepoint(event.pos):
            point=self.point(event.pos)
            if event.button==2:self.drag=("pan",);return True
            if event.button!=1:return True
            if self.selected and not pg.key.get_mods()&pg.KMOD_ALT:
                box=self.bbox(self.selected)
                corners=((0,0),(1,0),(1,1),(0,1))
                handle=next(((a,b) for a,b in corners if math.dist(self.screen_point((box[2] if a else box[0],box[3] if b else box[1])),event.pos)<8),None)
                if handle:self.remember();self.drag=("resize",handle,box,copy.deepcopy(self.shapes));return True
            if pg.key.get_mods()&pg.KMOD_ALT:
                hit=next(((index,key,i,j) for index in self.selected for key,i,j,p in vertices(self.shapes[index]) if math.dist(self.screen_point(p),event.pos)<9),None)
                if hit:self.remember();self.drag=("vertex",hit);return True
            hit=next((index for index in reversed(range(len(self.shapes))) if self.bbox([index])[0]<=point[0]<=self.bbox([index])[2] and self.bbox([index])[1]<=point[1]<=self.bbox([index])[3]),None)
            if hit is not None:
                if not pg.key.get_mods()&pg.KMOD_SHIFT and hit not in self.selected:self.selected.clear()
                self.selected.add(hit);self.remember();self.drag=("move",point,copy.deepcopy(self.shapes))
            else:self.selected.clear();self.drag=("select",point)
            return True
        if event.type==pg.MOUSEMOTION and self.drag:
            mode=self.drag[0]
            if mode=="pan":scale,_,_=self.geometry();self.pan[0]-=event.rel[0]/scale;self.pan[1]+=event.rel[1]/scale
            elif mode=="move":
                point=self.point(event.pos);old,snapshot=self.drag[1:];dx,dy=point[0]-old[0],point[1]-old[1]
                for index in self.selected:
                    self.shapes[index]=copy.deepcopy(snapshot[index]);transform(self.shapes[index],lambda p:(p[0]+dx,p[1]+dy))
                self.changed=True
            elif mode=="vertex":
                index,key,i,j=self.drag[1];shape=self.shapes[index];point=self.point(event.pos)
                if key=="points":shape[key][i]=list(point)
                elif key=="commands":shape[key]=[list(command) for command in shape[key]];shape[key][i][j:j+2]=point
                elif key=="center":shape["center"]=list(point)
                else:shape[key]=[point[0]-shape["center"][0],point[1]-shape["center"][1]]
                self.changed=True
            elif mode=="resize":
                handle,old,snapshot=self.drag[1:];point=self.point(event.pos)
                left,top,right,bottom=old
                if handle[0]:right=max(left+.001,point[0])
                else:left=min(right-.001,point[0])
                if handle[1]:bottom=max(top+.001,point[1])
                else:top=min(bottom-.001,point[1])
                sx=(right-left)/max(.001,old[2]-old[0]);sy=(bottom-top)/max(.001,old[3]-old[1])
                for index in self.selected:
                    self.shapes[index]=copy.deepcopy(snapshot[index]);transform(self.shapes[index],lambda p:(left+(p[0]-old[0])*sx,top+(p[1]-old[1])*sy),lambda p:(p[0]*sx,p[1]*sy))
                self.changed=True
            return True
        if event.type==pg.MOUSEBUTTONUP and self.drag:
            if self.drag[0]=="select":
                a=self.drag[1];b=self.point(event.pos);left,top,right,bottom=min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])
                self.selected={index for index in range(len(self.shapes)) if self.bbox([index])[0]>=left and self.bbox([index])[1]>=top and self.bbox([index])[2]<=right and self.bbox([index])[3]<=bottom}
            self.drag=None;return True
        return True

    def draw(self):
        if self.closed:return
        from engine.render import Camera
        from engine.render.render_full import NativeCanvas,ArtworkCache
        if self.changed:
            from editor.object_art import compile_art
            result=compile_art({"shapes":self.shapes,"aspect":self.aspect});namespace={};exec(compile(result["code"],"<art-preview>","exec"),namespace)
            self.function=namespace[result["name"]];self.changed=False
        area=self.area();surface=self.pg.Surface(area.size);surface.fill((24,34,38))
        scale,x,y=self.geometry();camera=Camera(*area.size);camera.x=x;camera.y=y;camera.zoom=1/scale;camera.shake_time=0
        if not hasattr(self,"artwork"):self.artwork=ArtworkCache(self.pg)
        canvas=NativeCanvas(self.pg,surface,camera,self.artwork)
        self.function(canvas,0,0,self.aspect,1)
        self.editor.screen.blit(surface,area)
        previous=self.editor.screen.get_clip();self.editor.screen.set_clip(area)
        for index in self.selected:
            left,top,right,bottom=self.bbox([index]);a=self.screen_point((left,top));b=self.screen_point((right,bottom));rect=self.pg.Rect(a[0],a[1],max(1,b[0]-a[0]),max(1,b[1]-a[1]))
            self.pg.draw.rect(self.editor.screen,(221,221,152),rect,1)
            for _,_,_,point in vertices(self.shapes[index]):self.pg.draw.circle(self.editor.screen,(132,197,221),tuple(map(int,self.screen_point(point))),4)
        if self.selected:
            left,top,right,bottom=self.bbox(self.selected)
            for point in ((left,top),(right,top),(right,bottom),(left,bottom)):
                x,y=self.screen_point(point);self.pg.draw.rect(self.editor.screen,(233,223,160),(x-4,y-4,8,8))
        self.editor.screen.set_clip(previous)
