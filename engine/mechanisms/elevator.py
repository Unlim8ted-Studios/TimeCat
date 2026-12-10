"""Cabin elevators with physical floors, interlocked doors and editable tracks."""
import math


class CabinPart:
    solid=True
    def __init__(self,owner,part):self.owner=owner;self.part=part
    @property
    def level_id(self):return getattr(self.owner,'level_id',None)
    @property
    def dead(self):return self.owner.dead
    @property
    def enabled(self):return self.owner.enabled and (self.part!='door' or self.owner.door_closed>.95)
    @property
    def timelines(self):return self.owner.timelines
    def rect(self):
        e=self.owner
        return {'floor':(e.x,e.y,e.width,1),'roof':(e.x,e.y+e.height-1,e.width,1),
                'back':(e.x,e.y+1,1,e.height-2),'door':(e.x+e.width-1,e.y+1,1,e.height-2)}[self.part]
    x=property(lambda self:self.rect()[0]);y=property(lambda self:self.rect()[1])
    width=property(lambda self:self.rect()[2]);height=property(lambda self:self.rect()[3])


class ElevatorRuntime:
    __timecat_custom__=True
    elevator=True
    solid=False
    def __init__(self,world,x=0,y=0,width=14,height=18,end_x=None,end_y=None,speed=12,
                 auto_start=True,close_on_enter=True,auto_close=True,door_seconds=.45,
                 dwell_seconds=.7,start_at_end=False,inputs=None,timelines=('lab','moss')):
        from engine.entities import Entity
        Entity.__init__(self,x,y,max(6,width),max(8,height),4)
        self.world=world;self.start_x=x;self.start_y=y
        self.end_x=x if end_x is None else end_x;self.end_y=y+30 if end_y is None else end_y
        self.speed=max(.1,speed);self.auto_start=auto_start;self.close_on_enter=close_on_enter;self.auto_close=auto_close
        self.door_seconds=max(.05,door_seconds);self.dwell_seconds=max(0,dwell_seconds)
        self.start_at_end=start_at_end;self.inputs=list(inputs or []);self.timelines=tuple(timelines)
        self.parts=[CabinPart(self,part) for part in ('floor','roof','back','door')]
        world.game.solids.extend(self.parts);self.reset()
    def reset(self):
        self.progress=1. if self.start_at_end else 0.;self.destination=self.progress
        self.x,self.y=self.position(self.progress);self.state='idle';self.door_closed=0.;self.clock=0
        self.signal=False;self._signal_was=False;self._inside_was=False;self.blocked=False
        self.enabled=self.world.timeline in self.timelines
    def position(self,fraction):return (self.start_x+(self.end_x-self.start_x)*fraction,self.start_y+(self.end_y-self.start_y)*fraction)
    def contains(self,body):
        return self.x+1<=body.x+body.width/2<=self.x+self.width-1 and self.y+.5<=body.y<=self.y+self.height-2
    def start(self):
        if self.state not in ('idle','opening'):return False
        self.destination=0. if self.progress>.5 else 1.;self.state='closing';self.clock=0;self.blocked=False
        return True
    def timecat_event(self,event,game,dt=0,payload=None,canvas=None):pass
    def update(self,game,dt):
        self.enabled=self.world.timeline in self.timelines
        if not self.enabled or getattr(game,'_editor_visual_only',False):return
        dt=max(0,min(.1,dt));inside=self.contains(game.player)
        signal=bool(getattr(self,'_graph_signal',self.signal) or any(self.world.signal(name) for name in self.inputs if name))
        pressed=inside and game.key_pressed('e')
        entered=inside and not self._inside_was
        if self.state=='idle':
            if pressed or signal and not self._signal_was or entered and self.auto_start:self.start()
            elif entered and self.close_on_enter:self.state='closing_idle'
            elif not inside and not self.close_on_enter:self.door_closed=max(0,self.door_closed-dt/self.door_seconds)
        if self.state in ('closing','closing_idle'):
            # Movement always waits for the safety door, even for manual trips.
            close=self.auto_close or self.close_on_enter or self.state=='closing'
            if close:self.door_closed=min(1,self.door_closed+dt/self.door_seconds)
            if self.door_closed>=1:
                self.clock+=dt
                if self.state=='closing' and self.clock>=self.dwell_seconds:self.state='moving'
                elif self.state=='closing_idle' and not inside:self.state='opening'
        elif self.state=='moving':
            length=math.hypot(self.end_x-self.start_x,self.end_y-self.start_y)
            amount=self.speed*dt/max(.001,length);sign=1 if self.destination>self.progress else -1
            fraction=min(self.destination,self.progress+amount) if sign>0 else max(self.destination,self.progress-amount)
            x,y=self.position(fraction);dx,dy=x-self.x,y-self.y
            riders=[body for body in [game.player,*self.world.boxes] if not body.dead and getattr(body,'enabled',True) and not getattr(body,'carried',False)
                    and body.x+body.width>self.x+1 and body.x<self.x+self.width-1
                    and min(abs(body.y-self.y-1),abs(body.y-self.y-self.height))<.35]
            if self.clear_path(game,x,y):
                self.progress=fraction;self.x,self.y=x,y
                for body in riders:body.x+=dx;body.y+=dy
            else:self.blocked=True;self.state='opening'
            if abs(self.progress-self.destination)<1e-6:self.state='opening'
        elif self.state=='opening':
            self.door_closed=max(0,self.door_closed-dt/self.door_seconds)
            if self.door_closed<=0:self.state='idle'
        self._inside_was=inside;self._signal_was=signal
    def clear_path(self,game,x,y):
        from engine.collisions import nearby_solids
        for solid in nearby_solids(game,x,self.width):
            if getattr(solid,'owner',None) is self or solid.dead or not getattr(solid,'enabled',True):continue
            if type(solid).__name__=='Box':continue
            if min(x+self.width,solid.x+solid.width)-max(x,solid.x)>.05 and min(y+self.height,solid.y+solid.height)-max(y,solid.y)>.05:
                if hasattr(solid,'body_overlap') and solid.body_overlap(x,y,self.width,self.height,0)<=.05:continue
                return False
        return True
    @property
    def visual_bounds(self):
        return (min(self.start_x,self.end_x),min(self.start_y,self.end_y),abs(self.end_x-self.start_x)+self.width,abs(self.end_y-self.start_y)+self.height)
    def draw(self,game,canvas):
        past=self.world.timeline=='lab';metal=(181,204,214) if past else (91,105,99);edge=(72,109,128) if past else (50,65,58)
        rust=(100,137,154) if past else (131,91,54);lamp=(111,241,189) if not self.blocked else (241,138,62)
        a=(self.start_x+self.width/2,self.start_y+self.height/2);b=(self.end_x+self.width/2,self.end_y+self.height/2)
        dx,dy=b[0]-a[0],b[1]-a[1];length=max(.001,math.hypot(dx,dy));nx,ny=-dy/length,dx/length
        for side in (-1,1):canvas.line(a[0]+nx*side*4,a[1]+ny*side*4,b[0]+nx*side*4,b[1]+ny*side*4,edge)
        for i in range(min(150,math.ceil(length/5))+1):
            t=i/max(1,math.ceil(length/5));cx,cy=a[0]+dx*t,a[1]+dy*t
            canvas.line(cx-nx*4,cy-ny*4,cx+nx*4,cy+ny*4,rust,.7)
        x,y,w,h=self.x,self.y,self.width,self.height
        canvas.rectangle(x,y,w,h,edge,.22)
        canvas.rectangle(x,y,w,1,metal);canvas.rectangle(x,y+h-1,w,1,metal)
        canvas.rectangle(x,y,1,h,metal)
        canvas.rectangle(x+w-1,y+1,1,(h-2)*self.door_closed,rust)
        canvas.rectangle(x+2,y+h-3,w-4,1,lamp)
        for offset in (2,w-3):
            canvas.circle(x+offset,y+.5,.35,rust);canvas.circle(x+offset,y+h-.5,.35,rust)
        if not past:
            for ox,oy in ((3,2),(w-4,h-4),(1,h*.4)):canvas.line(x+ox,y+oy,x+ox+1,y+oy+1,rust)
