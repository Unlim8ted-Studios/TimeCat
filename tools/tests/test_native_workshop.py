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
        from engine.content.files import ROOT
        from editor.native import Editor
        cls.pg=pygame
        cls.app=Editor(pygame,ROOT/'content/levels/level2.timecat',size=(1440,900))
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

    def test_coordinate_edit_uses_geometry_undo_without_copying_story(self):
        from editor.project import LevelSnapshot
        class NoCopy:
            def __deepcopy__(self,memo):raise AssertionError('A coordinate edit must not copy the story graphs')
        app=self.app;marker=NoCopy();app.project.data['logic']={'large_story':marker}
        record=app.project.level['objects'][0];app.object_id=record['id'];app.selection={record['id']}
        app.ui.refresh_panels()
        entry=next(entry for entry,(key,value,target,node) in app.ui.field_actions.items() if key=='x' and target is not None)
        original=record['x'];text=str(original+.5);entry.set_text(text)
        with patch.object(app,'rebuild'):
            app.ui.apply_field(SimpleNamespace(ui_element=entry,text=text))
        self.assertIsInstance(app.project.history[-1],LevelSnapshot)
        app.project.undo()
        restored=next(item for item in app.project.level['objects'] if item['id']==record['id'])
        self.assertEqual(restored['x'],original)
        self.assertIs(app.project.data['logic']['large_story'],marker)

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

    def test_mouse_motion_coalescing_preserves_click_order_and_deltas(self):
        app=self.app;pg=self.pg
        events=[pg.event.Event(pg.MOUSEMOTION,pos=(250,200),rel=(1,2),buttons=(0,0,0)),
                pg.event.Event(pg.MOUSEMOTION,pos=(253,204),rel=(3,4),buttons=(0,0,0)),
                pg.event.Event(pg.KEYDOWN,key=pg.K_a,mod=0),
                pg.event.Event(pg.MOUSEMOTION,pos=(256,207),rel=(3,3),buttons=(0,0,0))]
        with patch.object(app.ui,'process',return_value=False),patch.object(app,'handle') as handle:
            app.tick(events,1/60)
        received=[call.args[0] for call in handle.call_args_list]
        self.assertEqual(len(received),3)
        self.assertEqual(received[0].rel,(4,6));self.assertEqual(received[0].pos,(253,204))
        self.assertEqual(received[1].type,pg.KEYDOWN)
        self.assertEqual(received[2].rel,(3,3))

    def test_world_map_double_click_enters_room_without_dirtying_it(self):
        app=self.app;spatial=app.spatial;spatial.toggle_map()
        data=app.project.level;point=spatial.map_screen(data['left']+10,data['floor']+20)
        before=len(app.project.history)
        spatial.process(self.pg.event.Event(self.pg.MOUSEBUTTONDOWN,pos=point,button=1,clicks=1))
        spatial.process(self.pg.event.Event(self.pg.MOUSEBUTTONUP,pos=point,button=1))
        self.assertEqual(len(app.project.history),before);self.assertFalse(app.project.dirty)
        spatial.process(self.pg.event.Event(self.pg.MOUSEBUTTONDOWN,pos=point,button=1,clicks=2))
        self.assertFalse(spatial.map)

    def test_room_move_undo_never_copies_story_graph(self):
        app=self.app
        class NoCopy:
            def __deepcopy__(self,memo):raise AssertionError('Room movement must not copy story implementation')
        marker=NoCopy();app.project.data['logic']={'large_story':marker}
        left=app.project.level['left']
        app.project.checkpoint_level();app.project.level['left']+=10
        app.project.undo();self.assertEqual(app.project.level['left'],left)
        app.project.redo();self.assertEqual(app.project.level['left'],left+10)
        self.assertIs(app.project.data['logic']['large_story'],marker)

    def test_room_drag_with_nodes_open_keeps_story_lazy(self):
        from editor.project import Project
        app=self.app;spatial=app.spatial;spatial.toggle_map()
        path=next(path for path,data in spatial.sections() if data['id']=='archive')
        project=Project(path,geometry_only=True)
        app.projects[path.resolve()]=project;app.project=project;app.world_owner=project
        app.nodes_visible=True;spatial.drag=('section',copy.deepcopy(project.level),(0,0),False)
        app.draw()
        self.assertFalse(project._materialized)

    def test_world_map_uses_cached_files_and_draws_level_interiors(self):
        app=self.app;spatial=app.spatial
        spatial.toggle_map();spatial.sections(force=True)
        with patch('editor.world_tools.read',side_effect=AssertionError('Map redraw must not parse level files')):
            for _ in range(5):spatial.sections()
        app.project.level['objects']=[{'id':'solid','type':'block','x':10,'y':0,'width':5,'height':5},
                                      {'id':'crate','type':'box','x':30,'y':0,'width':5,'height':5},
                                      {'id':'cable','type':'wire','x':20,'y':0,'route':[[20,0],[20,10],[30,10]]}]
        spatial._map_geometry={};spatial.map_zoom=4;spatial.map_origin=[0,-20]
        app.draw()
        def sample(x,y):return tuple(app.screen.get_at(tuple(map(round,spatial.map_screen(x,y)))))[:3]
        self.assertEqual(sample(12.5,2.5),(123,146,149))
        self.assertEqual(sample(32.5,2.5),(197,162,105))
        self.assertEqual(sample(25,10),(119,169,155))

    def test_palette_virtualizes_offscreen_items(self):
        app=self.app;ui=app.ui
        ui.palette_mode='Thumbnails';ui.refresh_panels(force=True)
        self.assertLessEqual(len(ui.palette_tiles),2*(int(ui.palette_rect.h)//77+4))
        ui.palette_scroll.scrollable_container.set_relative_position((0,-770))
        ui.update_palette_rows()
        self.assertGreaterEqual(ui.palette_range[0],18)
        self.assertLessEqual(len(ui.palette_tiles),2*(int(ui.palette_rect.h)//77+4))

    def test_world_map_drag_does_not_rebuild_engine_and_preserves_routes(self):
        app=self.app;spatial=app.spatial;spatial.toggle_map()
        original=copy.deepcopy(app.project.level);start=app.regions()[0].center
        spatial.drag=('section',original,spatial.map_point(start))
        old_wire=next((r for r in original['objects'] if r.get('route')),None)
        destination=(start[0]+20,start[1]-10)
        with patch.object(app,'rebuild') as rebuild:
            spatial.process(self.pg.event.Event(self.pg.MOUSEMOTION,pos=destination,rel=(20,-10),buttons=(1,0,0)))
            spatial.process(self.pg.event.Event(self.pg.MOUSEBUTTONUP,pos=destination,button=1))
        rebuild.assert_not_called()
        moved=app.project.level;dx=moved['left']-original['left'];dy=moved['floor']-original['floor']
        self.assertEqual(moved['checkpoint'],[original['checkpoint'][0]+dx,original['checkpoint'][1]+dy])
        if old_wire:
            wire=next(r for r in moved['objects'] if r['id']==old_wire['id'])
            self.assertEqual(wire['route'],[[x+dx,y+dy] for x,y in old_wire['route']])
        self.assertTrue(app._preview_dirty)

    def test_library_keeps_current_world_context(self):
        from engine.content.files import ROOT
        app=self.app;identifier=app.project.level['id']
        app.open_path(ROOT/'content/levels/_story_chase.timecat')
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


    def type_into(self,entry,text):
        pg=self.pg;app=self.app;pos=entry.rect.center
        app.tick([pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=pos),pg.event.Event(pg.MOUSEBUTTONUP,button=1,pos=pos)],.016)
        self.assertTrue(entry.is_focused)
        for char in text:
            app.tick([pg.event.Event(pg.KEYDOWN,key=ord(char),unicode=char,mod=0)],.016)
            app.tick(pg.event.get(),.016)

    def test_search_fields_accept_real_clicks_and_keystrokes(self):
        app=self.app
        self.type_into(app.ui.entity_search,'piston')
        self.assertEqual(app.ui.entity_filter,'piston')
        self.assertTrue(app.ui.palette_entries)
        self.assertTrue(all('piston' in entry['label'].casefold() for entry in app.ui.palette_entries))
        query=app.project.level['objects'][0]['type']
        self.type_into(app.ui.object_search,query)
        self.assertEqual(app.ui.object_filter,query)
        self.assertTrue(app.ui.object_labels)
        self.assertTrue(all(query in label.casefold() for label in app.ui.object_labels))

    def test_node_and_docs_search_accept_real_clicks(self):
        app=self.app;app.palette='nodes';app.ui.open_palette()
        self.type_into(app.ui.palette_search,'logic and')
        self.assertIn('logic.and',app.palette_items())
        app.ui.close();app.ui.open_docs()
        self.type_into(app.ui.docs.search,'cutscene')
        self.assertTrue(app.ui.docs.pages)
        app.ui.docs.close()


class MapCacheTests(unittest.TestCase):
    def test_external_edits_and_live_undo_invalidate_cached_geometry(self):
        import tempfile
        from pathlib import Path
        from engine.content.files import write
        from editor.world_tools import SpatialTools
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'content/levels/level1.timecat';path.parent.mkdir(parents=True)
            level={'id':'test','name':'Room','left':0,'right':100,'floor':0,'checkpoint':[10,0],
                   'objects':[{'id':'box','type':'box','x':20,'y':0}]}
            document={'format':'timecat','version':1,'kind':'level','level':level}
            write(path,document)
            editor=SimpleNamespace(project=SimpleNamespace(path=path),projects={},world_owner=None)
            tools=SpatialTools(editor)
            first=tools.sections(force=True)[0][1]
            self.assertEqual(tools.section_bounds(first)[0],0)
            document['level']['objects'][0]['x']=-25;write(path,document)
            second=tools.sections(force=True)[0][1]
            self.assertEqual(tools.section_bounds(second)[0],-25)
            live=SimpleNamespace(level=copy.deepcopy(second))
            editor.projects[path.resolve()]=live
            self.assertIs(tools.sections()[0][1],live.level)
            live.level=copy.deepcopy(first)
            self.assertIs(tools.sections()[0][1],live.level)
            self.assertEqual(tools.section_bounds(live.level)[0],0)



class TitleEditorTests(unittest.TestCase):
    def test_graphical_title_opens_editor_on_existing_display(self):
        import pygame
        from engine.ui.title_screen import TitleMenu
        from engine.render.render_pygame import run_preview
        menu=TitleMenu(profile={'settings':{},'saves':{}});menu.index=3;menu.key('enter')
        self.assertTrue(menu.done);self.assertEqual(menu.result['action'],'editor')
        with patch('engine.ui.title_screen.pygame_title',return_value=menu.result),patch('editor.native.run_in_window') as open_editor:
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
        from engine.content.files import ROOT
        project=SimpleNamespace(path=ROOT/'content/levels/level2.timecat')
        with patch('subprocess.Popen') as launch:
            launch_terminal(project,{'id':'timebox'},'lab',[20,5])
        command=launch.call_args.args[0];environment=launch.call_args.kwargs['env']
        self.assertIn('--terminal',command)
        self.assertEqual(environment['ASCIICAT_EDITOR_LEVEL'],'timebox')
        self.assertEqual(environment['ASCIICAT_EDITOR_TIMELINE'],'lab')
        self.assertEqual(environment['ASCIICAT_EDITOR_SPAWN'],'[20, 5]')

    def test_terminal_editor_entry_is_inactive_and_labelled(self):
        from engine.ui.title_screen import TitleMenu
        menu=TitleMenu(terminal=True,profile={'settings':{},'saves':{}});menu.index=3;menu.key('enter')
        self.assertFalse(menu.done);self.assertIn('graphical only',menu.entries()[3])
