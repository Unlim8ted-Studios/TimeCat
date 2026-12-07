"""Bounded timeline clearance and non-destructive live effect previews."""
import unittest
from types import SimpleNamespace
from engine.time_travel import destination_clearance,show_blocked_destination,draw_destination_ghost

class ClearanceTests(unittest.TestCase):
    def game(self,overlap):
        player=SimpleNamespace(x=0,y=0,width=4,height=5)
        wall=SimpleNamespace(x=4-overlap,y=-10,width=10,height=30,dead=False,enabled=True)
        return SimpleNamespace(player=player,solids=[wall],terrain=[],elapsed_time=1),wall
    def test_tiny_overlap_pushes_only_to_nearest_clear_position(self):
        game,wall=self.game(.2);shift=destination_clearance(game,[wall])
        self.assertIsNotNone(shift);self.assertLess(abs(shift[0]),.25)
        self.assertEqual(shift[1],0);self.assertLess(game.player.x,0)
    def test_deep_overlap_is_rejected_without_moving_player(self):
        game,wall=self.game(2)
        self.assertIsNone(destination_clearance(game,[wall]))
        self.assertEqual((game.player.x,game.player.y),(0,0))
    def test_small_terrain_height_difference_lifts_cat_clear(self):
        from tools.tests.test_fan_editor_pause import fan_world
        from engine.entities import Terrain
        for height in (.2,.75,1.):
            game,scene,world=fan_world();game.player.x=5;game.player.y=0
            terrain=Terrain([(0,height),(30,height)],depth=10,roughness=0)
            game.terrain=[terrain]
            shift=destination_clearance(game,[])
            self.assertIsNotNone(shift)
            self.assertGreaterEqual(game.player.y,height-.001)
            self.assertLessEqual(shift[1],1.002)
            self.assertEqual(shift[0],0)

    def test_large_terrain_change_is_still_blocked(self):
        from tools.tests.test_fan_editor_pause import fan_world
        from engine.entities import Terrain
        game,scene,world=fan_world();game.player.x=5;game.player.y=0
        game.terrain=[Terrain([(0,2),(30,2)],depth=10,roughness=0)]
        self.assertIsNone(destination_clearance(game,[]))
        self.assertEqual(game.player.y,0)

    def test_destination_outline_fades_and_expires(self):
        from engine.render import Canvas
        game,wall=self.game(2);show_blocked_destination(game,[wall],'lab')
        game.elapsed_time+=.4
        canvas=Canvas(40,30,-15,-10,(0,0,0));draw_destination_ghost(game,canvas)
        self.assertTrue(any(pixel!=(0,0,0) for row in canvas.pixels for pixel in row))
        game.elapsed_time+=1;draw_destination_ghost(game,canvas);self.assertIsNone(game.timeline_ghost)
    def test_fan_preview_emits_without_pushing_player(self):
        from tools.tests.test_fan_editor_pause import fan_world
        from engine.entities import Fan
        from editor.preview_effects import advance
        game,scene,world=fan_world();fan=Fan(world,100,10,direction=0)
        game.add(fan);game.player.x=115;game.player.y=10
        for _ in range(5):advance(game,.1,'lab')
        self.assertEqual(game.player.velocity_x,0)
        self.assertTrue(any(system.particles for system in game.particle_systems))

if __name__=='__main__':unittest.main()
