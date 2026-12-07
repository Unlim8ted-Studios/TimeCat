"""Timeline-scoped collapses disappear and reset outside their configured date."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from engine.entities import Collapse
from engine.collisions import overlap_depth
from engine.render import Canvas,draw_entity

class CollapseTimelineTests(unittest.TestCase):
    def test_present_only_collapse_refalls_on_return(self):
        game,scene,world=fan_world();collapse=game.add(Collapse(world,10,0,4,8,0,timelines=['moss']))
        game.player.x=0;scene.timeline='moss';collapse.update(game,1)
        self.assertIsNotNone(collapse.time);self.assertTrue(collapse.enabled)
        self.assertGreater(overlap_depth(game,11,1,1,1,0),0)
        scene.timeline='lab'
        self.assertEqual(overlap_depth(game,11,1,1,1,0),0)
        collapse.timecat_event('time_travel',game)
        self.assertIsNone(collapse.time);self.assertFalse(collapse.enabled)
        scene.timeline='moss';collapse.update(game,.1)
        self.assertAlmostEqual(collapse.time,.1);self.assertFalse(collapse.enabled)
        collapse.update(game,.7);self.assertTrue(collapse.enabled)

    def test_both_dates_preserve_completed_collapse(self):
        game,scene,world=fan_world();collapse=game.add(Collapse(world,10,0,4,8,0))
        game.player.x=0;collapse.update(game,1);time=collapse.time
        scene.timeline='moss';collapse.timecat_event('time_travel',game)
        self.assertEqual(collapse.time,time);self.assertTrue(collapse.enabled)

    def test_absent_collapse_is_not_drawn(self):
        game,scene,world=fan_world();collapse=game.add(Collapse(world,10,0,4,8,0,timelines=['moss']))
        collapse.time=1;collapse.enabled=True
        canvas=Canvas(30,30,0,0,(0,0,0));draw_entity(game,collapse,canvas)
        self.assertFalse(any(tuple(c)!=(0,0,0) for row in canvas.pixels for c in row))
