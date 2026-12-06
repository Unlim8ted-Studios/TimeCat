"""Native timeline and curve views editing the same graph nodes and keyframes."""
import copy
import math

from engine.content.ids import new_id
from engine.content.timeline import MODES,sample,handle


class TimelinePanel:
    def __init__(self,editor,path):
        self.editor=editor;self.path=path;self.selected=set();self.track_id=None
        self.curves=False;self.component=0;self.drag=None;self.menu=None;self.clipboard=[]
        self.playhead=0.;self.playing=False;self.speed=1.;self.loop=False;self.snap=True
        self.span=(0,self.definition['duration']);self.values=(-.2,1.2);self.preview=None
        self.needs_refresh=False

    @property
    def definition(self):
        return self.editor.project.timeline_definition(self.path)

    def tracks(self):return [n for n in self.definition['graph']['nodes'] if n['op'] in ('timeline.event','timeline.interpolate')]
    def active(self):return next((n for n in self.tracks() if n['id']==self.track_id),None)
    def area(self):
        editor=self.editor;w,h=editor.screen.get_size()
        return editor.pg.Rect(editor.sidebar_width,h-265,max(250,w-editor.sidebar_width-editor.inspector_width),232)
    def plot(self):
        r=self.area();return self.editor.pg.Rect(r.x+120,r.y+70,max(100,r.w-132),r.h-82)
    def px(self,time):
        r=self.plot();return r.x+(time-self.span[0])/max(.001,self.span[1]-self.span[0])*r.w
    def tx(self,x):
        r=self.plot();t=self.span[0]+(x-r.x)/r.w*(self.span[1]-self.span[0])
        if self.snap:t=round(t/.1)*.1
        return max(0,min(self.definition['duration'],t))
    def py(self,value):
        r=self.plot();return r.bottom-(value-self.values[0])/max(.001,self.values[1]-self.values[0])*r.h
    def vy(self,y):
        r=self.plot();return self.values[0]+(r.bottom-y)/r.h*(self.values[1]-self.values[0])
    def scalar(self,value):return value[min(self.component,len(value)-1)] if isinstance(value,(list,tuple)) else value
    def set_scalar(self,item,key,value):
        if isinstance(item[key],list):item[key][min(self.component,len(item[key])-1)]=value
        else:item[key]=value

    def checkpoint(self):self.editor.project.checkpoint();self.playing=False
    def changed(self):
        if self.preview:self.preview.close();self.preview=None;self.needs_refresh=True
        if self.editor.ui:self.editor.ui.inspector_stamp=None
        self.editor.status='Timeline edited; Space previews, E edits selected time/value'
    def fit(self):
        track=self.active();keys=(track or {}).get('keyframes',[])
        self.span=(0,self.definition['duration'])
        values=[self.scalar(k['value']) for k in keys if isinstance(self.scalar(k['value']),(int,float))]
        if values:
            lo,hi=min(values),max(values);padding=max(.1,(hi-lo)*.15);self.values=(lo-padding,hi+padding)

    def add_event(self):
        self.checkpoint();identifier=new_id('event')
        self.definition['graph']['nodes'].append({'id':identifier,'op':'timeline.event','name':'Event','time':self.playhead,'editor':{'x':0,'y':len(self.tracks())*120}})
        self.track_id=identifier;self.changed()
    def add_track(self):
        self.checkpoint();identifier=new_id('track')
        self.definition['graph']['nodes'].append({'id':identifier,'op':'timeline.interpolate','name':'Value','value_type':'number',
            'keyframes':[{'id':new_id('key'),'time':0,'value':0,'interpolation':'linear'},
                         {'id':new_id('key'),'time':self.definition['duration'],'value':1,'interpolation':'linear'}],
            'editor':{'x':300,'y':len(self.tracks())*120}})
        self.track_id=identifier;self.changed();self.fit()
    def edit(self):
        track=self.active()
        if not track:return
        key=next((key for key in track.get('keyframes',[]) if key['id'] in self.selected),None)
        if key:
            def apply(text):
                time,value=text.split(',',1);t=float(time);kind=track.get('value_type','number')
                if kind=='boolean':
                    if value.strip().lower() not in ('true','false'):raise ValueError('Use true or false')
                    v=value.strip().lower()=='true'
                elif kind in ('string','entity'):v=value.strip()
                else:v=float(value)
                if not math.isfinite(t) or isinstance(v,float) and not math.isfinite(v):raise ValueError('Time and value must be finite')
                if any(other['id']!=key['id'] and other['time']==t for other in track['keyframes']):raise ValueError('A keyframe already exists at that time')
                self.checkpoint();key['time']=max(0,min(self.definition['duration'],t));self.set_scalar(key,'value',v);self.changed()
            self.editor.prompt('Keyframe: time, value',str(key['time'])+', '+str(self.scalar(key['value'])),apply)
        elif track['op']=='timeline.event':
            def apply(text):
                t=float(text)
                if not math.isfinite(t) or not 0<=t<=self.definition['duration']:raise ValueError('Invalid event time')
                self.checkpoint();track['time']=t;self.changed()
            self.editor.prompt('Event time',str(track['time']),apply)
    def rename(self):
        track=self.active()
        if track:
            def apply(text):self.checkpoint();track['name']=text;self.changed()
            self.editor.prompt('Track name',track.get('name','Track'),apply)
    def duration(self):
        def apply(text):
            value=float(text)
            last=max([n.get('time',0) for n in self.tracks()]+[k['time'] for n in self.tracks() for k in n.get('keyframes',[])]+[0])
            if not math.isfinite(value) or value<=0 or value<last:raise ValueError('Duration must include all events and keys')
            self.checkpoint();self.definition['duration']=value;self.changed();self.fit()
        self.editor.prompt('Duration in seconds',str(self.definition['duration']),apply)

    def ensure_preview(self):
        if self.preview:return
        from engine.content.preview import TimelinePreview
        from types import SimpleNamespace
        def factory():
            self.editor.rebuild();game=self.editor.game
            scene=game.dungeon
            if scene is None:
                scene=SimpleNamespace(active_data={'id':'timeline-preview'},handlers={},puzzles=SimpleNamespace(level_objects={}))
            owner=next((e for e in game.entities if type(e).__name__==self.editor.project.data['id']),None) if self.editor.project.data['kind']=='entity' else None
            parts=self.path.split(':')[1:]
            if parts[0]=='cutscene':
                import importlib
                card=next(node for node in self.editor.project.data['graph']['nodes'] if node['id']==parts[1])
                definition=card['implementation']
                preview_scene=definition.get('preview',{}).get('scene')
                if preview_scene:
                    from engine.scenes import start_scene
                    from engine.scene_audio import SceneAudio
                    game._timecat_preview_seeking=True
                    with SceneAudio.silenced():start_scene(game,preview_scene)
                    if game.dungeon is not None:scene=game.dungeon
                module=importlib.import_module(card.get('export_module',self.editor.project.data['module']))
                controller=getattr(module,definition['id'])
                candidates=[game.cutscene,game.dungeon,*game.entities]
                if game.dungeon is not None:candidates.extend(value for key,value in vars(game.dungeon).items() if not key.startswith('_'))
                owner_path=definition.get('preview',{}).get('owner_path')
                if owner_path:
                    candidate=game.dungeon
                    for field in owner_path.split('.'):
                        if not field.isidentifier() or field.startswith('_'):raise ValueError('Invalid preview owner path')
                        candidate=getattr(candidate,field)
                    candidates.insert(0,candidate)
                owner=next((value for value in candidates if isinstance(value,controller)),None)
                if owner is None:
                    parameters=definition['blueprint'].get('parameters',[])
                    missing=[p['name'] for p in parameters if p['name']!='game' and 'default' not in p]
                    if missing:raise ValueError('Cutscene preview needs these constructor properties: '+', '.join(missing))
                    owner=controller(**({'game':game} if any(p['name']=='game' for p in parameters) else {}))
                game._timecat_preview_seeking=True
                setup=getattr(controller,'_graph_preview',None)
                if setup:setup(scene,game,0,owner=owner)
                for field,value in self.definition.get('preview',{}).get('properties',{}).items():
                    if not field.isidentifier() or field.startswith('_'):raise ValueError('Invalid preview property')
                    setattr(owner,field,copy.deepcopy(value))
                setup_graph=self.definition.get('preview',{}).get('setup_graph')
                if setup_graph:
                    if not setup_graph.isidentifier() or setup_graph.startswith('_'):raise ValueError('Invalid preview setup graph')
                    callback=getattr(controller,'_graph_'+setup_graph,None)
                    if callback is None:raise ValueError('Unknown preview setup graph: '+setup_graph)
                    callback(scene,game,0,owner=owner)
                update=definition['blueprint'].get('method_interfaces',{}).get('update',{})
                if owner is not game.dungeon and hasattr(owner,'update') and 'game' in update.get('parameters',[]):game.cutscene=owner
            return scene,game,owner
        self.preview=TimelinePreview(self.definition,factory)
    def seek(self,time):
        self.ensure_preview();self.preview.seek(time);self.playhead=self.preview.time
    def tick(self,dt):
        if self.needs_refresh:
            self.needs_refresh=False;self.seek(self.playhead)
        if not self.playing:return
        self.ensure_preview();target=self.playhead+dt*self.speed
        if target>self.definition['duration']:
            if self.loop:self.seek(0)
            else:self.playing=False;target=self.definition['duration']
        self.preview.advance(max(0,target-self.playhead));self.playhead=self.preview.time
    def buttons(self):
        names=('Play','Stop','Begin','End','-Step','+Step','Curve','Event','Track','Fit','Edit','Name','Length','Type','Channel')
        r=self.area();width=max(28,(r.w-8)//len(names))
        return [(self.editor.pg.Rect(r.x+4+i*width,r.y+5,width-2,25),name) for i,name in enumerate(names)]
    def action(self,name):
        if name=='Play':self.ensure_preview();self.playing=not self.playing
        elif name=='Stop':
            self.playing=False
            if self.preview:self.preview.close();self.preview=None
            self.playhead=0;self.editor.rebuild()
        elif name=='Begin':self.seek(0)
        elif name=='End':self.seek(self.definition['duration'])
        elif name in ('-Step','+Step'):self.playing=False;self.seek(self.playhead+(-1 if name=='-Step' else 1)/60)
        elif name=='Curve':
            if (self.active() or {}).get('value_type') in ('boolean','string','entity'):self.curves=False
            else:self.curves=not self.curves
            self.fit()
        elif name=='Event':self.add_event()
        elif name=='Track':self.add_track()
        elif name=='Fit':self.fit()
        elif name=='Edit':self.edit()
        elif name=='Name':self.rename()
        elif name=='Length':self.duration()
        elif name=='Channel':
            track=self.active();keys=(track or {}).get('keyframes',[])
            if keys and isinstance(keys[0]['value'],list):self.component=(self.component+1)%len(keys[0]['value']);self.fit()
        elif name=='Type':
            track=self.active()
            if not track or track['op']!='timeline.interpolate':return
            def apply(text):
                values={'number':0.,'integer':0,'vector':[0.,0.],'color':[255.,255.,255.],'angle':0.,'boolean':False,'string':'','entity':''}
                if text not in values:raise ValueError('Choose number, integer, vector, color, angle, boolean, string or entity')
                self.checkpoint();track['value_type']=text;self.component=0
                for key in track['keyframes']:key['value']=copy.deepcopy(values[text]);key['interpolation']='constant' if text in ('boolean','string','entity') else 'linear';key.pop('in_handle',None);key.pop('out_handle',None)
                if text in ('boolean','string','entity'):self.curves=False
                self.changed();self.fit()
            self.editor.prompt('Track value type (replaces existing values)',track.get('value_type','number'),apply)

    def process(self,event):
        pg=self.editor.pg;r=self.area();track=self.active()
        if event.type==pg.KEYDOWN and self.preview and self.editor.regions()[0].collidepoint(pg.mouse.get_pos()) and getattr(self.preview.scene,'dialogue',None) is not None and event.key in (pg.K_RETURN,pg.K_SPACE,pg.K_e):
            dialogue=self.preview.scene.dialogue;game=self.preview.game
            game.pressed_keys={pg.key.name(event.key)};dialogue.time=max(.19,dialogue.time)
            try:dialogue.update(game,0)
            finally:game.pressed_keys.clear()
            if dialogue.finished:self.preview.scene.dialogue=None;self.preview.scene.popup=False
            return True
        if event.type==pg.KEYDOWN and r.collidepoint(pg.mouse.get_pos()):
            ctrl=event.mod&pg.KMOD_CTRL
            if event.key==pg.K_SPACE:self.action('Play');return True
            if event.key==pg.K_e:self.edit();return True
            if event.key==pg.K_s and not ctrl:self.snap=not self.snap;return True
            if event.key==pg.K_HOME:self.fit();return True
            if ctrl and event.key==pg.K_c:
                self.clipboard=copy.deepcopy([k for k in (track or {}).get('keyframes',[]) if k['id'] in self.selected]);return True
            if ctrl and event.key==pg.K_v and track and self.clipboard:
                self.checkpoint();offset=self.playhead-min(k['time'] for k in self.clipboard);self.selected.clear()
                for old in self.clipboard:
                    key=copy.deepcopy(old);key.update(id=new_id('key'),time=max(0,min(self.definition['duration'],key['time']+offset)))
                    if any(k['time']==key['time'] for k in track['keyframes']):continue
                    track['keyframes'].append(key);self.selected.add(key['id'])
                self.changed();return True
            if event.key==pg.K_DELETE and track:
                self.checkpoint()
                if self.selected:track['keyframes']=[k for k in track.get('keyframes',[]) if k['id'] not in self.selected]
                else:
                    graph=self.definition['graph'];graph['nodes']=[n for n in graph['nodes'] if n['id']!=track['id']]
                    graph['links']=[l for l in graph['links'] if track['id'] not in (l['from'][0],l['to'][0])];self.track_id=None
                self.selected.clear();self.changed();return True
        if event.type==pg.MOUSEWHEEL and r.collidepoint(pg.mouse.get_pos()):
            if pg.key.get_mods()&pg.KMOD_SHIFT:
                mid=sum(self.values)/2;half=(self.values[1]-self.values[0])/2/1.15**event.y;self.values=(mid-half,mid+half)
            else:
                mid=sum(self.span)/2;half=(self.span[1]-self.span[0])/2/1.15**event.y;self.span=(mid-half,mid+half)
            return True
        if event.type==pg.MOUSEBUTTONDOWN:
            if self.menu:
                for rect,mode in self.menu:
                    if rect.collidepoint(event.pos) and track:
                        self.checkpoint()
                        for key in track.get('keyframes',[]):
                            if key['id'] in self.selected:key['interpolation']=mode
                        self.changed()
                self.menu=None;return True
            if not r.collidepoint(event.pos):return False
            for rect,name in self.buttons():
                if rect.collidepoint(event.pos):self.action(name);return True
            plot=self.plot()
            if event.pos[0]<plot.x:
                i=(event.pos[1]-plot.y)//22;tracks=self.tracks()
                if 0<=i<len(tracks):self.track_id=tracks[i]['id'];self.selected.clear();self.fit()
                return True
            if event.button==2:self.drag=('pan',event.pos,self.span,self.values);return True
            if event.pos[1]<plot.y:self.playing=False;self.seek(self.tx(event.pos[0]));self.drag=('scrub',);return True
            if track is None:return True
            if track['op']=='timeline.event':
                self.checkpoint();track['time']=self.tx(event.pos[0]);self.drag=('event',);return True
            keys=sorted(track['keyframes'],key=lambda k:k['time'])
            if self.curves:
                for i,key in enumerate(keys):
                    if key['id'] not in self.selected:continue
                    for outgoing in (False,True):
                        x,y=handle(keys,i,outgoing,self.component if isinstance(key['value'],list) else None)
                        if math.dist((self.px(x),self.py(y)),event.pos)<7:
                            self.checkpoint();self.drag=('handle',key['id'],outgoing);return True
            hit=next((key for key in keys if math.dist((self.px(key['time']),self.py(self.scalar(key['value'])) if self.curves else plot.centery),event.pos)<9),None)
            if hit:
                if not pg.key.get_mods()&pg.KMOD_SHIFT:self.selected={hit['id']}
                else:self.selected.symmetric_difference_update({hit['id']})
                if event.button==3:
                    self.menu=[(pg.Rect(event.pos[0],min(event.pos[1],self.editor.screen.get_height()-len(MODES)*20)+i*20,130,20),mode) for i,mode in enumerate(MODES)];return True
                if getattr(event,'clicks',1)>=2:self.edit();return True
                self.checkpoint();self.drag=('keys',event.pos,copy.deepcopy(keys));return True
            if getattr(event,'clicks',1)>=2:
                t=self.tx(event.pos[0])
                if not any(k['time']==t for k in keys):
                    self.checkpoint();key={'id':new_id('key'),'time':t,'value':self.vy(event.pos[1]) if self.curves else sample(track,t),'interpolation':'linear'}
                    track['keyframes'].append(key);self.selected={key['id']};self.changed()
            else:self.selected.clear();self.drag=('box',event.pos)
            return True
        if event.type==pg.MOUSEMOTION and self.drag:
            mode=self.drag[0]
            if mode=='scrub':self.seek(self.tx(event.pos[0]))
            elif mode=='event' and track:track['time']=self.tx(event.pos[0]);self.changed()
            elif mode=='pan':
                _,start,times,values=self.drag;dx=(event.pos[0]-start[0])/self.plot().w*(times[1]-times[0]);dy=(event.pos[1]-start[1])/self.plot().h*(values[1]-values[0]);self.span=(times[0]-dx,times[1]-dx);self.values=(values[0]+dy,values[1]+dy)
            elif mode=='keys' and track:
                _,start,old=self.drag;dt=self.tx(event.pos[0])-self.tx(start[0]);dv=self.vy(event.pos[1])-self.vy(start[1])
                proposed={key['id']:max(0,min(self.definition['duration'],key['time']+dt)) if key['id'] in self.selected else key['time'] for key in old}
                if len(set(proposed.values()))==len(proposed):
                    for key,original in zip(sorted(track['keyframes'],key=lambda k:k['id']),sorted(old,key=lambda k:k['id'])):
                        if key['id'] not in self.selected:continue
                        key['time']=proposed[key['id']]
                        if self.curves:self.set_scalar(key,'value',self.scalar(original['value'])+dv)
                    self.changed()
            elif mode=='handle' and track:
                _,identifier,outgoing=self.drag;keys=sorted(track['keyframes'],key=lambda k:k['time']);i=next(i for i,k in enumerate(keys) if k['id']==identifier);key=keys[i]
                neighbor=keys[min(len(keys)-1,i+1) if outgoing else max(0,i-1)]
                x=max(min(key['time'],neighbor['time']),min(max(key['time'],neighbor['time']),self.tx(event.pos[0])))
                if outgoing and i+1<len(keys):x=min(x,handle(keys,i+1,False,self.component if isinstance(key['value'],list) else None)[0])
                elif not outgoing and i>0:x=max(x,handle(keys,i-1,True,self.component if isinstance(key['value'],list) else None)[0])
                name='out_handle' if outgoing else 'in_handle';key['handle_type']='free'
                value=copy.deepcopy(key.get(name,[x,key['value']])[1])
                if isinstance(value,list):value[self.component]=self.vy(event.pos[1])
                else:value=self.vy(event.pos[1])
                key[name]=[x,value];key['interpolation']='bezier' if outgoing else key.get('interpolation','linear');self.changed()
            return True
        if event.type==pg.MOUSEBUTTONUP and self.drag:
            if self.drag[0]=='box' and track:
                rect=pg.Rect(self.drag[1],(event.pos[0]-self.drag[1][0],event.pos[1]-self.drag[1][1]));rect.normalize();self.selected={k['id'] for k in track.get('keyframes',[]) if rect.collidepoint(self.px(k['time']),self.py(self.scalar(k['value'])) if self.curves else self.plot().centery)}
            self.drag=None;return True
        return False

    def draw(self):
        pg=self.editor.pg;screen=self.editor.screen;r=self.area();plot=self.plot();track=self.active()
        pg.draw.rect(screen,(23,38,43),r)
        for rect,name in self.buttons():pg.draw.rect(screen,(49,73,70),rect,border_radius=3);self.editor.label(name,(rect.x+3,rect.y+5),small=True)
        self.editor.label(('CURVE' if self.curves else 'TIMELINE')+'  '+self.definition.get('name','Timeline')+'  %.2fs'%self.playhead+'  Snap '+('0.1s' if self.snap else 'off'),(r.x+8,r.y+39),small=True)
        old=screen.get_clip();screen.set_clip(plot)
        for i in range(11):
            x=plot.x+i*plot.w/10;pg.draw.line(screen,(44,61,66),(x,plot.y),(x,plot.bottom));self.editor.label('%.1f'%(self.span[0]+i*(self.span[1]-self.span[0])/10),(x+2,plot.y),small=True)
        if track and track['op']=='timeline.interpolate':
            if self.curves:
                points=[]
                for x in range(plot.x,plot.right,3):
                    t=self.span[0]+(x-plot.x)/plot.w*(self.span[1]-self.span[0]);value=self.scalar(sample(track,t))
                    if isinstance(value,(int,float)) and math.isfinite(value):points.append((x,max(-10000,min(10000,self.py(value)))))
                if len(points)>1:pg.draw.lines(screen,(132,209,159),False,points,2)
            keys=sorted(track['keyframes'],key=lambda k:k['time'])
            for i,key in enumerate(keys):
                point=(self.px(key['time']),self.py(self.scalar(key['value'])) if self.curves else plot.centery)
                if self.curves and key['id'] in self.selected:
                    for outgoing in (False,True):
                        x,y=handle(keys,i,outgoing,self.component if isinstance(key['value'],list) else None);hp=(self.px(x),self.py(y));pg.draw.line(screen,(118,143,170),point,hp);pg.draw.circle(screen,(147,185,219),hp,4)
                pg.draw.circle(screen,(248,216,132) if key['id'] in self.selected else (147,205,170),point,6)
        elif track:pg.draw.line(screen,(231,173,117),(self.px(track['time']),plot.y),(self.px(track['time']),plot.bottom),3)
        pg.draw.line(screen,(240,223,158),(self.px(self.playhead),plot.y),(self.px(self.playhead),plot.bottom),2)
        screen.set_clip(old)
        for i,item in enumerate(self.tracks()[:plot.h//22]):
            self.editor.label(item.get('name',item['op'])[:14],(r.x+5,plot.y+i*22),(244,216,143) if item is track else (181,204,204),small=True)
        if self.menu:
            for rect,mode in self.menu:pg.draw.rect(screen,(48,64,70),rect);self.editor.label(mode,(rect.x+4,rect.y+2),small=True)
