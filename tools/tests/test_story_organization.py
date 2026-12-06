"""Owning-level cutscenes, navigation and graph layout regressions."""
import ast
import copy
import unittest
from pathlib import Path
from compiler.generate import implementation_tree,module_tree
from engine.content.files import ROOT,read
from engine.content.graph import validate
from engine.content.ir import decode
from engine.content.ownership import sources
from editor.project import Project

class StoryOrganizationTests(unittest.TestCase):
    def test_opening_fall_is_an_authoritative_cutscene_node(self):
        project=Project(ROOT/'content/levels/level1.timecat')
        node=next(n for n in project.graph()['nodes'] if n['id']=='cutscene_ground_collapse')
        self.assertEqual(node['op'],'cutscene.definition')
        definition=node['implementation']
        self.assertEqual(definition['blueprint']['authoring'],'manual')
        self.assertIs(project.graph('cutscene:'+node['id']+':update'),definition['graphs']['update'])
        self.assertNotIn('GroundCollapse',project.data.get('logic',{}).get('groups',{}))
        timeline=project.timeline_definition('timeline:cutscene:'+node['id']+':update:fall')
        self.assertEqual(timeline['duration'],5.4)
        self.assertTrue(any(n['op']=='timeline.event' and n['id']=='fall_complete' for n in timeline['graph']['nodes']))
        definition['blueprint']['flags']['DURATION']=9.25
        compiled=implementation_tree(project.data)
        fall=next(n for n in compiled.body if isinstance(n,ast.ClassDef) and n.name=='GroundCollapse')
        self.assertIn('DURATION = 9.25',ast.unparse(fall))
        compile(module_tree(project.data),'<fall>','exec')

    def test_every_story_entry_resolves_to_a_real_editable_group(self):
        entries=0
        for path in (ROOT/'content/levels').rglob('*.timecat'):
            data=read(path)
            if data['kind']!='level':continue
            validate(data.get('graph',{}))
            for entry in sources(data['level'],path.parent):
                target=Project(entry['path']);group='cutscene:'+entry['cutscene'] if entry.get('cutscene') else 'logic'
                if entry.get('class'):
                    self.assertTrue(target.graph('class:'+entry['class']+':'+entry['method'])['nodes'])
                elif entry.get('function'):
                    self.assertTrue(target.graph('module:'+entry['function'])['nodes'])
                elif entry.get('method'):
                    self.assertTrue(target.graph(group+':'+entry['method'])['nodes'])
                else:self.assertEqual(target.graph(group)['groups'][entry['group']],entry['root'])
                entries+=1
        self.assertGreater(entries,50)

    def test_chase_fall_is_present_on_its_owning_level(self):
        # Locate by authored identifier rather than depending on room numbering.
        project=next(Project(p) for p in (ROOT/'content/levels').glob('level*.timecat') if read(p)['level']['id']=='rat_chase_6')
        entries=[n for n in project.graph()['nodes'] if n.get('source_group')=='ChaseStory.cinematic']
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]['source_cutscene'],'cutscene_ChaseStory')

if __name__=='__main__':unittest.main()
