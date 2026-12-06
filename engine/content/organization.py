"""Readable views for implementation graphs; execution and data remain untouched."""
import copy
import re
from engine.content.ir import unpack_literal


def organize(graph):
    if graph.get('format')!='timecat.program' or graph.get('editor',{}).get('readable_views')==2:return graph
    records={n['id']:n for n in graph['nodes']};incoming={tuple(l['to']):l['from'][0] for l in graph['links']}
    outgoing={}
    for link in graph['links']:outgoing.setdefault(tuple(link['from']),[]).append(link['to'][0])
    def source(node,port):return records.get(incoming.get((node['id'],port)))
    def state_value(condition):
        if not condition:return None
        if condition['op']=='logic.and':
            for i in range(condition.get('operand_count',0)):
                value=state_value(source(condition,'operand:'+str(i)))
                if value:return value
        if condition['op']=='logic.compare' and condition.get('comparisons')==['equal']:
            a,b=source(condition,'a'),source(condition,'operand:0')
            if a and b and a['op']=='property.read' and a['inputs'].get('property')=='state' and b['op']=='value.literal':
                value=unpack_literal(b['inputs']['value'])
                if isinstance(value,str):return value
        return None
    # Collect all phase bodies first, before assigning view scopes.
    phases=[]
    for node in list(records.values()):
        if node['op']!='control.if' or node.get('body_scope'):continue
        state=state_value(source(node,'condition'))
        if not state:continue
        scope=node.get('scope','');members=set();queue=list(outgoing.get((node['id'],'then'),[]))
        while queue:
            key=queue.pop()
            if key in members or records[key].get('scope','')!=scope:continue
            members.add(key)
            for port,kind in records[key]['interface']['outputs'].items():
                if kind=='execution':queue.extend(outgoing.get((key,port),[]))
        queue=list(members)
        while queue:
            key=queue.pop()
            for port,kind in records[key]['interface']['inputs'].items():
                if kind=='execution':continue
                parent=incoming.get((key,port))
                if parent and parent not in members and records[parent].get('scope','')==scope:members.add(parent);queue.append(parent)
        phases.append((node,state,scope,members))
    views=graph.setdefault('views',{})
    for node,state,scope,members in phases:
        label=state.replace('_',' ').capitalize();view=scope+' / '+label
        if view in graph['groups']:view+=' '+node['id'][-6:]
        node['body_scope']=view;node['name']='Phase: '+label
        graph['groups'][view]=node['id'];views[node['id']]={'parent':scope,'label':label,'kind':'phase'}
        for key in members:records[key]['scope']=view
    for node in records.values():
        op=node['op']
        if op=='value.literal':
            value=unpack_literal(node['inputs']['value'])
            if isinstance(value,(int,float,bool)):node['name']=str(value)
            elif isinstance(value,str):node['name']=value[:45] if value else 'Empty text'
            elif isinstance(value,(tuple,list)):
                if len(value) in (3,4) and all(isinstance(v,(int,float)) for v in value):node['name']='Color / '+', '.join(str(v) for v in value)
                else:node['name']='Values ('+str(len(value))+')'
        elif op=='variable.read':node['name']='Self' if node['inputs']['name']=='self' else node['inputs']['name'].replace('_',' ')
        elif op=='property.read':node['name']='Get '+node['inputs']['property'].replace('_',' ')
        elif op in ('variable.assign','variable.modify'):
            target=source(node,'target:0' if op=='variable.assign' else 'target')
            name=(target.get('inputs',{}).get('property') or target.get('inputs',{}).get('name')) if target else None
            if name:node['name']=('Set ' if op=='variable.assign' else 'Change ')+name.replace('_',' ')
        elif op=='function.invoke':
            function=source(node,'function');method=function.get('inputs',{}).get('property') if function else None
            if method:
                node['name']='Call '+method.replace('_',' ')
            if method in ('rectangle','line','circle','ellipse','polygon','path'):
                node['name']='Draw '+method;node['category']='Drawing'
                labels={'rectangle':['X','Y','Width','Height','Color','Opacity'],'line':['X','Y','End X','End Y','Color','Opacity'],'circle':['X','Y','Radius','Color','Opacity'],'ellipse':['X','Y','Radius X','Radius Y','Color','Opacity'],'polygon':['Points','Color','Opacity'],'path':['Path','Color','Opacity']}[method]
                node['socket_labels']={'argument:'+str(i):label for i,label in enumerate(labels)}
        elif op in ('function.define','entity.define'):
            node['name']=re.sub(r'(?<=[a-z])(?=[A-Z])',' ',node['inputs']['name']).replace('_',' ')
        elif op.startswith('math.'):node['name']=op.split('.')[1].replace('_',' ').capitalize()
    graph.setdefault('editor',{})['readable_views']=2
    return graph


def view_nodes(graph,root=None):
    records={n['id']:n for n in graph['nodes']};parent=records.get(root);scope=parent.get('body_scope','') if parent else ''
    visible={n['id'] for n in records.values() if n.get('scope','')==scope}
    if parent:visible.add(parent['id'])
    # Boundary values stay visible as references when shared across phase views.
    for link in graph['links']:
        if link['to'][0] in visible and link['to'][1]!='exec':visible.add(link['from'][0])
    return [n for n in graph['nodes'] if n['id'] in visible]
