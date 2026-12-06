"""Authored graph locals and optimized property evaluation regressions."""
import ast
from types import SimpleNamespace
import unittest

from engine.content.graph import compile_function
from tools.migration.author_graphs import Graph


def callback(graph, event='function'):
    namespace={}
    tree=ast.Module(body=[compile_function(graph,'run',event=event)],type_ignores=[])
    exec(compile(ast.fix_missing_locations(tree),'<authored graph>','exec'),namespace)
    return namespace['run']


class AuthoredGraphRuntimeTests(unittest.TestCase):
    def test_ground_collapse_preview_uses_its_scene_and_seeks_deterministically(self):
        from engine.content.files import ROOT
        from editor.project import Project
        from editor.timeline_panel import TimelinePanel
        from engine.game import Game
        from tools.tests.test_story import Keyboard
        editor=SimpleNamespace(project=Project(ROOT/'content/levels/level1.timecat'))
        def rebuild():editor.game=Game(Keyboard(),100,54)
        editor.rebuild=rebuild
        panel=TimelinePanel(editor,'timeline:cutscene:cutscene_ground_collapse:update:fall')
        try:
            panel.seek(.5)
            first=(editor.game.player.x,editor.game.player.y,editor.game.camera.zoom)
            self.assertEqual(panel.preview.owner.x,editor.game.origin_x+436)
            panel.seek(.1);panel.seek(.5)
            self.assertEqual(first,(editor.game.player.x,editor.game.player.y,editor.game.camera.zoom))
        finally:
            if panel.preview:panel.preview.close()

    def test_library_constants_and_preview_graphs_are_editable(self):
        from engine.content.files import ROOT
        from editor.project import Project
        from compiler.generate import module_tree
        project=Project(ROOT/'content/levels/level24.timecat')
        library=project.data['libraries']['story_distrust']
        self.assertNotIn('logic',library)
        self.assertEqual(set(library['functions']),{'preview_iteration','preview_warning','preview_branch','encounter_lines'})
        self.assertTrue(project.graph('library:story_distrust:preview_warning')['nodes'])
        self.assertIn('independent_lab_4',next(node for node in library['functions']['encounter_lines']['graph']['nodes'] if node['id']=='lines')['inputs']['items'])
        compile(module_tree(library),'<distrust preview functions>','exec')

    def test_draw_random_streams_are_repeatable_without_advancing_global_random(self):
        import random
        graph=Graph('draw')
        generator=graph.add('generator','random.generator',{'seed':9})
        graph.add('store','local.set',{'name':'rng'},value=generator);graph.connect('entry','store')
        local=graph.add('local','local.get',{'name':'rng'})
        graph.add('sample','random.sample',{'distribution':'uniform','min':-2,'max':4},generator=local)
        graph.connect('store','sample');graph.add('return','function.return',value=('sample','value'));graph.connect('sample','return')
        run=callback(graph.result(),'draw');owner=SimpleNamespace();before=random.getstate()
        expected=random.Random(9).uniform(-2,4)
        self.assertEqual(run(None,None,0,owner=owner),expected)
        self.assertEqual(run(None,None,0,owner=owner),expected)
        self.assertEqual(random.getstate(),before)

    def test_waking_cutscene_is_an_editable_level_graph_and_releases_control(self):
        from engine.content.files import ROOT,read
        from compiler.blueprints import entity_tree
        from editor.project import Project
        path=ROOT/'content/levels/level1.timecat'
        project=Project(path)
        self.assertTrue(project.graph('cutscene:cutscene_HouseWake:update')['nodes'])
        definition=next(node['implementation'] for node in read(path)['graph']['nodes'] if node['id']=='cutscene_HouseWake')
        self.assertNotIn('logic',definition)
        namespace={}
        exec(compile(ast.fix_missing_locations(ast.Module(body=entity_tree(definition),type_ignores=[])),'<waking cutscene>','exec'),namespace)
        stages=[]
        game=SimpleNamespace(dungeon=None,world_left=0,player=SimpleNamespace(x=12,y=8),
            camera=SimpleNamespace(zoom=1,x=0,y=0,visible_width=100,visible_height=60),
            cutscene=True,enter_stage=stages.append)
        cutscene=namespace['HouseWake'](game)
        self.assertEqual(game.player.sleep_amount,1)
        cutscene.update(game,2.3)
        self.assertEqual(stages,['hike'])
        self.assertIsNone(game.cutscene)
        self.assertEqual((game.player.sleep_amount,game.player.tilt),(0,0))

    def test_switch_selects_one_named_branch_in_both_runtimes(self):
        from engine.content.workshop import GraphVM
        for selected,expected in [('idle',1),('run',2),('unknown',3)]:
            graph=Graph('update')
            value=graph.add('state','value.string',{'value':selected})
            graph.add('choose','control.switch',value=value)
            graph.nodes[-1]['cases']=['idle','run'];graph.connect('entry','choose')
            for case,result in [('idle',1),('run',2),('default',3)]:
                graph.add(case,'variable.set',{'name':'selected','value':result})
                graph.connect(('choose',case),case)
            data=graph.result();owner=SimpleNamespace(state={})
            callback(data,'update')(None,None,0,owner=owner)
            self.assertEqual(owner.state['selected'],expected)
            vm=GraphVM(data);vm.run();self.assertEqual(vm.variables['selected'],expected)

    def test_piston_keeps_external_signal_when_its_own_graph_updates_power(self):
        from engine.entities import Piston
        from engine.content.graph import Context
        game=SimpleNamespace(dungeon=None,player=SimpleNamespace(x=-100,y=0,width=4,grounded=False))
        world=SimpleNamespace(game=game,scene=None,timeline='lab',signal=lambda name:False)
        piston=Piston(world,0,0,'plate')
        context=Context(None,game,None,{})
        context.set_property(piston,'powered',True)
        piston.evaluate(game,.1)
        self.assertTrue(piston.powered)
        self.assertTrue(context.get_property(piston,'signal_override'))
        world.timeline='moss'
        piston.evaluate(game,.1)
        self.assertFalse(piston.powered)
        self.assertTrue(context.get_property(piston,'signal_override'))

    def test_library_function_keeps_public_signature_and_named_parameters(self):
        from compiler.library_graphs import function_tree
        import inspect
        graph=Graph('function')
        value=graph.add('amount','function.parameter',{'name':'amount'})
        doubled=graph.add('doubled','math.multiply',{'b':2},a=value)
        graph.add('return','function.return',value=doubled);graph.connect('entry','return')
        namespace={}
        tree=ast.Module(body=function_tree({'double':{'parameters':['amount'],'defaults':{'amount':3},'graph':graph.result()}}),type_ignores=[])
        exec(compile(ast.fix_missing_locations(tree),'<authored library>','exec'),namespace)
        self.assertEqual(str(inspect.signature(namespace['double'])),'(amount=3)')
        self.assertEqual(namespace['double'](),6)
        self.assertEqual(namespace['double'](amount=8),16)

    def test_readable_helper_graphs_are_available_in_the_entity_editor(self):
        from engine.content.files import ROOT
        from editor.project import Project
        project=Project(ROOT/'content/entities/scenery/vent.timecat')
        self.assertTrue(project.graph('library:vents:draw_cover')['nodes'])
        self.assertTrue(project.graph('library:vents:climb_pose')['nodes'])
        self.assertNotIn('logic',project.data['libraries']['vents'])

    def test_draw_locals_do_not_mutate_input_or_survive_next_invocation(self):
        graph=Graph('draw')
        source=graph.add('source','function.parameter',{'name':'points'})
        graph.add('initialize','local.set',{'name':'points'},value=source)
        graph.connect('entry','initialize')
        graph.add('append','local.append',{'name':'points','value':[3,4]})
        graph.connect('initialize','append')
        points=graph.add('points','local.get',{'name':'points'})
        graph.add('return','function.return',value=points)
        graph.connect('append','return')
        run=callback(graph.result(),'draw');owner=SimpleNamespace()
        original=[[1,2]]
        self.assertEqual(run(None,None,0,owner=owner,payload={'points':original}),[[1,2],[3,4]])
        self.assertEqual(original,[[1,2]])
        self.assertEqual(run(None,None,0,owner=owner,payload={'points':[]}),[[3,4]])

    def test_local_values_cannot_bypass_draw_gameplay_write_restriction(self):
        graph=Graph('draw')
        graph.add('write','entity.set',{'property':'x','value':9},entity=('self','value'))
        graph.connect('entry','write')
        owner=SimpleNamespace(x=1)
        with self.assertRaisesRegex(RuntimeError,'Draw graphs cannot'):
            callback(graph.result(),'draw')(None,None,0,owner=owner)
        self.assertEqual(owner.x,1)

    def test_pure_and_instrumented_paths_keep_unselected_branch_lazy(self):
        graph=Graph('function')
        valid=graph.add('valid','function.parameter',{'name':'valid'})
        array=graph.add('empty','array.make',{'items':[]})
        invalid=graph.add('invalid','array.get',{'index':8},array=array)
        choice=graph.add('choice','logic.select',{'true':7},condition=valid,false=invalid)
        graph.add('return','function.return',value=choice);graph.connect('entry','return')
        data=graph.result();data['pure']=True;run=callback(data)
        for debug in (False,True):
            game=SimpleNamespace(_timecat_debug_enabled=debug)
            self.assertEqual(run(None,game,0,owner=SimpleNamespace(),payload={'valid':True}),7)
            with self.assertRaises(IndexError):
                run(None,game,0,owner=SimpleNamespace(),payload={'valid':False})

    def test_pure_graph_rejects_gameplay_mutations(self):
        graph=Graph('function')
        graph.add('write','entity.set',{'property':'x','value':9},entity=('self','value'))
        graph.connect('entry','write');data=graph.result();data['pure']=True
        with self.assertRaisesRegex(ValueError,'cannot run in a pure graph'):
            callback(data)
