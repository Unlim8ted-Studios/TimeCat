"""Rig targets, vent traversal and a truly frozen frame before reality tears."""
import math
import unittest
from unittest.mock import patch

from engine.game import Game
from engine.rig import blood_strokes, solve_limb, writing_target
from tools.tests.test_story import Keyboard


class StoryAnimationTests(unittest.TestCase):
    def test_warning_is_a_single_complete_line(self):
        from engine.rig import WARNING_TEXT
        self.assertEqual(WARNING_TEXT, "DON'T TRUST HIM. KEEP IT ALIVE.")
        points = [start for start, end in blood_strokes(0, 0)]
        self.assertLessEqual(max(y for x, y in points) - min(y for x, y in points), 1.21)
        self.assertGreater(max(x for x, y in points), 35)

    def test_limb_solver_reaches_nearby_targets_without_detaching(self):
        hip, target = (2, 3), (3, .8)
        knee, paw = solve_limb(hip, target)
        self.assertAlmostEqual(math.dist(hip, knee), 1.7)
        self.assertAlmostEqual(math.dist(knee, paw), 1.7)
        self.assertAlmostEqual(math.dist(paw, target), 0)

    def test_blood_writing_targets_the_actual_ink_and_rat_is_hidden(self):
        game = Game(Keyboard(), 100, 44)
        game.start_scene("rat_chase_6")
        story = game.dungeon.chase
        game.player.x = 4906
        for _ in range(300):
            game.update(.05)
            if story.state == "write": break
        self.assertEqual(story.state, "write")
        for _ in range(35): game.update(.05)
        target = writing_target(story.ink, story.message_progress)
        self.assertEqual(game.player.paw_targets[1], target)
        self.assertFalse(story.visible)
        self.assertGreater(story.message_progress, 0)
        self.assertEqual(story.ink, blood_strokes(*story.message))
        game.render_frame()

    def test_vent_climb_cover_entry_and_exit_drop(self):
        game = Game(Keyboard(), 100, 44)
        game.start_scene("warning")
        story = game.dungeon.chase.distrust
        states, climbed, heights = set(), False, []
        for _ in range(800):
            keys = {"enter"} if game.dungeon.dialogue is not None else ()
            game.update(.05, keys)
            states.add(story.state)
            if story.state == "vent_climb":
                climbed |= bool(getattr(game.player, "paw_targets", {}))
            if story.state == "entry_fade": heights.append(game.player.y)
            if story.seen and story.state == "explore": break
        self.assertTrue({"vent_climb", "vent_rip", "vent_enter", "exit_fade", "entry_fade"}.issubset(states))
        self.assertTrue(climbed)
        self.assertGreater(max(heights), min(heights))
        self.assertEqual(game.dungeon.active_data["id"], "independent_lab_1")
        self.assertEqual(game.player.paw_targets, {})

    def test_vent_exists_on_both_visits_and_both_dates(self):
        game = Game(Keyboard(), 100, 44)
        game.start_scene("restoration")
        vents = [e for e in game.entities if type(e).__name__ == 'Vent']
        self.assertGreaterEqual(len(vents), 3)
        for vent in vents:
            self.assertEqual(set(vent.editor_timelines), {'lab', 'moss'})
        # Stationary vents use the normal entity pass, never the overlay.
        import vents as artwork
        from engine.render import Canvas
        canvas=Canvas(30,20,0,0,(0,0,0))
        artwork.draw_vent(canvas,10,8,scenery=False)
        self.assertFalse(any(any(pixel) for row in canvas.pixels for pixel in row))
        artwork.draw_vent(canvas,10,8,scenery=False,cover_time=.1)
        self.assertTrue(any(any(pixel) for row in canvas.pixels for pixel in row))

    def test_freeze_has_a_still_beat_then_distortion(self):
        game = Game(Keyboard(), 100, 44)
        game.start_scene("rat_chase_6")
        story = game.dungeon.chase
        game.player.x = 4906
        for _ in range(900):
            game.update(.05, {"enter"} if game.dungeon.dialogue is not None else ())
            if story.frozen: break
        self.assertTrue(story.frozen)
        pixels = game.render_frame()[0].pixels
        clock = game.elapsed_time
        for _ in range(8): game.update(.05)
        self.assertEqual(game.elapsed_time, clock)
        self.assertEqual(game.render_frame()[0].pixels, pixels)
        for _ in range(14): game.update(.05)
        self.assertEqual(game.elapsed_time, clock)
        self.assertNotEqual(game.render_frame()[0].pixels, pixels)

    def test_running_rat_changes_articulation_and_can_face_left(self):
        from rat_poses import draw_running_rat
        from engine.render import Canvas
        a = Canvas(60, 30, -20, -5, (0, 0, 0))
        b = Canvas(60, 30, -20, -5, (0, 0, 0))
        c = Canvas(60, 30, -20, -5, (0, 0, 0))
        draw_running_rat(a, 0, 0, .03, True)
        draw_running_rat(b, 0, 0, .13, True)
        draw_running_rat(c, 0, 0, .13, True, direction=-1)
        self.assertNotEqual(a.pixels, b.pixels)
        self.assertNotEqual(b.pixels, c.pixels)

    def test_extraction_pins_then_pulls_button_clear_before_freeze(self):
        game = Game(Keyboard(), 100, 44)
        game.start_scene("rat_chase_6")
        story = game.dungeon.chase
        game.player.x = 4906
        states = set()
        for _ in range(1000):
            game.update(.05, {"enter"} if game.dungeon.dialogue is not None else ())
            states.add(story.state)
            if story.frozen: break
        self.assertTrue({"extract_pin", "extract_grip", "extract_pull"}.issubset(states))
        self.assertGreater(math.dist(story.button_position, story.wound_position), 6)
        self.assertGreater(story.button_position[1], game.player.y + 7)
        self.assertLess(game.camera.zoom, .5)
        self.assertFalse(game.dungeon.button_eaten)
        self.assertFalse(game.dungeon.time_unlocked)
        self.assertTrue(story.frozen)


if __name__ == "__main__":
    unittest.main()
