"""Fan behavior, drag drawing, scrolling, collision caching and pause presentation."""
import ast
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

from engine.game import Game
from engine.entities import Fan
from engine.mechanics import PuzzleWorld
from engine.render import Canvas,draw_entity
from engine.render.vector import TranslatedCanvas


def fan_world():
    game=Game(SimpleNamespace(down=lambda key:False),level_builder=lambda game:None)
    scene=SimpleNamespace(timeline='lab',game=game,active_data={'id':'fan_test'},handlers={})
    game.dungeon=scene
    scene.puzzles=PuzzleWorld(scene,game)
    return game,scene,scene.puzzles


class FanTests(unittest.TestCase):
    def test_running_fan_emits_directional_particles_and_stops_emitting_when_held(self):
        game,scene,world=fan_world();fan=Fan(world,100,10,direction=180,wind_power=120,wind_distance=30)
        game.add(fan)
        for _ in range(12):fan.update(game,.05)
        particles=[p for system in game.particle_systems for p in system.particles]
        self.assertGreater(len(particles),0)
        self.assertTrue(all(p.velocity_x<0 for p in particles))
        self.assertTrue(all(abs(p.velocity_y)<.001 for p in particles))
        self.assertTrue(all(p.lifetime<=2 for p in particles))
        count=len(particles);fan.signal=True
        for _ in range(12):fan.update(game,.05)
        self.assertEqual(sum(len(s.particles)for s in game.particle_systems),count)

    def test_held_signal_inverts_both_default_states_and_release_restores_them(self):
        for initial in (True,False):
            game,scene,world=fan_world()
            fan=Fan(world,100,10,initially_on=initial,direction=0)
            game.add(fan);game.player.x=115;game.player.y=10
            fan.update(game,.1);self.assertEqual(fan.active,initial)
            fan.signal=True;fan.update(game,.1);self.assertEqual(fan.active,not initial)
            phase=fan.phase
            fan.signal=False;fan.update(game,.1);self.assertEqual(fan.active,initial)
            self.assertEqual(fan.phase>phase,initial)

    def test_off_and_other_timeline_fans_emit_nothing(self):
        game,scene,world=fan_world()
        off=Fan(world,100,10,initially_on=False,timelines=['lab'])
        hidden=Fan(world,100,10,initially_on=True,timelines=['moss'])
        for _ in range(20):off.update(game,.1);hidden.update(game,.1)
        self.assertFalse(off.active);self.assertFalse(hidden.active)
        self.assertEqual(off.phase,0);self.assertEqual(hidden.phase,0)
        self.assertFalse(any(system.particles for system in game.particle_systems))
        scene.timeline='moss';hidden.enabled=True
        for _ in range(3):hidden.update(game,.1)
        particles=[p for system in game.particle_systems for p in system.particles]
        self.assertTrue(particles)
        self.assertTrue(all(tuple(p.editor_timelines)==('moss',) for p in particles))

    def test_wind_tears_a_box_free_only_inside_airflow(self):
        from engine.wind import apply_wind
        from engine.entities import Box
        game,scene,world=fan_world();fan=Fan(world,100,10,direction=0)
        box=Box(world,115,10);game.add(box);world.carried=box;box.carried=True
        apply_wind(game,fan,0,120,40,10,.1)
        self.assertIsNone(world.carried);self.assertFalse(box.carried)
        self.assertGreater(box.velocity_x,6)
        world.carried=box;box.carried=True;box.x=200
        apply_wind(game,fan,0,120,40,10,.1)
        self.assertIs(world.carried,box);self.assertTrue(box.carried)

    def test_wind_respects_direction_range_and_timeline(self):
        from engine.wind import apply_wind
        game,scene,world=fan_world();fan=Fan(world,100,10,direction=0)
        player=game.player;player.x=115;player.y=10
        self.assertEqual(apply_wind(game,fan,0,120,40,10,.1),1)
        self.assertGreater(player.velocity_x,0)
        player.velocity_x=0;player.x=80
        self.assertEqual(apply_wind(game,fan,0,120,40,10,.1),0)
        player.x=180
        self.assertEqual(apply_wind(game,fan,0,120,40,10,.1),0)
        player.x=115;fan.timelines=['moss']
        self.assertEqual(apply_wind(game,fan,0,120,40,10,.1),0)

    def test_node_wire_drives_signal_in_real_fan_graph(self):
        from engine.content.graph import compile_function
        from engine.content.levels import placement_graph
        game,scene,world=fan_world();fan=Fan(world,100,10,initially_on=False)
        plate=SimpleNamespace(pressed=True)
        world.level_objects.update(plate=plate,fan=fan)
        level={'objects':[{'id':'plate','name':'switch','type':'plate','x':0,'y':0},
            {'id':'fan','type':'actor','entity_class':'Fan','x':100,'y':10,'inputs':['switch']}]}
        graph=placement_graph(level);namespace={}
        function=compile_function(graph,'run',event='update')
        exec(compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),'<fan wires>','exec'),namespace)
        namespace['run'](scene,game,.1);fan.update(game,.1);self.assertTrue(fan.active)
        plate.pressed=False
        namespace['run'](scene,game,.1);fan.update(game,.1);self.assertFalse(fan.active)

    def test_fan_draws_at_placement_and_can_be_dragged(self):
        game,scene,world=fan_world();fan=Fan(world,100,10)
        background=(0,0,0)
        canvas=Canvas(40,30,90,0,background)
        draw_entity(game,fan,canvas)
        pixels={(x,y)for y,row in enumerate(canvas.pixels)for x,p in enumerate(row)if p!=background}
        self.assertTrue(pixels)
        shifted=Canvas(40,30,90,0,background)
        draw_entity(game,fan,TranslatedCanvas(shifted,5,3))
        moved={(x,y)for y,row in enumerate(shifted.pixels)for x,p in enumerate(row)if p!=background}
        self.assertEqual(moved,{(x+5,y+3)for x,y in pixels})

    def test_plant_selection_fits_plant(self):
        from editor.world_tools import bounds
        self.assertEqual(bounds({'type':'decoration','kind':'plant','x':967,'y':-27}),(967,-27,5,5))
        self.assertEqual(bounds({'type':'actor','entity_class':'Grass','x':0,'y':0}),(0,0,5,5))

    def test_collision_slice_cache_invalidates_on_geometry_changes(self):
        from engine.collisions import terrain_spans
        terrain=SimpleNamespace(points=[[0,0],[10,5]],bottom=-10,roughness=0,spans=Mock(return_value=[(0,10)]))
        game=SimpleNamespace(elapsed_time=0)
        terrain_spans(game,terrain,0);terrain_spans(game,terrain,0)
        self.assertEqual(terrain.spans.call_count,1)
        terrain.points[1][1]=6
        terrain_spans(game,terrain,0)
        self.assertEqual(terrain.spans.call_count,2)


class PauseTests(unittest.TestCase):
    def setUp(self):
        self.environment=patch.dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy');self.environment.start()
        import pygame
        self.pg=pygame;pygame.display.init();pygame.font.init()
        self.screen=pygame.display.set_mode((800,600))

    def tearDown(self):self.pg.quit();self.environment.stop()

    def test_pause_frame_presents_only_after_menu(self):
        from engine.render.render_pygame import PygameRenderer
        from engine.ui.pause_menu import PauseMenu
        game=SimpleNamespace(stage='hike',dungeon=None,preferences={})
        renderer=PygameRenderer(self.pg,self.screen)
        canvas=Canvas(80,36,0,0,(10,20,30))
        with patch.object(self.pg.display,'flip') as present:
            renderer.draw(game,canvas,'',present=False)
            PauseMenu(self.pg,game).draw(self.screen)
            present.assert_not_called()
            self.pg.display.flip();self.assertEqual(present.call_count,1)

    def test_pause_keyboard_resumes_and_mouse_opens_settings(self):
        from engine.ui.pause_menu import PauseMenu
        game=SimpleNamespace(preferences={});menu=PauseMenu(self.pg,game);menu.draw(self.screen)
        result=menu.process(self.pg.event.Event(self.pg.KEYDOWN,key=self.pg.K_ESCAPE))
        self.assertEqual(result,'resume')
        menu.process(self.pg.event.Event(self.pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons[1].center))
        self.assertTrue(menu.settings)
        self.assertIn('GPU rendering: On',menu.entries())

    def test_editor_palette_wheel_is_monotonic_over_thumbnail_images(self):
        from editor.native import Editor
        from engine.content.files import ROOT
        editor=Editor(self.pg,ROOT/'content/levels/level6.timecat',size=(1280,800))
        ui=editor.ui;offsets=[]
        for _ in range(25):
            ui.process(self.pg.event.Event(self.pg.MOUSEWHEEL,x=0,y=-1,pos=ui.palette_rect.center))
            ui.manager.update(.016);ui.update_palette_rows()
            offsets.append(-ui.palette_scroll.scrollable_container.relative_rect.y)
        self.assertEqual(offsets,sorted(offsets))
        self.assertGreater(offsets[-1],800)
        ui.process(self.pg.event.Event(self.pg.MOUSEWHEEL,x=0,y=1,pos=ui.palette_rect.center))
        ui.manager.update(.016)
        self.assertLess(-ui.palette_scroll.scrollable_container.relative_rect.y,offsets[-1])

    def test_editor_reuses_existing_window_without_resizing(self):
        from editor.native import Editor
        from engine.content.files import ROOT
        original=self.screen.get_size()
        with patch('editor.native.set_mode') as recreate:
            editor=Editor(self.pg,ROOT/'content/levels/level6.timecat',screen=self.screen)
        recreate.assert_not_called()
        self.assertIs(editor.screen,self.screen)
        self.assertEqual(editor.screen.get_size(),original)
        self.assertEqual(editor.game._timecat_debug_enabled,bool(editor._armed_breakpoints))

    def test_project_picker_preserves_window_size(self):
        from editor.project_picker import select_project
        picker=SimpleNamespace(running=False,quit_requested=False,result=None)
        with patch('editor.project_picker.ProjectPicker',return_value=picker),patch('editor.project_picker.set_mode') as resize:
            select_project(self.pg,self.screen)
        resize.assert_not_called()

    def test_saved_breakpoints_are_detected_inside_nested_cutscenes(self):
        from editor.debugging import has_breakpoints
        self.assertFalse(has_breakpoints({'graph':{'nodes':[{'id':'noop','op':'event.update'}]}}))
        self.assertTrue(has_breakpoints({'graph':{'nodes':[{'implementation':{'graphs':{'update':{'nodes':[{'breakpoint':True}]}}}}]}}))

    def test_game_session_reuses_window_and_does_not_quit_between_menus(self):
        from engine.render.render_pygame import _run_preview_session
        with patch('engine.render.render_pygame.create_game',return_value=SimpleNamespace()), \
             patch.object(self.pg.event,'get',return_value=[self.pg.event.Event(self.pg.QUIT)]), \
             patch('engine.render.render_pygame.set_mode') as recreate, \
             patch.object(self.pg,'quit') as shutdown:
            _run_preview_session(keep_window=True)
        recreate.assert_not_called();shutdown.assert_not_called()
        self.assertEqual(self.pg.display.get_surface().get_size(),(800,600))

    def test_grid_artwork_preserves_full_resolution_background_around_fan(self):
        import numpy as np
        from editor.scene_view import draw_artwork
        game,scene,world=fan_world();fan=Fan(world,10,2);world.level_objects['fan']=fan
        surface=self.pg.Surface((400,240))
        for x in range(400):self.pg.draw.line(surface,((x%2)*255,37,71),(x,0),(x,239))
        before=self.pg.surfarray.array3d(surface)
        game.camera=SimpleNamespace(x=0,y=-4,visible_width=40,visible_height=24)
        editor=SimpleNamespace(pg=self.pg,screen=surface,game=game,spatial=SimpleNamespace(drag=None),
            world_screen=lambda x,y:(x*10,240-(y+4)*10))
        self.assertTrue(draw_artwork(editor,surface.get_rect(),{'id':'fan','type':'actor','x':10,'y':2}))
        changed=np.any(before!=self.pg.surfarray.array3d(surface),axis=2)
        self.assertTrue(changed.any())
        self.assertFalse(changed[:90].any());self.assertFalse(changed[211:].any())

    def test_normal_game_does_not_activate_experimental_art(self):
        from engine.render.render_pygame import PygameRenderer
        game=Game(SimpleNamespace(down=lambda key:False))
        self.assertFalse(any(getattr(e,'native_visuals',False)for e in game.entities))
        canvas,hint=PygameRenderer(self.pg,self.screen).frame(game)
        self.assertIsInstance(canvas,Canvas)
        self.assertFalse(hasattr(canvas,'surface'))


if __name__=='__main__':unittest.main()
