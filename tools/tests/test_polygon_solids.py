"""Closed solid polygons and rough tunnel dirt clipping."""
import copy
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from editor.level_data import load_level
from editor.polygon_tools import initialize,change
from editor.world_tools import sync_terrain,translate
from engine.collisions import overlap_depth,support_height,move_on_terrain
from engine.helpers import build_burrow,overlaps
from engine.render import Canvas,draw_entity
from engine.polygon_solids import contains

class PolygonSolidTests(unittest.TestCase):
    def triangle(self):
        game,scene,world=fan_world()
        load_level(world,{'levels':[{'id':'test','objects':[{'id':'slope','type':'block','x':0,'y':0,'width':10,'height':10,'polygon_mode':True,'polygon_points':[[0,0],[10,0],[10,10]]}]}]},'test')
        return game,world,world.level_objects['slope']

    def test_triangle_collides_only_inside_its_outline(self):
        game,world,block=self.triangle()
        self.assertEqual(overlap_depth(game,1,7,1,1,0),0)
        self.assertGreater(overlap_depth(game,7,1,1,1,0),0)
        self.assertAlmostEqual(support_height(game,5,.2,10),5.15,places=2)
        self.assertFalse(overlaps(type('Body',(),dict(x=1,y=7,width=1,height=1))(),block))

    def test_concave_notch_is_empty(self):
        game,scene,world=fan_world()
        load_level(world,{'levels':[{'id':'test','objects':[{'id':'notch','type':'block','x':0,'y':0,'width':10,'height':10,'polygon_mode':True,'polygon_points':[[0,0],[10,0],[10,3],[3,3],[3,10],[0,10]]}]}]},'test')
        self.assertEqual(overlap_depth(game,5,5,1,1,0),0)
        self.assertGreater(overlap_depth(game,1,5,1,1,0),0)

    def test_tunnel_dirt_is_clipped_to_custom_outer_polygon(self):
        game,scene,world=fan_world();polygon=[[0,-5],[20,-5],[20,15],[0,8]]
        build_burrow(world,{'id':'tunnel','x':0,'y':0,'width':20,'height':8,'dirt_polygon':polygon,'timelines':['lab']})
        self.assertTrue(world.blocks)
        self.assertTrue(all(hasattr(b,'polygon_points') for b in world.blocks))
        self.assertTrue(all(-5-.001<=y<=15+.001 for b in world.blocks for x,y in b.polygon_points))
        self.assertEqual(overlap_depth(game,5,25,1,1,0),0)

    def test_draw_does_not_fill_empty_corner(self):
        game,world,block=self.triangle();canvas=Canvas(20,20,0,0,(0,0,0));draw_entity(game,block,canvas)
        self.assertEqual(tuple(canvas.pixels[7][1]),(0,0,0))
        self.assertNotEqual(tuple(canvas.pixels[1][7]),(0,0,0))

    def test_editing_polygon_updates_bounds_and_preserves_tunnel_opening(self):
        block={'id':'block','type':'block','x':0,'y':0,'width':10,'height':5}
        initialize(block);block['polygon_points'][2]=[12,8];sync_terrain(block)
        self.assertEqual((block['width'],block['height']),(12,8))
        change(block,'x',20);self.assertEqual(block['polygon_points'][0],[20,0])
        translate(block,2,3);self.assertEqual(block['polygon_points'][0],[22,3])
        tunnel={'id':'t','type':'tunnel','x':10,'y':4,'width':20,'height':8}
        initialize(tunnel);tunnel['dirt_polygon'][0]=[-10,-20];sync_terrain(tunnel)
        self.assertEqual((tunnel['x'],tunnel['y'],tunnel['width'],tunnel['height']),(10,4,20,8))

    def test_polygon_point_snapping_can_be_disabled(self):
        from editor.polygon_tools import snap_point
        self.assertEqual(snap_point({},1.26,-2.22),[1.5,-2.])
        self.assertEqual(snap_point({'snap_points':False},1.26,-2.22),[1.26,-2.22])

    def test_descending_jump_recovers_shallow_slope_overlap(self):
        game,world,block=self.triangle()
        body=game.player;body.width=1;body.height=2
        body.x=4;body.y=4.5;body.velocity_y=-2
        result=move_on_terrain(game,body,.2,-.2)
        self.assertTrue(result.grounded)
        self.assertAlmostEqual(body.y,support_height(game,body.x,body.width))
        self.assertEqual(body.velocity_y,0)

    def test_slope_does_not_pull_up_a_body_far_below_surface(self):
        game,world,block=self.triangle()
        body=game.player;body.width=1;body.height=2
        body.x=4;body.y=2;body.velocity_y=-2
        result=move_on_terrain(game,body,0,-.2)
        self.assertFalse(result.grounded)
        self.assertLess(body.y,2)
