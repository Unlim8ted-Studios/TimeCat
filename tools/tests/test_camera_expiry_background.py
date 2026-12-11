"""Timed camera releases and background transitions preserve framing and pixels."""
import unittest
from types import SimpleNamespace
from engine.render import Canvas
from engine.render.background_transition import transition
from engine.camera_triggers import update,respawn


class TimedCameraTests(unittest.TestCase):
    def test_expiry_eases_out_even_when_latched(self):
        from tools.tests.test_camera_triggers import CameraTriggerTests
        game,region=CameraTriggerTests().make_game()
        region.disable_after=.5;region.restore_on_exit=False
        region.transition_seconds=.5
        for _ in range(4):update(game,.1)
        before=game.camera.zoom;self.assertGreater(before,1)
        update(game,.1)
        self.assertTrue(region._camera_expired)
        self.assertGreater(game.camera.zoom,1);self.assertLess(game.camera.zoom,before)
        for _ in range(20):update(game,.1)
        self.assertAlmostEqual(game.camera.zoom,1,places=3)
        game.player.x=100;update(game,.1);game.player.x=5;update(game,.1)
        self.assertTrue(region._camera_expired)
        respawn(game);self.assertFalse(region._camera_expired)

    def test_handoff_from_absolute_to_follow_keeps_outgoing_displacement(self):
        from tools.tests.test_camera_triggers import CameraTriggerTests
        from engine.entities import CameraTrigger
        game,first=CameraTriggerTests().make_game()
        base_x,base_y=game.camera.x,game.camera.y
        first.affect_position=True;first.affect_size=False
        first.target_x=100;first.target_y=100
        update(game,0,instant=True);old_x=game.camera.x;old_y=game.camera.y
        second=CameraTrigger(None,90,0,transition_seconds=0,affect_size=False)
        game.entities.append(second);game.player.x=100
        dx,dy=game.camera._region_applied_offset
        game.camera.x-=dx;game.camera.y-=dy  # normal follow before region effects
        update(game,.016)
        self.assertGreater(game.camera.x,0);self.assertLess(game.camera.x,old_x)
        self.assertGreater(game.camera.y,0);self.assertLess(game.camera.y,old_y)
        for _ in range(80):
            dx,dy=game.camera._region_applied_offset
            game.camera.x-=dx;game.camera.y-=dy
            update(game,.016)
        self.assertAlmostEqual(game.camera.x,base_x,places=3)
        self.assertAlmostEqual(game.camera.y,base_y,places=3)

    def test_zero_duration_remains_active(self):
        from tools.tests.test_camera_triggers import CameraTriggerTests
        game,region=CameraTriggerTests().make_game()
        region.disable_after=0
        update(game,100)
        self.assertEqual(game.camera.zoom,2)
        self.assertFalse(getattr(region,'_camera_expired',False))


class BackgroundTransitionTests(unittest.TestCase):
    def test_room_change_fades_only_background_and_finishes(self):
        scene=SimpleNamespace(active_data={'id':'a'},timeline='moss')
        game=SimpleNamespace(elapsed_time=0)
        a=Canvas(4,4,0,0,(20,20,20));transition(scene,game,a)
        a.pixels[0][0]=(255,0,0)  # foreground drawn after the snapshot
        scene.active_data={'id':'b'}
        b=Canvas(4,4,0,0,(100,100,100));transition(scene,game,b)
        self.assertEqual(b.pixels[0][0],(20,20,20))
        game.elapsed_time=.35;c=Canvas(4,4,0,0,(100,100,100));transition(scene,game,c)
        self.assertEqual(c.pixels[0][0],(60,60,60))
        game.elapsed_time=.8;d=Canvas(4,4,0,0,(100,100,100));transition(scene,game,d)
        self.assertEqual(d.pixels[0][0],(100,100,100))
        self.assertIsNone(scene._background_fade)

    def test_pan_does_not_stretch_old_background_and_dates_switch_cleanly(self):
        scene=SimpleNamespace(active_data={'id':'a'},timeline='moss');game=SimpleNamespace(elapsed_time=0)
        a=Canvas(4,2,0,0,(20,20,20));a.pixels[0][2]=(50,50,50);transition(scene,game,a)
        scene.active_data={'id':'b'};b=Canvas(4,2,2,0,(100,100,100));transition(scene,game,b)
        self.assertEqual(b.pixels[0][0],(50,50,50));self.assertEqual(b.pixels[0][-1],(100,100,100))
        scene.timeline='lab';c=Canvas(4,2,2,0,(200,200,200));transition(scene,game,c)
        self.assertEqual(c.pixels[0][0],(200,200,200))

if __name__=='__main__':unittest.main()
