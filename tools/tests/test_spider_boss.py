"""Playable cinematic spider pursuit, causality, hazards and environmental finale."""
import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from tools.tests.test_fan_editor_pause import fan_world
from types import SimpleNamespace

class CinematicSpiderTests(unittest.TestCase):
 def setUp(self):
  self.game=Game(Keyboard(),100,44);self.game.start_scene('boss');self.scene=self.game.dungeon;self.boss=self.scene.boss;self.world=self.scene.puzzles;self.data=self.scene.active_data;self.left=self.data['left'];self.floor=self.data['floor'];self.player=self.game.player
 def strike(self,kind,x,y=None):
  self.player.x=x;self.player.y=self.floor if y is None else y;self.boss.begin_attack(kind)
  self.player.x=x-15;self.boss.attack_time=self.boss.telegraph+.2;self.boss.update(.02)
 def test_entry_is_playable_and_wall_only_breaks_in_present(self):
  self.boss.update(.05);self.assertEqual(self.boss.state,'breach');self.assertFalse(self.game.controls_locked)
  wall=self.world.level_objects['boss_escape_wall'];self.boss.begin_attack('slam');self.assertTrue(wall.enabled)
  self.strike('slam',self.left+62)
  self.assertEqual(self.boss.state,'box_route');self.assertEqual(tuple(wall.timelines),('lab',));self.assertEqual(self.boss.wall_damage,1)
 def test_past_lift_requires_box_and_present_lift_stays_dead(self):
  piston=self.world.level_objects['boss_descent'];plate=self.world.level_objects['boss_piston_plate'];box=self.world.level_objects['boss_timebox']
  self.scene.timeline='lab';box.timeline='lab';box.x=plate.x+1;box.y=plate.y;box.enabled=True;self.player.x=self.left+80;self.world.refresh();piston.target_pose();self.assertTrue(piston.powered)
  self.scene.timeline='moss';self.world.refresh();piston.target_pose();self.assertFalse(piston.powered)
 def test_tunnel_has_advance_warning_and_acid_pressure(self):
  self.boss.change_state('tunnel');self.boss.attack_cooldown=0;self.player.x=self.left+160;self.player.y=self.floor-42
  self.boss.update(.05);self.assertEqual(self.boss.attack,'stab');self.assertFalse(self.boss.attack_resolved)
  start=self.boss.acid_front;self.boss.state_time=2;self.boss.attack_cooldown=5;self.boss.update(.1);self.assertGreater(self.boss.acid_front,start)
  self.player.x=self.left+219;self.boss.update(.05);self.assertEqual(self.boss.state,'climb')
 def test_climb_burst_is_one_shot_and_has_fans(self):
  self.boss.change_state('climb');self.player.x=self.left+245;self.player.y=self.floor
  self.boss.update(.02);self.assertTrue(self.boss.burst_done);wall=self.world.level_objects['boss_climb_burst_wall'];self.assertEqual(tuple(wall.timelines),('lab',))
  self.assertEqual(len([e for e in self.game.entities if type(e).__name__=='Fan' and getattr(e,'level_id',None)=='boss']),3)
  self.assertEqual(len(self.boss.actor.surface_feet),8)
 def test_final_uses_three_different_environmental_counterattacks(self):
  self.boss.change_state('final')
  for index,(kind,x) in enumerate([('acid',285),('stab',309),('slam',326)]):
   self.strike(kind,self.left+x,self.floor+50);self.assertEqual(self.boss.objective,index+1)
   self.boss.attack=None
  self.assertEqual(self.boss.state,'escape');self.assertFalse(self.boss.locked)
  self.boss.update(3.6);self.assertEqual(self.boss.state,'rat_arrival')
  self.boss.update(1.3);self.assertEqual(self.scene.dialogue.lines[0],('Rat',"So that's where it's been hiding."))
  self.scene.dialogue.on_finish();self.assertEqual(self.boss.state,'aftermath')
 def test_near_miss_slows_world_but_keeps_controls(self):
  self.boss.change_state('breach');self.boss.target_x=self.left+40;self.boss.target_y=self.floor;self.player.x=self.left+46;self.player.y=self.floor
  self.boss.resolve_attack();self.assertGreater(self.game.cinematic_slow_remaining,0);self.assertFalse(self.game.controls_locked);self.assertIsNone(self.game.recovery)
 def test_draw_all_sections_and_reset_restores_world(self):
  for state,x,y in [('breach',40,0),('shaft',110,-34),('tunnel',160,-42),('climb',245,0),('final',300,50),('escape',315,50)]:
   self.boss.change_state(state);self.player.x=self.left+x;self.player.y=self.floor+y;self.boss.choreograph(.02);self.game.render_frame()
  self.boss.reset();self.assertEqual(self.boss.state,'waiting');self.assertEqual(self.boss.objective,0);self.assertIsNone(self.boss.actor.surface_foot_state)

 def test_actual_lift_descent_keeps_authored_travel_and_reaches_tunnel(self):
  self.boss.state='box_route';self.scene.timeline='lab'
  box=self.world.level_objects['boss_timebox'];plate=self.world.level_objects['boss_piston_plate']
  box.timeline='lab';box.enabled=True;box.x=plate.x+1;box.y=plate.y
  piston=self.world.level_objects['boss_descent'];self.player.x=piston.x+10;self.player.y=self.floor+4;self.player.grounded=True
  for _ in range(230):self.game.update(.02)
  self.assertEqual(piston.travel,42)
  self.assertAlmostEqual(self.player.y,self.floor-38,delta=.25)
  self.assertEqual(self.boss.state,'shaft')
  self.assertTrue(self.scene.switch_timeline(self.game))
  self.game.keyboard.held={'d'}
  for _ in range(300):
   self.game.update(.02)
   if self.boss.state=='climb':break
  self.assertEqual(self.boss.state,'climb')
  self.assertIsNone(self.game.recovery)

 def test_slow_motion_expires_in_real_time_and_still_accepts_movement(self):
  self.boss.state='breach';self.boss.attack_cooldown=10
  self.game.cinematic_slow_remaining=.2;self.game.cinematic_slow_scale=.4
  self.game.keyboard.held={'d'};x=self.player.x;clock=self.game.elapsed_time
  self.game.update(.05)
  self.assertGreater(self.player.x,x)
  self.assertAlmostEqual(self.game.elapsed_time-clock,.02)
  self.assertAlmostEqual(self.game.cinematic_slow_remaining,.15)
  self.game.update(.3)
  self.assertEqual(self.game.cinematic_slow_remaining,0)

 def test_fan_ascent_is_playable_with_attacks_enabled(self):
  self.boss.state='climb';self.player.x=self.left+235;self.player.y=self.floor-42
  highest=-42;phase=0
  for tick in range(700):
   highest=max(highest,self.player.y-self.floor)
   if highest>7:phase=max(phase,1)
   if highest>22:phase=max(phase,2)
   if highest>50:phase=3
   target=[244,231,249,283][phase];x=self.player.x-self.left
   self.game.keyboard.held={'d'} if x<target-.8 else {'a'} if x>target+.8 else set()
   self.game.update(.02,{'space'} if tick%18==0 else ())
   if self.boss.state=='final' or self.game.recovery:break
  self.assertEqual(self.boss.state,'final')
  self.assertIsNone(self.game.recovery)

if __name__=='__main__':unittest.main()
