"""Public, reusable node functions with ordinary Python call signatures."""
import ast
import keyword

from engine.content.graph import compile_function


def function_tree(functions):
    body=ast.parse('from types import SimpleNamespace\n_timecat_function_scope=SimpleNamespace()').body
    exports={}
    for name,definition in functions.items():
        parameters=definition.get('parameters',[])
        for value in (name,*parameters):
            if not value.isidentifier() or value.startswith('_') or keyword.iskeyword(value):
                raise ValueError('Invalid authored function name')
        callback='_nodes_function_'+name
        body.append(compile_function(definition['graph'],callback,event=definition.get('event','function')))
        exports[name]=callback
        defaults=definition.get('defaults',{})
        signature=', '.join(p+('='+repr(defaults[p]) if p in defaults else '') for p in parameters)
        game='game' if 'game' in parameters else "getattr(getattr(scene,'puzzles',None),'game',getattr(scene,'game',None))" if 'scene' in parameters else 'None'
        scene='scene' if 'scene' in parameters else "getattr(game,'dungeon',None)" if 'game' in parameters else 'None'
        canvas='canvas' if 'canvas' in parameters else 'None'
        payload='{'+', '.join(repr(p)+': '+p for p in parameters)+'}'
        body.extend(ast.parse('def '+name+'('+signature+'):\n    return '+callback+'('+scene+','+game+',0,owner=_timecat_function_scope,canvas='+canvas+',payload='+payload+')').body)
    body.extend(ast.parse('__timecat_graph_functions__={'+', '.join(repr(name)+': '+callback for name,callback in exports.items())+'}').body)
    body.extend(ast.parse('__timecat_graph_defaults__='+repr({name:definition.get('defaults',{}) for name,definition in functions.items()})).body)
    return body
