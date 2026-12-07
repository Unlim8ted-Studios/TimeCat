"""Do not draw adjacent rooms above/below a small camera view."""
import unittest
from types import SimpleNamespace
from engine.render import Canvas
from engine.render.culling import visible
from engine.render.dirt_texture import color_at

class RenderCullingTests(unittest.TestCase):
    def test_stacked_room_block_is_not_drawn(self):
        block=type('TimelineBlock',(),{})();block.x=0;block.y=-100;block.width=40;block.height=10
        canvas=Canvas(80,36,0,0,(0,0,0));self.assertFalse(visible(block,canvas))
        block.y=4;self.assertTrue(visible(block,canvas))

    def test_screen_effects_remain_visible(self):
        entity=SimpleNamespace(screen_space=True)
        self.assertTrue(visible(entity,Canvas(80,36,0,0,(0,0,0))))

    def test_dirt_is_stable_and_varied(self):
        first=[color_at(x,y) for y in range(24) for x in range(24)]
        self.assertEqual(first,[color_at(x,y) for y in range(24) for x in range(24)])
        self.assertGreater(len(set(first)),30)
