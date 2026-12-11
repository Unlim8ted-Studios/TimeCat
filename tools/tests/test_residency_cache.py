"""Residency snapshots avoid rescanning the campaign and follow runtime changes."""
import unittest
from types import SimpleNamespace
from engine.level_regions import resident_entities
from tools.tests.test_fan_editor_pause import fan_world
from engine.entities import Entity

class ResidencyCacheTests(unittest.TestCase):
    def test_snapshot_is_reused_and_room_changes_refresh_it(self):
        a=SimpleNamespace(level_id='a');b=SimpleNamespace(level_id='b')
        game=SimpleNamespace(entities=[a,b],loaded_sections={'a'})
        first=resident_entities(game);self.assertEqual(first,(a,))
        self.assertIs(first,resident_entities(game))
        game.loaded_sections={'b'};self.assertEqual(resident_entities(game),(b,))
        game.entities=[a];self.assertEqual(resident_entities(game),())

    def test_spawn_invalidates_snapshot_even_if_list_length_returns_to_same_size(self):
        game,scene,world=fan_world();game.loaded_sections={'fan_test'}
        old=game.add(Entity(0,0,2,2));old.level_id='fan_test'
        initial=resident_entities(game)
        new=game.add(Entity(5,0,2,2));new.level_id='fan_test'
        game.entities.remove(old)
        current=resident_entities(game)
        self.assertNotIn(old,current);self.assertIn(new,current);self.assertIsNot(initial,current)

if __name__=='__main__':unittest.main()


class PanelRenderingTests(unittest.TestCase):
    def test_fast_rows_match_pixel_renderer_with_fractional_clipping(self):
        from engine.render import Canvas
        from engine.render.render import draw_solid_material
        class PixelOnly:
            def __init__(self,canvas):self.canvas=canvas
            def __getattr__(self,name):
                if name=='pixels':raise AttributeError(name)
                return getattr(self.canvas,name)
        for date in (False,True):
            for scale in (.5,1,2):
                with self.subTest(date=date,scale=scale):
                    a=Canvas(80,44,2.5,-6.5,(0,0,0),scale)
                    b=Canvas(80,44,2.5,-6.5,(0,0,0),scale)
                    bounds=(4.3,-8.2,66.7,42.8)
                    draw_solid_material(a,bounds,date)
                    draw_solid_material(PixelOnly(b),bounds,date)
                    self.assertEqual(a.pixels,b.pixels)
