"""Small authoring helpers for writing and reviewing ordinary editor graphs.

This builds the same nodes and connections the editor creates. It does not read
or translate implementation code.
"""
from engine.content.graph import validate


class Graph:
    def __init__(self,event='draw'):
        self.nodes=[];self.links=[];self.variables={}
        self.add('entry','event.'+event,label=event.replace('_',' ').capitalize())
        self.add('self','entity.self',label='This entity')

    def add(self,name,operation,inputs=None,label=None,**connections):
        if any(node['id']==name for node in self.nodes):raise ValueError('Duplicate authored node: '+name)
        self.nodes.append({'id':name,'op':operation,'name':label or name.replace('_',' ').capitalize(),'inputs':inputs or {},'editor':{}})
        for socket,source in connections.items():self.connect(source,name,socket)
        return (name,'value')

    def connect(self,source,target,socket='exec'):
        if isinstance(source,str):source=(source,'exec')
        self.links.append({'from':list(source),'to':[target,socket]})

    def get(self,name,property=None):
        return self.add(name,'entity.get',{'property':property or name},entity=('self','value'))

    def set(self,name,property,value,previous='entry'):
        result=self.add(name,'entity.set',{'property':property},entity=('self','value'),value=value)
        self.connect(previous,name);return result

    def pack(self,name,*values,kind='array'):
        result=self.add(name,'collection.pack',**{str(i):value for i,value in enumerate(values)})
        self.nodes[-1].update(arity=len(values),output_type=kind)
        return result

    def result(self):
        graph={'nodes':self.nodes,'links':self.links,'variables':self.variables}
        # A literal used once belongs in the receiving socket's editable field,
        # rather than becoming a needless extra box on the authored canvas.
        for node in list(graph['nodes']):
            if node['op'] not in ('value.number','value.boolean','value.string','value.color') or node.get('exposed'):continue
            incoming=[link for link in graph['links'] if link['to'][0]==node['id']]
            outgoing=[link for link in graph['links'] if link['from']==[node['id'],'value']]
            if incoming or len(outgoing)!=1 or 'value' not in node['inputs']:continue
            link=outgoing[0];target=next(item for item in graph['nodes'] if item['id']==link['to'][0])
            target.setdefault('inputs',{})[link['to'][1]]=node['inputs']['value']
            graph['links'].remove(link);graph['nodes'].remove(node)
        from editor.project import arrange_graph
        arrange_graph(graph);validate(graph);return graph
