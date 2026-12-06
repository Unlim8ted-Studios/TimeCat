"""Official compiler equivalence and editor save/graph regressions."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from engine.content.files import ROOT,read,write
from engine.content.ir import decode
from engine.content.program import encode
from engine.content.merge import merge
from editor import documentation


class NormalizeImports(ast.NodeTransformer):
    def visit_ImportFrom(self,node):
        if node.module=='engine':return ast.Import(names=node.names)
        if node.module and node.module.startswith('engine.'):node.module=node.module[7:]
        return node
    def visit_Import(self,node):
        for alias in node.names:
            if alias.name.startswith('engine.'):
                alias.name=alias.name[7:]
                if alias.asname==alias.name:alias.asname=None
        return node


def normalize_imports(tree):return NormalizeImports().visit(copy.deepcopy(tree))


class ProgramConversionTests(unittest.TestCase):
    def test_retained_programs_preserve_compiler_structures(self):
        references=json.loads((ROOT/'tools/tests/fixtures/program_reference.json').read_text())['programs']
        self.assertGreater(len(references),0)
        for name,expected in references.items():
            path,_,library=name.partition('#')
            data=read(ROOT/path)
            if library:
                from engine.content.modules import library_document
                data=library_document(data,library)
            if data['kind']=='entity_index':
                self.assertNotIn('logic',data)
                self.assertTrue(data['definitions'])
                self.assertTrue(data['imports'])
                continue
            if data.get('blueprint'):
                self.assertNotIn('logic',data);self.assertIn(data['blueprint']['authoring'],('manual','shared_template'));continue
            if data.get('authoring',{}).get('method')=='manual' and data['kind'] in ('level','library'):
                self.assertNotIn('logic',data)
                from compiler.generate import module_tree
                compile(module_tree(data),name,'exec')
                continue
            graph=data['logic']
            self.assertEqual(graph['format'],'timecat.program',name)
            self.assertTrue(all(not n['op'].startswith('syntax.') and 'fields' not in n for n in graph['nodes']),name)
            from compiler.generate import implementation_tree
            tree=implementation_tree(data) if data['kind'] in ('level','library') else decode(graph)
            digest=hashlib.sha256(ast.dump(normalize_imports(tree)).encode()).hexdigest()
            self.assertEqual(digest,expected,name)

    def test_closures_comprehensions_unpacking_and_short_circuit(self):
        source='''class Actor:
    def run(self, items, factor=2):
        def scale(value):return value * factor
        result=[scale(x) for x in items if x > 0]
        a, b = (result[0], len(result)) if result else (0, 0)
        return (a, b, f"count={b}")
'''
        original=ast.parse(source);visual=encode(original)
        self.assertEqual(ast.dump(original),ast.dump(decode(visual)))
        self.assertIn('Actor.run',visual['groups'])
        self.assertTrue(any(n['op']=='collection.comprehension' for n in visual['nodes']))

    def test_independent_object_additions_and_link_edits_merge(self):
        base={'nodes':[{'id':'plate','editor':{}},{'id':'door','editor':{}}],'links':[{'from':['plate','pressed'],'to':['door','open'],'binding':'circuit'}]}
        current=copy.deepcopy(base);current['nodes'].append({'id':'box_3740b89c','editor':{'x':100}});current['links']=[]
        edited=copy.deepcopy(base);edited['nodes'].append({'id':'and','op':'logic.and'});edited['links']=[{'from':['plate','pressed'],'to':['and','a']},{'from':['and','value'],'to':['door','open']}]
        result=merge(base,current,edited)
        self.assertEqual({n['id'] for n in result['nodes']},{'plate','door','box_3740b89c','and'})
        self.assertEqual(result['links'],edited['links'])
        with self.assertRaises(FileExistsError):merge({'x':1},{'x':2},{'x':3})

    def test_two_plate_and_opens_door_only_when_both_pressed(self):
        from types import SimpleNamespace
        from engine.entities import Door
        from engine.content.examples import graph,node,link
        from tools.tests.test_timecat import world,callback
        game,scene,puzzle=world();puzzle.timeline='moss';puzzle.signal=lambda name:False
        a=SimpleNamespace(pressed=False);b=SimpleNamespace(pressed=False);door=Door(puzzle,30,0)
        puzzle.level_objects.update(a=a,b=b,door=door)
        data=graph([node('a','entity.instance'),node('b','entity.instance'),node('and','logic.and'),node('door','entity.instance')],
                   [link('a','pressed','and','a'),link('b','pressed','and','b'),link('and','value','door','open')])
        update=callback(data)
        for av,bv in ((False,False),(True,False),(False,True),(True,True),(False,False)):
            a.pressed=av;b.pressed=bv;update(scene,game,.1);door.evaluate(game)
            self.assertEqual(door.powered,av and bv)

    def test_docs_search_navigation_rendering_and_path_validation(self):
        self.assertGreaterEqual(len(documentation.catalog()),10)
        self.assertTrue(documentation.search('Bézier'))
        rendered=documentation.page()['html']
        self.assertIn('01-getting-started.md',rendered)
        self.assertIn('<h1',rendered)
        self.assertNotIn('<script>',documentation.render('<script>alert(1)</script>'))
        self.assertNotIn('href="javascript:',documentation.render('[bad](javascript:alert(1))'))
        with self.assertRaises(ValueError):documentation.locate('../server.py')


if __name__=='__main__':unittest.main()
