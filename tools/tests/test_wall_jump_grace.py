import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from tools.tests.test_fan_editor_pause import fan_world
from types import SimpleNamespace

class WallJumpGraceTests(unittest.TestCase):
 def world(self):
  game,scene,world=fan_world();scene.acquiring=scene.popup=scene.story_locked=False
  game.keyboard=Keyboard();world.block(14,0,4,30);player=game.player;player.x=10;player.y=10;player.velocity_y=-1
  game.keyboard.held={'d'};player.update(game,.02)
  return game,world,player
 def test_turning_before_jump_uses_original_wall(self):
  game,world,p=self.world();self.assertGreater(p.wall_jump_grace,0)
  game.keyboard.held={'a'};p.update(game,.04);game.pressed_keys={'space'};p.update(game,.02)
  self.assertGreater(p.velocity_y,0);self.assertLess(p.velocity_x,0);self.assertEqual(p.wall_jump_grace,0)
 def test_old_contact_expires(self):
  game,world,p=self.world();game.keyboard.held={'a'}
  for _ in range(12):p.update(game,.02)
  game.pressed_keys={'space'};p.update(game,.02)
  self.assertLessEqual(p.velocity_y,0)
 def test_slippery_wall_does_not_grant_grace(self):
  game,world,p=self.world();p.wall_jump_grace=0;world.blocks[0].slippery=True;game.keyboard.held={'d'};p.x=10;p.update(game,.02)
  self.assertEqual(p.wall_jump_grace,0)


if __name__=='__main__':unittest.main()
