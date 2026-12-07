"""Editable vine surfaces retain stable, bounded procedural geometry."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from engine.entities import VineSurface
from engine.vines import geometry
from engine.render import Canvas,draw_entity
from editor.world_tools import resize_object

class VineSurfaceTests(unittest.TestCase):
    def test_geometry_is_seeded_cached_and_bounded(self):
        game,scene,world=fan_world();a=VineSurface(world,0,0);b=VineSurface(world,10,0)
        first=geometry(a);self.assertIs(first,geometry(a));self.assertEqual(first,geometry(b))
        stems,leaves=first;self.assertTrue(stems);self.assertTrue(leaves)
        self.assertLessEqual(len(stems),240);self.assertLessEqual(len(leaves),1600)
        self.assertTrue(all(0<=x<=a.width and 0<=y<=a.height for stem in stems for x,y in stem))
        a.seed+=1;self.assertNotEqual(first,geometry(a))

    def test_hanging_roots_attach_to_top_edge(self):
        game,scene,world=fan_world();v=VineSurface(world,0,0,fill_surface=False,branch_chance=0)
        self.assertTrue(all(stem[0][1]==v.height for stem in geometry(v)[0]))

    def test_draw_and_timeline_visibility(self):
        game,scene,world=fan_world();v=VineSurface(world,0,0,timelines=['lab'])
        canvas=Canvas(50,40,-10,-5,(0,0,0));draw_entity(game,v,canvas)
        self.assertTrue(any(tuple(c)!=(0,0,0) for row in canvas.pixels for c in row))
        scene.timeline='moss';canvas=Canvas(50,40,-10,-5,(0,0,0));draw_entity(game,v,canvas)
        self.assertFalse(any(tuple(c)!=(0,0,0) for row in canvas.pixels for c in row))

    def test_resize_edits_surface_dimensions(self):
        record={'type':'actor','entity_class':'VineSurface','x':0,'y':0,'settings':{'width':30,'height':25}}
        resize_object(record,50,40)
        self.assertEqual(record['settings'],{'width':50,'height':40})
        self.assertNotIn('scale_x',record)
