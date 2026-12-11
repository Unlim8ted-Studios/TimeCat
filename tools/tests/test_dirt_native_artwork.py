"""Ragged block art and faster intrinsic rendering preserve gameplay and artwork."""
import unittest
from unittest.mock import patch
from engine.render import Canvas,draw_entity
from engine.render.dirt_blocks import outline
from tools.tests.test_fan_editor_pause import fan_world

class DirtBlockTests(unittest.TestCase):
    def test_outline_is_irregular_and_cached_without_changing_collision(self):
        points=((0,0),(20,0),(20,12),(0,12))
        shape=outline(points)
        self.assertIs(shape,outline(points))
        self.assertGreater(len({round(x,3) for x,y in shape if x<0}),2)
        game,scene,world=fan_world();block=world.block(0,0,20,12);block.material='dirt'
        before=(block.x,block.y,block.width,block.height)
        draw_entity(game,block,Canvas(32,24,-5,-5,(0,0,0)))
        self.assertEqual(before,(block.x,block.y,block.width,block.height))

    def test_tunnel_strips_keep_their_authored_outline(self):
        from engine.helpers import build_burrow
        game,scene,world=fan_world()
        build_burrow(world,{'id':'tunnel','x':0,'y':0,'width':20,'height':10})
        blocks=[b for b in game.solids if getattr(b,'material',None)=='dirt']
        self.assertTrue(blocks);self.assertTrue(all(b.tunnel_dirt for b in blocks))
        with patch('engine.render.dirt_blocks.draw') as rough:
            for block in blocks:draw_entity(game,block,Canvas(32,24,-5,-5,(0,0,0)))
            rough.assert_not_called()

class NativeArtworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from engine.game import Game
        from tools.tests.test_story import Keyboard
        cls.game=Game(Keyboard(),100,44);cls.game.start_scene('boss')
        cls.boss=cls.game.dungeon.boss;cls.boss.choreograph(.02)

    def test_spider_native_and_authored_pixels_match(self):
        from engine.render.spider_art import SpiderArt
        a=self.boss.actor;original=list(self.boss.leg_health)
        try:
            for health in ([1]*8,[0,1,0,1,1,1,1,1]):
                self.boss.leg_health=list(health)
                for past,mutated,shell in ((False,False,False),(True,False,False),(True,True,False),(False,True,False),(False,False,True)):
                    with self.subTest(past=past,mutated=mutated,shell=shell,health=health):
                        one=Canvas(160,140,a.center_x-80,a.center_y-70,(0,0,0));two=Canvas(160,140,a.center_x-80,a.center_y-70,(0,0,0))
                        args=dict(metal=[150,170,180],past=past,mutated=mutated,shell=shell)
                        a._graph_draw_legs(self.game.dungeon,self.game,0,owner=a,canvas=one,payload=args)
                        SpiderArt.draw_legs_native(a,canvas=two,**args)
                        self.assertEqual(one.pixels,two.pixels)
        finally:self.boss.leg_health=original

    def test_lamp_native_and_authored_pixels_match_when_swinging(self):
        from engine.render.lamp_art import LampArt
        a=next(e for e in self.game.entities if type(e).__name__=='HangingLamp')
        for t in (0,1,3):
            self.game.elapsed_time=t
            one=Canvas(80,80,a.x-30,a.y-20,(10,20,30));two=Canvas(80,80,a.x-30,a.y-20,(10,20,30))
            a._graph_draw(self.game.dungeon,self.game,0,owner=a,canvas=one)
            LampArt.draw_native(a,self.game,two)
            self.assertEqual(one.pixels,two.pixels)

if __name__=='__main__':unittest.main()
