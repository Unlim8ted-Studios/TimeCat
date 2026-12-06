"""Playable temporal pursuit, irreversible warning, and the second iteration."""

import unittest
from unittest.mock import patch

from editor.level_data import read_document, validate_document
from engine.game import Game
from engine.helpers import PRESENT, PAST
from levels.level2 import INTRO_DIALOGUE
from story_chase import second_iteration_document
from tools.tests.test_story import Keyboard


class ChaseStoryTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard, 100, 44)
        self.game.start_scene("rat_chase_1")
        self.scene = self.game.dungeon
        self.story = self.scene.chase
        self.sounds = []
        self.game.on_sound = self.sounds.append

    def tick(self, duration):
        for _ in range(round(duration / .05)):
            self.game.update(.05)

    def until(self, state, timeout=40):
        for _ in range(round(timeout / .05)):
            if self.story.state == state:
                return
            self.game.update(.05)
        self.fail("Did not reach " + state + ": " + self.story.state)

    def start_fall(self):
        self.game.start_scene("rat_chase_6")
        self.scene, self.story = self.game.dungeon, self.game.dungeon.chase
        drop = self.scene.puzzles.level_objects[self.story.drop_room["refs"]["drop"]]
        self.game.player.x = drop.x
        self.game.update(.05)

    def test_first_jump_has_a_second_of_peace_later_jumps_do_not(self):
        self.game.update(.05, {"f"})
        self.assertEqual(self.scene.timeline, PAST)
        self.assertFalse(self.story.visible)
        self.assertEqual(self.game.camera.shake_time, 0)
        self.assertFalse(self.game.controls_locked)
        self.tick(.9)
        self.assertFalse(self.story.visible)
        self.tick(.2)
        self.assertTrue(self.story.visible)
        self.assertGreater(self.story.rat.velocity_x, 0)
        self.assertGreater(self.game.camera.shake_time, 0)
        self.game.update(.05, {"f"})
        self.assertEqual(self.scene.timeline, PRESENT)
        self.assertFalse(self.story.visible)
        self.tick(.1)
        self.assertTrue(self.story.visible)
        self.assertEqual(self.story.jump_count, 2)
        self.assertIn("chase_quiet", self.sounds)
        self.assertIn("rat_screech", self.sounds)

    def test_chase_shells_and_replay_copies_are_authored_editor_sections(self):
        document = read_document()
        previous = next(room for room in document["levels"] if room["id"] == "final_boss")
        for index in range(1, 7):
            room = next(room for room in document["levels"] if room["id"] == "rat_chase_" + str(index))
            self.assertEqual(room["left"], previous["right"])
            self.assertFalse(any(obj["type"] in ("door", "plate", "box") for obj in room["objects"]))
            previous = room
        for source in ("dungeon_intro", "collapsed_light", "past_gate", "restoration"):
            original = next(room for room in document["levels"] if room["id"] == source)
            copied = next(room for room in document["levels"] if room["id"] == "loop_" + source)
            copied_puzzle = [obj for obj in copied["objects"] if obj["id"] != copied.get("refs", {}).get("warning_escape")]
            self.assertEqual(len(original["objects"]), len(copied_puzzle))
            self.assertEqual(copied["floor"], original["floor"] - 160)
            self.assertEqual(copied["left"], original["left"] + 4176)
            self.assertTrue(all(obj["id"].startswith("loop_") for obj in copied["objects"]))
        replay = validate_document(second_iteration_document(document))
        self.assertFalse(any(room["id"].startswith("loop_") for room in replay["levels"]))
        intro = replay["levels"][0]
        self.assertEqual(intro["refs"]["button"], document["levels"][0]["refs"]["button"])

    def test_fall_writes_both_lines_in_past_and_world_freezes_on_extraction(self):
        self.start_fall()
        self.assertEqual(self.story.state, "collapse")
        self.assertTrue(self.game.controls_locked)
        self.until("write")
        self.assertEqual(self.scene.active_data["id"], "loop_restoration")
        self.assertEqual(self.scene.timeline, PAST)
        roof = self.scene.puzzles.level_objects["loop_object_036"]
        self.assertTrue(roof.enabled)
        self.assertEqual(roof.timelines, (PAST,))
        self.assertTrue(self.story.wounded)
        self.assertFalse(self.story.visible)
        self.tick(4.5)
        self.assertGreater(self.story.message_progress, .4)
        self.assertLess(self.story.message_progress, .6)
        self.until("last_words")
        self.assertEqual(self.story.message_progress, 1)
        from engine.rig import blood_strokes
        self.assertEqual(self.story.ink, blood_strokes(*self.story.message))
        self.assertEqual(self.scene.dialogue.lines, [("Rat", "Now I have it all.")])
        while self.scene.dialogue is not None:
            self.game.update(.25, {"enter"})
        self.until("freeze")
        self.assertTrue(self.story.frozen)
        self.assertFalse(self.scene.button_eaten)
        before = self.game.elapsed_time, self.game.player.x, self.game.player.y
        particles = [(particle.x, particle.y) for system in self.game.particle_systems for particle in system.particles]
        self.tick(.5)
        self.assertEqual(before, (self.game.elapsed_time, self.game.player.x, self.game.player.y))
        self.assertEqual(particles, [(particle.x, particle.y) for system in self.game.particle_systems for particle in system.particles])
        self.game.render_frame()
        original_scene = self.scene
        self.tick(2.2)
        self.assertIsNot(self.game.dungeon, original_scene)
        replay = self.game.dungeon
        self.assertEqual(self.game.story_iteration, 2)
        self.assertEqual(replay.active_data["id"], "dungeon_intro")
        self.assertTrue(replay.acquiring)
        self.assertEqual(replay.timeline, PAST)
        self.assertFalse(replay.time_unlocked)
        self.assertEqual(replay.chase.message, self.game.loop_message)
        self.assertEqual(replay.chase.message_progress, 1)
        self.tick(3)
        self.assertEqual(replay.timeline, PRESENT)
        self.assertFalse(replay.acquiring)
        self.assertFalse(replay.chase.started)
        from levels.level2 import start_rat_introduction
        self.assertEqual(start_rat_introduction(replay).lines, INTRO_DIALOGUE)

    def test_final_floor_is_intact_in_past(self):
        self.game.start_scene("rat_chase_6")
        self.scene, self.story = self.game.dungeon, self.game.dungeon.chase
        self.game.player.x = 4897
        self.assertTrue(self.scene.switch_timeline(self.game))
        self.game.update(.05)
        self.assertEqual(self.scene.timeline, PAST)
        self.assertEqual(self.story.state, "chase")
        self.assertTrue(self.scene.puzzles.level_objects["chase_return_past_wall"].enabled)

    def test_saved_second_iteration_resumes_in_copies_with_warning(self):
        from engine.ui.title_screen import configure_game
        game = Game(Keyboard(), 100, 44)
        configure_game(game, {"slot": "1", "settings": {}, "saved": {
            "section": "restoration", "timeline": PRESENT, "iteration": 2,
            "loop_message": [4893, -193],
        }})
        self.assertEqual(game.story_iteration, 2)
        self.assertEqual(game.dungeon.active_data["left"], 4856)
        self.assertEqual(game.dungeon.chase.message, [4893, -193])
        self.assertEqual(game.dungeon.chase.message_progress, 1)
        self.assertFalse(game.dungeon.chase.started)

    def test_reset_preserves_copied_puzzle_edits_and_clears_hostile_rat(self):
        document = read_document()
        copied = next(room for room in document["levels"] if room["id"] == "loop_restoration")
        copied["objects"][0]["width"] = 139
        replay = second_iteration_document(document)
        restored = next(room for room in replay["levels"] if room["id"] == "restoration")
        self.assertEqual(restored["objects"][0]["width"], 139)


if __name__ == "__main__":
    unittest.main()
