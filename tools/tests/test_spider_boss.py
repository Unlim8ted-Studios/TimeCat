"""Playable encounter checks: inputs, hit rules, causality, recovery and ending."""

import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from engine.helpers import PAST, PRESENT
from engine.render import Canvas
from engine.entities import WebStrand


class SpiderBossTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(Keyboard(), 100, 44)
        self.game.enter_dungeon()
        self.scene = self.game.dungeon
        self.scene.preview_level(self.game, "boss")
        self.boss = self.scene.boss
        self.game.player.x = 1942
        self.game.update(0.02)

    def tick(self, seconds):
        for _ in range(round(seconds / 0.02)):
            self.game.update(0.02)

    def test_escape_rat_enters_then_discusses_missing_component(self):
        self.boss.change_state("escape")
        self.boss.update(3.7)
        self.assertEqual(self.boss.state, "rat_arrival")
        self.assertFalse(self.boss.wall.enabled)
        self.assertTrue(self.boss.locked)
        start = self.boss.aftermath_rat.x
        self.boss.update(.5)
        self.assertGreater(self.boss.aftermath_rat.x, start)
        self.boss.update(2)
        dialogue = self.scene.dialogue
        self.assertEqual(dialogue.lines[0], ("Rat", "So that's where it's been hiding."))
        self.assertTrue(self.scene.popup)
        dialogue.on_finish()
        self.scene.dialogue = None
        self.scene.popup = False
        self.assertEqual(self.boss.state, "aftermath")
        self.assertTrue(self.boss.rat_conversation_done)
        self.assertFalse(self.boss.locked)

    def start_fight(self):
        self.tick(4.2)
        self.assertEqual(self.boss.state, "combat")

    def sever_four(self):
        for index in range(4):
            for hit in range(2):
                wx, wy = self.boss.actor.weak_point(index)
                self.game.player.x = wx - 6
                self.game.player.y = self.boss.floor
                self.game.player.facing_direction = 1
                self.boss.claw_cooldown = 0
                self.game.pressed_keys = {"j"}
                self.boss.update(0.02)
                self.boss.hit_pause = 0
        self.assertEqual(self.boss.destroyed_legs, 4)

    def test_intro_seals_room_descends_lands_then_returns_control(self):
        self.assertTrue(self.game.controls_locked)
        self.assertFalse(self.scene.puzzles.external_signals["boss_entry_open"])
        initial = self.boss.actor.center_x
        self.tick(2.95)
        self.assertLess(self.boss.actor.center_x, initial)
        self.assertTrue(
            any(name == "ceiling_impact" for name, _ in self.boss.sound_events)
        )
        self.assertTrue(self.boss.shockwaves)
        self.tick(1.2)
        self.assertFalse(self.game.controls_locked)

    def test_armor_rejects_and_only_exposed_past_segments_take_claw_damage(self):
        self.start_fight()
        wx, wy = self.boss.actor.weak_point(0)
        player = self.game.player
        player.x, player.y = wx - 6, wy - 3
        player.facing_direction = 1
        self.assertFalse(self.boss.claw())
        self.assertEqual(self.boss.leg_health, [2] * 8)
        self.assertTrue(any(name == "armor_ping" for name, _ in self.boss.sound_events))
        player.y = self.boss.floor
        self.assertTrue(self.scene.switch_timeline(self.game))
        self.boss.claw_cooldown = 0
        # Hitting body armor in the past also fails.
        player.x = self.boss.actor.center_x - 6
        player.y = self.boss.actor.center_y - 3
        self.assertFalse(self.boss.claw())
        self.boss.claw_cooldown = 0
        wx, wy = self.boss.actor.weak_point(0)
        player.x, player.y = wx - 6, self.boss.floor
        self.assertTrue(self.boss.claw())
        self.assertEqual(self.boss.leg_health[0], 1)
        self.assertGreater(self.boss.hit_pause, 0)

    def test_entire_temporal_fight_and_physical_walk_into_safe_aftermath(self):
        self.start_fight()
        self.game.update(0.02, {"q"})
        self.assertEqual(self.scene.timeline, PAST)
        self.sever_four()
        self.assertEqual(self.boss.state, "curl")
        self.tick(1.8)
        self.assertEqual(self.boss.state, "shell")
        self.assertFalse(self.boss.claw())
        self.game.player.y = -68
        self.game.update(0.02, {"q"})
        self.assertEqual(self.scene.timeline, PRESENT)
        self.assertEqual(self.boss.phase, 3)
        self.assertEqual(self.boss.leg_health[:4], [0] * 4)
        self.tick(2.1)
        for cycle in range(5):
            self.boss.begin_attack("acid")
            self.boss.resolve_attack()
            self.boss.actor.center_y = -58
            self.game.player.x = self.boss.actor.center_x - 6
            self.game.player.y = -62
            self.game.player.facing_direction = 1
            self.boss.claw_cooldown = 0
            self.assertTrue(self.boss.claw())
            self.boss.hit_pause = 0
        self.assertEqual(self.boss.state, "escape")
        self.assertFalse(self.scene.completed)
        self.tick(4)
        self.assertEqual(self.boss.state, "rat_arrival")
        self.tick(2)
        self.assertIsNotNone(self.scene.dialogue)
        # Advance the actual dialogue controls before checking the exit.
        for _ in range(len(self.scene.dialogue.lines) * 2):
            self.game.update(.2, {"enter"})
        self.assertEqual(self.boss.state, "aftermath")
        self.assertFalse(self.boss.wall.enabled)
        self.assertFalse(self.boss.actor.dead)
        self.assertFalse(self.scene.completed)
        self.game.player.x, self.game.player.y = self.boss.world_x(2175), self.boss.floor
        self.game.keyboard.held = {"d"}
        self.tick(3.6)
        self.assertGreater(self.game.player.x, self.boss.world_x(2220))
        self.assertFalse(self.scene.completed)
        self.assertFalse(self.scene.puzzles.level_objects["boss_far_wall"].enabled)

    def test_stab_warns_tracks_locked_target_and_can_be_dodged(self):
        self.start_fight()
        self.game.player.x = 2000
        self.boss.begin_attack("stab")
        target = self.boss.target_x
        health = self.boss.player_health
        self.boss.update(0.3)
        self.assertEqual(health, self.boss.player_health)
        self.game.player.x = 2015
        self.boss.update(0.65)
        self.assertEqual(target, self.boss.target_x)
        self.assertEqual(health, self.boss.player_health)
        self.boss.begin_attack("stab")
        self.boss.update(1)
        self.assertEqual(self.boss.player_health, health - 1)
        self.boss.resolve_attack()
        self.assertEqual(self.boss.player_health, health - 1)

    def test_second_stage_barrage_and_recovering_islands_never_all_sink(self):
        self.start_fight()
        self.scene.timeline = PAST
        self.boss.timeline_changed()
        self.boss.leg_health[:2] = [0, 0]
        self.boss.begin_attack("barrage")
        self.assertEqual(self.boss.barrage_remaining, 3)
        self.assertEqual(self.boss.attack, "stab")
        self.boss.phase = 3
        for island in self.boss.islands:
            for _ in range(2):
                self.boss.damage_platform(island.x + 10)
        self.assertLessEqual(sum(t > 0 for t in self.boss.sink_timers), 5)
        self.boss.update_islands(1)
        self.assertLess(self.boss.islands[0].y, -80)
        for _ in range(300):
            self.boss.update_islands(0.02)
        self.assertTrue(all(t == 0 for t in self.boss.sink_timers))
        self.assertTrue(all(island.y >= -80 for island in self.boss.islands))

    def test_death_resets_boss_history_and_arena(self):
        self.start_fight()
        self.boss.leg_health[0] = 0
        self.boss.core_health = 1
        self.boss.damage_platform(1970)
        self.boss.player_health = 1
        self.boss.invulnerability = 0
        self.boss.hurt_player(2000)
        self.assertIsNotNone(self.game.recovery)
        self.game.update(2.4)
        self.assertEqual(self.boss.state, "waiting")
        self.assertEqual(self.boss.leg_health, [2] * 8)
        self.assertEqual(self.boss.core_health, 5)
        self.assertEqual(self.scene.timeline, PRESENT)
        self.assertEqual(self.boss.wall.timelines, ("lab", "moss"))

    def test_breakable_strands_and_subpixel_lines_remain_visible(self):
        self.game.player.x, self.game.player.y = 1410, -48
        self.scene.locate(self.game)
        strand = self.game.add(WebStrand(self.scene.puzzles, 1412, -48))
        strand.update(self.game, 0.02)
        self.assertTrue(strand.broken)
        for offset in (0.01, 0.3, 0.8, 0.99):
            canvas = Canvas(20, 10, offset, offset, (0, 0, 0), 2)
            canvas.rectangle(5, 3, 0.05, 6, (255, 255, 255))
            self.assertGreater(
                sum(p != (0, 0, 0) for row in canvas.pixels for p in row), 0
            )

    def test_present_crawls_on_ceiling_then_past_legs_become_reachable(self):
        self.start_fight()
        self.assertAlmostEqual(self.boss.actor.center_y, -8, delta=1)
        for index in range(8):
            self.assertGreaterEqual(self.boss.actor.leg_points(index)[2][1], 8)
        self.boss.begin_attack("stab")
        self.assertEqual(self.boss.target_x, self.game.player.x + 2)
        self.assertTrue(self.scene.switch_timeline(self.game))
        self.assertEqual(self.boss.actor.center_y, self.boss.floor + 17)
        self.assertLess(self.boss.actor.weak_point(0)[1], self.boss.floor + 6)
        for _ in range(120):
            self.game.camera.update(self.game, 0.02)
        self.assertLessEqual(self.game.camera.visible_width, 151)

    def test_purple_field_locks_each_phase_until_its_objective_is_finished(self):
        self.start_fight()
        self.game.update(0.02, {"q"})
        self.assertEqual(self.scene.timeline, PAST)
        self.assertTrue(self.boss.temporal_lock)
        self.assertFalse(self.scene.switch_timeline(self.game))
        self.assertFalse(self.scene.puzzles.switch())
        self.game.update(0.02, {"q"})
        self.assertEqual(self.scene.timeline, PAST)
        self.sever_four()
        self.assertTrue(self.boss.temporal_lock)
        self.tick(1.8)
        self.assertFalse(self.boss.temporal_lock)
        self.game.player.y = -68
        self.assertTrue(self.scene.switch_timeline(self.game))
        self.assertEqual(self.boss.phase, 3)
        self.assertTrue(self.boss.temporal_lock)
        self.tick(2.1)
        self.assertFalse(self.scene.switch_timeline(self.game))
        self.assertEqual(self.scene.timeline, PRESENT)
        self.boss.change_state("aftermath")
        self.assertFalse(self.boss.temporal_lock)

    def test_terminal_camera_offsets_keep_detail_sampling_stable(self):
        from engine.render import draw_masonry

        images = []
        for offset in (0.05, 0.15, 0.3, 0.45):
            canvas = Canvas(32, 20, offset, offset, (0, 0, 0))
            draw_masonry(canvas, (0, 0, 40, 30), True, True)
            canvas.line(3, 2, 23, 17, (245, 210, 180))
            images.append(canvas.pixels)
        self.assertTrue(all(image == images[0] for image in images))

    def test_terminal_draws_all_boss_states_in_both_timelines(self):
        for timeline in (PAST, PRESENT):
            self.scene.timeline = timeline
            for state in (
                "intro",
                "combat",
                "curl",
                "shell",
                "unfold",
                "escape",
                "aftermath",
            ):
                self.boss.state = state
                canvas = Canvas(100, 44, 1930, -76, (5, 9, 12), 2.6)
                self.game.render_frame(canvas)
