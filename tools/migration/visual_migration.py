"""Strict incremental syntax-to-semantic conversion and private migration backups.

Unsupported code raises ConversionError, leaving the authoritative file untouched.
No Python source or legacy callback is embedded in the generated visual graph.
"""
import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil

from engine.content.files import ROOT,read,user_root,read_with_revision,write
from engine.content.graph import ENTITY_PORTS,validate
from engine.content.ids import new_id
from engine.content.ir import decode


class ConversionError(ValueError):pass


class Converter:
    def __init__(self,property_types=None):
        self.graph={'nodes':[],'links':[],'variables':{}}
        self.locals={};self.property_types={**ENTITY_PORTS,**(property_types or {})}
        self.self_ref=None

    def add(self,op,inputs=None,kind=None,label=None):
        node={'id':new_id(),'op':op,'inputs':inputs or {},'editor':{}}
        if kind:node['output_type']=kind
        if label:node['name']=label
        self.graph['nodes'].append(node)
        return node['id'],'value'

    def connect(self,reference,target,socket):
        self.graph['links'].append({'from':list(reference),'to':[target,socket]})

    def expression(self,tree,hint=None):
        try:value=ast.literal_eval(tree)
        except (ValueError,TypeError):pass
        else:
            if value is None:raise ConversionError('Null values need an explicit nullable socket')
            kind=hint or ('boolean' if isinstance(value,bool) else 'number' if isinstance(value,(int,float)) else 'string' if isinstance(value,str) else 'geometry')
            if kind=='array':return self.add('array.make',{'items':list(value)},'array')
            if kind=='vector':
                if not isinstance(value,(tuple,list)) or len(value)!=2:raise ConversionError('Invalid vector literal')
                return self.add('value.vector',dict(zip(('x','y'),value)),'vector')
            if kind not in ('boolean','number','string','color','geometry'):raise ConversionError('Unsupported literal '+kind)
            return self.add('value.'+kind,{'value':value},kind)
        if isinstance(tree,ast.Name):
            if tree.id in self.locals:return self.locals[tree.id]
            if tree.id=='self':
                if self.self_ref is None:self.self_ref=self.add('entity.self',kind='entity')
                return self.self_ref
            raise ConversionError('Unbound name: '+tree.id)
        if isinstance(tree,ast.Attribute) and isinstance(tree.value,ast.Name) and tree.value.id=='self':
            if tree.attr.startswith('_'):raise ConversionError('Private property needs an exposed socket: '+tree.attr)
            ref=self.add('entity.get',{'property':tree.attr},self.property_types.get(tree.attr,hint or 'number'),tree.attr.replace('_',' ').title())
            self.connect(self.expression(tree.value),ref[0],'entity');return ref
        if isinstance(tree,ast.Attribute) and tree.attr=='timeline' and isinstance(tree.value,ast.Attribute) and tree.value.attr=='world' and isinstance(tree.value.value,ast.Name) and tree.value.value.id=='self':
            return self.add('era.current',kind='string')
        if isinstance(tree,ast.IfExp):
            ref=self.add('logic.select',kind=hint)
            for socket,part in (('condition',tree.test),('true',tree.body),('false',tree.orelse)):
                self.connect(self.expression(part,'boolean' if socket=='condition' else hint),ref[0],socket)
            return ref
        if isinstance(tree,ast.BinOp):
            operators={ast.Add:'add',ast.Sub:'subtract',ast.Mult:'multiply',ast.Div:'divide',ast.Mod:'modulo',ast.Pow:'power'}
            if type(tree.op) not in operators:raise ConversionError('Unsupported binary operator')
            ref=self.add('math.'+operators[type(tree.op)],kind='number')
            self.connect(self.expression(tree.left),ref[0],'a');self.connect(self.expression(tree.right),ref[0],'b');return ref
        if isinstance(tree,ast.UnaryOp):
            if isinstance(tree.op,ast.USub):
                ref=self.add('math.multiply',{'b':-1},'number');self.connect(self.expression(tree.operand),ref[0],'a');return ref
            if isinstance(tree.op,ast.Not):
                ref=self.add('logic.not',kind='boolean');self.connect(self.expression(tree.operand,'boolean'),ref[0],'value');return ref
        if isinstance(tree,ast.Compare) and len(tree.ops)==1:
            if isinstance(tree.ops[0],(ast.In,ast.NotIn)):
                ref=self.add('logic.contains',kind='boolean');self.connect(self.expression(tree.comparators[0],'array'),ref[0],'a');self.connect(self.expression(tree.left),ref[0],'b')
                if isinstance(tree.ops[0],ast.NotIn):
                    inverse=self.add('logic.not',kind='boolean');self.connect(ref,inverse[0],'value');return inverse
                return ref
            operators={ast.Gt:'greater',ast.Lt:'less',ast.Eq:'equal',ast.GtE:'greater_equal',ast.LtE:'less_equal'}
            if type(tree.ops[0]) not in operators:raise ConversionError('Unsupported comparison')
            ref=self.add('logic.'+operators[type(tree.ops[0])],kind='boolean')
            self.connect(self.expression(tree.left),ref[0],'a');self.connect(self.expression(tree.comparators[0]),ref[0],'b');return ref
        if isinstance(tree,ast.BoolOp):
            ref=self.expression(tree.values[0],'boolean')
            for value in tree.values[1:]:
                result=self.add('logic.and' if isinstance(tree.op,ast.And) else 'logic.or',kind='boolean')
                self.connect(ref,result[0],'a');self.connect(self.expression(value,'boolean'),result[0],'b');ref=result
            return ref
        if isinstance(tree,(ast.Tuple,ast.List)) and len(tree.elts)==2 and hint=='vector':
            ref=self.add('value.vector',kind='vector')
            for socket,part in zip(('x','y'),tree.elts):self.connect(self.expression(part),ref[0],socket)
            return ref
        if isinstance(tree,(ast.Tuple,ast.List)):
            ref=self.add('collection.pack',kind=hint or 'array');self.graph['nodes'][-1]['arity']=len(tree.elts)
            for i,part in enumerate(tree.elts):self.connect(self.expression(part,'vector' if hint=='geometry' else None),ref[0],str(i))
            return ref
        raise ConversionError('Unsupported expression: '+type(tree).__name__)

    def vector(self,a,b):
        ref=self.add('value.vector',kind='vector')
        self.connect(self.expression(a),ref[0],'x');self.connect(self.expression(b),ref[0],'y');return ref

    def draw_function(self,function):
        if not isinstance(function,ast.FunctionDef):raise ConversionError('Expected a drawing function')
        self.statements(function.body,[(self.add('event.draw')[0],'exec')])
        from editor.project import arrange_graph
        arrange_graph(self.graph);validate(self.graph)
        return self.graph

    def statements(self,statements,previous):
        for statement in statements:
            if not previous:break
            if isinstance(statement,ast.Return):
                if statement.value is not None:raise ConversionError('Drawing return values are unsupported')
                target=self.add('function.return')[0]
                for ref in previous:self.connect(ref,target,'exec')
                previous=[];continue
            if isinstance(statement,ast.If):
                condition=self.expression(statement.test,'boolean');target=self.add('control.if')[0];self.connect(condition,target,'condition')
                for ref in previous:self.connect(ref,target,'exec')
                before=dict(self.locals)
                left=self.statements(statement.body,[(target,'then')]);left_locals=dict(self.locals)
                self.locals=dict(before);right=self.statements(statement.orelse,[(target,'else')]);right_locals=dict(self.locals)
                if left and right:
                    self.locals={}
                    for name in left_locals.keys()&right_locals.keys():
                        a,b=left_locals[name],right_locals[name]
                        if a==b:self.locals[name]=a
                        else:
                            result=self.add('logic.select');self.connect(condition,result[0],'condition');self.connect(a,result[0],'true');self.connect(b,result[0],'false');self.locals[name]=result
                else:self.locals=left_locals if left else right_locals
                previous=left+right;continue
            if isinstance(statement,ast.Assign) and len(statement.targets)==1 and isinstance(statement.targets[0],ast.Name):
                name=statement.targets[0].id
                self.locals[name]=self.expression(statement.value,'color' if name in ('color','colour') else None);continue
            if isinstance(statement,ast.Assign) and len(statement.targets)==1 and isinstance(statement.targets[0],(ast.Tuple,ast.List)):
                ref=self.expression(statement.value,'array')
                for i,target in enumerate(statement.targets[0].elts):
                    if not isinstance(target,ast.Name):raise ConversionError('Nested assignment target requires restructuring')
                    item=self.add('array.get',{'index':i});self.connect(ref,item[0],'array');self.locals[target.id]=item
                continue
            if isinstance(statement,ast.Pass):continue
            if not isinstance(statement,ast.Expr) or not isinstance(statement.value,ast.Call):raise ConversionError('Unsupported drawing statement: '+type(statement).__name__)
            call=statement.value
            if not isinstance(call.func,ast.Attribute) or not isinstance(call.func.value,ast.Name) or call.func.value.id!='canvas':raise ConversionError('Drawing calls must use the canvas capability')
            op=call.func.attr;args=call.args
            layouts={'rectangle':(('position','vector',2),('size','vector',2),('color','color',1),('alpha','number',1)),
                     'circle':(('position','vector',2),('radius','number',1),('color','color',1),('alpha','number',1)),
                     'line':(('start','vector',2),('end','vector',2),('color','color',1),('alpha','number',1)),
                     'polygon':(('points','geometry',1),('color','color',1),('alpha','number',1)),
                     'path':(('commands','geometry',1),('color','color',1),('alpha','number',1))}
            if op not in layouts:raise ConversionError('Unsupported drawing operation: '+op)
            target=self.add('draw.'+op)[0]
            for ref in previous:self.connect(ref,target,'exec')
            previous=[(target,'exec')];index=0
            for socket,kind,count in layouts[op]:
                if index>=len(args):
                    if socket!='alpha':raise ConversionError('Missing drawing argument: '+socket)
                    break
                if index+count>len(args):raise ConversionError('Missing vector component')
                reference=self.vector(*args[index:index+2]) if count==2 else self.expression(args[index],kind)
                self.connect(reference,target,socket);index+=count
            if index<len(args):raise ConversionError('Extra drawing arguments')
            for keyword in call.keywords:
                if keyword.arg!='alpha':raise ConversionError('Unsupported drawing keyword: '+str(keyword.arg))
                if any(l['to']==[target,'alpha'] for l in self.graph['links']):raise ConversionError('Duplicate alpha argument')
                self.connect(self.expression(keyword.value,'number'),target,'alpha')
        return previous


def audit(root=ROOT):
    result={'files':0,'legacy_files':[],'syntax_operations':Counter(),'draw_candidates':[],'blocked_draws':[]}
    for path in sorted(list((Path(root)/'content/entities').rglob('*.timecat'))+list((Path(root)/'content/levels').rglob('*.timecat'))):
        data=read(path);result['files']+=1
        if not data.get('logic'):continue
        if data['logic'].get('format')=='timecat.syntax':result['legacy_files'].append(str(path.relative_to(root)))
        tree=decode(data['logic'])
        result['syntax_operations'].update(type(n).__name__ for n in ast.walk(tree))
        for function in ast.walk(tree):
            if not isinstance(function,ast.FunctionDef) or function.name!='draw':continue
            label=str(path.relative_to(root))+':draw:'+str(function.lineno if hasattr(function,'lineno') else '')
            try:Converter().draw_function(function)
            except (ConversionError,ValueError) as error:result['blocked_draws'].append({'function':label,'reason':str(error)})
            else:result['draw_candidates'].append(label)
    return result


def backup(root=ROOT):
    files=sorted(list((Path(root)/'content/entities').rglob('*.timecat'))+list((Path(root)/'content/levels').rglob('*.timecat')))
    digest=hashlib.sha256(b''.join(str(p.relative_to(root)).encode()+p.read_bytes() for p in files)).hexdigest()
    target=user_root()/'private-migration-backups'/digest
    for path in files:
        destination=target/path.relative_to(root);destination.parent.mkdir(parents=True,exist_ok=True)
        if not destination.exists():shutil.copy2(path,destination)
        if destination.read_bytes()!=path.read_bytes():raise ValueError('Backup verification failed: '+str(path))
    return target


def migrate_draw(path):
    """Convert a whole drawing method, pruning only its syntax subtree afterward."""
    path=Path(path);data,revision=read_with_revision(path)
    if data.get('graphs',{}).get('draw'):raise ConversionError('Drawing graph already exists; merge it explicitly')
    tree=decode(data['logic'])
    if not isinstance(tree,ast.ClassDef):raise ConversionError('Expected one entity definition')
    function=next((n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='draw'),None)
    if function is None:raise ConversionError('Entity has no authored drawing method')
    graph=Converter().draw_function(function)
    # Compile the semantic replacement before touching the authoritative content.
    from engine.content.graph import compile_function
    compile(ast.fix_missing_locations(ast.Module(body=[compile_function(graph,'verify_draw','draw')],type_ignores=[])),'<converted-draw>','exec')
    backup(path.parent.parent)
    syntax=data['logic'];records={n['id']:n for n in syntax['nodes']};root=records[syntax['root']]
    methods={n['id'] for n in syntax['nodes'] if n['op']=='syntax.FunctionDef' and n.get('fields',{}).get('name')=='draw'}
    root['fields']['body']=[ref for ref in root['fields']['body'] if ref.get('node') not in methods]
    reached=set()
    def visit(value):
        if isinstance(value,dict):
            if set(value)=={'node'}:
                key=value['node']
                if key not in reached:reached.add(key);visit(records[key].get('fields',{}))
            else:
                for item in value.values():visit(item)
        elif isinstance(value,list):
            for item in value:visit(item)
    visit({'node':syntax['root']});syntax['nodes']=[n for n in syntax['nodes'] if n['id'] in reached]
    data.setdefault('graphs',{})['draw']=graph
    data.setdefault('graph_overrides',[]).append('draw')
    data.setdefault('migration',{})['draw']={'source_sha256':hashlib.sha256(ast.unparse(function).encode()).hexdigest(),'representation':'semantic_graph'}
    write(path,data,revision)
    return len(graph['nodes'])


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--backup',action='store_true');parser.add_argument('--output',type=Path)
    parser.add_argument('--convert-draw',type=Path,action='append',default=[],help='Convert a complete supported draw method after a verified private backup')
    parser.add_argument('--convert-all',action='store_true',help='Convert every legacy implementation to connected visual programs, verifying compiler equivalence')
    options=parser.parse_args()
    if options.backup:print('Verified private backup: '+str(backup()))
    if options.convert_all:
        from engine.content.program import encode as visual_program,decode as compile_program
        plans=[]
        for directory in ('entities','levels'):
            for path in sorted((ROOT/directory).rglob('*.timecat')):
                data,stamp=read_with_revision(path)
                if data.get('logic',{}).get('format')!='timecat.syntax':continue
                original=decode(data['logic']);converted=visual_program(original);rebuilt=compile_program(converted)
                if ast.dump(original)!=ast.dump(rebuilt):raise ConversionError('Compiler equivalence failed: '+str(path))
                compile(rebuilt if isinstance(rebuilt,ast.Module) else ast.fix_missing_locations(ast.Module(body=[rebuilt],type_ignores=[])),str(path),'exec')
                data['logic']=converted;plans.append((path,data,stamp))
        print('Verified all '+str(len(plans))+' conversions; backing up before writing',flush=True)
        print('Private backup: '+str(backup()),flush=True)
        for path,data,stamp in plans:write(path,data,stamp)
        print('Converted '+str(len(plans))+' implementations without compiler changes',flush=True)
    for path in options.convert_draw:print(str(path)+': '+str(migrate_draw(path))+' semantic nodes')
    result=audit();result['syntax_operations']=dict(result['syntax_operations'].most_common())
    if options.output:options.output.parent.mkdir(parents=True,exist_ok=True);options.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(str(len(result['legacy_files']))+' files still use legacy syntax; '+str(len(result['draw_candidates']))+' drawing functions convert with the initial strict converter')


if __name__=='__main__':main()
