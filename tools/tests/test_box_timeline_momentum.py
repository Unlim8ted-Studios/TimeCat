"""Box momentum clears only when a timeline switch actually succeeds."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world

class BoxTimelineMomentumTests(unittest.TestCase):
    def world(self):
        game,scene,world=fan_world();scene.timeline='moss';scene.can_time_travel=lambda:True
        game.player.x=-50;game.player.y=20
        return game,scene,world
    def test_present_fan_height_does_not_change_past_and_momentum_clears(self):
        game,scene,world=self.world();box=world.box(100,10)
        box.positions={'lab':(100,10),'moss':(100,30)}
        box.y=30;box.velocity_x=12;box.velocity_y=25
        self.assertTrue(world.switch())
        self.assertEqual((box.x,box.y),(100,10))
        self.assertEqual((box.velocity_x,box.velocity_y),(0,0))
        box.velocity_x=-10;box.velocity_y=15
        self.assertTrue(world.switch())
        self.assertEqual((box.velocity_x,box.velocity_y),(0,0))
    def test_blocked_switch_preserves_box_momentum(self):
        game,scene,world=self.world();box=world.box(100,10)
        world.block(-55,15,20,20,timelines=['lab'])
        box.velocity_x=12;box.velocity_y=25
        self.assertFalse(world.switch())
        self.assertEqual((box.velocity_x,box.velocity_y),(12,25))
        self.assertEqual(scene.timeline,'moss')

if __name__=='__main__':unittest.main()
