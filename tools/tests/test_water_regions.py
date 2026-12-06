"""Authored fluid regions and local swimming, independent of the old ocean."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from engine.entities import Water, Waterfall, Stream
from engine.render import Canvas, draw_entity
from editor.level_data import load_level

class WaterTests(unittest.TestCase):
    def test_local_swimming_enters_and_exits_without_changing_stage(self):
        game,scene,world=fan_world();world.add(Water(world,0,-70))
        game.player.x=2;game.player.y=-65
        self.assertTrue(game.player.swimming)
        self.assertEqual(game.player_water_surface,-58)
        game.player.update(game,1/60)
        self.assertGreater(game.player.y,-70)
        game.player.x=50
        self.assertFalse(game.player.swimming)
        self.assertEqual(game.stage,'hike')

    def test_timeline_visibility_controls_water_physics(self):
        game,scene,world=fan_world();water=world.add(Water(world,0,0,timelines=['moss']))
        game.player.x=2;game.player.y=1
        self.assertFalse(game.player.swimming)
        scene.timeline='moss';self.assertTrue(game.player.swimming)
        water.dead=True;self.assertFalse(game.player.swimming)

    def test_flow_drag_spray_and_waterfall_default(self):
        for cls in (Water,Waterfall,Stream):
            game,scene,world=fan_world();water=world.add(cls(world,0,0))
            game.player.x=2;game.player.y=1;game.player.velocity_x=10
            water.update(game,.2)
            self.assertTrue(game.particle_systems)
            self.assertEqual(game.player.swimming,cls is not Waterfall)
            if cls is Water:self.assertLess(game.player.velocity_x,10)
            if cls is Waterfall:self.assertLess(game.player.velocity_y,0)
            canvas=Canvas(80,40,-10,-5,(0,0,0));draw_entity(game,water,canvas)
            self.assertTrue(any(tuple(c)!=(0,0,0) for row in canvas.pixels for c in row))

    def test_offscreen_spray_is_not_created(self):
        game,scene,world=fan_world();water=world.add(Waterfall(world,10000,0))
        water.update(game,.5)
        self.assertEqual(game.particle_systems,[])

    def test_preview_does_not_move_player_and_particles_are_bounded(self):
        game,scene,world=fan_world();water=world.add(Stream(world,0,0,particle_rate=120))
        game.player.x=2;game.player.y=1;game.player.velocity_x=7
        game._editor_visual_only=True
        for i in range(200):water.update(game,.1)
        self.assertEqual(game.player.velocity_x,7)
        self.assertLessEqual(sum(len(s.particles) for s in game.particle_systems),64)

    def test_editor_loads_local_water_with_authored_dimensions(self):
        game,scene,world=fan_world()
        load_level(world,{'levels':[{'id':'test','objects':[{'id':'water','type':'actor','entity_class':'Water','x':0,'y':0,'settings':{'width':24,'height':9},'timelines':['lab']}]}]},'test')
        water=world.level_objects['water']
        self.assertEqual((water.width,water.height),(24,9))
        self.assertIn(water,game.water_volumes)
