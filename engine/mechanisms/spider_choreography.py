"""Physical choreography for the authored spider encounter's playable beats.

Level volumes choose when each beat starts; this module handles motion, framing
and effects using the placed wall/tunnel geometry rather than room offsets.
"""
import math


class SpiderChoreography:
    def __init__(self):pass

    def reset(self):
        for wall,dates in getattr(self,'breach_originals',[]):
            wall.timelines=dates;wall.enabled=self.scene.timeline in dates
        for block in getattr(self,'breach_fragments',[]):block.dead=True
        self.breach_originals=[];self.breach_fragments=[]
        self.climb_breaching=False;self.burst_pending=False;self.burst_clock=0
        self.breach_anchor=None;self.burst_rumbles=0;self.breach_shock=0
        self.strike_hits_wall=False;self.breach_lunge=0;self.breach_entry=None
        self.claw_remaining=0;self.reveal_remaining=0;self.attack_serial=0
        self.acid_active=False;self.acid_reveal_delay=0;self.acid_pour_time=0
        self.directed_focus=None;self.wall_hits=0
        self.graph_reset()
        self.motion_center=(self.actor.center_x,self.actor.center_y);self.motion_angle=self.actor.body_angle

    def tunnel_records(self):
        return sorted((r for r in self.scene.active_data['objects'] if r['type']=='tunnel'),key=lambda r:r['x'])

    def opening(self):
        tunnels=self.tunnel_records()
        return (tunnels[0]['x'],tunnels[0]['y'],tunnels[0]['height']) if tunnels else (self.game.player.x,self.game.player.y,12)

    def target_wall(self):
        return self.scene.puzzles.level_objects.get(getattr(self,'break_target','boss_escape_wall'))

    def claw(self):
        self.claw_remaining=2.4;self.attacks_enabled=True
        self.attack=None;self.trying_wall=False
        self.directed_focus='opening';self.reveal_remaining=1.8
        self.sound('electronics')

    def start_acid_reveal(self):
        self.directed_focus='vomit';self.reveal_remaining=2.6
        self.acid_reveal_delay=.7;self.acid_active=False;self.acid_pour_time=0
        self.attack=None;self.attacks_enabled=False
        self.acid_front=self.opening()[0]

    def attempt_climb(self,target=''):
        self.change_state('climb');self.climb_breaching=True;self.burst_done=False
        self.break_target=target or 'boss_climb_left';self.trying_wall=True
        self.allow_wall_break=False;self.attacks_enabled=True;self.attack=None
        wall=self.target_wall()
        self.breach_anchor=(wall.x-25,max(self.actor.center_y,self.tunnel_roof(wall.x)+52,wall.y+40)) if wall is not None else (self.actor.center_x,self.actor.center_y)
        self.directed_focus='wall';self.reveal_remaining=1.8
        self.begin_attack('slam')

    def release_climb(self,target=''):
        if self.burst_pending or self.burst_done:return
        if target and target in self.scene.puzzles.level_objects:self.break_target=target
        self.burst_pending=True;self.burst_clock=0;self.attacks_enabled=True
        self.burst_rumbles=0
        self.directed_focus='wall';self.reveal_remaining=1.5
        self.begin_attack('slam')

    def begin_attack(self,kind):
        self.graph_begin_attack(kind)
        self.attack_serial+=1;self.strike_dust=False;self.strike_damaged=False
        wall=self.target_wall()
        self.strike_hits_wall=wall is not None and self.state=='climb' and self.climb_breaching
        if wall is not None and self.state=='climb' and self.climb_breaching:
            self.target_x=wall.x+wall.width/2
            self.target_y=wall.y+wall.height/2 if self.state=='breach' else max(wall.y+6,min(wall.y+wall.height-6,(self.breach_anchor or (0,self.actor.center_y))[1]))
            self.telegraph=1.25
        elif self.state=='tunnel' and kind=='stab':
            p=self.game.player
            # Alternate delayed and predicted strikes. Both lock their marker
            # before impact, so changing direction remains a useful defence.
            lead=.32 if self.attack_serial%2==0 else 0
            self.target_x=p.x+p.width/2+max(-9,min(9,p.velocity_x*lead))
            self.target_y=p.y;self.telegraph=1.05
            self.striking_leg=5 if self.target_x>=self.actor.center_x else 1

    def update(self,delta_time):
        previous_serial=self.attack_serial;previous_time=self.attack_time
        self.graph_update(delta_time)
        if not self.active:return
        if self.attack is not None:
            self.check_strike_hit(previous_time if previous_serial==self.attack_serial else 0)
        if self.state=='shaft' and self.attack and self.attack_time>self.telegraph+.55:self.attack=None
        self.breach_lunge=max(0,self.breach_lunge-delta_time)
        self.breach_shock=max(0,self.breach_shock-delta_time)
        self.reveal_remaining=max(0,self.reveal_remaining-delta_time)
        self.claw_remaining=max(0,self.claw_remaining-delta_time)
        if self.acid_reveal_delay>0:
            self.acid_reveal_delay-=delta_time
            if self.acid_reveal_delay<=0:
                self.acid_active=True;self.acid_pour_time=2.2;self.sound('explosion')
                self.game.camera.shake_time=max(self.game.camera.shake_time,.35)
                self.attacks_enabled=True;self.attack_cooldown=1.2
        self.acid_pour_time=max(0,self.acid_pour_time-delta_time)
        if self.burst_pending:
            self.burst_clock+=delta_time
            count=min(2,int(self.burst_clock/max(.01,self.telegraph)*3))
            if count>self.burst_rumbles:
                self.burst_rumbles=count
                self.impact(self.target_x,self.target_y+count*3,.45+count*.2,False)
            if self.burst_clock>=self.telegraph+.12:
                self.burst_pending=False;self.break_climb_wall()
        # Catch the actual approaching strike, not the scripted wall collapse.
        if self.attack in ('stab','slam') and not self.strike_hits_wall and self.claw_remaining<=0 and self.slow_cooldown<=0 and self.telegraph-.08<=self.attack_time<=self.telegraph+.18:
            p=self.game.player;dx=abs(p.x+p.width/2-self.target_x)
            if dx<7 and p.y-2<=self.target_y<=p.y+p.height+2:
                self.slow_motion(.55,.3);self.slow_cooldown=2.5

    def tunnel_roof(self,x):
        from engine.helpers import tunnel_profile
        records=self.tunnel_records()
        r=next((r for r in records if r['x']<=x<=r['x']+r['width']),records[-1] if records else None)
        if r is None:return self.game.player.y+12
        return r['y']+tunnel_profile(max(0,min(r['width'],x-r['x'])),r['width'],r['height'],r.get('seed',17),r.get('roughness',1))[1]

    def stage_tunnel(self,delta_time):
        if not self.acid_active:return
        records=self.tunnel_records();end=max((r['x']+r['width'] for r in records),default=self.game.player.x+30)
        self.acid_front=min(end,self.acid_front+9*delta_time)
        if self.scene.timeline=='moss' and self.game.player.x<self.acid_front-1:self.hurt_player(self.acid_front)

    def choreograph(self,delta_time):
        actor=self.actor
        actor.center_x,actor.center_y=getattr(self,'motion_center',(actor.center_x,actor.center_y))
        actor.body_angle=getattr(self,'motion_angle',actor.body_angle)
        old=(actor.center_x,actor.center_y)
        p=self.game.player;target=None;speed=28
        wall=self.target_wall()
        if self.state=='shaft' or self.state=='tunnel' and (self.claw_remaining>0 or self.acid_pour_time>0 or self.acid_reveal_delay>0):
            x,y,h=self.opening();target=(x-18,y+h+8)
        elif self.state=='tunnel':target=(p.x-12,self.tunnel_roof(p.x)+12)
        elif self.state=='climb':
            speed=8
            if self.climb_breaching:target=self.breach_anchor or old
            elif self.breach_lunge>0 and self.breach_entry is not None:target=self.breach_entry;speed=100
            else:target=(p.x-15,p.y-22)
        elif self.state=='breach':
            # Circle/reposition around the cat; the TimeBox wall is scenery
            # struck by an overshooting attack, never the spider's objective.
            left=self.scene.active_data['left']+14
            right=wall.x-22 if wall is not None else self.scene.active_data['right']-14
            target=(max(left,min(right,p.x-30+math.sin(self.time*.9)*14)),p.y+21+math.sin(self.time*1.3)*6)
            speed=23
        if target:
            distance=math.hypot(target[0]-old[0],target[1]-old[1]);t=min(1,max(0,delta_time)*speed/max(.001,distance))
            center=(old[0]+(target[0]-old[0])*t,old[1]+(target[1]-old[1])*t)
            if self.state=='breach':center=self.confined_motion(old,center)
            actor.center_x,actor.center_y=center
            from engine.surface_rig import advance_feet
            offsets=[[-22,-30],[-24,-12],[-24,10],[-22,30],[24,-30],[24,-12],[24,10],[24,30]] if self.state=='climb' else [[-22,19],[-32,14],[-42,7],[-49,-8],[22,19],[32,14],[42,7],[49,-8]]
            actor.surface_feet=advance_feet(self.game,actor,offsets,delta_time,radius=22,stride=12,lift=3)
            if self.state=='breach':actor.surface_feet=[self.reachable_contact((actor.center_x,actor.center_y),foot) for foot in actor.surface_feet]
            actor.x=actor.center_x-70;actor.y=actor.center_y-55
            actor.width=140;actor.height=110;actor.editor_timelines=('lab','moss')
            actor.body_angle+=((-55 if self.state=='climb' else 0)-actor.body_angle)*min(1,delta_time*4)
        else:self.graph_choreograph(delta_time)
        self.motion_center=(actor.center_x,actor.center_y);self.motion_angle=actor.body_angle
        self.attack_pose()
        if self.claw_remaining>0 and self.attack is None:
            self.begin_attack('stab');x,y,h=self.opening();self.target_x=x+2;self.target_y=y+h/2;self.telegraph=.45

    def attack_pose(self):
        if self.attack not in ('stab','slam'):return
        actor=self.actor;side=1 if self.striking_leg>=4 else -1
        age=self.attack_time;warning=max(.01,self.telegraph)
        if age<warning:
            t=max(0,min(1,age/warning));t=t*t*(3-2*t)
            shift=-side*3.5*t;dip=-2.5*t;angle=-side*13*t
        else:
            t=max(0,min(1,(age-warning)/.1,(.55-age+warning)/.35))
            shift=side*7*t;dip=2*t;angle=side*17*t
        center=(actor.center_x+shift,actor.center_y+dip)
        if self.state=='breach':center=self.confined_motion((actor.center_x,actor.center_y),center)
        actor.center_x,actor.center_y=center;actor.body_angle+=angle
        actor.x=actor.center_x-70;actor.y=actor.center_y-55

    def strike_sweeps_wall(self,wall):
        if wall is None or self.attack not in ('stab','slam'):return False
        side=1 if self.striking_leg>=4 else -1
        end=self.target_x+side*10
        return min(self.target_x,end)<=wall.x+wall.width and max(self.target_x,end)>=wall.x and wall.y-1<=self.target_y<=wall.y+wall.height+1

    def resolve_attack(self):
        wall=self.target_wall();was_enabled=wall is not None and wall.enabled
        allowed=self.allow_wall_break
        collateral=self.state=='breach' and self.strike_sweeps_wall(wall)
        if self.state=='breach':self.allow_wall_break=allowed and collateral
        try:self.graph_resolve_attack()
        finally:self.allow_wall_break=allowed
        if wall is not None and (collateral or self.climb_breaching):
            self.wall_hits+=1
            self.impact(self.target_x,self.target_y,.55,True)
            if was_enabled and not wall.enabled:
                for f in (.15,.4,.65,.9):self.impact(wall.x+wall.width/2,wall.y+wall.height*f,1.1,False)
                self.directed_focus='wall';self.reveal_remaining=1.4;self.sound('explosion')
                self.breach_shock=.85
                self.breach_debris(wall.x+wall.width/2,wall.y+wall.height/2)

    def break_climb_wall(self):
        wall=self.target_wall()
        if wall is not None:
            dates=tuple(wall.timelines);self.breach_originals.append((wall,dates))
            wall.timelines=tuple(t for t in dates if t!=self.scene.timeline);wall.enabled=False
            bottom=max(wall.y,self.target_y-8);top=min(wall.y+wall.height,self.target_y+10)
            for y,h in ((wall.y,bottom-wall.y),(top,wall.y+wall.height-top)):
                if h>.1:
                    part=self.scene.puzzles.block(wall.x,y,wall.width,h,(self.scene.timeline,))
                    part.level_id=getattr(wall,'level_id',None);self.breach_fragments.append(part)
            for f in (0,.33,.66,1):self.impact(wall.x+wall.width/2,bottom+(top-bottom)*f,1,False)
        self.breach_shock=1.2
        if wall is not None:
            self.breach_entry=(wall.x+wall.width+16,(self.breach_anchor or (0,self.actor.center_y))[1]);self.breach_lunge=.45
        self.game.camera.shake_time=max(self.game.camera.shake_time,2.4)
        self.game.flash_time=max(self.game.flash_time,.1)
        self.breach_debris(self.target_x,self.target_y)
        self.burst_done=True;self.climb_breaching=False;self.trying_wall=False
        self.attacks_enabled=True;self.attack_resolved=True;self.attack_cooldown=1.7
        self.actor.surface_foot_state=None;self.sound('explosion')

    def slow_motion(self,seconds,scale):
        self.game.cinematic_slow_remaining=max(self.game.cinematic_slow_remaining,seconds)
        self.game.cinematic_slow_scale=scale

    def breach_debris(self,x,y):
        from engine.particles import ParticleSystem
        for dust in (False,True):
            self.game.add(ParticleSystem(position=(x,y),burst=28 if dust else 32,max_particles=32,
                name='breach_dust' if dust else 'breach_chunks',particle_settings={
                    'velocity_x':(-8,28) if dust else (8,40),'velocity_y':(-6,22),
                    'lifetime':(.6,1.6) if dust else (1,2.2),'gravity':4 if dust else 32,
                    'opacity':.25 if dust else 1,
                    'color':(143,139,117) if dust else (113,130,125)}))

    def check_strike_hit(self,previous_time=None):
        if self.claw_remaining>0 or self.climb_breaching or getattr(self,'strike_damaged',False):return
        if self.attack in ('stab','slam'):
            # Low frame rates can jump over the instant the tip passes through
            # the cat. Sample the intervening visible poses, not just the last
            # pose after follow-through. This also handles slow-motion frames.
            now=self.attack_time;start=now if previous_time is None else max(previous_time,self.telegraph+.08)
            end=min(now,self.telegraph+.4)
            if start>end or now<self.telegraph+.08:return
            from engine.polygon_solids import segment_hit
            p=self.game.player;pad=.35
            rect=[[p.x-pad,p.y-pad],[p.x+p.width+pad,p.y-pad],
                  [p.x+p.width+pad,p.y+p.height+pad],[p.x-pad,p.y+p.height+pad]]
            steps=max(1,math.ceil((end-start)/.02));hit=None
            try:
                for step in range(steps+1):
                    self.attack_time=start+(end-start)*step/steps
                    chain=self.actor.leg_points(self.striking_leg)
                    if any(segment_hit(rect,a,b) is not None for a,b in zip(chain,chain[1:])):
                        hit=chain[-1][0];break
            finally:self.attack_time=now
            if hit is not None:
                self.strike_damaged=True;self.hurt_player(hit)
        else:self.graph_check_strike_hit()

    def body_solids(self,left,width):
        from engine.collisions import nearby_solids
        return [s for s in nearby_solids(self.game,left,width) if not s.dead and getattr(s,'enabled',True)
                and type(s).__name__ in ('DungeonBlock','TimelineBlock','CollisionObject')]

    def confined_motion(self,start,end):
        solids=self.body_solids(min(start[0],end[0])-12,abs(end[0]-start[0])+24)
        def clear(x,y):
            for s in solids:
                if x+12<=s.x or x-12>=s.x+s.width or y+14<=s.y or y-14>=s.y+s.height:continue
                if hasattr(s,'body_overlap') and s.body_overlap(x-12,y-14,24,28,0)<.05:continue
                return False
            return True
        x,y=start;steps=max(1,math.ceil(math.hypot(end[0]-x,end[1]-y)/.5));dx=(end[0]-x)/steps;dy=(end[1]-y)/steps
        for _ in range(steps):
            if clear(x+dx,y):x+=dx
            if clear(x,y+dy):y+=dy
        return x,y

    def reachable_contact(self,start,end):
        from engine.polygon_solids import segment_hit
        first=1
        for s in self.body_solids(min(start[0],end[0]),abs(end[0]-start[0])):
            polygon=getattr(s,'polygon_points',None) or [[s.x,s.y],[s.x+s.width,s.y],[s.x+s.width,s.y+s.height],[s.x,s.y+s.height]]
            hit=segment_hit(polygon,start,end)
            if hit is not None:first=min(first,hit)
        return (start[0]+(end[0]-start[0])*first,start[1]+(end[1]-start[1])*first)

    def update_camera(self,camera,delta_time):
        self.graph_update_camera(camera,delta_time)
        p=self.game.player;amount=1-math.exp(-delta_time*4)
        if self.state=='tunnel':
            # Keep the cat low enough that the ceiling and approaching legs
            # remain visible, rather than showing only the tunnel interior.
            camera.y+=(p.y-10-camera.y)*amount
        if self.reveal_remaining<=0:return
        wall=self.target_wall()
        if self.directed_focus=='wall' and wall is not None:focus=(wall.x+wall.width/2,self.target_y)
        else:
            x,y,h=self.opening();focus=(x-5,y+h+5)
        width=abs(p.x-focus[0])+38;height=abs(p.y-focus[1])+24
        zoom=max(.8,width/camera.viewport_width,height/camera.viewport_height)
        camera.zoom+=(min(3.2,zoom)-camera.zoom)*amount
        cx=(focus[0]+p.x+p.width/2)/2;cy=(focus[1]+p.y+p.height/2)/2
        camera.x+=(cx-camera.visible_width/2-camera.x)*amount
        camera.y+=(cy-camera.visible_height/2-camera.y)*amount

    def draw_acid(self,canvas):
        if self.scene.timeline!='moss' or not self.acid_active:return
        from engine.helpers import tunnel_profile
        for r in self.tunnel_records():
            start=max(r['x'],canvas.x-2);end=min(r['x']+r['width'],self.acid_front,canvas.x+canvas.world_width+2)
            x=start
            while x<end:
                floor=tunnel_profile(x-r['x'],r['width'],r['height'],r.get('seed',17),r.get('roughness',1))[0]+r['y']
                w=min(2,end-x);canvas.rectangle(x,floor,w,1.8,(96,150,42),.85)
                canvas.line(x,floor+1.8,x+w,floor+1.8,(167,201,79),.8);x+=w
        if self.acid_pour_time>0:
            x,y,h=self.opening();mouth=(self.actor.center_x+6,self.actor.center_y-5)
            canvas.line(*mouth,x+3,y+1,(123,176,48),.9)
            canvas.line(mouth[0]+1,mouth[1],x+4,y+1,(177,205,75),.65)

    def draw_overlay(self,canvas):
        if self.attack=='acid' and self.attack_time>=self.telegraph:
            canvas.line(self.actor.center_x,self.actor.center_y,self.target_x,self.target_y,(119,166,44),.85)
        if self.breach_shock>0:
            t=1-min(1,self.breach_shock/1.2)
            for i in range(4):
                canvas.circle(self.target_x+4+i*3,self.target_y+(i-1.5)*3,2+t*7,(139,139,122),.16*(1-t))

# Expose only these explicit native entry points to authored function-call nodes.
# GraphContext intentionally does not allow arbitrary Python method invocation.
def _graph_entry(name):
    def invoke(scene,game,dt,*,owner,canvas=None,payload=None):
        arguments=dict(payload or {})
        if name.startswith('draw_'):arguments.setdefault('canvas',canvas)
        return getattr(owner,name)(**arguments)
    return staticmethod(invoke)

for _name in ('reset','begin_attack','update','stage_tunnel','choreograph','resolve_attack','check_strike_hit','update_camera','draw_acid','draw_overlay','claw'):
    setattr(SpiderChoreography,'_graph_'+_name,_graph_entry(_name))
