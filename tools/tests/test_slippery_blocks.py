"""Slippery surfaces block movement but provide no wall grip."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from editor.level_data import load_level
from engine.render import Canvas, draw_entity

class SlipperyTests(unittest.TestCase):
    def test_wall_grip_and_solid_collision(self):
        game,scene,world=fan_world()
        load_level(world,{'levels':[{'id':'test','objects':[{'id':'wall','type':'block','x':5,'y':0,'width':5,'height':20,'slippery':True}]}]},'test')
        wall=world.level_objects['wall'];cat=game.player
        cat.x=5-cat.width;cat.y=3
        self.assertTrue(wall.slippery)
        self.assertTrue(game.blocked(cat,.4))
        self.assertFalse(game.climbable_wall(cat,.4))
        wall.slippery=False
        self.assertTrue(game.climbable_wall(cat,.4))
        wall.slippery=True;wall.enabled=False
        self.assertFalse(game.climbable_wall(cat,.4))

    def test_surface_has_distinct_art(self):
        game,scene,world=fan_world()
        load_level(world,{'levels':[{'id':'test','objects':[{'id':'wall','type':'block','x':0,'y':0,'width':12,'height':12,'slippery':True}]}]},'test')
        canvas=Canvas(30,30,-5,-5,(0,0,0))
        draw_entity(game,world.level_objects['wall'],canvas)
        colors={tuple(color) for row in canvas.pixels for color in row}
        self.assertIn((74,123,144),colors)
        self.assertIn((193,237,243),colors)
