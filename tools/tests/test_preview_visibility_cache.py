"""Cached preview visibility must retain per-era correctness and invalidate on edits."""
import unittest
from unittest.mock import patch
from tools.tests.test_fan_editor_pause import fan_world
from editor.visibility import apply_preview,visible

class PreviewVisibilityCacheTests(unittest.TestCase):
 def setup_world(self):
  game,scene,world=fan_world();block=world.block(10,0,4,8,timelines=['lab'])
  record={'id':'block','type':'block','timelines':['lab']};wire={'id':'wire','type':'wire','source':'block','timelines':['lab','moss']}
  scene.layout=[{'objects':[record,wire]}];world.level_objects['block']=block
  return game,scene,record,block
 def test_unchanged_panes_reuse_metadata_but_still_switch_visibility(self):
  game,scene,record,block=self.setup_world();apply_preview(game,'lab',revision=1)
  with patch('editor.visibility.visible',wraps=visible) as sample:
   apply_preview(game,'moss',revision=1)
   self.assertFalse(block.enabled);self.assertEqual(scene.timeline,'moss');sample.assert_not_called()
   apply_preview(game,'lab',revision=1);self.assertTrue(block.enabled)
 def test_edit_revision_refreshes_metadata(self):
  game,scene,record,block=self.setup_world();apply_preview(game,'lab',revision=1)
  record['timelines']=['moss'];block.timelines=['moss'];apply_preview(game,'moss',revision=2)
  self.assertEqual(block.editor_timelines,('moss',))
 def test_unversioned_call_remains_live_for_other_preview_clients(self):
  game,scene,record,block=self.setup_world();apply_preview(game,'lab')
  record['timelines']=['moss'];apply_preview(game,'moss')
  self.assertEqual(block.editor_timelines,('moss',))

if __name__=='__main__':unittest.main()
