"""Community code cannot reach trusted syntax/native loaders or engine objects."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engine.content.examples import graph,node,link
from engine.content.workshop import EntityAccess,EntityHandle,GraphVM,load_document,safe_value,validate_community_graph


class WorkshopTests(unittest.TestCase):
    def test_interpreter_executes_without_python_compiler_or_exec(self):
        data=graph([node('update','event.update'),node('a','value.number',{'value':2}),
                    node('b','math.multiply',{'b':3}),node('set','variable.set',{'name':'answer'})],
                   [link('update','exec','set','exec'),link('a','value','b','a'),link('b','value','set','value')])
        with patch('builtins.exec',side_effect=AssertionError('exec must not run')),patch('builtins.compile',side_effect=AssertionError('compile must not run')):
            vm=GraphVM(data);vm.run()
        self.assertEqual(vm.variables['answer'],6)

    def test_unexposed_properties_and_raw_objects_are_rejected(self):
        entity=SimpleNamespace(x=1,y=2,dead=False)
        access=EntityAccess({'cat':entity});handle=access.reference('cat')
        self.assertIsInstance(handle,EntityHandle);self.assertEqual(access.get(handle,'position'),[1,2])
        access.set(handle,'position',[8,9]);self.assertEqual((entity.x,entity.y),(8,9))
        for property_name in ('__class__','world','game','draw','__dict__'):
            with self.assertRaises(ValueError):access.get(handle,property_name)
            with self.assertRaises(ValueError):access.set(handle,property_name,1)
        with self.assertRaises(ValueError):safe_value(entity)
        with self.assertRaises(ValueError):access.get(entity,'x')

    def test_recursive_events_and_loops_cannot_reset_limits(self):
        recursive=graph([node('event','event.custom',{'name':'again'}),node('emit','event.emit',{'name':'again'})],[link('event','exec','emit','exec')])
        with self.assertRaisesRegex(RuntimeError,'depth'):GraphVM(recursive).run('again')
        loop=graph([node('event','event.update'),node('loop','control.while',{'condition':True})],[link('event','exec','loop','exec')])
        with self.assertRaisesRegex(RuntimeError,'instruction'):GraphVM(loop).run()

    def test_unknown_unsafe_operations_and_oversized_values_rejected(self):
        for operation in ('syntax.Call','python.exec','native.load','entity.spawn'):
            with self.assertRaisesRegex(ValueError,'Unsupported'):validate_community_graph(graph([node('bad',operation)],[]))
        with self.assertRaises(ValueError):safe_value([0]*257)
        with self.assertRaises(ValueError):safe_value(float('inf'))
        with self.assertRaises(ValueError):safe_value({'x':object()})

    def test_documents_reject_legacy_native_impersonation_and_json_ambiguity(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'content/project.timecat'
            base={'format':'timecat','version':1,'kind':'level','id':'custom','graph':graph([],[])}
            for extra in ({'logic':{}},{'official_module':'levels.level1'},{'official':True},{'nested':{'format':'timecat.syntax'}}):
                path.write_text(json.dumps({**base,**extra}),encoding='utf-8')
                with self.assertRaises(ValueError):load_document(path)
            path.write_text('{"format":"timecat","format":"other","version":1,"kind":"level"}',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Duplicate JSON'):load_document(path)
            path.write_text(json.dumps(base),encoding='utf-8');self.assertEqual(load_document(path)['id'],'custom')


if __name__=='__main__':unittest.main()
