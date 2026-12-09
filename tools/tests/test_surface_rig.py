import unittest
from types import SimpleNamespace
from tools.tests.test_fan_editor_pause import fan_world
from engine.surface_rig import nearest_surface,advance_feet

class SurfaceRigTests(unittest.TestCase):
 def test_feet_stay_planted_when_camera_or_body_moves_slightly(self):
  game,scene,world=fan_world();world.block(20,0,4,30)
  entity=SimpleNamespace(center_x=10,center_y=15)
  first=advance_feet(game,entity,[[10,0]],.02)
  game.camera.x+=100;entity.center_x+=2
  self.assertEqual(first,advance_feet(game,entity,[[10,0]],.02))
  self.assertEqual(first,[(20,15)])
 def test_contacts_respect_timeline_and_disabled_geometry(self):
  game,scene,world=fan_world();block=world.block(20,0,4,30,timelines=['moss'])
  self.assertIsNone(nearest_surface(game,(19,15),4))
  scene.timeline='moss';block.enabled=True
  self.assertEqual(nearest_surface(game,(19,15),4),(20,15))
  block.enabled=False;self.assertIsNone(nearest_surface(game,(19,15),4))
 def test_no_surface_falls_back_without_unbounded_search(self):
  game,scene,world=fan_world();entity=SimpleNamespace(center_x=10,center_y=15)
  self.assertEqual(advance_feet(game,entity,[[10,0]],10000),[(20,15)])

 def test_contacts_include_authored_terrain_slopes(self):
  game,scene,world=fan_world();game.add_terrain([(0,0),(20,10)],roughness=0)
  self.assertEqual(nearest_surface(game,(10,5),4),(10,5))

if __name__=='__main__':unittest.main()
