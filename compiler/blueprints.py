"""Compile authored entity construction data and typed behavior graphs."""
import ast
import keyword

from content.graph import compile_function


def entity_tree(data):
    definition=data['blueprint'];name=data['id'];constructor_base=definition['base'];base=data.get('base_definition',constructor_base)
    parameters=[dict(p) for p in definition['parameters']];names={p['name'] for p in parameters}
    for parameter in parameters:
        entry=data.get('properties',{}).get(parameter['name'])
        if entry is not None and 'default' in parameter:parameter['default']=entry.get('default') if isinstance(entry,dict) else entry
    for value in (name,base,constructor_base,*names):
        if not value.isidentifier() or keyword.iskeyword(value):raise ValueError('Invalid blueprint identifier')
    def expression(value):
        if isinstance(value,dict) and set(value)=={'parameter'}:
            if value['parameter'] not in names:raise ValueError('Unknown constructor parameter')
            return value['parameter']
        if isinstance(value,dict) and set(value)=={'tuple'}:
            return 'tuple('+expression(value['tuple'])+')'
        return repr(value)
    signature=', '.join(p['name']+('='+repr(p['default']) if 'default' in p else '') for p in parameters)
    lines=['from entities import '+', '.join(dict.fromkeys((base,constructor_base))),'class '+name+'('+base+'):',
        '    __timecat_graph_entity__=True',
        '    _properties={}',
        '    def __init__(self,'+signature+'):',
        '        '+constructor_base+'.__init__(self,'+', '.join(expression(v) for v in definition['base_arguments'])+')']
    for field,value in definition['initial_state'].items():
        if not field.isidentifier() or field.startswith('_'):raise ValueError('Invalid state property')
        lines.append('        self.'+field+'='+expression(value))
    if 'initialize' in data['graphs']:lines.append('        self.initialize(world.game)')
    for field,value in definition.get('flags',{}).items():
        if not field.isidentifier() or field.startswith('_') or keyword.iskeyword(field):raise ValueError('Invalid class property')
        lines.append('    '+field+'='+repr(value))
    lines.extend(['    def timecat_event(self,event,game,dt=0,payload=None,canvas=None):',
        '        from content.graph import dispatch_entity',
        '        return dispatch_entity(self,event,game,dt,payload,canvas)'])
    callbacks=[]
    for method,graph in data['graphs'].items():
        if not method.isidentifier() or method.startswith('_'):raise ValueError('Invalid blueprint method')
        callback='_nodes_'+name+'_'+method
        callbacks.append(compile_function(graph,callback,event='function' if graph.get('parameters') else method))
        lines.append('    _graph_'+method+'=staticmethod('+callback+')')
        if graph.get('parameters'):
            parameters=graph['parameters']
            if any(not p.isidentifier() or p.startswith('_') for p in parameters):raise ValueError('Invalid method parameter')
            payload='{'+', '.join(repr(p)+': '+p for p in parameters)+'}'
            lines.extend(['    def '+method+'(self,'+', '.join(parameters)+'):', '        return '+callback+'(self.world.scene,self.world.game,0,owner=self,payload='+payload+')'])
            continue
        arguments='self,game,canvas' if method=='draw' else 'self,game,dt' if method=='update' else 'self,game'
        dt='dt' if method=='update' else '0'
        extra=',canvas=canvas' if method=='draw' else ''
        lines.extend(['    def '+method+'('+arguments+'):','        return '+callback+'(self.world.scene,game,'+dt+',owner=self'+extra+')'])
    return callbacks+ast.parse('\n'.join(lines)).body
