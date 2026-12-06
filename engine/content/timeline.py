"""Deterministic timeline playback and interpolation shared by editor and compiler.

Tracks are nodes inside a timeline's graph: there is no second marker/curve list.
Handle coordinates are absolute (time, value) pairs, not easing percentages.
"""
import copy
import math


MODES = ('constant', 'linear', 'bezier', 'quadratic', 'cubic', 'quartic',
         'quintic', 'sine', 'exponential', 'circular', 'back', 'elastic', 'bounce')
DISCRETE = ('boolean', 'string', 'entity')


def finite(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def easing(t, mode='linear', direction='in'):
    if mode in ('constant', 'linear'): return 0 if mode == 'constant' else t
    def inward(x):
        if mode in ('quadratic', 'cubic', 'quartic', 'quintic'):
            return x ** {'quadratic': 2, 'cubic': 3, 'quartic': 4, 'quintic': 5}[mode]
        if mode == 'sine': return 1-math.cos(x*math.pi/2)
        if mode == 'exponential': return 0 if x == 0 else 2**(10*x-10)
        if mode == 'circular': return 1-math.sqrt(max(0, 1-x*x))
        if mode == 'back': return 2.70158*x*x*x-1.70158*x*x
        if mode == 'elastic':
            return x if x in (0, 1) else -(2**(10*x-10))*math.sin((10*x-10.75)*2*math.pi/3)
        if mode == 'bounce':
            y=1-x
            if y < 1/2.75: out=7.5625*y*y
            elif y < 2/2.75: y-=1.5/2.75;out=7.5625*y*y+.75
            elif y < 2.5/2.75: y-=2.25/2.75;out=7.5625*y*y+.9375
            else: y-=2.625/2.75;out=7.5625*y*y+.984375
            return 1-out
        raise ValueError('Unknown interpolation mode: '+mode)
    if direction == 'out': return 1-inward(1-t)
    if direction == 'in_out': return inward(t*2)/2 if t < .5 else 1-inward((1-t)*2)/2
    if direction != 'in': raise ValueError('Unknown easing direction')
    return inward(t)


def cubic(a,b,c,d,u):
    v=1-u
    return v*v*v*a+3*v*v*u*b+3*v*u*u*c+u*u*u*d


def handle(keys, index, outgoing, component=None):
    key=keys[index];name='out_handle' if outgoing else 'in_handle'
    value=key['value'] if component is None else key['value'][component]
    kind=key.get('handle_type','free')
    if name in key and kind in ('free','aligned'):
        point=key[name]
        y=point[1] if component is None else point[1][component]
        return point[0],y
    neighbor=index+1 if outgoing else index-1
    if not 0<=neighbor<len(keys):return key['time'],value
    other=keys[neighbor];other_value=other['value'] if component is None else other['value'][component]
    dx=(other['time']-key['time'])/3
    slope=(other_value-value)/(other['time']-key['time'])
    if kind in ('automatic','automatic_clamped') and 0<index<len(keys)-1:
        previous,following=keys[index-1],keys[index+1]
        a=previous['value'] if component is None else previous['value'][component]
        b=following['value'] if component is None else following['value'][component]
        slope=(b-a)/(following['time']-previous['time'])
        if kind=='automatic_clamped':
            left=(value-a)/(key['time']-previous['time']);right=(b-value)/(following['time']-key['time'])
            slope=0 if left*right<=0 else math.copysign(min(abs(slope),3*abs(left),3*abs(right)),slope)
    return key['time']+dx,value+slope*dx


def bezier(keys,index,time,component=None):
    a,b=keys[index:index+2]
    x1,y1=handle(keys,index,True,component);x2,y2=handle(keys,index+1,False,component)
    if not a['time']<=x1<=x2<=b['time']:raise ValueError('Bezier handles must have monotonic times within their segment')
    low,high=0.,1.
    for _ in range(48):
        u=(low+high)/2
        if cubic(a['time'],x1,x2,b['time'],u)<time:low=u
        else:high=u
    av=a['value'] if component is None else a['value'][component]
    bv=b['value'] if component is None else b['value'][component]
    return cubic(av,y1,y2,bv,(low+high)/2)


def sample(track,time):
    keys=sorted(track.get('keyframes',[]),key=lambda key:(key['time'],key['id']))
    kind=track.get('value_type','number')
    def endpoint(value):
        if kind=='integer':return math.floor(value+.5) if value>=0 else math.ceil(value-.5)
        return copy.deepcopy(value)
    if not keys:return copy.deepcopy(track.get('default'))
    if time<=keys[0]['time']:return endpoint(keys[0]['value'])
    if time>=keys[-1]['time']:return endpoint(keys[-1]['value'])
    index=next(i for i in range(len(keys)-1) if keys[i]['time']<=time<keys[i+1]['time'])
    a,b=keys[index:index+2];mode=a.get('interpolation','linear');kind=track.get('value_type','number')
    if mode=='constant' or kind in DISCRETE:return endpoint(a['value'])
    factor=(time-a['time'])/(b['time']-a['time'])
    def channel(av,bv,component=None):
        if mode=='bezier':result=bezier(keys,index,time,component)
        else:
            delta=bv-av
            if kind=='angle' and track.get('shortest_path',True):delta=(delta+180)%360-180
            result=av+delta*easing(factor,mode,a.get('ease','in'))
        if track.get('clamp'):result=max(min(av,bv),min(max(av,bv),result))
        # Half values round away from zero, consistently across platforms.
        if kind=='integer':result=math.floor(result+.5) if result>=0 else math.ceil(result-.5)
        return result
    if isinstance(a['value'],(list,tuple)):
        return [channel(av,bv,i) for i,(av,bv) in enumerate(zip(a['value'],b['value']))]
    return channel(a['value'],b['value'])


def validate_timeline(node):
    duration=node.get('duration',1)
    if not finite(duration) or duration<=0:raise ValueError('Timeline duration must be positive and finite')
    graph=node.get('graph',{});seen=set()
    for track in graph.get('nodes',[]):
        if track['id'] in seen:raise ValueError('Duplicate timeline node ID')
        seen.add(track['id'])
        if track['op']=='timeline.event':
            if not finite(track.get('time')) or not 0<=track['time']<=duration:raise ValueError('Event time outside timeline')
        if track['op']!='timeline.interpolate':continue
        kind=track.get('value_type','number')
        if kind not in ('number','integer','vector','color','angle',*DISCRETE):raise ValueError('Invalid track value type')
        times=set()
        keys=sorted(track.get('keyframes',[]),key=lambda key:key['time'])
        for i,key in enumerate(keys):
            if key['id'] in seen:raise ValueError('Duplicate timeline keyframe ID')
            seen.add(key['id'])
            if not finite(key['time']) or not 0<=key['time']<=duration or key['time'] in times:raise ValueError('Invalid or duplicate keyframe time')
            times.add(key['time']);value=key['value']
            valid=isinstance(value,bool) if kind=='boolean' else isinstance(value,str) if kind in ('string','entity') else isinstance(value,list) and len(value) in ((2,) if kind=='vector' else (3,4)) and all(finite(v) for v in value) if kind in ('vector','color') else finite(value)
            if not valid:raise ValueError('Invalid keyframe value for '+kind)
            mode=key.get('interpolation','linear')
            if mode not in MODES:raise ValueError('Unknown interpolation mode')
            if kind in DISCRETE and mode!='constant':raise ValueError('Discrete tracks require constant interpolation')
            if key.get('ease','in') not in ('in','out','in_out'):raise ValueError('Invalid ease direction')
            if key.get('handle_type','free') not in ('free','aligned','vector','automatic','automatic_clamped'):raise ValueError('Invalid handle type')
            if mode=='bezier' and i+1<len(keys):
                for component in range(len(value)) if isinstance(value,list) else (None,):
                    for k,outgoing in ((i,True),(i+1,False)):
                        point=handle(keys,k,outgoing,component)
                        if not all(finite(v) for v in point):raise ValueError('Invalid Bezier handle')
                    bezier(keys,i,(key['time']+keys[i+1]['time'])/2,component)
    return node


class Playback:
    """Independent state per node instance. Crossing order is stable, including loops."""
    def __init__(self,definition):
        validate_timeline(definition)
        self.definition=definition;self.time=0.;self.playing=False;self.paused=False
        self.speed=1.;self.reverse=False;self.loop=False;self.pending_zero=False

    @property
    def duration(self):return self.definition.get('duration',1)

    def command(self,command,time=None):
        if command=='start':
            if self.playing and not self.definition.get('restart_on_start',False):return []
            self.time=self.duration if self.reverse else 0.;self.playing=True;self.paused=False;self.pending_zero=True
            return ['started']
        if command=='pause' and self.playing and not self.paused:self.paused=True;return ['paused']
        if command=='resume' and self.playing and self.paused:self.paused=False;return ['resumed']
        if command=='stop':self.playing=False;self.paused=False;return ['stopped']
        if command=='reset':self.time=0.;self.playing=False;self.paused=False;self.pending_zero=False;return []
        if command=='set_time':
            if not finite(time):raise ValueError('Timeline time must be finite')
            self.time=max(0.,min(self.duration,time));self.pending_zero=False
        return []

    def advance(self,dt,guard=lambda:None,on_event=lambda event:None):
        if not finite(dt) or dt<0:raise ValueError('Timeline dt must be finite and nonnegative')
        if not finite(self.speed) or self.speed<0:raise ValueError('Playback speed must be finite and nonnegative')
        if not self.playing or self.paused:return []
        markers=sorted((n for n in self.definition.get('graph',{}).get('nodes',[]) if n['op']=='timeline.event'),key=lambda n:(n['time'],n['id']))
        result=[]
        steps=0
        external_guard=guard
        def guard():
            nonlocal steps
            steps+=1
            if steps>100000:raise RuntimeError('Timeline crossing budget exceeded')
            external_guard()
        def emit(event):
            guard();result.append(event);on_event(event)
        def emit_at(time):
            for marker in markers:
                if marker['time']==time:emit(marker['id'])
        if self.pending_zero:emit_at(self.time);self.pending_zero=False
        remaining=dt*self.speed
        while remaining>0 and self.playing and not self.paused:
            guard();start=self.time;distance=start if self.reverse else self.duration-start
            step=min(remaining,distance);end=start-step if self.reverse else start+step
            crossed=[m for m in markers if end<=m['time']<start] if self.reverse else [m for m in markers if start<m['time']<=end]
            # Ties always use stable IDs, even during reverse playback.
            crossed.sort(key=lambda m:((-m['time'] if self.reverse else m['time']),m['id']))
            interrupted=False
            for marker in crossed:
                self.time=marker['time'];emit(marker['id'])
                if self.paused or not self.playing:interrupted=True;break
            if interrupted:break
            self.time=end;remaining=max(0.,remaining-step)
            if step==distance:
                if self.loop:
                    emit('looped');self.time=self.duration if self.reverse else 0.;emit_at(self.time)
                else:self.playing=False;emit('finished')
        return result

    def snapshot(self):
        return {key:copy.deepcopy(getattr(self,key)) for key in ('time','playing','paused','speed','reverse','loop','pending_zero')}

    def restore(self,state):
        for key in self.snapshot():setattr(self,key,copy.deepcopy(state[key]))
