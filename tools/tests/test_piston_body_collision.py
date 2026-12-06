"""Piston shafts obstruct actors and timeline destinations."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from editor.level_data import load_level
from engine.collisions import overlap_depth, support_height
from engine.piston_collision import body_parts

class PistonBodyTests(unittest.TestCase):
    def piston(self,angle=0,timeline='moss'):
        game,scene,world=fan_world();scene.timeline=timeline
        load_level(world,{'levels':[{'id':'test','objects':[{'id':'p','type':'piston','x':0,'y':-2,'floor':0,'rotation':angle,'axis':'vertical','source':None}]}]},'test')
        return game,world.level_objects['p']

    def test_shaft_blocks_in_both_dates_and_all_rotations(self):
        for timeline in ('lab','moss'):
            for angle in (0,45,90,180,270):
                game,piston=self.piston(angle,timeline)
                parts=body_parts(piston);self.assertTrue(parts)
                part=parts[len(parts)//2]
                x=part.x+part.width/2;y=part.y+part.height/2
                self.assertGreater(overlap_depth(game,x-.3,y-.3,.6,.6,0),0)
                piston.enabled=False
                self.assertEqual(overlap_depth(game,x-.3,y-.3,.6,.6,0),0)

    def test_horizontal_shaft_is_walkable(self):
        game,piston=self.piston(90)
        self.assertIsNotNone(support_height(game,17,1,20))

    def test_body_cache_follows_head_movement(self):
        game,piston=self.piston()
        original=body_parts(piston)
        self.assertIs(original,body_parts(piston))
        piston.y+=3
        self.assertIsNot(original,body_parts(piston))
