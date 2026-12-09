"""Bounded, optimistic plate/box reasoning for softlock proofs.

Only supported Boolean wiring is analysed. Unknown scripting remains potentially
solvable; exhaustion or budget limits never become a reason to kill the cat.
"""
import time
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=32)
def _read_graph(path,stamp,size):
    from engine.content.files import read
    return read(path).get('graph',{})


def scene_graph(scene):
    explicit=getattr(scene,'_softlock_graph',None)
    if explicit is not None:return explicit
    handler=getattr(scene,'handlers',{}).get(scene.active_data['id'])
    path=getattr(handler,'__timecat__',None)
    if path:
        try:
            stat=Path(path).stat();return _read_graph(path,stat.st_mtime_ns,stat.st_size)
        except OSError:pass
    return {}


class CircuitModel:
    def __init__(self,scene):
        self.scene=scene;graph=scene_graph(scene)
        self.nodes={n['id']:n for n in graph.get('nodes',[])}
        self.links={(l['to'][0],l['to'][1]):l['from'] for l in graph.get('links',[]) if l.get('binding') not in ('circuit','entity_signal')}
        self.plates={p.name:p for p in scene.puzzles.plates.values()}
        self.ids={getattr(p,'editor_id',p.name):p.name for p in self.plates.values()}
        self.conditions={}

    def expression(self,reference,visiting=None):
        identifier,port=reference;visiting=set(visiting or ())
        if identifier in visiting or len(visiting)>32:return None
        visiting.add(identifier);node=self.nodes.get(identifier,{})
        op=node.get('op');inputs=node.get('inputs',{})
        def arg(name,default=None):
            ref=self.links.get((identifier,name))
            if ref:return self.expression(ref,visiting)
            value=inputs.get(name,default)
            return ('const',value) if isinstance(value,bool) else None
        if op=='entity.instance' and port=='pressed':
            name=self.ids.get(node.get('entity',identifier))
            return ('plate',name) if name else None
        if op in ('logic.and','logic.or'):return (op.split('.')[1],arg('a',False),arg('b',False))
        if op=='logic.not':return ('not',arg('value',False))
        if op in ('value.boolean','value.bool') and isinstance(inputs.get('value'),bool):return ('const',inputs['value'])
        if op=='entity.get' and inputs.get('property')=='pressed':
            ref=self.links.get((identifier,'entity'))
            target=self.nodes.get(ref[0],{}) if ref else {}
            name=self.ids.get(target.get('entity',target.get('inputs',{}).get('id',ref[0] if ref else '')))
            return ('plate',name) if name else None
        return None

    def condition(self,door):
        identifier=getattr(door,'editor_id',None)
        cache_key=identifier if identifier is not None else id(door)
        if cache_key in self.conditions:return self.conditions[cache_key]
        ref=self.links.get((identifier,'open'))
        condition=self.expression(ref) if ref else None
        if not ref:
            names=tuple(door.inputs)+tuple(door.latch_inputs)
            condition=('const',False)
            for name in names:
                leaf=('plate',name) if name in self.plates else ('external',name)
                condition=('or',condition,leaf)
        self.conditions[cache_key]=condition
        return condition

    def persistent_requirements(self,door):
        return any(len({name for name in on if name in self.plates})>1 for on,off in self.requirements(self.condition(door)))

    def requirements(self,expression,negated=False):
        if expression is None:return [(set(),set())]
        op=expression[0]
        if op=='const':return [(set(),set())] if bool(expression[1])!=negated else []
        if op in ('plate','external'):
            return [(set(),{expression[1]})] if negated else [({expression[1]},set())]
        if op=='not':return self.requirements(expression[1],not negated)
        if op in ('and','or'):
            left=self.requirements(expression[1],negated);right=self.requirements(expression[2],negated)
            conjunction=(op=='and')!=negated
            result=[]
            if not conjunction:return left+right if len(left)+len(right)<=64 else [(set(),set())]
            if len(left)*len(right)>64:return [(set(),set())]
            for on,off in left:
                for other_on,other_off in right:
                    yes,no=on|other_on,off|other_off
                    if not yes.intersection(no):result.append((yes,no))
            return result
        return [(set(),set())]

    def can_open(self,game,door,phase,reachable,boxes,deadline):
        """boxes contains (box,x,y,can_move); reachable contains plate names."""
        if time.perf_counter()>deadline:return True
        external=self.scene.puzzles.external_signals
        fixed={name for name,value in external.items() if value}
        for box,x,y,movable in boxes:
            if movable:continue
            for name,plate in self.plates.items():
                if phase in plate.timelines and x+box.width>plate.x+.5 and x<plate.x+plate.width-.5 and abs(y-plate.y)<.9:fixed.add(name)
        for required,off in self.requirements(self.condition(door)):
            if fixed.intersection(off.intersection(self.plates)):continue
            multiple=sum(name in self.plates for name in required)>1
            required=required-fixed
            # Unknown/external signals can still be set by scripts or events.
            required={name for name in required if name in self.plates}
            if any(phase not in self.plates[name].timelines or name not in reachable for name in required):continue
            if not required:return True
            if len(required)>12:return True
            plates=[self.plates[name] for name in sorted(required)];full=(1<<len(plates))-1
            def coverage(body,x,y,cat=False):
                return sum(1<<i for i,p in enumerate(plates) if (not cat or getattr(p,'weight_mode','any')=='any')
                           and x+body.width>p.x+.5 and x<p.x+p.width-.5 and abs(y-p.y)<.9)
            def placements(body,cat=False):
                masks={0}
                for plate in plates:
                    # Endpoints and midpoints include placements spanning two
                    # nearby plates; a box is never counted twice.
                    for x in (plate.x+.501-body.width,plate.x+(plate.width-body.width)/2,plate.x+plate.width-.501):
                        if cat and multiple and not door.latch:
                            if x+body.width<door.x or x>door.x+door.width:continue
                        masks.add(coverage(body,x,plate.y,cat))
                return masks
            states=placements(game.player,True)
            for box,x,y,movable in boxes:
                if not movable:continue
                choices=placements(box)
                states={old|mask for old in states for mask in choices}
                if full in states:return True
                if len(states)>4096 or time.perf_counter()>deadline:return True
            if full in states:return True
        return False
