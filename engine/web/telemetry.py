"""Bounded gameplay diagnostics, without raw keys, typed text or account data."""
import time


class PlaytestRecorder:
    def __init__(self,sink,build_id):
        self.sink=sink;self.build_id=build_id;self.started=time.monotonic();self.room=None
        self.timeline=None;self.recovery=None;self.boss=None;self.last_sample=0;self.last_stats=0
        self.frames=[];self.deaths=0;self.actions={};self.mechanisms={};self.last_position=None;self.still=0;self.room_started=0
        self.emit('session_start',{'build':build_id})

    def emit(self,event,data):
        self.sink({'event':event,'seconds':round(time.monotonic()-self.started,3),**data})

    def sample(self,game,elapsed,pressed=()):
        self.frames.append(min(10,max(0,elapsed))*1000)
        if len(self.frames)>600:self.frames.pop(0)
        for action in pressed:
            if action in ('space','e','f','r'):self.actions[action]=self.actions.get(action,0)+1
        scene=game.dungeon;room=getattr(scene,'active_data',{}).get('id','forest');date=getattr(scene,'timeline',None)
        if room!=self.room:
            at=time.monotonic()-self.started
            self.emit('checkpoint',{'from':self.room,'to':room,'previous_room_seconds':round(at-self.room_started,2)});self.room=room;self.room_started=at
        if 'f' in pressed:self.emit('time_travel_attempt',{'room':room,'from':self.timeline,'to':date,'blocked':bool(getattr(scene,'switch_blocked',False))})
        if date!=self.timeline:self.emit('timeline',{'from':self.timeline,'to':date,'room':room});self.timeline=date
        recovery=getattr(game,'recovery',None)
        if recovery is not None and recovery is not self.recovery:
            self.deaths+=1;self.emit('death',{'reason':recovery.reason,'room':room,'timeline':date,'x':round(game.player.x,1),'y':round(game.player.y,1)})
        elif recovery is None and self.recovery is not None:self.emit('respawn',{'room':room})
        self.recovery=recovery
        phase=getattr(getattr(scene,'boss',None),'state',None)
        if phase!=self.boss:self.emit('boss_phase',{'from':self.boss,'to':phase,'room':room});self.boss=phase
        now=time.monotonic()-self.started
        if now-self.last_sample>=2:
            self.last_sample=now;p=game.player;position=(round(p.x,1),round(p.y,1))
            self.still=self.still+2 if position==self.last_position else 0;self.last_position=position
            self.emit('position',{'room':room,'timeline':date,'x':position[0],'y':position[1],'grounded':bool(p.grounded),'idle_seconds':self.still,'switch_blocked':bool(getattr(scene,'switch_blocked',False))})
        world=getattr(scene,'puzzles',None)
        for entity in [*getattr(world,'plates',{}).values(),*getattr(world,'doors',[])]:
            if getattr(entity,'level_id',room)!=room:continue
            key=getattr(entity,'editor_id',str(id(entity)));state=bool(getattr(entity,'pressed',getattr(entity,'powered',False)))
            if key in self.mechanisms and state!=self.mechanisms[key]:self.emit('mechanism',{'room':room,'id':key,'timeline':date,'active':state})
            self.mechanisms[key]=state
        if now-self.last_stats>=10 and self.frames:
            self.last_stats=now;frames=sorted(self.frames)
            self.emit('performance',{'room':room,'frame_ms_mean':round(sum(frames)/len(frames),2),'frame_ms_p95':round(frames[int((len(frames)-1)*.95)],2),'frame_ms_max':round(max(frames),2),'slow_frames':sum(ms>50 for ms in frames),'deaths':self.deaths,'actions':dict(self.actions)})
