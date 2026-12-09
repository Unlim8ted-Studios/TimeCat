"""Level merges preserve puzzle graphs and provide reversible disk changes."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest
from editor.merge_levels import build_merge,commit_merge,undo_merge
from engine.content.levels import placement_graph,level_files,resolve_level_id
from engine.content.files import read


def document(identifier,left):
    level={'id':identifier,'name':identifier,'left':left,'right':left+40,'floor':0,'checkpoint':[left+2,0],
           'objects':[{'id':identifier+'_plate','type':'plate','name':identifier+'_signal','x':left+5,'y':0},
                      {'id':identifier+'_door','type':'door','x':left+20,'y':0,'inputs':[identifier+'_signal']}]}
    graph=placement_graph(level)
    graph['nodes'].append({'id':'logic','op':'logic.not','inputs':{'value':False},'editor':{'x':0,'y':0}})
    graph['variables']={'flag':False}
    graph['nodes'].append({'id':'read_flag','op':'variable.get','inputs':{'name':'flag'}})
    return {'format':'timecat','version':1,'kind':'level','module':'levels.level'+('1' if identifier=='a' else '2'),'level':level,'graph':graph}


class MergeLevelTests(unittest.TestCase):
    def test_merge_preserves_geometry_and_remaps_local_nodes(self):
        a,b=Path('level1.timecat'),Path('level2.timecat');docs={a:document('a',0),b:document('b',40)}
        before=copy.deepcopy(docs);merged=build_merge(docs,a,'Combined')
        self.assertEqual(docs,before)
        self.assertEqual(merged['level']['id'],'a');self.assertEqual(merged['level']['checkpoint'],[2,0])
        self.assertEqual(merged['level']['name'],'Combined');self.assertEqual(len(merged['level']['objects']),4)
        self.assertEqual(merged['level']['objects'][2]['x'],45)
        nodes={n['id']:n for n in merged['graph']['nodes']}
        self.assertIn('b__logic',nodes);self.assertEqual(nodes['b__read_flag']['inputs']['name'],'b__flag')
        self.assertEqual(merged['graph']['variables'],{'flag':False,'b__flag':False})
        self.assertEqual(sum(l.get('binding')=='circuit' for l in merged['graph']['links']),2)

    def test_story_scripts_are_not_silently_discarded(self):
        a,b=Path('level1.timecat'),Path('level2.timecat');docs={a:document('a',0),b:document('b',40)}
        docs[b]['functions']={'update':{'graph':{'nodes':[],'links':[]}}}
        with self.assertRaisesRegex(ValueError,'story/module scripts'):build_merge(docs,a)

    def test_commit_aliases_backup_and_undo(self):
        with TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'content/levels';folder.mkdir(parents=True)
            (root/'content/project.timecat').write_text(json.dumps({'format':'timecat','version':1,'kind':'project','name':'test'}))
            a,b=folder/'level1.timecat',folder/'level2.timecat';docs={a:document('a',0),b:document('b',40)}
            for path,data in docs.items():path.write_text(json.dumps(data))
            transaction=commit_merge(root,docs,a,build_merge(docs,a))
            self.assertFalse(b.exists());self.assertEqual(len(level_files(folder)),1)
            self.assertEqual(resolve_level_id('b',root),'a')
            self.assertTrue((transaction['backup']/b.name).exists())
            self.assertEqual(read(root/'content/project.timecat')['level_module_aliases']['levels.level2'],'levels.level1')
            editor=SimpleNamespace(_last_level_merge=transaction,projects={})
            with patch('editor.merge_levels.refresh_editor'):undo_merge(editor)
            self.assertTrue(b.exists());self.assertEqual(read(a),docs[a]);self.assertEqual(read(b),docs[b])

    def test_real_puzzle_rooms_can_be_merged_without_modifying_sources(self):
        a,b=Path('content/levels/level9.timecat'),Path('content/levels/level10.timecat')
        docs={a:read(a),b:read(b)}
        merged=build_merge(docs,a)
        self.assertEqual(len(merged['level']['objects']),sum(len(d['level']['objects']) for d in docs.values()))

    def test_story_reference_requires_keeping_referenced_identity(self):
        from editor.merge_levels import check_external_references
        a,b=Path('content/levels/level9.timecat'),Path('content/levels/level10.timecat')
        docs={a:read(a),b:read(b)}
        check_external_references(Path('.'),docs,a)
        with self.assertRaisesRegex(ValueError,'Keep'):
            check_external_references(Path('.'),docs,b)
