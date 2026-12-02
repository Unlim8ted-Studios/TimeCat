"""Native workshop regressions for HTML-equivalent editing workflows."""
import copy
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')


class NativeWorkshopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pygame
        from content.files import ROOT
        from editor.native import Editor
        cls.pg=pygame
        cls.app=Editor(pygame,ROOT/'levels/level2.timecat',size=(1440,900))
        cls.original_project=cls.app.project
        cls.original=copy.deepcopy(cls.app.project.data)

    def setUp(self):
        app=self.app
        app.project=self.original_project;app.world_owner=app.project;app.stack=[];app.node_selection=set()
        app.project.data=copy.deepcopy(self.original);app.project.dirty=False
        app.group='graph';app.selected=None;app.object_id=None;app.selection=set()
        app.timeline_view='stacked';app.preview_timeline='moss';app.game_view=True
        app.nodes_visible=False;app.spatial.map=False;app.spatial.drag=None;app.snap=1
        app.ui.close();app.ui.build_toolbar();app.ui.refresh_panels(force=True)
        app.tick([],1/60)

    @classmethod
    def tearDownClass(cls):cls.pg.quit()

    def test_game_view_switch_changes_drawing_without_changing_content(self):
        app=self.app;before=copy.deepcopy(app.project.data)
        game_pixels=self.pg.image.tostring(app.screen,'RGB')
        camera=(app.game.camera.x,app.game.camera.y,app.game.camera.zoom)
        app.ui.toggle_game_view();app.tick([],1/60)
        self.assertNotEqual(game_pixels,self.pg.image.tostring(app.screen,'RGB'))
        self.assertEqual(camera,(app.game.camera.x,app.game.camera.y,app.game.camera.zoom))
        self.assertEqual(before,app.project.data)
        self.assertFalse(app.project.dirty)

    def test_stacked_timelines_share_world_coordinates(self):
        app=self.app
        (present,_),(past,_)=app.world_panes()
        a=app.pick_world((present.x+100,present.y+50))
        b=app.pick_world((past.x+100,past.y+50))
        self.assertAlmostEqual(a[0],b[0]);self.assertAlmostEqual(a[1],b[1],delta=.5)
        self.assertEqual(app.preview_timeline,'lab')

    def test_node_panel_is_toggleable_and_connections_drag_between_sockets(self):
        app=self.app;app.ui.toggle_nodes()
        self.assertTrue(app.nodes_visible)
        nodes=[{'id':'input','op':'value.boolean','inputs':{'value':True},'editor':{'x':0,'y':0}},
               {'id':'and','op':'logic.and','editor':{'x':330,'y':0}}]
        app.project.data['graph']={'nodes':nodes,'links':[]}
        source=app.socket_positions(nodes[0],app.node_rect(nodes[0]),True)['value']
        target=app.socket_positions(nodes[1],app.node_rect(nodes[1]),False)['a']
        app.handle(self.pg.event.Event(self.pg.MOUSEBUTTONDOWN,button=1,pos=source))
        app.handle(self.pg.event.Event(self.pg.MOUSEBUTTONUP,button=1,pos=target))
        self.assertEqual(app.graph()['links'][0]['from'],['input','value'])
        self.assertEqual(app.graph()['links'][0]['to'],['and','a'])

    def test_inspector_does_not_drop_lower_properties(self):
        app=self.app
        keys={key for key,_,_,_ in app.ui.field_actions.values()}
        self.assertIn('checkpoint_x',keys);self.assertIn('checkpoint_y',keys)
        self.assertTrue(any(key.startswith('ref:') for key in keys))

    def test_library_keeps_current_world_context(self):
        from content.files import ROOT
        app=self.app;identifier=app.project.level['id']
        app.open_path(ROOT/'levels/_story_chase.timecat')
        self.assertEqual(app.display_level['id'],identifier)
        app.game_view=False;app.tick([],1/60)
        self.assertEqual(app.display_level['id'],identifier)
        app.activate_world();self.assertEqual(app.project.level['id'],identifier)

    def test_entity_nodes_expose_public_properties_and_piston_input(self):
        app=self.app
        app._port_stamp=app._entity_stamp
        app._port_definitions={'Custom':{'properties':{'strength':{'type':'number'},'game':{'type':'any'}}}}
        node={'id':'custom','op':'entity.instance','definition':'Custom'}
        self.assertEqual(app.node_ports(node)['strength'],'number')
        self.assertNotIn('game',app.node_ports(node))
        piston={'id':'piston','op':'entity.instance','definition':'piston'}
        self.assertEqual(app.node_ports(piston)['signal'],'boolean')
        self.assertEqual(app.node_ports(piston,True)['powered'],'boolean')
        app._port_stamp=None

    def test_reopening_follows_game_without_discarding_drafts(self):
        app=self.app;old=app.project;old.checkpoint()
        app.follow_game(SimpleNamespace(dungeon=SimpleNamespace(active_data={'id':'timebox'})))
        self.assertEqual(app.display_level['id'],'timebox')
        self.assertIs(app.projects[old.path.resolve()],old)
        self.assertTrue(old.dirty)

    def test_graph_copy_paste_retains_internal_connections(self):
        app=self.app;app.focus='nodes'
        app.project.data['graph']={'nodes':[{'id':'a','op':'value.boolean','inputs':{'value':True}},{'id':'b','op':'logic.not'}],
                                   'links':[{'from':['a','value'],'to':['b','value']}]}
        app.node_selection={'a','b'};app.copy_nodes();app.paste_nodes()
        graph=app.graph();self.assertEqual(len(graph['nodes']),4);self.assertEqual(len(graph['links']),2)
        self.assertNotEqual(graph['links'][0],graph['links'][1])
        self.assertEqual(len({node['id'] for node in graph['nodes']}),4)

    def test_artwork_retains_both_timeline_drafts_and_instance_scope(self):
        from editor.art_canvas import ArtCanvas
        app=self.app;record=next(r for r in app.project.level['objects'] if r['type']=='door')
        app.spatial.select(record);art=ArtCanvas(app.ui,record)
        art.switch_artwork(record,'lab')
        self.assertIn((record['id'],'moss'),art.drafts)
        with patch('editor.python_artwork.save_artwork') as save,patch('editor.python_artwork.replace_class_artwork') as replace:
            art.apply()
        self.assertEqual(save.call_count,2);replace.assert_not_called()
        self.assertTrue(record['artwork_past'].startswith('ArtEdited'))
        self.assertTrue(record['artwork_present'].startswith('ArtEdited'))
        self.assertTrue(art.closed)

    def test_list_and_thumbnail_palette_are_both_available(self):
        app=self.app
        self.assertTrue(app.ui.palette_tiles)
        app.ui.palette_mode='List';app.ui.refresh_panels(force=True)
        self.assertIsNotNone(app.ui.entity_list)
        app.ui.palette_mode='Thumbnails';app.ui.refresh_panels(force=True)
        self.assertTrue(app.ui.palette_tiles)

    def test_wire_routes_survive_endpoint_move(self):
        app=self.app
        plate={'id':'p','type':'plate','name':'p','x':0,'y':0}
        door={'id':'d','type':'door','x':30,'y':0}
        wire={'id':'w','type':'wire','source':'p','target':'d','x':0,'y':0,'route':[[4.5,0],[4.5,-3],[32.5,-3],[32.5,0]]}
        app.project.level['objects']=[plate,door,wire]
        plate['x']=10;app.spatial.sync_routes()
        self.assertEqual(wire['route'][0],[14.5,0])
        self.assertEqual(wire['route'][1:-1],[[4.5,-3],[32.5,-3]])
        self.assertEqual(len(app.project.level['objects']),3)

    def test_toolbar_actions_remain_within_window(self):
        app=self.app
        for width,height in [(900,600),(1280,720),(1600,1000)]:
            app.screen=self.pg.display.set_mode((width,height));app.ui.manager.set_window_resolution((width,height));app.ui.build_toolbar()
            for button in app.ui.buttons:
                self.assertGreaterEqual(button.rect.left,0)
                self.assertLessEqual(button.rect.right,width)
                self.assertLessEqual(button.rect.bottom,app.toolbar_bottom)
        app.screen=self.pg.display.set_mode((1440,900));app.ui.manager.set_window_resolution((1440,900))

    def test_new_object_defaults_include_terrain_and_timeline(self):
        from editor.object_factory import make_object
        terrain=make_object({'kind':'terrain'},20,0,'lab',self.app.project.level)
        self.assertEqual(len(terrain['points']),4)
        self.assertEqual(terrain['timelines'],['lab'])
        box=make_object({'kind':'box','timebox':True},20,0,'moss',self.app.project.level)
        self.assertTrue(box['timebox']);self.assertEqual(box['timeline'],'moss')


class TitleEditorTests(unittest.TestCase):
    def test_graphical_title_opens_editor_on_existing_display(self):
        import pygame
        from title_screen import TitleMenu
        from render.render_pygame import run_preview
        menu=TitleMenu(profile={'settings':{},'saves':{}});menu.index=3;menu.key('enter')
        self.assertTrue(menu.done);self.assertEqual(menu.result['action'],'editor')
        with patch('title_screen.pygame_title',return_value=menu.result),patch('editor.native.run_in_window') as open_editor:
            run_preview(show_title=True)
        self.assertEqual(open_editor.call_count,1)
        self.assertIs(open_editor.call_args.args[0],pygame)

    def test_native_workshop_is_the_default_launcher(self):
        from editor.__main__ import main
        with patch('editor.native.main') as launch:
            main(['--smoke-frames','1'])
        launch.assert_called_once_with(['--smoke-frames','1'])

    def test_terminal_playtest_uses_selected_level_timeline_and_spawn(self):
        from editor.playtest import launch_terminal
        from content.files import ROOT
        project=SimpleNamespace(path=ROOT/'levels/level2.timecat')
        with patch('subprocess.Popen') as launch:
            launch_terminal(project,{'id':'timebox'},'lab',[20,5])
        command=launch.call_args.args[0];environment=launch.call_args.kwargs['env']
        self.assertIn('--terminal',command)
        self.assertEqual(environment['ASCIICAT_EDITOR_LEVEL'],'timebox')
        self.assertEqual(environment['ASCIICAT_EDITOR_TIMELINE'],'lab')
        self.assertEqual(environment['ASCIICAT_EDITOR_SPAWN'],'[20, 5]')

    def test_terminal_editor_entry_is_inactive_and_labelled(self):
        from title_screen import TitleMenu
        menu=TitleMenu(terminal=True,profile={'settings':{},'saves':{}});menu.index=3;menu.key('enter')
        self.assertFalse(menu.done);self.assertIn('graphical only',menu.entries()[3])
