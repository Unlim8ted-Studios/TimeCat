"""Compile read-only math/property graphs without allocating runtime contexts.

The normal instrumented graph remains available when editor debugging is on.
Only the explicitly listed side-effect-free operations can use this backend.
"""
import ast
import copy
from collections import Counter


def share_expressions(body):
    """Evaluate shared data-flow values once, keeping lazy branches lazy."""
    serial=0
    def eligible(node):
        if isinstance(node,(ast.BinOp,ast.UnaryOp,ast.Compare,ast.IfExp)):return True
        if isinstance(node,ast.Call):
            if isinstance(node.func,ast.Name) and node.func.id=='static_operation' and node.args and isinstance(node.args[0],ast.Constant) and node.args[0].value in ('collection.copy','collection.sorted','collection.updated','geometry.transform'):return False
            return True
        return False
    def expression(root):
        nonlocal serial
        counts=Counter(ast.dump(node) for node in ast.walk(root) if eligible(node))
        def visit(node,cache):
            nonlocal serial
            original=ast.dump(node) if eligible(node) else None
            if original in cache:return ast.Name(id=cache[original],ctx=ast.Load())
            if isinstance(node,ast.IfExp):
                node.test=visit(node.test,cache)
                node.body=visit(node.body,dict(cache));node.orelse=visit(node.orelse,dict(cache))
            elif isinstance(node,ast.BoolOp):
                node.values=[visit(value,cache if index==0 else dict(cache)) for index,value in enumerate(node.values)]
            elif isinstance(node,ast.Compare):
                node.left=visit(node.left,cache)
                node.comparators=[visit(value,cache if index==0 else dict(cache)) for index,value in enumerate(node.comparators)]
            else:
                for field,value in ast.iter_fields(node):
                    if isinstance(value,ast.expr):setattr(node,field,visit(value,cache))
                    elif isinstance(value,list):
                        setattr(node,field,[visit(item,cache) if isinstance(item,(ast.expr,ast.keyword)) else item for item in value])
            if original is not None and counts[original]>1:
                name='_pure_value_'+str(serial);serial+=1;cache[original]=name
                return ast.NamedExpr(target=ast.Name(id=name,ctx=ast.Store()),value=node)
            return node
        return visit(root,{})
    class Share(ast.NodeTransformer):
        def visit_Return(self,node):
            if node.value is not None:node.value=expression(node.value)
            return node
        def visit_If(self,node):
            node.test=expression(node.test)
            node.body=[self.visit(item) for item in node.body]
            node.orelse=[self.visit(item) for item in node.orelse]
            return node
    transformer=Share()
    return [transformer.visit(item) for item in body]


def static_operation(operation,arguments):
    from engine.content.operations import execute
    return execute(None,'pure',operation,arguments)


def fast_body(function,graph):
    from engine.content.operations import PURE
    allowed={'event.function','function.parameter','function.return','function.evaluate','control.if','entity.self','entity.get',
             'collection.pack','array.make','array.get','dictionary.make','dictionary.get','draw.gradient','era.current'}
    excluded={'math.random','logic.changed','time.elapsed','time.delta','draw.pixel_size','draw.snap_to_pixel'}
    for node in graph.get('nodes',[]):
        op=node['op']
        if op in excluded or not (op in allowed or op.startswith(('math.','logic.','value.')) or op in PURE and op.startswith(('geometry.','collection.','context.','color.','string.'))):
            raise ValueError('This operation cannot run in a pure graph: '+op)
        if op=='entity.get' and isinstance(node.get('inputs',{}).get('property'),str) and node['inputs']['property'].startswith('_'):
            raise ValueError('Private engine properties are not exposed')

    class NativeMath(ast.NodeTransformer):
        def visit_ImportFrom(self,node):
            if node.module=='engine.content.graph':return ast.parse('from engine.content.graph import lerp, Context\nfrom compiler.pure_graphs import static_operation\nfrom engine.helpers import mix').body
            return node

        def visit_Assign(self,node):
            if any(isinstance(target,ast.Name) and target.id in ('ctx','_debug','_observe') for target in node.targets):return None
            return self.generic_visit(node)

        def visit_If(self,node):
            if isinstance(node.test,ast.Name) and node.test.id=='_debug':return None
            return self.generic_visit(node)

        def visit_With(self,node):
            if any(isinstance(item.context_expr,ast.Call) and isinstance(item.context_expr.func,ast.Attribute) and item.context_expr.func.attr=='execution' for item in node.items):
                result=[]
                for statement in node.body:
                    transformed=self.visit(statement)
                    if isinstance(transformed,list):result.extend(transformed)
                    elif transformed is not None:result.append(transformed)
                return result
            return self.generic_visit(node)

        def visit_Expr(self,node):
            if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute) and isinstance(node.value.func.value,ast.Name) and node.value.func.value.id=='ctx' and node.value.func.attr in ('guard','trace_node'):
                return None
            return self.generic_visit(node)

        def visit_Call(self,node):
            if isinstance(node.func,ast.Name) and node.func.id=='_observe':return self.visit(node.args[2])
            if isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=='ctx':
                name=node.func.attr;args=[self.visit(arg) for arg in node.args]
                if name=='operation':
                    operation=ast.literal_eval(args[1])
                    values={ast.literal_eval(key):value for key,value in zip(args[2].keys,args[2].values)}
                    def call(name,*arguments):return ast.Call(func=ast.Name(id=name,ctx=ast.Load()),args=list(arguments),keywords=[])
                    if operation=='color.mix':return call('mix',values['a'],values['b'],values['factor'])
                    if operation=='math.clamp':return call('max',values['min'],call('min',values['max'],values['value']))
                    if operation in ('math.degrees','math.radians','math.trunc','math.atan2'):
                        parameters=[values['y'],values['x']] if operation=='math.atan2' else [values['value']]
                        return ast.Call(func=ast.Attribute(value=ast.Name(id='math',ctx=ast.Load()),attr=operation.split('.')[1],ctx=ast.Load()),args=parameters,keywords=[])
                    if operation=='logic.is_null':return ast.Compare(left=values['value'],ops=[ast.Is()],comparators=[ast.Constant(None)])
                    if operation=='logic.not_equal':return ast.Compare(left=values['a'],ops=[ast.NotEq()],comparators=[values['b']])
                    if operation=='logic.contains':return ast.Compare(left=values['b'],ops=[ast.In()],comparators=[values['a']])
                    if operation=='collection.length':return call('len',values['collection'])
                    if operation=='context.scene':return ast.Name(id='scene',ctx=ast.Load())
                    if operation=='context.game':return ast.Name(id='game',ctx=ast.Load())
                    if operation=='era.current':return ast.parse("getattr(owner,'world',scene).timeline",mode='eval').body
                    return ast.Call(func=ast.Name(id='static_operation',ctx=ast.Load()),args=args[1:],keywords=[])
                if name=='get_property':
                    return ast.Call(func=ast.Attribute(value=ast.Name(id='Context',ctx=ast.Load()),attr='get_property',ctx=ast.Load()),args=[ast.Constant(None),*args],keywords=[])
                if name=='vector':
                    return ast.Call(func=ast.Attribute(value=ast.Name(id='Context',ctx=ast.Load()),attr='vector',ctx=ast.Load()),args=[ast.Constant(None),*args],keywords=[])
            return self.generic_visit(node)

        def visit_Attribute(self,node):
            if isinstance(node.value,ast.Name) and node.value.id=='ctx' and node.attr=='payload':return ast.Name(id='payload',ctx=ast.Load())
            return self.generic_visit(node)

    fast=NativeMath().visit(copy.deepcopy(function))
    fast.body.insert(0,ast.parse('payload = payload or {}').body[0])
    if any(isinstance(node,ast.Name) and node.id=='ctx' for statement in fast.body for node in ast.walk(statement)):
        raise ValueError('Unsupported runtime state in a pure graph')
    return share_expressions(fast.body)
