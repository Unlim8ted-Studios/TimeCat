"""Batch inspector updates preserve independent values and route geometry."""
import copy
import unittest
from types import SimpleNamespace
from editor.multi_edit import apply
from editor.world_tools import SpatialTools

class MultiEditTests(unittest.TestCase):
    def editor(self,records):
        editor=SimpleNamespace(project=SimpleNamespace(level={'objects':records}),selection={r['id'] for r in records})
        editor.spatial=SpatialTools(editor);return editor

    def test_all_selected_blocks_receive_the_value(self):
        records=[{'id':str(i),'type':'block','x':i*20,'y':0,'width':10,'height':5} for i in range(2)]
        editor=self.editor(records);apply(editor,records[0],'slippery',True)
        self.assertTrue(all(r['slippery'] for r in records))
        apply(editor,records[0],'width',8);self.assertEqual([r['width'] for r in records],[8,8])

    def test_each_object_gets_an_independent_array(self):
        records=[{'id':str(i),'type':'door','x':i*20,'y':0,'inputs':[]} for i in range(2)]
        editor=self.editor(records);apply(editor,records[0],'inputs',['plate'])
        records[0]['inputs'].append('extra');self.assertEqual(records[1]['inputs'],['plate'])

    def test_stale_primary_is_resolved_to_live_snapshot(self):
        live={'id':'block','type':'block','x':0,'y':0,'width':10,'height':5};stale=copy.deepcopy(live)
        editor=self.editor([live]);apply(editor,stale,'slippery',True)
        self.assertTrue(live['slippery']);self.assertNotIn('slippery',stale)
