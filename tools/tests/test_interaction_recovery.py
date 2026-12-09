"""Physical box interactions, stable terminal presentation and recovery sequences."""
import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from engine.render import Canvas
from engine.entities import Box
from engine.helpers import overlaps
from engine.mechanics import SoftlockWatch


class InteractionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.keyboard=Keyboard()
        self.game=Game(self.keyboard,100,42)
        self.game.enter_dungeon()
        self.scene=self.game.dungeon
        self.scene.preview_level(self.game,'restoration')
        self.world=self.scene.puzzles
        self.player=self.game.player

    def test_box_pushes_chain_and_wall_stops_whole_chain(self):
        self.world.block(730,96,60,4)
        first=self.world.box(750,100)
        second=self.world.box(755,100)
        self.player.x,self.player.y=746,100
        self.player.move(2,0)
        self.assertGreater(first.x,750)
        self.assertGreater(second.x,755)
        self.assertFalse(overlaps(first,second))
        self.world.block(764,100,2,12)
        self.player.move(25,0)
        self.assertLessEqual(second.x+5,764.01)
        self.assertLessEqual(first.x+5,second.x+.01)

    def test_stretched_carry_drops_and_overlap_does_not_block_release(self):
        box=self.world.box(750,-28)
        self.world.carried=box;box.carried=True
        self.player.x,self.player.y=730,-28
        self.world.sync_boxes(.02)
        self.assertIsNone(self.world.carried)
        self.assertFalse(box.carried)
        self.world.carried=box;box.carried=True
        self.player.x,self.player.y=box.x,box.y
        self.world.interact()
        self.assertIsNone(self.world.carried)

    def test_falling_box_lands_on_another_box(self):
        lower=self.world.box(750,-28)
        upper=self.world.box(750,-18)
        for _ in range(180):self.world.sync_boxes(1/120)
        self.assertAlmostEqual(upper.y,lower.y+lower.height,delta=.05)
        self.assertFalse(overlaps(lower,upper))

    def test_mouse_aim_does_not_rotate_or_turn_player(self):
        self.player.x,self.player.y=745,-28
        self.keyboard.mouse_world=(755,-15)
        for _ in range(20):self.player.update(self.game,.02)
        self.assertAlmostEqual(self.player.tilt,0,delta=.05)
        self.assertEqual(self.player.facing_direction,1)
        self.assertEqual((self.player.width,self.player.height),(4,4))

    def test_checkpoint_restore_is_hidden_until_fade(self):
        self.player.x=760
        self.scene.respawn(self.game,'spikes')
        self.assertTrue(self.game.controls_locked)
        self.game.update(.4)
        self.assertGreater(self.player.x,740)
        self.assertFalse(self.game.recovery.restored)
        self.game.update(.8)
        self.assertTrue(self.game.recovery.restored)
        self.assertEqual(self.player.x,self.scene.active_data['checkpoint'][0])
        self.game.update(1.2)
        self.assertIsNone(self.game.recovery)

    def test_four_recovery_variants_render_and_finish(self):
        variants=set()
        for reason in ('fall','spikes','acid','restart'):
            self.scene.respawn(self.game,reason)
            variants.add(self.game.recovery.variant)
            self.game.update(.35)
            self.game.render_frame(Canvas(100,42,700,-35,(0,0,0)))
            self.game.update(2.4)
            self.assertIsNone(self.game.recovery)
        self.assertEqual(len(variants),4)

    def test_softlock_timelapse_only_for_clear_trap_not_idle(self):
        watch=SoftlockWatch()
        self.player.x,self.player.y=745,-28
        for _ in range(30):watch.update(self.game,.25)
        self.assertIsNone(self.game.recovery)
        self.world.block(744,-28,8,8)
        for _ in range(16):watch.update(self.game,.25)
        self.assertIsNotNone(self.game.recovery)
        self.assertTrue(self.game.recovery.softlock)
        self.game.update(2)
        self.assertFalse(self.game.recovery.restored)
        self.game.update(self.game.recovery.cover_at - 2 + .1)
        self.assertTrue(self.game.recovery.restored)
        self.game.update(1.2)
        self.assertIsNone(self.game.recovery)

    def make_closed_pocket(self, timelines=("lab", "moss")):
        self.player.x, self.player.y = 745, 100
        self.world.block(738, 96, 32, 4)
        self.world.block(738, 124, 32, 4)
        self.world.block(738, 100, 4, 24, timelines)
        self.world.block(766, 100, 4, 24, timelines)
        self.world.refresh()

    def test_enclosed_pocket_recovers_even_while_walking_with_time_power(self):
        self.make_closed_pocket()
        watch = SoftlockWatch()
        for index in range(18):
            self.player.x = 745 + index % 8
            watch.update(self.game, .25)
        self.assertIsNotNone(self.game.recovery)
        self.assertTrue(self.game.recovery.softlock)
        self.assertIn("closed barriers", self.game.recovery.detail)

    def test_closed_doors_with_switch_outside_trigger_timelapse(self):
        self.player.x, self.player.y = 750, 100
        self.world.block(738, 96, 38, 4)
        self.world.block(738, 124, 38, 4)
        self.world.plate("outside_pocket", 738, 100)
        for x in (742, 766):
            self.world.door(x, 100, inputs=["outside_pocket"])
            self.world.block(x, 107, 5, 17)
        self.world.refresh()
        watch = SoftlockWatch()
        for _ in range(18):
            watch.update(self.game, .25)
        self.assertIsNotNone(self.game.recovery)
        self.assertTrue(self.game.recovery.softlock)
        self.game.update(2)
        self.assertFalse(self.game.recovery.restored)
        self.game.update(self.game.recovery.cover_at - 2 + .1)
        self.assertTrue(self.game.recovery.restored)

    def test_pocket_with_open_alternate_timeline_does_not_recover(self):
        self.make_closed_pocket((self.scene.timeline,))
        watch = SoftlockWatch()
        for _ in range(18):
            watch.update(self.game, .25)
        self.assertIsNone(self.game.recovery)

    def test_unconnected_plate_inside_pocket_does_not_hide_softlock(self):
        self.make_closed_pocket()
        self.world.plate("pocket_exit", 753, 100)
        watch = SoftlockWatch()
        for _ in range(18):
            watch.update(self.game, .25)
        self.assertIsNotNone(self.game.recovery)

    def test_large_sealed_room_with_box_and_useless_switch_recovers(self):
        self.player.x,self.player.y=750,100
        self.world.block(690,96,110,4)
        self.world.block(690,124,110,4)
        self.world.block(690,100,4,24)
        self.world.block(796,100,4,24)
        self.world.box(735,100)
        self.world.plate("irrelevant_pocket_switch",745,100,timelines=("lab",))
        watch=SoftlockWatch()
        for index in range(18):
            self.scene.timeline="lab" if index%2 else "moss"
            self.world.refresh()
            self.player.x=750+index%7
            watch.update(self.game,.25)
        self.assertIsNotNone(self.game.recovery)
        self.assertTrue(self.game.recovery.softlock)

    def test_reachable_switch_that_can_open_exit_is_not_a_softlock(self):
        self.player.x,self.player.y=747,100
        self.world.block(738,96,40,4)
        self.world.block(738,124,40,4)
        self.world.block(738,100,4,24)
        self.world.plate("working_pocket_exit",750,100)
        self.world.door(766,100,inputs=["working_pocket_exit"])
        self.world.block(766,107,5,17)
        self.world.refresh()
        watch=SoftlockWatch()
        for _ in range(18):watch.update(self.game,.25)
        self.assertIsNone(self.game.recovery)

    def test_remote_box_holding_a_past_switch_keeps_time_escape_valid(self):
        self.player.x,self.player.y=750,100
        self.world.block(738,96,40,4);self.world.block(738,124,40,4)
        self.world.plate("remote_past_exit",730,100,timelines=("lab",))
        box=self.world.box(731,100);box.positions["lab"]=(731,100);box.x=700
        for x in (742,766):
            self.world.door(x,100,inputs=["remote_past_exit"])
            self.world.block(x,107,5,17)
        self.scene.timeline="moss";self.world.refresh()
        watch=SoftlockWatch()
        for _ in range(18):watch.update(self.game,.25)
        self.assertIsNone(self.game.recovery)

    def test_open_graph_gate_does_not_prove_a_softlock(self):
        self.player.x,self.player.y=747,100
        self.world.block(738,96,40,4);self.world.block(738,124,40,4)
        self.world.block(738,100,4,24)
        door=self.world.door(766,100);door._graph_open=True
        self.world.block(766,107,5,17);self.world.refresh()
        watch=SoftlockWatch()
        for _ in range(18):watch.update(self.game,.25)
        self.assertIsNone(self.game.recovery)

    def test_closed_graph_gate_still_detects_unreachable_plate_trap(self):
        self.player.x,self.player.y=747,100
        self.world.block(738,96,40,4);self.world.block(738,124,40,4)
        self.world.block(738,100,4,24)
        self.world.plate('outside_graph_exit',730,100)
        door=self.world.door(766,100,inputs=['outside_graph_exit']);door._graph_open=False
        self.world.block(766,107,5,17);self.world.refresh()
        watch=SoftlockWatch()
        for _ in range(18):watch.update(self.game,.25)
        self.assertIsNotNone(self.game.recovery)

    def test_pending_first_rat_scene_suspends_softlock_detection(self):
        self.game=Game(self.keyboard,100,42);self.game.enter_dungeon()
        self.scene=self.game.dungeon;self.world=self.scene.puzzles;self.player=self.game.player
        self.scene.rat_spoken=False
        self.world.block(self.player.x-1,self.player.y-1,10,10)
        watch=SoftlockWatch()
        for _ in range(18):watch.update(self.game,.25)
        self.assertIsNone(self.game.recovery)

    def test_acid_is_visible_and_pursuit_has_no_combat_health_hud(self):
        self.scene.preview_level(self.game,'boss')
        boss=self.scene.boss;left=self.scene.active_data['left']
        boss.state='tunnel';boss.acid_front=left+145
        canvas=Canvas(100,42,left+120,boss.floor-45,(9,12,17))
        boss.draw_background(canvas)
        _,row=canvas.screen_position(left+135,boss.floor-41)
        self.assertTrue(any(color[1]>color[0]*1.2 for color in canvas.pixels[int(row)]))
        self.assertNotIn('CAT 5/5',self.scene.hint())
        self.assertNotIn('CORE 5/5',self.scene.hint())

    def test_terminal_frame_uses_synchronized_rows_without_newline_scroll(self):
        frame=self.game.draw()
        self.assertIn('\x1b[?2026h',frame)
        self.assertTrue(frame.endswith('\x1b[?2026l'))
        self.assertNotIn('\r\n',frame)
        self.assertIn('\x1b[22;1f',frame)
