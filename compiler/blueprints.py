"""Compile authored entity construction data and typed behavior graphs."""
import ast
import keyword

from engine.content.graph import compile_function


def artwork_fields(data,root=None):
    artwork=data.get('artwork',{});resources=dict(artwork.get('resources',{}))
    if artwork.get('resource'):
        from pathlib import Path
        from engine.content.files import ROOT,read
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
    signature=', '.join(('**' if p.get('kind')=='keyword_variadic' else '*' if p.get('kind')=='positional_variadic' else '')+p['name']+('='+repr(p['default']) if 'default' in p else '') for p in parameters)
    imports=[] if definition.get('base_scope')=='module' else list(dict.fromkeys(v for v in (base,constructor_base) if v!='object'))
    lines=(['from engine.entities import '+', '.join(imports)] if imports else [])+['class '+name+'('+base+'):',
        '    __timecat_graph_entity__='+repr(any(g.get('nodes') for g in data['graphs'].values())),
        '    _properties={}',
        '    _graph_defaults='+repr({method:interface.get('defaults',{}) for method,interface in definition.get('method_interfaces',{}).items()}),
        '    _graph_pure_methods='+repr(tuple(method for method,graph in data['graphs'].items() if graph.get('pure'))),
        ]
    if any(interface.get('static') for interface in definition.get('method_interfaces',{}).values()):
        lines.insert(0,'from types import SimpleNamespace')
        lines.append('    _graph_static_scope=SimpleNamespace()')
    if not definition.get('inherit_constructor'):
        arguments=[expression(v) for v in definition['base_arguments']]
        if definition.get('base_keywords') is not None:arguments.append('**'+expression(definition['base_keywords']))
        lines.extend(['    def __init__(self,'+signature+'):', '        '+constructor_base+'.__init__(self,'+', '.join(arguments)+')'])
    for field,value in definition.get('initial_state',{}).items():
        if not field.isidentifier() or field.startswith('_'):raise ValueError('Invalid state property')
        lines.append('        self.'+field+'='+expression(value))
    if 'initialize' in data['graphs']:
        interface=definition.get('method_interfaces',{}).get('initialize',{})
        arguments=', '.join(expression({'parameter':p}) for p in interface.get('parameters',[])) if 'parameters' in interface else "getattr(getattr(self,'world',None),'game',getattr(self,'game',None))"
        lines.extend(['        '+name+'.initialize(self'+(','+arguments if arguments else '')+')','        self._node_initialized=True'])
    for field,value in definition.get('flags',{}).items():
        if not field.isidentifier() or field.startswith('_') or keyword.iskeyword(field):raise ValueError('Invalid class property')
        lines.append('    '+field+'='+repr(value))
    for field,value in artwork_fields(data,root).items():lines.append('    '+field+'='+repr(value))
    if any(g.get('nodes') for g in data['graphs'].values()):lines.extend(['    def timecat_event(self,event,game,dt=0,payload=None,canvas=None):',
        '        from engine.content.graph import dispatch_entity',
        '        return dispatch_entity(self,event,game,dt,payload,canvas)'])
    callbacks=[];timeline_initializers={}
    for method,graph in data['graphs'].items():
        if not method.isidentifier() or method.startswith('_'):raise ValueError('Invalid blueprint method')
        if not graph.get('nodes'):
            arguments='self,game,canvas' if method=='draw' else 'self,game,dt' if method=='update' else 'self,game'
            lines.extend(['    def '+method+'('+arguments+'):','        return None'])
            continue
        callback='_nodes_'+name+'_'+method
        interface=definition.get('method_interfaces',{}).get(method,{})
        is_method='parameters' in interface or bool(graph.get('parameters'))
        callbacks.append(compile_function(graph,callback,event=interface.get('event','function') if is_method else method))
        timelines=[node['id'] for node in graph.get('nodes',[]) if node['op']=='timeline']
        if timelines:
            initializer='_register_'+name+'_'+method
            registry=dict(graph)
            excluded={node['id'] for node in graph['nodes'] if node['op']=='function.output'}
            instances={node['id'] for node in graph['nodes'] if node['op']=='entity.instance'}
            registry['nodes']=[node for node in graph['nodes'] if node['id'] not in excluded]
            registry['links']=[link for link in graph.get('links',[]) if link['from'][0] not in excluded and link['to'][0] not in excluded|instances]
            callbacks.append(compile_function(registry,initializer,event='register'))
            timeline_initializers.update({identifier:initializer for identifier in timelines})
        lines.append('    _graph_'+method+'=staticmethod('+callback+')')
        if is_method:
            parameters=interface.get('parameters',graph.get('parameters'))
            if any(not p.isidentifier() or p.startswith('_') for p in parameters):raise ValueError('Invalid method parameter')
            payload='{'+', '.join(repr(p)+': '+p for p in parameters)+'}'
            if interface.get('property'):lines.append('    @property')
            if interface.get('property_setter'):lines.append('    @'+interface['property_setter']+'.setter')
            if interface.get('static'):lines.append('    @staticmethod')
            game='game' if 'game' in parameters else "getattr(getattr(self,'world',None),'game',getattr(self,'game',None))"
            declared=', '.join(p+('='+repr(interface['defaults'][p]) if p in interface.get('defaults',{}) else '') for p in parameters)
            exposed=interface.get('property_setter',method)
            extra=',canvas=canvas' if 'canvas' in parameters else ''
            if interface.get('static'):game='game' if 'game' in parameters else 'None'
            signature=declared if interface.get('static') else 'self'+(','+declared if parameters else '')
            scene="None" if interface.get('static') else "getattr(getattr(self,'world',None),'scene',getattr(self,'scene',getattr(_game,'dungeon',None)))"
            owner=name+'._graph_static_scope' if interface.get('static') else 'self'
            delta=interface.get('dt_parameter')
            if delta is not None and delta not in parameters:raise ValueError('Unknown delta-time parameter')
            elapsed=delta or '0'
            lines.extend(['    def '+exposed+'('+signature+'):',
                '        _game='+game,
                '        return '+callback+'('+scene+',_game,'+elapsed+',owner='+owner+',payload='+payload+extra+')'])
            continue
        arguments='self,game,canvas' if method=='draw' else 'self,game,dt' if method=='update' else 'self,game'
        dt='dt' if method=='update' else '0'
        extra=',canvas=canvas' if method=='draw' else ''
        lines.extend(['    def '+method+'('+arguments+'):','        return '+callback+"(getattr(getattr(self,'world',None),'scene',getattr(self,'scene',getattr(game,'dungeon',None))),game,"+dt+',owner=self'+extra+')'])
    if timeline_initializers:
        lines.append('    _graph_timeline_initializers={**getattr('+base+',"_graph_timeline_initializers",{}),'+', '.join(repr(key)+': '+value for key,value in timeline_initializers.items())+'}')
    return callbacks+ast.parse('\n'.join(lines)).body
