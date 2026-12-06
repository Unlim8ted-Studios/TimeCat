"""Camera regions zoom without becoming colliders or overriding cinematics."""
import unittest
from types import SimpleNamespace
from engine.camera_triggers import update
from render import Camera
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
        game.entities.append(other);update(game,.1);self.assertEqual(game.camera.zoom,3)
        game.cutscene=object();other.zoom=4;update(game,.1);self.assertEqual(game.camera.zoom,3)
        self.assertFalse(region.solid)
    def test_region_resizing_updates_real_dimensions(self):
        record={'type':'actor','entity_class':'CameraTrigger','x':0,'y':0,'settings':{'width':25,'height':20}}
        resize_object(record,40,30)
        self.assertEqual(record['settings'],{'width':40,'height':30})

if __name__=='__main__':unittest.main()
