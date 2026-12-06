"""Editable vector-frame resources, independent of implementation-language graphs."""
import copy
from engine.render.vector import VectorCommands


class Recorder(VectorCommands):
    """Import existing artwork through its public drawing API without parsing code."""
    def __init__(self):self.calls=[]
    def record(self,operation,*arguments,**options):
        self.calls.append({'operation':operation,'arguments':copy.deepcopy(arguments),'options':copy.deepcopy(options)})
    def rectangle(self,*args,**options):self.record('rectangle',*args,**options)
    def polygon(self,*args,**options):self.record('polygon',*args,**options)
    def line(self,*args,**options):self.record('line',*args,**options)
    def circle(self,*args,**options):self.record('circle',*args,**options)
    def pixel(self,*args,**options):self.record('pixel',*args,**options)
    def ellipse(self,*args,**options):self.record('ellipse',*args,**options)
    def path(self,*args,**options):self.record('path',*args,**options)


def draw(canvas,resource,frame,entity,timeline=None):
    if not resource:return
    variant=resource.get('variants',{}).get(timeline)
    if variant is not None:resource=variant;frame=0
    if not resource['frames']:return
    index=int(frame)
    if index!=frame or not 0<=index<len(resource['frames']):return
    local=canvas.local(entity.x,entity.y,entity.width,entity.height)
    prepared=resource.get('_prepared_frames')
    if prepared is None:
        color_slots={'rectangle':4,'polygon':1,'line':4,'circle':3,'ellipse':4,'path':1,'pixel':2}
        prepared=[]
        for calls in resource['frames']:
            frame_calls=[]
            for call in calls:
                operation=call['operation']
                if operation not in color_slots:raise ValueError('Unknown vector artwork operation')
                arguments=list(call['arguments']);slot=color_slots[operation]
                if arguments[slot] is not None:arguments[slot]=tuple(arguments[slot])
                options=dict(call.get('options',{}))
                if options.get('stroke') is not None:options['stroke']=tuple(options['stroke'])
                frame_calls.append((operation,arguments,options))
            prepared.append(frame_calls)
        resource['_prepared_frames']=prepared
    for operation,arguments,options in prepared[index]:
        getattr(local,operation)(*arguments,**options)
