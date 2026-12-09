"""Native builds bound compiler memory and bootstrap without importing themselves."""
import ast
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from compiler.release import nuitka
from compiler.generate import entities_tree

class ReleaseBuildTests(unittest.TestCase):
 def test_native_compile_uses_low_memory_flags_and_bounded_optimization(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory)
   with patch('compiler.release.environment',return_value={'CFLAGS':'-DTEST=1'}),patch('compiler.release.subprocess.run',return_value=types.SimpleNamespace(returncode=0)) as run:
    nuitka(root/'entities_impl.py',root/'native',['--mode=module'],root/'compile.log',memory_safe=True)
   args,kwargs=run.call_args
   self.assertIn('--jobs=1',args[0]);self.assertIn('--low-memory',args[0])
   self.assertEqual(kwargs['env']['CFLAGS'],'-DTEST=1 -O1')
 def test_out_of_memory_is_reported_directly(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory)
   def failed(*args,**kwargs):
    kwargs['stdout'].write('cc1.exe: out of memory allocating bytes\n')
    return types.SimpleNamespace(returncode=1)
   with patch('compiler.release.environment',return_value={}),patch('compiler.release.subprocess.run',side_effect=failed):
    with self.assertRaisesRegex(RuntimeError,'C compiler ran out of memory'):
     nuitka(root/'entities_impl.py',root/'native',['--mode=module'],root/'compile.log')
 def test_standalone_entity_source_bootstraps_with_empty_engine_exports(self):
  tree=entities_tree(release=True)
  namespace={'__name__':'entities_impl'};empty=types.ModuleType('engine.entities')
  with patch.dict(sys.modules,{'engine.entities':empty,'entities':empty}):
   exec(compile(tree,'<release entities>','exec'),namespace)
   self.assertTrue(issubclass(namespace['Player'],namespace['Entity']))
   self.assertTrue(issubclass(namespace['Piston'],namespace['TimelineBlock']))

if __name__=='__main__':unittest.main()
