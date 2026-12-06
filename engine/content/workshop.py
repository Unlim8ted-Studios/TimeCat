"""Restricted community graph interpreter, separate from trusted content imports.

This entry point never calls the syntax decoder, Python compiler, exec or native
loader. Unsupported operations fail validation rather than falling back to them.
The initial allowlist intentionally excludes capabilities not implemented here.
"""
import copy
from dataclasses import dataclass
import math

from engine.content.files import read
from engine.content.graph import validate


@dataclass(frozen=True)
class EntityHandle:
    identifier: str


READABLE={'x','y','width','height','health','velocity_x','velocity_y','position','velocity',
          'enabled','dead','grounded','pressed','powered','open','signal','color'}
WRITABLE=READABLE-{'pressed','powered','grounded'}
PURE={'value.number','value.boolean','value.string','value.color','value.vector','value.geometry',
      'entity.self','entity.reference','entity.get','variable.get','array.make','array.get','dictionary.make',
      'dictionary.get','logic.not','logic.select','logic.and','logic.or','logic.equal','logic.greater',
      'logic.less','logic.greater_equal','logic.less_equal','math.add','math.subtract','math.multiply',
      'math.divide','math.modulo','math.power','math.min','math.max','math.sin','math.cos','math.tan',
      'math.sqrt','math.abs','math.floor','math.ceil','time.previous'}
FLOW={'event.initialize','event.update','event.custom','control.if','control.switch','control.sequence','control.else',
      'control.for','control.while','variable.set','entity.set','event.emit'}
ALLOWLIST=PURE|FLOW


def safe_value(value,depth=0):
    if depth>16:raise ValueError('Community value nesting limit exceeded')
    if value is None or isinstance(value,(bool,EntityHandle)):return value
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        if not math.isfinite(value) or abs(value)>1e100:raise ValueError('Community numeric limit exceeded')
        return value
    if isinstance(value,str):
        if len(value)>4096:raise ValueError('Community string limit exceeded')
        return value
    if isinstance(value,(list,tuple)):
        if len(value)>256:raise ValueError('Community collection limit exceeded')
        return [safe_value(item,depth+1) for item in value]
    if isinstance(value,dict):
        if len(value)>256 or any(not isinstance(key,str) or len(key)>128 for key in value):raise ValueError('Invalid community dictionary')
        return {key:safe_value(item,depth+1) for key,item in value.items()}
    raise ValueError('Engine objects cannot enter community graph state')


class EntityAccess:
    """Engine-supplied handles; graph code never receives the underlying objects."""
    def __init__(self,entities=None):self._entities=dict(entities or {})
    def resolve(self,handle):
        if not isinstance(handle,EntityHandle):raise ValueError('Expected safe entity handle')
        entity=self._entities.get(handle.identifier)
        return entity if entity is not None and not getattr(entity,'dead',False) else None
    def reference(self,identifier):
        if not isinstance(identifier,str):raise ValueError('Entity ID must be a string')
        return EntityHandle(identifier) if identifier in self._entities else None
    def get(self,handle,name):
        if name not in READABLE:raise ValueError('Entity property is not readable: '+str(name))
        entity=self.resolve(handle) if handle is not None else None
        if entity is None:return None
        if name=='position':return [entity.x,entity.y]
        if name=='velocity':return [entity.velocity_x,entity.velocity_y]
        if name=='open':return bool(getattr(entity,'_graph_open',getattr(entity,'powered',False)))
        if name=='signal':return bool(getattr(entity,'_graph_signal',getattr(entity,'powered',False)))
        return safe_value(getattr(entity,name,None))
    def set(self,handle,name,value):
        if name not in WRITABLE:raise ValueError('Entity property is not writable: '+str(name))
        value=safe_value(value);entity=self.resolve(handle) if handle is not None else None
        if entity is None:return
        if name in ('position','velocity'):
            if not isinstance(value,list) or len(value)!=2 or any(not isinstance(v,(float,int)) or isinstance(v,bool) for v in value):raise ValueError('Expected a two-component numeric vector')
            if name=='position':entity.x,entity.y=value
            else:entity.velocity_x,entity.velocity_y=value
        elif name in ('enabled','dead','open','signal'):
            if not isinstance(value,bool):raise ValueError('Expected Boolean entity property')
            setattr(entity,{'open':'_graph_open','signal':'_graph_signal'}.get(name,name),value)
        elif name=='color':
            if not isinstance(value,list) or len(value) not in (3,4) or any(not isinstance(v,(int,float)) or isinstance(v,bool) for v in value):raise ValueError('Expected RGB or RGBA color')
            entity.color=tuple(max(0,min(255,round(v))) for v in value)
        else:
            if not isinstance(value,(int,float)) or isinstance(value,bool):raise ValueError('Expected numeric entity property')
            setattr(entity,name,value)


def validate_community_graph(graph):
    if len(graph.get('nodes',[]))>2048 or len(graph.get('links',[]))>8192:raise ValueError('Community graph size limit exceeded')
    for node in graph.get('nodes',[]):
        if node.get('op') not in ALLOWLIST:raise ValueError('Unsupported community operation: '+str(node.get('op')))
        safe_value(node.get('inputs',{}))
        if node['op'] in ('entity.get','entity.set'):
            name=node.get('inputs',{}).get('property')
            if name is not None and name not in (READABLE if node['op']=='entity.get' else WRITABLE):raise ValueError('Unexposed community entity property')
    safe_value(graph.get('variables',{}));validate(graph)
    return graph


def load_document(path):
    document=read(path)
    def inspect(value,depth=0):
        if depth>64:raise ValueError('Community document nesting limit exceeded')
        if isinstance(value,dict):
            if value.get('format')=='timecat.syntax' or value.get('op','').startswith('syntax.'):
                raise ValueError('Community projects cannot contain legacy syntax')
            if any(key in value for key in ('logic','official_module','native_module')):raise ValueError('Community projects cannot load Python or native implementations')
            if value.get('official') is True:raise ValueError('Community content cannot impersonate official content')
            for item in value.values():inspect(item,depth+1)
        elif isinstance(value,list):
            if len(value)>8192:raise ValueError('Community document collection limit exceeded')
            for item in value:inspect(item,depth+1)
        elif isinstance(value,float) and not math.isfinite(value):raise ValueError('Non-finite community number')
    inspect(document)
    if document.get('kind') not in ('level','entity'):raise ValueError('Unsupported community document kind')
    for graph in ([document['graph']] if 'graph' in document else document.get('graphs',{}).values()):validate_community_graph(graph)
    return document


class GraphVM:
    def __init__(self,graph,entities=None,self_handle=None):
        validate_community_graph(graph)
        self.graph=copy.deepcopy(graph);self.nodes={n['id']:n for n in self.graph['nodes']}
        self.incoming={tuple(l['to']):l['from'] for l in self.graph.get('links',[])}
        self.variables=safe_value(copy.deepcopy(graph.get('variables',{})))
        self.entities=entities or EntityAccess();self.self_handle=self_handle;self.previous={}
        self.steps=0;self.depth=0;self.running=False;self.cache={};self.payload={};self.results={}

    def guard(self):
        self.steps+=1
        if self.steps>20000:raise RuntimeError('Community instruction limit exceeded')
        if self.depth>64:raise RuntimeError('Community execution depth exceeded')
    def input(self,node,key,default=None):
        ref=self.incoming.get((node['id'],key))
        return self.value(*ref) if ref else copy.deepcopy(node.get('inputs',{}).get(key,default))
    def value(self,identifier,port='value'):
        self.guard();self.depth+=1
        try:
            self.guard();n=self.nodes[identifier];op=n['op'];get=lambda key,default=None:self.input(n,key,default)
            if op=='time.previous':return self.previous.get(identifier,get('default'))
            if op.startswith('value.'):
                value=[get('x',0),get('y',0)] if op=='value.vector' else get('value',0)
            elif op=='entity.self':value=self.self_handle
            elif op=='entity.reference':value=self.entities.reference(get('id',''))
            elif op=='entity.set':value=self.results.get(identifier)
            elif op=='entity.get':value=self.entities.get(get('entity'),get('property',''))
            elif op=='variable.get':value=self.variables.get(get('name',''))
            elif op in ('array.make','dictionary.make'):value=get('items',[] if op=='array.make' else {})
            elif op=='array.get':value=get('array',[])[int(get('index',0))]
            elif op=='dictionary.get':value=get('dictionary',{}).get(get('key',''),get('default'))
            elif op=='logic.select':value=get('true') if get('condition',False) else get('false')
            elif op=='logic.not':value=not get('value',False)
            elif op in ('logic.and','logic.or'):
                a=get('a',False);value=(a and get('b',False)) if op=='logic.and' else (a or get('b',False))
            elif op.startswith('math.') or op.startswith('logic.'):
                name=op.split('.')[1]
                if name in ('sin','cos','tan','sqrt','floor','ceil'):value=getattr(math,name)(get('value',0))
                elif name=='abs':value=abs(get('value',0))
                else:
                    a,b=get('a',0),get('b',1 if name in ('divide','modulo','power') else 0)
                    if name=='power' and (not isinstance(b,(int,float)) or abs(b)>64):raise ValueError('Community exponent limit exceeded')
                    operations={'add':lambda:a+b,'subtract':lambda:a-b,'multiply':lambda:a*b,'divide':lambda:a/b,'modulo':lambda:a%b,
                                'power':lambda:a**b,'min':lambda:min(a,b),'max':lambda:max(a,b),'equal':lambda:a==b,'greater':lambda:a>b,
                                'less':lambda:a<b,'greater_equal':lambda:a>=b,'less_equal':lambda:a<=b}
                    if name in ('add','subtract','multiply','divide','modulo','power','min','max') and (not isinstance(a,(int,float)) or not isinstance(b,(int,float))):raise ValueError('Community arithmetic requires numbers')
                    value=operations[name]()
            else:raise ValueError('Not a community data operation: '+op)
            return safe_value(value)
        finally:self.depth-=1

    def branch(self,identifier,socket='exec'):
        for link in self.graph.get('links',[]):
            if link['from']==[identifier,socket]:self.flow(link['to'][0])
    def flow(self,identifier):
        self.depth+=1
        try:
            self.guard();node=self.nodes[identifier];op=node['op'];get=lambda name,default=None:self.input(node,name,default)
            if op=='control.if':self.branch(identifier,'then' if get('condition',False) else 'else');return
            if op=='control.switch':
                value=get('value','');self.branch(identifier,value if value in node.get('cases',[]) else 'default');return
            if op=='control.for':
                for _ in range(max(0,min(20001,int(get('count',0))))):self.guard();self.branch(identifier,'body')
            elif op=='control.while':
                while get('condition',False):self.guard();self.branch(identifier,'body')
            elif op=='variable.set':self.variables[get('name','')]=safe_value(get('value'));safe_value(self.variables)
            elif op=='entity.set':
                handle=get('entity');property=get('property','');self.entities.set(handle,property,get('value'));self.results[identifier]=self.entities.get(handle,property)
            elif op=='event.emit':self.run(get('name',''),get('payload',{}))
            elif op not in FLOW:raise ValueError('Not a community execution operation: '+op)
            self.branch(identifier)
        finally:self.depth-=1
    def run(self,event='update',payload=None):
        outer=not self.running;old_payload=self.payload
        if outer:self.steps=0;self.cache={}
        self.running=True;self.payload=safe_value(payload or {})
        try:
            for node in self.nodes.values():
                if node['op']=='event.'+event or node['op']=='event.custom' and node.get('inputs',{}).get('name')==event:self.flow(node['id'])
            if event=='update':
                self.previous.update({node['id']:self.input(node,'value') for node in self.nodes.values() if node['op']=='time.previous'})
        finally:
            self.payload=old_payload
            if outer:self.running=False
