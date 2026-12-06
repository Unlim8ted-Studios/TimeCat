"""Piston source art keeps its proportions when rotated in either timeline."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from editor.level_data import load_level
from engine.render import Canvas,draw_entity

class PistonRotationTests(unittest.TestCase):
    def extents(self,timeline,angle):
        game,scene,world=fan_world();scene.timeline=timeline
        level={'id':'test','objects':[{'id':'piston','type':'piston','x':0,'y':-2,'floor':0,'rotation':angle,'source':None,'axis':'vertical'}]}
        load_level(world,{'levels':[level]},'test');piston=world.level_objects['piston']
        canvas=Canvas(140,140,-70,-70,(0,0,0));before=(piston.x,piston.y,piston.width,piston.height)
        draw_entity(game,piston,canvas)
        self.assertEqual(before,(piston.x,piston.y,piston.width,piston.height))
        pixels=[(x,y) for y,row in enumerate(canvas.pixels) for x,color in enumerate(row) if tuple(color)!=(0,0,0)]
        self.assertTrue(pixels)
        return max(x for x,y in pixels)-min(x for x,y in pixels),max(y for x,y in pixels)-min(y for x,y in pixels)
    def test_horizontal_axis_matches_vertical_quarter_turn(self):
        for timeline in ('lab','moss'):
            frames=[]
            for axis,angle in [('horizontal',0),('vertical',90)]:
                game,scene,world=fan_world();scene.timeline=timeline
                load_level(world,{'levels':[{'id':'test','objects':[{'id':'p','type':'piston','x':0,'y':-2,'floor':0,'rotation':angle,'source':None,'axis':axis}]}]},'test')
                piston=world.level_objects['p'];canvas=Canvas(100,100,-50,-50,(0,0,0))
                draw_entity(game,piston,canvas)
                frames.append((piston.x,piston.y,piston.width,piston.height,canvas.pixels))
            self.assertEqual(frames[0],frames[1])

    def test_quarter_turn_rotates_both_past_and_present_art(self):
        for timeline in ('lab','moss'):
            original=self.extents(timeline,0);rotated=self.extents(timeline,90)
            self.assertAlmostEqual(original[0],rotated[1],delta=2)
            self.assertAlmostEqual(original[1],rotated[0],delta=2)

if __name__=='__main__':unittest.main()
