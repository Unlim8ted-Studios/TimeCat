"""Structured visual programs for complete routines, classes and reusable groups.

Statements have execution connections; expressions have typed value connections.
Function/class bodies are navigable scopes. Static artwork remains literal data.
Only this compiler uses Python AST objects; none are persisted in the documents.
Community projects cannot load this trusted implementation format.
"""
import ast
import copy
import re

from engine.content.ir import pack_literal,unpack_literal,socket_type
from engine.content.ids import new_id

BINARY={ast.Add:'add',ast.Sub:'subtract',ast.Mult:'multiply',ast.Div:'divide',ast.FloorDiv:'floor_divide',ast.Mod:'modulo',ast.Pow:'power',ast.BitOr:'bit_or'}
COMPARE={ast.Eq:'equal',ast.NotEq:'not_equal',ast.Lt:'less',ast.LtE:'less_equal',ast.Gt:'greater',ast.GtE:'greater_equal',ast.Is:'is',ast.IsNot:'is_not',ast.In:'contains_item',ast.NotIn:'excludes_item'}
UNARY={ast.USub:'negate',ast.UAdd:'positive',ast.Not:'not',ast.Invert:'invert'}
CAPABILITIES={'engine.render.lamp_art','engine.render.spider_art','engine.mechanisms.spider_choreography','engine.mechanisms.elevator','engine.mechanisms.boss_triggers','engine.entities','engine.scenes','engine','engine.collisions','engine.effects','engine.helpers','engine.mechanics','engine.particles','engine.rig','engine.scene_audio','engine.softlock','math','random','copy','types','entities','engine.render','engine.render.vector','helpers','vector','effects','rig','particles','collisions',
    'scene_audio','mechanics','editor.entity_catalog','editor.level_data','levels','story_chase','story_distrust',
    'story_finale','story_art','timelapse','vents','rat_poses'}
RESTRICTED_SYMBOLS={'exec','eval','compile','__import__','open','globals','locals','vars','input','breakpoint'}


def encode(tree):
    nodes=[];links=[];groups={};scope=''
    def add(op,inputs=None,kind='any',name=None,**metadata):
        identifier=new_id('program');record={'id':identifier,'op':op,'inputs':inputs or {},'scope':scope,
            'interface':{'inputs':{},'outputs':{'value':kind}},'category':{'math':'Mathematics','logic':'Logic','control':'Control flow','function':'Functions','entity':'Entities','variable':'Variables','property':'Properties','collection':'Collections','text':'Text','value':'Values','capability':'Engine capabilities'}.get(op.split('.')[0],'Programming'),'editor':{},**metadata}
        if name:record['name']=name
        for key,value in record['inputs'].items():record['interface']['inputs'][key]='boolean' if isinstance(value,bool) else 'number' if isinstance(value,(int,float)) else 'string' if isinstance(value,str) else 'any'
        nodes.append(record);return record
    def wire(source,target,socket,kind='any',output='value'):
        if kind=='boolean' and source['interface']['outputs'][output] not in ('boolean','any'):
            conversion=add('logic.truthy',kind='boolean',name='Is truthy');wire(source,conversion,'value');source=conversion
        target['interface']['inputs'][socket]=kind;links.append({'from':[source['id'],output],'to':[target['id'],socket]})
    def input_expr(record,socket,value,kind='any'):
        if value is not None:wire(expr(value),record,socket,kind)
    def expression_list(record,prefix,values):
        record[prefix+'_count']=len(values)
        for i,value in enumerate(values):input_expr(record,prefix+':'+str(i),value)
    def target(value):return expr(value,target=True)
    def expr(value,target=False):
        if not target and isinstance(value,(ast.Constant,ast.Tuple,ast.List,ast.Dict,ast.Set)):
            try:literal=ast.literal_eval(value)
            except (ValueError,TypeError):pass
            else:return add('value.literal',{'value':pack_literal(literal)},socket_type(value),name='Static artwork' if isinstance(literal,(list,tuple)) and len(literal)>8 else 'Value')
        if isinstance(value,ast.Name):return add('variable.reference' if target else 'variable.read',{'name':value.id},name=value.id)
        if isinstance(value,ast.Attribute):
            record=add('property.reference' if target else 'property.read',{'property':value.attr},socket_type(value),value.attr.replace('_',' '));input_expr(record,'object',value.value);return record
        if isinstance(value,ast.Subscript):
            record=add('collection.reference' if target else 'collection.index');input_expr(record,'collection',value.value);input_expr(record,'index',value.slice);return record
        if isinstance(value,ast.Slice):
            record=add('collection.slice')
            for key in ('lower','upper','step'):input_expr(record,key,getattr(value,key))
            return record
        if isinstance(value,(ast.Tuple,ast.List,ast.Set)):
            record=add('collection.'+('unpack_' if target else '')+('tuple' if isinstance(value,ast.Tuple) else 'list' if isinstance(value,ast.List) else 'set'))
            record['item_count']=len(value.elts)
            for i,item in enumerate(value.elts):wire(expr(item,target),record,'item:'+str(i))
            return record
        if isinstance(value,ast.Dict):
            record=add('collection.dictionary',pair_count=len(value.keys))
            for i,(key,item) in enumerate(zip(value.keys,value.values)):
                input_expr(record,'key:'+str(i),key);input_expr(record,'item:'+str(i),item)
            return record
        if isinstance(value,ast.Starred):
            record=add('collection.expand_reference' if target else 'collection.expand');wire(expr(value.value,target),record,'value');return record
        if isinstance(value,ast.BinOp):
            record=add('math.'+BINARY[type(value.op)],kind='number');input_expr(record,'a',value.left);input_expr(record,'b',value.right);return record
        if isinstance(value,ast.UnaryOp):
            record=add('logic.not' if isinstance(value.op,ast.Not) else 'math.'+UNARY[type(value.op)],kind='boolean' if isinstance(value.op,ast.Not) else 'number');input_expr(record,'value',value.operand);return record
        if isinstance(value,ast.BoolOp):
            record=add('logic.and' if isinstance(value.op,ast.And) else 'logic.or',kind='boolean');expression_list(record,'operand',value.values);return record
        if isinstance(value,ast.Compare):
            record=add('logic.compare',kind='boolean',comparisons=[COMPARE[type(op)] for op in value.ops]);input_expr(record,'a',value.left);expression_list(record,'operand',value.comparators);return record
        if isinstance(value,ast.IfExp):
            record=add('logic.select');input_expr(record,'condition',value.test,'boolean');input_expr(record,'true',value.body);input_expr(record,'false',value.orelse);return record
        if isinstance(value,ast.Call):
            label=value.func.attr if isinstance(value.func,ast.Attribute) else value.func.id if isinstance(value.func,ast.Name) else 'Invoke function'
            record=add('function.invoke',name=label.replace('_',' '),keyword_names=[item.arg for item in value.keywords]);input_expr(record,'function',value.func);expression_list(record,'argument',value.args)
            for i,keyword in enumerate(value.keywords):input_expr(record,'keyword:'+str(i),keyword.value)
            return record
        if isinstance(value,ast.Lambda):
            record=add('function.lambda',name='Anonymous function');signature(record,value.args);input_expr(record,'result',value.body);return record
        if isinstance(value,(ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)):
            record=add('collection.comprehension',collection_kind={ast.ListComp:'list',ast.SetComp:'set',ast.DictComp:'dictionary',ast.GeneratorExp:'generator'}[type(value)],generators=[])
            if isinstance(value,ast.DictComp):input_expr(record,'key',value.key);input_expr(record,'value',value.value)
            else:input_expr(record,'value',value.elt)
            for i,generator in enumerate(value.generators):
                wire(expr(generator.target,True),record,'target:'+str(i));input_expr(record,'source:'+str(i),generator.iter)
                record['generators'].append({'filters':len(generator.ifs),'async':bool(generator.is_async)})
                for j,condition in enumerate(generator.ifs):input_expr(record,'filter:'+str(i)+':'+str(j),condition,'boolean')
            return record
        if isinstance(value,ast.JoinedStr):
            record=add('text.format');expression_list(record,'part',value.values);return record
        if isinstance(value,ast.FormattedValue):
            record=add('text.format_value',conversion=value.conversion);input_expr(record,'value',value.value);input_expr(record,'format',value.format_spec);return record
        raise ValueError('Unsupported visual expression: '+type(value).__name__)
    def signature(record,arguments):
        record['parameters']={'positional_only':[a.arg for a in arguments.posonlyargs],'positional':[a.arg for a in arguments.args],
            'keyword_only':[a.arg for a in arguments.kwonlyargs],'variadic':arguments.vararg.arg if arguments.vararg else None,'keywords':arguments.kwarg.arg if arguments.kwarg else None}
        expression_list(record,'default',arguments.defaults)
        expression_list(record,'keyword_default',arguments.kw_defaults)
        for argument in [*arguments.posonlyargs,*arguments.args,*arguments.kwonlyargs,*([arguments.vararg] if arguments.vararg else []),*([arguments.kwarg] if arguments.kwarg else [])]:input_expr(record,'annotation:'+argument.arg,argument.annotation)
    def block(statements,parent=None,port='body',nested_scope=None):
        nonlocal scope
        previous=None;old=scope
        if nested_scope is not None:scope=nested_scope
        for statement in statements:
            record=stmt(statement);record['interface']['inputs']['exec']='execution';record['interface']['outputs']['exec']='execution'
            if previous:wire(previous,record,'exec','execution','exec')
            elif parent:
                parent['interface']['outputs'][port]='execution';wire(parent,record,'exec','execution',port)
            previous=record
        scope=old
    def stmt(value):
        if isinstance(value,(ast.FunctionDef,ast.ClassDef)):
            record=add('function.define' if isinstance(value,ast.FunctionDef) else 'entity.define',{'name':value.name},name=value.name)
            qualified=(scope+'.' if scope else '')+value.name;groups[qualified]=record['id'];record['body_scope']=qualified
            expression_list(record,'decorator',value.decorator_list)
            if isinstance(value,ast.FunctionDef):signature(record,value.args);input_expr(record,'returns',value.returns)
            else:
                expression_list(record,'base',value.bases);record['keyword_names']=[k.arg for k in value.keywords]
                for i,key in enumerate(value.keywords):input_expr(record,'keyword:'+str(i),key.value)
            block(value.body,record,nested_scope=qualified);return record
        if isinstance(value,(ast.Import,ast.ImportFrom)):
            return add('capability.import',module=value.module if isinstance(value,ast.ImportFrom) else None,relative_level=getattr(value,'level',0),bindings=[{'name':a.name,'alias':a.asname} for a in value.names])
        if isinstance(value,ast.Assign):
            record=add('variable.assign',target_count=len(value.targets));input_expr(record,'value',value.value)
            for i,item in enumerate(value.targets):wire(target(item),record,'target:'+str(i))
            return record
        if isinstance(value,ast.AugAssign):
            record=add('variable.modify',operator=BINARY[type(value.op)]);wire(target(value.target),record,'target');input_expr(record,'value',value.value);return record
        if isinstance(value,ast.Expr):
            record=add('control.evaluate');input_expr(record,'value',value.value);return record
        if isinstance(value,ast.If):
            record=add('control.if');input_expr(record,'condition',value.test,'boolean');block(value.body,record,'then');block(value.orelse,record,'else');return record
        if isinstance(value,ast.For):
            record=add('control.for_each');wire(target(value.target),record,'target');input_expr(record,'collection',value.iter);block(value.body,record);block(value.orelse,record,'completed');return record
        if isinstance(value,ast.While):
            record=add('control.while');input_expr(record,'condition',value.test,'boolean');block(value.body,record);block(value.orelse,record,'completed');return record
        if isinstance(value,ast.Return):
            record=add('function.return');input_expr(record,'value',value.value);return record
        if isinstance(value,ast.Raise):
            record=add('control.raise');input_expr(record,'error',value.exc);input_expr(record,'cause',value.cause);return record
        if isinstance(value,(ast.Break,ast.Continue,ast.Pass)):return add({ast.Break:'control.break',ast.Continue:'control.continue',ast.Pass:'control.pass'}[type(value)])
        raise ValueError('Unsupported visual statement: '+type(value).__name__)
    entry=add('control.entry',kind='execution');entry['interface']['outputs']={'body':'execution'}
    block(tree.body if isinstance(tree,ast.Module) else [tree],entry)
    # Readable scopes: execution spine, with data providers arranged beside it.
    per_scope={}
    for record in nodes:
        row=per_scope.get(record['scope'],0);per_scope[record['scope']]=row+1
        record['editor']={'x':0 if 'exec' in record['interface']['inputs'] else -320,'y':row*90}
    return {'format':'timecat.program','version':1,'root':entry['id'],'root_kind':'module' if isinstance(tree,ast.Module) else 'definition','nodes':nodes,'links':links,'groups':groups}


def decode(graph):
    if graph.get('format')!='timecat.program' or graph.get('version')!=1:raise ValueError('Unsupported visual program')
    records={node['id']:node for node in graph['nodes']}
    if len(records)!=len(graph['nodes']):raise ValueError('Duplicate visual program IDs')
    incoming={};outgoing={}
    for link in graph.get('links',[]):
        a,b=link['from'],link['to']
        if a[0] not in records or b[0] not in records:raise ValueError('Dangling program connection')
        if a[1] not in records[a[0]]['interface']['outputs'] or b[1] not in records[b[0]]['interface']['inputs']:raise ValueError('Invalid program socket')
        at=records[a[0]]['interface']['outputs'][a[1]];bt=records[b[0]]['interface']['inputs'][b[1]]
        if at!=bt and ('execution' in (at,bt) or 'any' not in (at,bt)):raise ValueError('Incompatible program socket types')
        if b[1]!='exec':
            if tuple(b) in incoming:raise ValueError('Multiple program input connections')
            incoming[tuple(b)]=a[0]
        else:
            if tuple(a) in outgoing:raise ValueError('Ambiguous execution order')
            outgoing[tuple(a)]=b[0]
    binary={v:k for k,v in BINARY.items()};compare={v:k for k,v in COMPARE.items()};unary={v:k for k,v in UNARY.items()};active=set()
    def expression(node,socket,required=True):
        key=incoming.get((node['id'],socket))
        if key is None:
            if socket in node.get('inputs',{}):return ast.parse(repr(unpack_literal(node['inputs'][socket])),mode='eval').body
            if required:raise ValueError('Missing program input: '+node['id']+'.'+socket)
            return None
        if socket=='condition' and records[key]['op']=='logic.truthy':return expression(records[key],'value')
        return expr(key)
    def expr(identifier):
        if identifier in active:raise ValueError('Circular program data dependency')
        active.add(identifier);n=records[identifier];op=n['op'];get=lambda socket,required=True:expression(n,socket,required)
        def seq(prefix):return [get(prefix+':'+str(i),False) for i in range(n.get(prefix+'_count',0))]
        try:
            if op=='value.literal':result=ast.parse(repr(unpack_literal(n['inputs']['value'])),mode='eval').body
            elif op in ('function.define','entity.define'):result=ast.Name(id=n['inputs']['name'],ctx=ast.Load())
            elif op in ('variable.read','variable.reference'):
                if n['inputs']['name'] in RESTRICTED_SYMBOLS:raise ValueError('This capability is not available in visual programs')
                result=ast.Name(id=n['inputs']['name'],ctx=ast.Store() if op.endswith('reference') else ast.Load())
            elif op in ('property.read','property.reference'):result=ast.Attribute(value=get('object'),attr=n['inputs']['property'],ctx=ast.Store() if op.endswith('reference') else ast.Load())
            elif op in ('collection.index','collection.reference'):result=ast.Subscript(value=get('collection'),slice=get('index'),ctx=ast.Store() if op.endswith('reference') else ast.Load())
            elif op=='collection.slice':result=ast.Slice(lower=get('lower',False),upper=get('upper',False),step=get('step',False))
            elif op in ('collection.tuple','collection.list','collection.set','collection.unpack_tuple','collection.unpack_list'):
                items=[get('item:'+str(i)) for i in range(n['item_count'])]
                if op=='collection.set':result=ast.Set(elts=items)
                else:result=(ast.Tuple if op.endswith('tuple') else ast.List)(elts=items,ctx=ast.Store() if 'unpack' in op else ast.Load())
            elif op=='collection.dictionary':result=ast.Dict(keys=[get('key:'+str(i),False) for i in range(n['pair_count'])],values=[get('item:'+str(i)) for i in range(n['pair_count'])])
            elif op in ('collection.expand','collection.expand_reference'):result=ast.Starred(value=get('value'),ctx=ast.Store() if op.endswith('reference') else ast.Load())
            elif op.startswith('math.') and op[5:] in binary:result=ast.BinOp(left=get('a'),op=binary[op[5:]](),right=get('b'))
            elif op.startswith('math.') and op[5:] in unary:result=ast.UnaryOp(op=unary[op[5:]](),operand=get('value'))
            elif op=='logic.not':result=ast.UnaryOp(op=ast.Not(),operand=get('value'))
            elif op=='logic.truthy':result=ast.Call(func=ast.Name(id='bool',ctx=ast.Load()),args=[get('value')],keywords=[])
            elif op in ('logic.and','logic.or'):result=ast.BoolOp(op=ast.And() if op=='logic.and' else ast.Or(),values=seq('operand'))
            elif op=='logic.compare':result=ast.Compare(left=get('a'),ops=[compare[name]() for name in n['comparisons']],comparators=seq('operand'))
            elif op=='logic.select':result=ast.IfExp(test=get('condition'),body=get('true'),orelse=get('false'))
            elif op=='function.invoke':result=ast.Call(func=get('function'),args=seq('argument'),keywords=[ast.keyword(arg=name,value=get('keyword:'+str(i))) for i,name in enumerate(n['keyword_names'])])
            elif op=='function.lambda':result=ast.Lambda(args=signature(n),body=get('result'))
            elif op=='collection.comprehension':
                generators=[ast.comprehension(target=get('target:'+str(i)),iter=get('source:'+str(i)),ifs=[get('filter:'+str(i)+':'+str(j)) for j in range(item['filters'])],is_async=int(item['async'])) for i,item in enumerate(n['generators'])]
                kind=n['collection_kind']
                result=ast.DictComp(key=get('key'),value=get('value'),generators=generators) if kind=='dictionary' else {'list':ast.ListComp,'set':ast.SetComp,'generator':ast.GeneratorExp}[kind](elt=get('value'),generators=generators)
            elif op=='text.format':result=ast.JoinedStr(values=seq('part'))
            elif op=='text.format_value':result=ast.FormattedValue(value=get('value'),conversion=n['conversion'],format_spec=get('format',False))
            else:raise ValueError('Unknown visual value operation: '+op)
        finally:active.remove(identifier)
        return result
    def signature(node):
        p=node['parameters']
        def argument(name):return ast.arg(arg=name,annotation=expression(node,'annotation:'+name,False),type_comment=None)
        return ast.arguments(posonlyargs=[argument(n) for n in p['positional_only']],args=[argument(n) for n in p['positional']],vararg=argument(p['variadic']) if p['variadic'] else None,
            kwonlyargs=[argument(n) for n in p['keyword_only']],kw_defaults=[expression(node,'keyword_default:'+str(i),False) for i in range(node['keyword_default_count'])],
            kwarg=argument(p['keywords']) if p['keywords'] else None,defaults=[expression(node,'default:'+str(i)) for i in range(node['default_count'])])
    def body(parent,port='body',chain=()):
        result=[];key=outgoing.get((parent['id'],port));seen=set(chain)
        while key is not None:
            if key in seen:raise ValueError('Cyclic program execution')
            seen.add(key);n=records[key];op=n['op'];get=lambda socket,required=True:expression(n,socket,required)
            if op=='function.define':
                value=ast.FunctionDef(name=n['inputs']['name'],args=signature(n),body=body(n,chain=seen) or [ast.Pass()],decorator_list=[get('decorator:'+str(i)) for i in range(n['decorator_count'])],returns=get('returns',False),type_comment=None)
            elif op=='entity.define':value=ast.ClassDef(name=n['inputs']['name'],bases=[get('base:'+str(i)) for i in range(n['base_count'])],keywords=[ast.keyword(arg=name,value=get('keyword:'+str(i))) for i,name in enumerate(n['keyword_names'])],body=body(n,chain=seen) or [ast.Pass()],decorator_list=[get('decorator:'+str(i)) for i in range(n['decorator_count'])])
            elif op=='capability.import':
                modules=[n['module']] if n['module'] is not None else [item['name'] for item in n['bindings']]
                if n.get('relative_level') or any(module not in CAPABILITIES and not re.fullmatch(r'levels\.level\d+',module) for module in modules):raise ValueError('Unregistered engine capability import')
                if any(item['name'].startswith('__') for item in n['bindings']):raise ValueError('Private engine capabilities are not exposed')
                names=[ast.alias(name=item['name'],asname=item['alias']) for item in n['bindings']]
                value=ast.Import(names=names) if n['module'] is None else ast.ImportFrom(module=n['module'],names=names,level=n['relative_level'])
            elif op=='variable.assign':value=ast.Assign(targets=[get('target:'+str(i)) for i in range(n['target_count'])],value=get('value'),type_comment=None)
            elif op=='variable.modify':value=ast.AugAssign(target=get('target'),op=binary[n['operator']](),value=get('value'))
            elif op=='control.evaluate':value=ast.Expr(value=get('value'))
            elif op=='control.if':value=ast.If(test=get('condition'),body=body(n,'then',seen) or [ast.Pass()],orelse=body(n,'else',seen))
            elif op=='control.for_each':value=ast.For(target=get('target'),iter=get('collection'),body=body(n,chain=seen) or [ast.Pass()],orelse=body(n,'completed',seen),type_comment=None)
            elif op=='control.while':value=ast.While(test=get('condition'),body=body(n,chain=seen) or [ast.Pass()],orelse=body(n,'completed',seen))
            elif op=='function.return':value=ast.Return(value=get('value',False))
            elif op=='control.raise':value=ast.Raise(exc=get('error',False),cause=get('cause',False))
            elif op in ('control.break','control.continue','control.pass'):value={'control.break':ast.Break,'control.continue':ast.Continue,'control.pass':ast.Pass}[op]()
            else:raise ValueError('Unknown visual execution operation: '+op)
            result.append(value);key=outgoing.get((n['id'],'exec'))
        return result
    statements=body(records[graph['root']])
    result=ast.Module(body=statements,type_ignores=[]) if graph.get('root_kind')=='module' else statements[0]
    return ast.fix_missing_locations(result)


def ports(node,output=False):return node.get('interface',{}).get('outputs' if output else 'inputs',{})


def templates():
    snippets={'Number':'0','Text':"'text'",'Variable':'value','Property':'self.x','Set variable':'value = 0',
        'Set property':'self.x = 0','Arithmetic':'0 + 1','Compare':'0 > 1','Select':'1 if True else 0',
        'If / Else':'if True:\n    pass\nelse:\n    pass','For Each':'for item in []:\n    pass',
        'While':'while False:\n    pass','Function':'def custom_function(value):\n    return value',
        'Return':'return None','Call':'callback()','Rectangle':'canvas.rectangle(0,0,5,5,(255,255,255))',
        'Polygon':'canvas.polygon([(0,0),(5,0),(5,5)],(255,255,255))','Circle':'canvas.circle(0,0,5,(255,255,255))'}
    return {name:encode(ast.parse(source)) for name,source in snippets.items()}


def insert_template(graph,template,scope='',position=(0,0)):
    from engine.content.ids import new_id
    source=copy.deepcopy(template);mapping={n['id']:new_id() for n in source['nodes']};root=source['root']
    first=next((l['to'][0] for l in source['links'] if l['from']==[root,'body']),None)
    for node in source['nodes']:
        if node['id']==root:continue
        node['id']=mapping[node['id']];node['scope']=scope+('.'+node['scope'] if node['scope'] else '') if scope else node['scope']
        if 'body_scope' in node and scope:node['body_scope']=scope+'.'+node['body_scope']
        node['editor']['x']+=position[0];node['editor']['y']+=position[1]
        graph['nodes'].append(node)
    for link in source['links']:
        if link['from'][0]==root:continue
        graph['links'].append({'from':[mapping[link['from'][0]],link['from'][1]],'to':[mapping[link['to'][0]],link['to'][1]]})
    for name,identifier in source['groups'].items():graph.setdefault('groups',{})[(scope+'.' if scope else '')+name]=mapping[identifier]
    return next(n for n in graph['nodes'] if n['id']==mapping[first])


def append_statement(graph,identifier,root=None):
    records={n['id']:n for n in graph['nodes']};node=records[identifier];parent=records[root or graph['root']]
    if any(l['to']==[identifier,'exec'] for l in graph['links']):raise ValueError('This statement is already connected')
    if 'exec' not in ports(node):
        node={'id':new_id(),'op':'control.evaluate','scope':parent.get('body_scope',''),'inputs':{},'editor':dict(node.get('editor',{})),
              'interface':{'inputs':{'exec':'execution','value':'any'},'outputs':{'exec':'execution'}}}
        graph['nodes'].append(node);graph['links'].append({'from':[identifier,'value'],'to':[node['id'],'value']})
    source=[parent['id'],'body'];seen=set()
    while True:
        link=next((l for l in graph['links'] if l['from']==source),None)
        if link is None:break
        if link['to'][0] in seen:raise ValueError('Execution cycle')
        seen.add(link['to'][0]);source=[link['to'][0],'exec']
    parent['interface']['outputs']['body']='execution'
    graph['links'].append({'from':source,'to':[node['id'],'exec']})
    return node
