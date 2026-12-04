"""Owning-level cutscenes, navigation and graph layout regressions."""
import ast
import copy
import unittest
from pathlib import Path
from compiler.generate import implementation_tree,module_tree
from content.files import ROOT,read
from content.graph import validate
from content.ir import decode
from content.ownership import sources
from editor.project import Project

class StoryOrganizationTests(unittest.TestCase):
    def test_opening_fall_is_an_authoritative_cutscene_node(self):
        project=Project(ROOT/'assets/levels/level1.timecat')
        node=next(n for n in project.graph()['nodes'] if n['id']=='cutscene_ground_collapse')
        self.assertEqual(node['op'],'cutscene.definition')
        self.assertIs(project.graph('cutscene:'+node['id']),node['implementation'])
        self.assertNotIn('GroundCollapse',project.data['logic']['groups'])
        tree=decode(node['implementation'])
        if isinstance(tree,ast.Module):tree=next(item for item in tree.body if isinstance(item,ast.ClassDef) and item.name=='GroundCollapse')
        duration=next(n for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='DURATION')
        duration.value=ast.Constant(9.25)
        from content.program import encode
        node['implementation']=encode(tree)
        compiled=implementation_tree(project.data)
        fall=next(n for n in compiled.body if isinstance(n,ast.ClassDef) and n.name=='GroundCollapse')
        self.assertIn('DURATION = 9.25',ast.unparse(fall))
        compile(module_tree(project.data),'<fall>','exec')

    def test_every_story_entry_resolves_to_a_real_editable_group(self):
        entries=0
        for path in (ROOT/'assets/levels').rglob('*.timecat'):
            data=read(path)
            if data['kind']!='level':continue
            validate(data.get('graph',{}))
            for entry in sources(data['level'],path.parent):
                target=Project(entry['path']);group='cutscene:'+entry['cutscene'] if entry.get('cutscene') else 'logic'
                if entry.get('method'):
                    self.assertTrue(target.graph(group+':'+entry['method'])['nodes'])
                else:self.assertEqual(target.graph(group)['groups'][entry['group']],entry['root'])
                entries+=1
        self.assertGreater(entries,50)

    def test_chase_fall_is_present_on_its_owning_level(self):
        # Locate by authored identifier rather than depending on room numbering.
        project=next(Project(p) for p in (ROOT/'assets/levels').glob('level*.timecat') if read(p)['level']['id']=='rat_chase_6')
        entries=[n for n in project.graph()['nodes'] if n.get('source_group')=='ChaseStory.cinematic']
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]['source_cutscene'],'cutscene_ChaseStory')

if __name__=='__main__':unittest.main()
