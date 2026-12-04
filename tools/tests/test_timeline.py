"""Timeline crossing, real curves, condition edges and nested execution limits."""
import copy
import math
import unittest
import ast

from content.examples import graph,node,link
from content.graph import Context,validate
from content.ids import duplicate_graph,new_id
from content.timeline import Playback,sample,validate_timeline
from tools.tests.test_timecat import callback,world


def timeline():
    return {'id':new_id(),'op':'timeline','duration':5,'graph':graph([
        dict(node('zero','timeline.event'),time=0),
        dict(node('middle','timeline.event'),time=2.5),
        dict(node('end','timeline.event'),time=5)],[])}


class TimelineTests(unittest.TestCase):
    def test_crossings_zero_large_steps_reverse_and_loop(self):
        state=Playback(timeline());self.assertEqual(state.command('start'),['started'])
        self.assertEqual(state.advance(5),['zero','middle','end','finished'])
        state.reverse=True;state.command('start')
        self.assertEqual(state.advance(5),['end','middle','zero','finished'])
        state.reverse=False;state.loop=True;state.command('start')
        self.assertEqual(state.advance(10),['zero','middle','end','looped','zero','middle','end','looped','zero'])
        self.assertEqual(state.time,0)

    def test_pause_at_marker_stops_remaining_step(self):
        state=Playback(timeline());state.command('start')
        output=state.advance(5,on_event=lambda event:state.command('pause') if event=='middle' else None)
        self.assertEqual(output,['zero','middle']);self.assertEqual(state.time,2.5)
        self.assertEqual(state.command('start'),[])
        state.command('resume');self.assertEqual(state.advance(2.5),['end','finished'])

    def test_linear_discrete_angles_and_integer_rounding(self):
        track={'value_type':'number','keyframes':[{'id':'a','time':0,'value':0},{'id':'b','time':2,'value':10}]}
        self.assertEqual(sample(track,1),5)
        track['value_type']='integer';self.assertEqual(sample(track,.5),3)
        track.update(value_type='angle');track['keyframes'][0]['value']=350;track['keyframes'][1]['value']=10
        self.assertEqual(sample(track,1),360)
        track.update(value_type='boolean');track['keyframes'][0].update(value=False,interpolation='constant');track['keyframes'][1]['value']=True
        self.assertFalse(sample(track,1.99));self.assertTrue(sample(track,2))

    def test_bezier_uses_horizontal_handles_and_overshoot(self):
        track={'value_type':'number','keyframes':[
            {'id':'a','time':0,'value':0,'interpolation':'bezier','out_handle':[.05,2]},
            {'id':'b','time':1,'value':1,'in_handle':[.1,2]}]}
        first=sample(track,.5);self.assertGreater(first,1)
        track['keyframes'][0]['out_handle'][0]=.8;track['keyframes'][1]['in_handle'][0]=.9
        self.assertNotAlmostEqual(first,sample(track,.5))
        definition=timeline();definition['graph']['nodes'].append(dict(track,id='track',op='timeline.interpolate'))
        validate_timeline(definition)
        track['keyframes'][1]['in_handle'][0]=.2
        with self.assertRaisesRegex(ValueError,'monotonic'):sample(track,.5)

    def test_condition_first_edges_initialization_disable_reset_independent(self):
        game,scene,_=world();ctx=Context(scene,game,None,{})
        self.assertEqual(ctx.condition('a',True),['while_true','changed','became_true','first_true'])
        self.assertEqual(ctx.condition('b',True,initial='observe'),['while_true'])
        ctx.clock+=1;self.assertEqual(ctx.condition('a',True),['while_true'])
        ctx.clock+=1;self.assertEqual(ctx.condition('a',False),['while_false','changed','became_false'])
        ctx.clock+=1;ctx.condition('a',False,enabled=False)
        ctx.clock+=1;self.assertNotIn('first_true',ctx.condition('a',True))
        ctx.reset_condition('a');self.assertIn('first_true',ctx.condition('a',True))

    def test_condition_compiles_and_only_fires_first_once(self):
        game,scene,_=world()
        data=graph([node('condition','event.condition',{'condition':True}),
                    node('set','variable.set',{'name':'x','value':10})],[link('condition','first_true','set','exec')])
        update=callback(data);update(scene,game,.1);ctx=scene._timecat_contexts['test']
        self.assertEqual(ctx.variables['x'],10);ctx.variables['x']=20
        update(scene,game,.1);self.assertEqual(ctx.variables['x'],20)

    def test_compiled_timeline_marker_and_interpolation(self):
        game,scene,_=world();definition=timeline()
        inner=definition['graph'];inner['nodes'] += [node('set','variable.set',{'name':'marker','value':True}),
            dict(node('track','timeline.interpolate'),value_type='number',keyframes=[{'id':'ka','time':0,'value':0},{'id':'kb','time':5,'value':10}]),
            node('update','timeline.update'),node('value','variable.set',{'name':'value'})]
        inner['links'] += [link('middle','exec','set','exec'),link('track','value','value','value'),link('update','exec','value','exec')]
        data=graph([node('start','event.initialize'),definition],[link('start','exec',definition['id'],'start')])
        initialize=callback(data,'initialize');update=callback(data)
        initialize(scene,game,0);update(scene,game,2.5);ctx=scene._timecat_contexts['test']
        self.assertTrue(ctx.variables['marker']);self.assertEqual(ctx.variables['value'],5)
        update(scene,game,2.5);self.assertEqual(ctx.variables['value'],10)

    def test_draw_cannot_mutate_and_data_cycles_rejected(self):
        data=graph([node('draw','event.draw'),node('set','variable.set',{'name':'x','value':1})],[link('draw','exec','set','exec')])
        game,scene,_=world()
        with self.assertRaisesRegex(RuntimeError,'Draw graphs'):callback(data,'draw')(scene,game,0)
        data=graph([node('a','math.add'),node('b','math.add')],[link('a','value','b','a'),link('b','value','a','a')])
        with self.assertRaisesRegex(ValueError,'Data cycle'):validate(data)

    def test_duplicate_inputs_nonfinite_colors_and_graph_ids(self):
        data=graph([node('a','value.number'),node('b','value.number'),node('c','math.add')],[link('a','value','c','a'),link('b','value','c','a')])
        with self.assertRaisesRegex(ValueError,'Multiple'):validate(data)
        with self.assertRaisesRegex(ValueError,'Invalid'):validate(graph([node('c','value.color',{'value':[math.nan,0,0]})],[]))
        data=graph([timeline()],[]);duplicate=duplicate_graph(data)
        self.assertNotEqual(data['nodes'][0]['id'],duplicate['nodes'][0]['id'])
        self.assertNotEqual(data['nodes'][0]['graph']['nodes'][0]['id'],duplicate['nodes'][0]['graph']['nodes'][0]['id'])

    def test_recursive_events_share_depth_and_instruction_limits(self):
        game,scene,_=world();data=graph([node('event','event.custom',{'name':'again'}),node('emit','event.emit',{'name':'again'})],[link('event','exec','emit','exec')])
        scene.handlers['test']=type('Handler',(),{'timecat_graph_again':staticmethod(callback(data,'again'))})
        with self.assertRaisesRegex(RuntimeError,'depth exceeded'):scene.handlers['test'].timecat_graph_again(scene,game,0)

    def test_visual_conversion_equivalence_for_conditional_color_and_geometry(self):
        from tools.visual_migration import Converter,ConversionError
        from types import SimpleNamespace
        source='''def draw(self, game, canvas):
    color = (116, 242, 170) if self.powered else (211, 107, 79)
    height = 6.6 * (1 - self.open_amount)
    canvas.rectangle(self.x, self.y, 5, height, color)
'''
        tree=ast.parse(source);namespace={};exec(compile(tree,'<original>','exec'),namespace)
        visual=Converter().draw_function(tree.body[0]);render=callback(visual,'draw')
        class Capture:
            def __init__(self):self.items=[]
            def rectangle(self,*args):self.items.append(tuple(tuple(v) if isinstance(v,list) else v for v in args))
        for powered in (True,False):
            for amount in (0,.25,.5,1):
                owner=SimpleNamespace(x=2,y=4,powered=powered,open_amount=amount)
                game,scene,_=world();original=Capture();converted=Capture()
                namespace['draw'](owner,game,original);render(scene,game,0,owner,converted)
                # The renderer's default opacity is explicitly supplied by nodes.
                self.assertEqual(original.items[0],converted.items[0][:-1]);self.assertEqual(converted.items[0][-1],1)
        with self.assertRaises(ConversionError):Converter().draw_function(ast.parse('def draw(self,game,canvas):\n    arbitrary()').body[0])

    def test_preview_replay_is_deterministic_and_preserves_authoring(self):
        from content.preview import TimelinePreview
        definition=timeline();inner=definition['graph']
        inner['nodes'].append(node('set','variable.set',{'name':'seen','value':True}));inner['links'].append(link('middle','exec','set','exec'))
        original=copy.deepcopy(definition)
        def factory():
            game,scene,_=world();return scene,game,None
        preview=TimelinePreview(definition,factory);preview.seek(3)
        self.assertTrue(preview.scene._timecat_contexts['test'].variables['seen'])
        preview.seek(1);self.assertNotIn('seen',preview.scene._timecat_contexts['test'].variables)
        preview.seek(3);self.assertTrue(preview.scene._timecat_contexts['test'].variables['seen'])
        self.assertEqual(definition,original);preview.close()

    def test_do_once_toggle_and_for_each_break(self):
        game,scene,_=world()
        data=graph([node('update','event.update'),node('once','control.do_once'),node('toggle','control.toggle')],
                   [link('update','exec','once','exec'),link('once','exec','toggle','exec')])
        update=callback(data);update(scene,game,.1);update(scene,game,.1)
        self.assertTrue(scene._timecat_contexts['test'].control_state['toggle'])
        data=graph([node('update','event.update'),node('loop','control.for_each',{'collection':[1,2,3]}),
                    node('set','variable.set',{'name':'last'}),node('break','control.break')],
                   [link('update','exec','loop','exec'),link('loop','body','set','exec'),link('loop','item','set','value'),link('set','exec','break','exec')])
        callback(data)(scene,game,.1);self.assertEqual(scene._timecat_contexts['test'].variables['last'],1)

    def test_camera_dialogue_and_input_controls_reuse_engine(self):
        from render import Camera
        from types import SimpleNamespace
        game,scene,_=world();game.camera=Camera(100,50)
        game.keyboard=SimpleNamespace(down=lambda key:key=='space');game.key_pressed=lambda key:key=='space'
        data=graph([node('tick','event.update'),node('move','camera.move',{'position':[8,12]}),
                    node('lock','input.enable',{'enabled':False}),node('dialogue','dialogue.show',{'speaker':'CAT','text':'Hello.'})],
                   [link('tick','exec','move','exec'),link('move','exec','lock','exec'),link('lock','exec','dialogue','exec')])
        callback(data)(scene,game,.1)
        self.assertEqual((game.camera.x,game.camera.y),(8,12));self.assertTrue(game.camera.node_locked)
        self.assertTrue(game.node_input_locked);self.assertEqual(scene.dialogue.lines,[('CAT','Hello.')])

    def test_random_is_evaluated_once_per_node_per_tick(self):
        game,scene,_=world()
        data=graph([node('update','event.update'),node('random','math.random',{'min':0,'max':1,'seed':42}),
                    node('a','variable.set',{'name':'a'}),node('b','variable.set',{'name':'b'})],
                   [link('update','exec','a','exec'),link('a','exec','b','exec'),link('random','value','a','value'),link('random','value','b','value')])
        update=callback(data);update(scene,game,.1);ctx=scene._timecat_contexts['test']
        self.assertEqual(ctx.variables['a'],ctx.variables['b']);previous=ctx.variables['a']
        update(scene,game,.1);self.assertNotEqual(previous,ctx.variables['a'])

    def test_debug_values_execution_and_breakpoints_are_node_specific(self):
        from content.graph import GraphBreakpoint
        game,scene,_=world();game._timecat_debug_enabled=True
        data=graph([node('tick','event.update'),node('value','value.number',{'value':7}),node('set','variable.set',{'name':'a'})],
                   [link('tick','exec','set','exec'),link('value','value','set','value')])
        callback(data)(scene,game,.1);ctx=scene._timecat_contexts['test']
        self.assertEqual(ctx.debug_values[('value','value')][1],7)
        self.assertEqual(ctx.debug_execution[-1][1],'set')
        data['nodes'][-1]['breakpoint']=True
        with self.assertRaisesRegex(GraphBreakpoint,'set'):callback(data)(scene,game,.1)

    def test_official_box_and_door_art_convert_with_exact_pixel_equivalence(self):
        from content.files import ROOT,read
        from content.ir import decode
        from tools.visual_migration import Converter
        from render import Canvas
        from types import SimpleNamespace
        import hashlib,json
        references=json.loads((ROOT/'tools/tests/fixtures/visual_art_reference.json').read_text())['frames']
        for name in ('box','door'):
            data=read(ROOT/'assets/entities'/(name+'.timecat'));tree=decode(data['logic'])
            if 'draw' in data.get('graph_overrides',[]):
                self.assertFalse(any(isinstance(n,ast.FunctionDef) and n.name=='draw' for n in tree.body))
                migrated=callback(data['graphs']['draw'],'draw')
            else:
                function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='draw')
                migrated=callback(Converter().draw_function(function),'draw')
            for enabled in (False,True):
                for variant in (False,True):
                    for amount in (0,.25,.5,1):
                        game,scene,_=world();scene.timeline='lab'
                        owner=SimpleNamespace(x=2,y=3,enabled=enabled,timebox=variant,trapped=not variant,
                            world=scene,timelines=('lab','moss') if enabled else ('moss',),powered=variant,broken=not variant,open_amount=amount)
                        after=Canvas(64,48,-2,-2,(0,0,0),.25);migrated(scene,game,0,owner,after)
                        digest=hashlib.sha256(bytes(c for row in after.pixels for pixel in row for c in pixel)).hexdigest()
                        self.assertEqual(digest,references[f'{name}:{int(enabled)}:{int(variant)}:{amount}'])

    def test_internal_condition_can_resume_a_paused_timeline(self):
        game,scene,_=world();definition=timeline();identifier=definition['id'];inner=definition['graph']
        inner['nodes'] += [node('pause','timeline.control',{'command':'pause'}),
            node('condition','event.condition',{'initial':'observe'}),node('ready','variable.get',{'name':'ready'}),
            node('resume','timeline.control',{'command':'resume'})]
        inner['links'] += [link('middle','exec','pause','exec'),link('ready','value','condition','condition'),link('condition','became_true','resume','exec')]
        data=graph([node('start','event.initialize'),definition],[link('start','exec',identifier,'start')])
        callback(data,'initialize')(scene,game,0);update=callback(data);update(scene,game,5)
        ctx=scene._timecat_contexts['test'];state=ctx.timelines[identifier]
        self.assertTrue(state.paused);self.assertEqual(state.time,2.5)
        ctx.variables['ready']=True;update(scene,game,.5)
        self.assertFalse(state.paused);self.assertEqual(state.time,3)


if __name__=='__main__':unittest.main()
