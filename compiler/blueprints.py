"""Compile authored entity construction data and typed behavior graphs."""
import ast
import keyword

from content.graph import compile_function


def artwork_fields(data,root=None):
    artwork=data.get('artwork',{});resources=dict(artwork.get('resources',{}))
    if artwork.get('resource'):
        from pathlib import Path
        from content.files import ROOT,read
        directory=Path(root or ROOT).resolve();relative=artwork['resource'];path=(directory/relative).resolve()
        if not path.is_relative_to(directory):raise ValueError('Artwork must stay inside the project')
        resources[relative]=read(path)
    fields={}
    if artwork.get('metadata'):fields['_asset_entry']=artwork['metadata']
    if resources:fields['_artwork_resources']=resources
    return fields


def entity_tree(data,root=None):
    definition=data['blueprint'];name=data['id'];constructor_base=definition['base'];base=data.get('base_definition',constructor_base)
    parameters=[dict(p) for p in definition.get('parameters',[])];names={p['name'] for p in parameters}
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
        if isinstance(value,list):return '['+', '.join(expression(v) for v in value)+']'
        if isinstance(value,dict):return '{'+', '.join(repr(k)+': '+expression(v) for k,v in value.items())+'}'
        return repr(value)
    signature=', '.join(p['name']+('='+repr(p['default']) if 'default' in p else '') for p in parameters)
    imports=list(dict.fromkeys(v for v in (base,constructor_base) if v!='object'))
    lines=(['from entities import '+', '.join(imports)] if imports else [])+['class '+name+'('+base+'):',
        '    __timecat_graph_entity__='+repr(any(g.get('nodes') for g in data['graphs'].values())),
        '    _properties={}',
        ]
    if not definition.get('inherit_constructor'):
        lines.extend(['    def __init__(self,'+signature+'):', '        '+constructor_base+'.__init__(self,'+', '.join(expression(v) for v in definition['base_arguments'])+')'])
    for field,value in definition.get('initial_state',{}).items():
        if not field.isidentifier() or field.startswith('_'):raise ValueError('Invalid state property')
        lines.append('        self.'+field+'='+expression(value))
    if 'initialize' in data['graphs']:lines.extend(["        self.initialize(getattr(getattr(self,'world',None),'game',None))",'        self._node_initialized=True'])
    for field,value in definition.get('flags',{}).items():
        if not field.isidentifier() or field.startswith('_') or keyword.iskeyword(field):raise ValueError('Invalid class property')
        lines.append('    '+field+'='+repr(value))
    for field,value in artwork_fields(data,root).items():lines.append('    '+field+'='+repr(value))
    if any(g.get('nodes') for g in data['graphs'].values()):lines.extend(['    def timecat_event(self,event,game,dt=0,payload=None,canvas=None):',
        '        from content.graph import dispatch_entity',
        '        return dispatch_entity(self,event,game,dt,payload,canvas)'])
    callbacks=[]
    for method,graph in data['graphs'].items():
        if not method.isidentifier() or method.startswith('_'):raise ValueError('Invalid blueprint method')
        if not graph.get('nodes'):
            arguments='self,game,canvas' if method=='draw' else 'self,game,dt' if method=='update' else 'self,game'
            lines.extend(['    def '+method+'('+arguments+'):','        return None'])
            continue
        callback='_nodes_'+name+'_'+method
        interface=definition.get('method_interfaces',{}).get(method,{})
        is_method='parameters' in interface or bool(graph.get('parameters'))
        callbacks.append(compile_function(graph,callback,event='function' if is_method else method))
        lines.append('    _graph_'+method+'=staticmethod('+callback+')')
        if is_method:
            parameters=interface.get('parameters',graph.get('parameters'))
            if any(not p.isidentifier() or p.startswith('_') for p in parameters):raise ValueError('Invalid method parameter')
            payload='{'+', '.join(repr(p)+': '+p for p in parameters)+'}'
            if interface.get('property'):lines.append('    @property')
            lines.extend(['    def '+method+'(self'+(','+', '.join(parameters) if parameters else '')+'):', '        return '+callback+'(self.world.scene,self.world.game,0,owner=self,payload='+payload+')'])
            continue
        arguments='self,game,canvas' if method=='draw' else 'self,game,dt' if method=='update' else 'self,game'
        dt='dt' if method=='update' else '0'
        extra=',canvas=canvas' if method=='draw' else ''
        lines.extend(['    def '+method+'('+arguments+'):','        return '+callback+"(getattr(getattr(self,'world',None),'scene',getattr(game,'dungeon',None)),game,"+dt+',owner=self'+extra+')'])
    return callbacks+ast.parse('\n'.join(lines)).body
