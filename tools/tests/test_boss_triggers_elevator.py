"""Authored boss cues, cabin transport and axis-specific camera controls."""
import unittest
from types import SimpleNamespace
from tools.tests.test_fan_editor_pause import fan_world
from tools.tests.test_story import Keyboard
from engine.entities import Elevator, BossTrigger
from engine.game import Game


class ElevatorTests(unittest.TestCase):
    def make(self,**options):
        game,scene,world=fan_world()
        lift=game.add(Elevator(world,100,0,end_y=12,door_seconds=.1,dwell_seconds=0,**options))
        lift.level_id='fan_test';game.player.x=104;game.player.y=1
        return game,scene,world,lift

    def test_automatic_trip_interlocks_door_and_carries_rider(self):
        game,scene,world,lift=self.make()
        lift.update(game,.05)
        self.assertEqual(lift.y,0);self.assertGreater(lift.door_closed,0)
        for _ in range(35):lift.update(game,.05)
        self.assertAlmostEqual(lift.y,12);self.assertAlmostEqual(game.player.y,13)
        self.assertEqual(lift.state,'idle');self.assertEqual(lift.door_closed,0)
        lift.update(game,.05);self.assertEqual(lift.state,'idle')

    def test_manual_and_signal_departures(self):
        game,scene,world,lift=self.make(auto_start=False,close_on_enter=False)
        for _ in range(10):lift.update(game,.05)
        self.assertEqual(lift.progress,0);self.assertEqual(lift.door_closed,0)
        lift._graph_signal=True
        for _ in range(30):lift.update(game,.05)
        self.assertEqual(lift.progress,1)

    def test_closed_idle_can_be_started_manually(self):
        game,scene,world,lift=self.make(auto_start=False)
        lift.update(game,.1);self.assertEqual(lift.state,'closing_idle')
        game.key_pressed=lambda key:key=='e';lift.update(game,.1)
        self.assertEqual(lift.state,'moving')

    def test_obstruction_stops_cabin_and_timeline_disables_parts(self):
        game,scene,world,lift=self.make()
        world.block(100,20,14,3,timelines=('lab','moss'))
        for _ in range(35):lift.update(game,.05)
        self.assertTrue(lift.blocked);self.assertLess(lift.y+lift.height,20.1)
        lift.timelines=('lab',);scene.timeline='moss';lift.update(game,.05)
        self.assertFalse(lift.enabled);self.assertTrue(all(not p.enabled for p in lift.parts))

    def test_editor_endpoints_translate_together(self):
        from editor.elevator_route import move,endpoints
        from editor.world_tools import translate
        record={'id':'lift','type':'actor','entity_class':'Elevator','x':0,'y':0,'width':14,'height':18,'settings':{'end_x':0,'end_y':30}}
        move(record,1,(27,59));self.assertEqual(endpoints(record)[1],(20,50))
        translate(record,3,4);self.assertEqual(endpoints(record),((3,4),(23,54)))


class BossCueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game=Game(Keyboard(),100,44);cls.game.start_scene('boss')
        cls.boss=cls.game.dungeon.boss;cls.world=cls.game.dungeon.puzzles
    def setUp(self):
        self.game.dungeon.timeline='moss';self.boss.reset()
        self.game.cinematic_slow_remaining=0
        self.game.player.velocity_x=self.game.player.velocity_y=0
        self.game.player.x,self.game.player.y=self.game.dungeon.active_data['checkpoint']
    def cue(self,action):BossTrigger(self.world,action=action).activate(self.game)

    def test_wall_attempt_and_success_are_separate_cues(self):
        self.cue('start_breaking_wall');self.assertFalse(self.boss.allow_wall_break)
        self.boss.resolve_attack();self.assertEqual(tuple(self.world.level_objects['boss_escape_wall'].timelines),('lab','moss'))
        wall=self.world.level_objects['boss_escape_wall'];self.game.player.x=wall.x-5
        self.boss.actor.center_x=wall.x-30
        self.cue('break_wall');self.boss.resolve_attack()
        self.assertEqual(tuple(self.world.level_objects['boss_escape_wall'].timelines),('lab',))
        self.assertEqual(self.boss.state,'box_route')

    def test_climb_is_slow_and_spider_exists_in_both_dates(self):
        self.cue('start_climb');actor=self.boss.actor;x,y=actor.center_x,actor.center_y
        self.game.player.y+=40;self.boss.choreograph(.05)
        self.assertLessEqual(abs(actor.center_x-x),.501);self.assertLessEqual(abs(actor.center_y-y),.501)
        self.assertEqual(tuple(actor.editor_timelines),('lab','moss'))
        self.game.dungeon.timeline='lab';self.boss.update(.02);self.game.render_frame()

    def test_before_timebox_breach_spider_roams_and_aims_at_cat(self):
        self.game.player.x=1490;self.cue('start_breaking_wall')
        self.assertAlmostEqual(self.boss.target_x,1492)
        wall=self.world.level_objects['boss_escape_wall']
        self.assertNotEqual(self.boss.target_x,wall.x+wall.width/2)
        self.boss.attack=None
        self.boss.time=1;self.boss.choreograph(1);a=self.boss.motion_center
        self.boss.time=4;self.boss.choreograph(1);b=self.boss.motion_center
        self.assertNotEqual(a,b);self.assertFalse(self.boss.trying_wall)

    def test_tunnel_strikes_stop_aiming_at_breached_wall(self):
        self.cue('start_breaking_wall');self.cue('start_tunnel')
        self.game.player.x=1500;self.boss.begin_attack('stab')
        self.assertAlmostEqual(self.boss.target_x,1500+self.game.player.width/2)

    def test_strike_uses_real_leg_chain(self):
        self.cue('start_encounter');self.boss.begin_attack('stab')
        self.boss.attack_time=self.boss.telegraph+.24
        leg=self.boss.actor.leg_points(self.boss.striking_leg)
        self.assertEqual(len(leg),3)
        side=1 if self.boss.striking_leg>=4 else -1
        self.assertAlmostEqual(leg[-1][0],self.boss.target_x+side*10)
        self.assertAlmostEqual(leg[-1][1],self.boss.target_y)

    def test_tunnel_entrance_claws_and_vomit_has_camera_lead_in(self):
        self.cue('enter_shaft');self.assertGreater(self.boss.claw_remaining,0)
        self.boss.choreograph(.02);self.assertEqual(self.boss.attack,'stab')
        x,y,h=self.boss.opening();self.assertEqual(self.boss.target_x,x+2)
        self.cue('start_tunnel');self.cue('start_acid')
        self.assertFalse(self.boss.acid_active);front=self.boss.acid_front
        self.boss.update(.3);self.assertEqual(self.boss.acid_front,front)
        self.assertEqual(self.boss.directed_focus,'vomit')
        self.boss.update_camera(self.game.camera,.1)
        for _ in range(30):self.boss.update(.02)
        self.assertTrue(self.boss.acid_active);self.assertGreater(self.boss.acid_front,front)
        self.assertGreater(self.boss.acid_pour_time,0);self.game.render_frame()

    def test_tunnel_strikes_alternate_locked_and_predicted_targets(self):
        self.cue('start_tunnel');p=self.game.player;p.x=1500;p.velocity_x=20
        self.boss.begin_attack('stab');a=self.boss.target_x
        self.boss.begin_attack('stab');b=self.boss.target_x
        self.assertAlmostEqual(abs(b-a),6.4)
        locked=self.boss.target_x;p.x+=10
        self.assertEqual(self.boss.target_x,locked)
        self.boss.attack_time=self.boss.telegraph-.2;self.boss.update(.01)
        self.assertFalse(self.boss.strike_dust)

    def test_climb_attempt_waits_for_separate_break_in_then_restores_wall(self):
        self.cue('attempt_climb_wall');wall=self.world.level_objects['boss_climb_left']
        self.assertTrue(self.boss.climb_breaching)
        for _ in range(100):self.boss.update(.02)
        self.assertTrue(wall.enabled);self.assertFalse(self.boss.burst_done)
        self.cue('burst_wall');self.boss.update(.05)
        self.assertTrue(wall.enabled)
        for _ in range(90):self.boss.update(.02)
        self.assertFalse(wall.enabled);self.assertTrue(self.boss.burst_done)
        self.assertFalse(self.boss.climb_breaching)
        self.assertTrue(self.boss.breach_fragments)
        fragments=list(self.boss.breach_fragments);self.boss.reset()
        self.assertTrue(wall.enabled);self.assertTrue(all(f.dead for f in fragments))

    def test_spider_stays_at_breach_height_until_wall_gives_way(self):
        self.cue('attempt_climb_wall')
        self.boss.motion_center=self.boss.breach_anchor
        self.boss.actor.center_x,self.boss.actor.center_y=self.boss.breach_anchor
        y=self.boss.breach_anchor[1]
        self.game.player.y+=80
        for _ in range(100):self.boss.update(.02)
        self.assertAlmostEqual(self.boss.motion_center[1],y)
        self.assertAlmostEqual(self.boss.breach_anchor[1],y)
        self.cue('burst_wall')
        for _ in range(30):self.boss.update(.02)
        self.assertAlmostEqual(self.boss.motion_center[1],y)
        self.assertTrue(self.boss.climb_breaching)
        for _ in range(45):self.boss.update(.02)
        self.assertFalse(self.boss.climb_breaching)
        for _ in range(6):self.boss.update(.1)
        self.assertGreater(self.boss.actor.center_y,y)

    def test_breach_is_full_speed_and_emits_debris(self):
        self.cue('attempt_climb_wall');self.cue('burst_wall')
        self.game.cinematic_slow_remaining=0
        for _ in range(55):self.boss.update(.02)
        self.assertTrue(self.boss.climb_breaching)
        self.assertEqual(self.game.cinematic_slow_remaining,0)
        for _ in range(20):self.boss.update(.02)
        self.assertFalse(self.boss.climb_breaching)
        self.assertEqual(self.game.cinematic_slow_remaining,0)
        self.assertGreaterEqual(self.game.camera.shake_time,2)
        self.assertGreater(self.boss.breach_shock,0)
        systems=[s for s in self.game.particle_systems if s.name in ('breach_dust','breach_chunks')]
        self.assertEqual(len(systems),2)
        for system in systems:system.update(self.game,.02)
        self.assertGreater(sum(len(s.particles) for s in systems),0)
        self.game.render_frame()

    def test_close_incoming_leg_slows_simulation_with_controls_unlocked(self):
        self.cue('start_tunnel');self.boss.claw_remaining=0
        p=self.game.player;p.x=1450;p.y=-74
        self.boss.begin_attack('stab');p.x+=4
        self.boss.attack_time=self.boss.telegraph-.09
        self.boss.update(.02)
        self.assertEqual(self.game.cinematic_slow_scale,.3)
        self.assertGreaterEqual(self.game.cinematic_slow_remaining,.5)
        self.assertFalse(self.game.controls_locked)
        before=self.game.elapsed_time;self.game.update(.05)
        self.assertAlmostEqual(self.game.elapsed_time-before,.015)

    def test_distant_strikes_do_not_slow_the_game(self):
        self.cue('start_tunnel');self.boss.claw_remaining=0
        self.boss.begin_attack('stab');self.game.player.x+=20
        self.boss.attack_time=self.boss.telegraph-.09
        self.boss.update(.02)
        self.assertEqual(self.game.cinematic_slow_remaining,0)

    def test_timebox_wall_breaks_on_animated_impact(self):
        wall=self.world.level_objects['boss_escape_wall']
        self.game.player.x=wall.x-5;self.boss.actor.center_x=wall.x-30
        self.cue('break_wall')
        self.boss.update(.1);self.assertTrue(wall.enabled)
        for _ in range(85):self.boss.update(.02)
        self.assertFalse(wall.enabled);self.assertEqual(self.boss.state,'box_route')
        self.assertEqual(self.boss.directed_focus,'wall')

    def test_armed_wall_does_not_break_from_an_unrelated_attack(self):
        self.game.player.x=1450;self.cue('break_wall')
        self.boss.resolve_attack()
        self.assertTrue(self.world.level_objects['boss_escape_wall'].enabled)
        self.assertEqual(self.boss.state,'breach')

    def test_windup_moves_body_and_leg_without_target_overlays(self):
        from unittest.mock import Mock
        self.cue('start_tunnel');self.boss.claw_remaining=0
        self.boss.choreograph(.02);self.boss.begin_attack('stab')
        index=self.boss.striking_leg
        self.boss.attack_time=0;rest=self.boss.actor.leg_points(index)[-1]
        self.boss.attack_time=self.boss.telegraph*.8
        prepared=self.boss.actor.leg_points(index)[-1]
        self.assertNotEqual(rest,prepared)
        self.boss.choreograph(.02)
        self.assertNotEqual((self.boss.actor.center_x,self.boss.actor.center_y),self.boss.motion_center)
        self.assertNotEqual(self.boss.actor.body_angle,self.boss.motion_angle)
        canvas=Mock();self.boss.draw_overlay(canvas)
        self.assertEqual(canvas.mock_calls,[])

    def test_visible_contact_matches_damage_and_followthrough_is_later(self):
        from unittest.mock import Mock
        self.cue('start_encounter');self.boss.choreograph(.02)
        self.boss.begin_attack('stab');self.boss.attack_time=self.boss.telegraph+.12
        chain=self.boss.actor.leg_points(self.boss.striking_leg)
        self.assertAlmostEqual(chain[-1][0],self.boss.target_x)
        original=self.boss.hurt_player;self.boss.hurt_player=Mock()
        try:
            self.boss.check_strike_hit();self.boss.hurt_player.assert_called_once()
            self.boss.hurt_player.reset_mock();self.game.player.x+=20
            self.boss.check_strike_hit();self.boss.hurt_player.assert_not_called()
        finally:self.boss.hurt_player=original

    def test_start_room_ceiling_blocks_body_and_legs(self):
        self.cue('start_encounter');self.boss.attack=None
        ceiling=self.world.level_objects['boss_ceiling']
        self.game.player.x=1500;self.game.player.y=50
        for _ in range(150):self.boss.choreograph(.04)
        self.assertLessEqual(self.boss.actor.center_y+14,ceiling.y+.05)
        self.assertTrue(all(foot[1]<=ceiling.y+.05 for foot in self.boss.actor.surface_feet))

    def test_climb_breach_starts_above_tunnel(self):
        self.boss.actor.center_y=-52;self.boss.motion_center=(self.boss.actor.center_x,-52)
        self.cue('attempt_climb_wall');wall=self.world.level_objects['boss_climb_left']
        self.assertGreaterEqual(self.boss.breach_anchor[1],self.boss.tunnel_roof(wall.x)+52)
        self.assertGreater(self.boss.breach_anchor[1],-52)

    def test_volume_is_one_shot_and_rearms_on_reset(self):
        p=self.game.player;t=BossTrigger(self.world,p.x,p.y,action='start_encounter')
        t.update(self.game,.02);self.assertTrue(t.fired)
        self.boss.state='waiting';t.update(self.game,.02);self.assertEqual(self.boss.state,'waiting')
        self.boss.reset();t.update(self.game,.02);self.assertEqual(self.boss.state,'breach')


class SpiderDamageIntegrationTests(unittest.TestCase):
    def test_standing_still_is_hit_in_actual_game_loop_on_both_dates(self):
        for timeline in ('lab','moss'):
            with self.subTest(timeline=timeline):
                game=Game(Keyboard(),100,44);game.start_scene('boss')
                game.dungeon.timeline=timeline;boss=game.dungeon.boss
                boss.change_state('breach');boss.begin_attack('stab')
                for _ in range(200):
                    game.update(.02)
                    if game.recovery is not None:break
                self.assertIsNotNone(game.recovery)

    def test_first_strike_kills_at_low_fps_and_finishes_respawn(self):
        for dt in (.05,.1,.15):
            with self.subTest(dt=dt):
                game=Game(Keyboard(),100,44);game.start_scene('boss');boss=game.dungeon.boss
                boss.change_state('breach');boss.begin_attack('slam')
                for _ in range(100):
                    game.update(dt)
                    if game.recovery is not None:break
                    if boss.attack_serial>1:break
                self.assertIsNotNone(game.recovery)
                self.assertEqual(boss.attack_serial,1)
                self.assertEqual(game.recovery.reason,'boss')
                checkpoint=tuple(game.dungeon.active_data['checkpoint'])
                for _ in range(40):
                    game.update(.1)
                    if game.recovery is None:break
                self.assertIsNone(game.recovery)
                self.assertAlmostEqual(game.player.x,checkpoint[0],delta=.1)
                self.assertAlmostEqual(game.player.y,checkpoint[1],delta=.1)

    def test_dodging_clear_of_visible_strike_remains_safe(self):
        game=Game(Keyboard(),100,44);game.start_scene('boss');boss=game.dungeon.boss
        boss.change_state('breach');boss.begin_attack('stab')
        game.player.x+=30
        # Stop before a second attack can acquire the new position.
        for _ in range(85):boss.update(.02)
        self.assertIsNone(game.recovery)


class LayerOrderTests(unittest.TestCase):
    def test_timebox_draws_after_spider_on_shared_layer(self):
        from unittest.mock import patch
        from engine.render import Canvas
        game,scene,world=fan_world()
        def entity(name,**properties):
            return SimpleNamespace(name=name,x=0,y=0,width=5,height=5,layer=5,dead=False,enabled=True,**properties)
        box=entity('timebox',timebox=True);spider=entity('spider')
        game.entities=[box,spider];order=[]
        with patch('engine.render.draw_entity',side_effect=lambda g,e,c:order.append(e.name)):
            game._draw_entities(Canvas(20,20,0,0,(0,0,0)),include_particles=False)
        self.assertEqual(order,['spider','timebox'])


class AuthoringOptionsTests(unittest.TestCase):
    def test_dirt_fill_extends_beyond_original_tunnel(self):
        from engine.helpers import build_burrow
        def solids(fill):
            game,scene,world=fan_world()
            build_burrow(world,{'id':'dirt','x':100,'y':0,'width':10,'height':8,'dirt_polygon':[[90,-20],[130,-20],[130,60],[90,60]],'fill_polygon':fill})
            return game.solids
        self.assertTrue(all(s.x>=100 and s.x+s.width<=110 for s in solids(False)))
        expanded=solids(True);self.assertEqual(min(s.x for s in expanded),90);self.assertEqual(max(s.x+s.width for s in expanded),130)
        self.assertTrue(any(s.y+s.height==60 for s in expanded))

    def test_camera_can_lock_x_and_leave_y_free(self):
        from tools.tests.test_camera_triggers import CameraTriggerTests
        from engine.camera_triggers import update
        game,region=CameraTriggerTests().make_game()
        region.affect_position=True;region.affect_x=True;region.affect_y=False
        region.target_x=100;region.target_y=200;region.affect_size=False
        game.camera.y=17;update(game,.1)
        self.assertEqual(game.camera.y,17);self.assertNotEqual(game.camera.x,0)
        game.camera.y=21;update(game,.1);self.assertEqual(game.camera.y,21)

    def test_nested_timeline_lists_use_selector(self):
        from editor.inspector_fields import fields
        self.assertEqual(list(fields({'settings':{'timelines':['lab','moss']}})),[(('settings','timelines'),['lab','moss'])])

if __name__=='__main__':unittest.main()
