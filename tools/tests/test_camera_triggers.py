"""Camera regions zoom without becoming colliders or overriding cinematics."""
import unittest
from types import SimpleNamespace
from engine.camera_triggers import update
from engine.render import Camera
from editor.world_tools import resize_object

class CameraTriggerTests(unittest.TestCase):
    def make_game(self):
        from engine.entities import CameraTrigger
        region=CameraTrigger(None,0,0,zoom=2,transition_seconds=0)
        camera=Camera(80,36)
        game=SimpleNamespace(camera=camera,cutscene=None,dungeon=SimpleNamespace(timeline='moss'),entities=[region],player=SimpleNamespace(x=5,y=5,width=4,height=5))
        return game,region
    def test_enter_exit_and_latched_zoom(self):
        game,region=self.make_game();update(game,.1);self.assertEqual(game.camera.zoom,2)
        game.player.x=100;update(game,.1);self.assertEqual(game.camera.zoom,1)
        region.restore_on_exit=False;game.player.x=5;update(game,.1)
        game.player.x=100;update(game,.1);self.assertEqual(game.camera.zoom,2)
    def test_priority_smoothing_timeline_and_cinematic(self):
        from engine.entities import CameraTrigger
        game,region=self.make_game();region.transition_seconds=1
        update(game,.05);self.assertGreater(game.camera.zoom,1);self.assertLess(game.camera.zoom,2)
        other=CameraTrigger(None,0,0,zoom=3,transition_seconds=0,priority=10)
        game.entities.append(other);update(game,.1);self.assertGreater(game.camera.zoom,1);self.assertLess(game.camera.zoom,3)
        before=game.camera.zoom
        game.cutscene=object();other.zoom=4;update(game,.1);self.assertEqual(game.camera.zoom,before)
        self.assertFalse(region.solid)
    def test_region_resizing_updates_real_dimensions(self):
        record={'type':'actor','entity_class':'CameraTrigger','x':0,'y':0,'settings':{'width':25,'height':20}}
        resize_object(record,40,30)
        self.assertEqual(record['settings'],{'width':40,'height':30})

    def test_target_rectangle_can_change_both_size_and_position(self):
        game,region=self.make_game()
        region.target_x=100;region.target_y=200;region.target_width=160;region.target_height=72
        region.affect_position=True
        update(game,.1)
        self.assertEqual(game.camera.zoom,2)
        self.assertAlmostEqual(game.camera.x,100);self.assertAlmostEqual(game.camera.y,200)

    def test_position_only_and_size_only_are_independent(self):
        game,region=self.make_game()
        region.target_x=100;region.target_y=200;region.target_width=160;region.target_height=72
        region.affect_position=True;region.affect_size=False
        update(game,.1)
        self.assertEqual(game.camera.zoom,1)
        self.assertEqual((game.camera.x,game.camera.y),(140,218))
        game,region=self.make_game();region.target_x=100;region.target_y=200
        region.target_width=160;region.target_height=72;region.affect_position=False
        update(game,.1)
        self.assertEqual(game.camera.zoom,2);self.assertLess(game.camera.x,0)

    def test_visual_target_edits_leave_activation_region_unchanged(self):
        from editor.camera_boxes import edit,target_bounds
        from editor.world_tools import translate
        record={'id':'camera','type':'actor','entity_class':'CameraTrigger','x':10,'y':20,'settings':{'width':25,'height':20,'target_x':0,'target_y':0,'target_width':80,'target_height':36}}
        edit(record,target_bounds(record),(0,0),(100,50),'right top')
        self.assertEqual(target_bounds(record),(0,0,100,50))
        self.assertEqual((record['x'],record['y'],record['settings']['width'],record['settings']['height']),(10,20,25,20))
        edit(record,target_bounds(record),(0,0),(5,7),'move')
        self.assertEqual(target_bounds(record),(5,7,100,50))
        translate(record,10,-2);self.assertEqual(target_bounds(record),(15,5,100,50))

    def test_shake_only_region_axes_and_exit(self):
        game,region=self.make_game()
        region.affect_size=False;region.affect_position=False
        region.affect_shake=True;region.shake_strength=.8;region.shake_speed=7
        region.shake_vertical=False
        update(game,.02)
        self.assertEqual(game.camera.zoom,1)
        self.assertNotEqual(game.camera._region_shake[0],0)
        self.assertEqual(game.camera._region_shake[1],0)
        self.assertLessEqual(abs(game.camera._region_shake[0]),.8)
        canvas=game.camera.create_canvas((0,0,0))
        self.assertAlmostEqual(canvas.x,game.camera.x+game.camera._region_shake[0],delta=game.camera.zoom/2)
        game.player.x=100;update(game,.02)
        self.assertEqual(game.camera._region_shake,(0,0))

    def test_shake_smooths_and_cinematic_suppresses_it(self):
        game,region=self.make_game();region.transition_seconds=.6
        region.affect_size=False;region.affect_shake=True;region.shake_strength=1
        update(game,.02)
        self.assertGreater(game.camera._region_state['shake'],0)
        self.assertLess(game.camera._region_state['shake'],1)
        game.cutscene=object();update(game,.02)
        self.assertEqual(game.camera._region_shake,(0,0))

    def test_exit_does_not_smooth_normal_vertical_follow_a_second_time(self):
        game,region=self.make_game();region.transition_seconds=1
        region.affect_position=True;region.affect_size=False
        update(game,.1)
        state=game.camera._region_state
        state['position_y']=0;state['applied_offset']=(0,0)
        game.player.x=100;game.camera.y=20
        update(game,1/60)
        self.assertEqual(game.camera.y,20)
        self.assertNotIn('position_y',game.camera._region_state or {})

    def test_respawn_settles_trigger_before_screen_is_uncovered(self):
        from engine.camera_triggers import respawn
        game,region=self.make_game();region.transition_seconds=3;region.affect_position=True
        region.target_x=100;region.target_y=200;region.target_width=160;region.target_height=72
        update(game,.1)
        respawn(game)
        self.assertAlmostEqual(game.camera.zoom,2)
        self.assertAlmostEqual(game.camera.x,100);self.assertAlmostEqual(game.camera.y,200)
        game.camera.x=game.player.x-game.camera.visible_width*.36;game.camera.y=game.player.y-8
        update(game,.1)
        self.assertAlmostEqual(game.camera.x,100);self.assertAlmostEqual(game.camera.y,200)
        self.assertEqual(game.camera._region_state['baseline'],1)

if __name__=='__main__':unittest.main()
