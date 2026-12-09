"""Hanging lamps must draw in editor previews without forest-only coordinates."""
import math
import unittest
from unittest.mock import patch
from engine.entities import HangingLamp
from engine.render import Canvas
from tools.tests.test_fan_editor_pause import fan_world

class HangingLampPreviewTests(unittest.TestCase):
 def render(self,ground=False):
  game,scene,world=fan_world()
  if hasattr(game,'origin_y'):del game.origin_y
  if ground:world.block(0,-2,50,2)
  lamp=HangingLamp(10,10,length=12)
  canvas=Canvas(60,50,0,-5,(0,0,0))
  with patch.object(canvas,'polygon',wraps=canvas.polygon) as draw:
   lamp.draw(game,canvas)
   polygons=[call.args[0] for call in draw.call_args_list]
  self.assertTrue(polygons)
  self.assertTrue(all(math.isfinite(value) for polygon in polygons for point in polygon for value in point))
  return polygons[-1]
 def test_empty_preview_uses_lamp_base_as_fallback(self):
  cone=self.render()
  self.assertEqual([p[1] for p in cone[-2:]],[10,10])
 def test_local_ground_does_not_require_origin_y(self):
  cone=self.render(True)
  self.assertEqual([p[1] for p in cone[-2:]],[0,0])

if __name__=='__main__':unittest.main()
