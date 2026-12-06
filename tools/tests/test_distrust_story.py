"""Second-iteration warning, the alternate route, and non-hostile rat encounters."""

import os
import unittest
from unittest.mock import patch

from editor.level_data import read_document, validate_document
from engine.game import Game
from engine.helpers import PAST, PRESENT
from story_distrust import RAT_ENCOUNTERS
from tools.tests.test_story import Keyboard


class DistrustStoryTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(Keyboard(), 100, 44)
        self.game.start_scene("warning")
        self.scene = self.game.dungeon
        self.story = self.scene.chase.distrust

    def tick(self, seconds):
        for _ in range(round(seconds / .05)):
            self.game.update(.05)

    def until(self, state, timeout=20):
        for _ in range(round(timeout / .05)):
            if self.story.state == state:
                return
            self.game.update(.05)
        self.fail("Expected " + state + ", got " + self.story.state)

    def finish_dialogue(self):
        self.assertIsNotNone(self.scene.dialogue)
        lines = self.scene.dialogue.lines
        while self.scene.dialogue is not None:
            self.game.update(.25, {"enter"})
        return lines

    def test_warning_silence_retreat_and_escape_into_blank_branch(self):
        self.until("dialogue")
        self.assertTrue(self.game.controls_locked)
        self.assertEqual(self.finish_dialogue(), [("Cat", "Rat?")])
        start = self.story.rat.x
        self.tick(.5)
        self.assertGreater(self.story.rat.x, start)
        self.until("dialogue")
        self.assertEqual(self.finish_dialogue(), [("Rat", "Interesting.")])
        self.assertEqual(self.story.state, "silence")
        self.tick(2)
        self.assertIsNone(self.scene.dialogue)
        self.until("dialogue")
        self.assertEqual(self.finish_dialogue(), [("Rat", "How many times have we had this conversation?")])
        before = self.game.player.x
        self.tick(.5)
        self.assertGreater(self.game.player.x, before)
        self.assertEqual(self.game.player.facing_direction, -1)
        self.until("explore")
        self.assertEqual(self.scene.active_data["id"], "independent_lab_1")
        self.assertTrue(self.game.warning_seen)
        self.assertFalse(self.game.controls_locked)
        self.assertFalse(self.scene.puzzles.level_objects["distrust_branch_entry"].enabled)
        self.assertFalse(self.scene.rat_hostile)
        self.assertFalse(self.scene.rat_can_time_travel)
        self.game.render_frame()
        # Coming back to the message does not replay the confrontation.
        self.game.player.x = self.game.loop_message[0] + 4
        self.game.player.y = self.story.room["floor"]
        self.game.update(.05)
        self.assertEqual(self.story.state, "explore")

    def test_only_second_iteration_triggers_warning(self):
        game = Game(Keyboard(), 100, 44)
        game.start_scene("loop_restoration")
        game.player.x = 4897
        game.update(.05)
        self.assertEqual(game.story_iteration, 1)
        self.assertIsNone(game.dungeon.chase.distrust)
        self.assertIsNone(game.dungeon.dialogue)

    def test_occasional_encounters_progress_without_attacking(self):
        for number in (2, 4, 6):
            identifier = "independent_lab_" + str(number)
            self.game.start_scene(identifier)
            self.scene = self.game.dungeon
            self.story = self.scene.chase.distrust
            marker = self.scene.puzzles.level_objects[self.scene.active_data["refs"]["rat"]]
            self.game.player.x, self.game.player.y = marker.x - 14, marker.y
            self.game.update(.05)
            self.assertEqual(self.finish_dialogue(), RAT_ENCOUNTERS[identifier])
            self.assertIn(identifier, self.game.rat_encounters)
            self.assertFalse(self.scene.rat_hostile)
            self.assertFalse(self.scene.rat_can_time_travel)
            self.assertFalse(self.game.controls_locked)
            self.game.update(.05)
            self.assertIsNone(self.scene.dialogue)
            self.game.render_frame()
        self.assertNotIn("spider", " ".join(text for _, text in RAT_ENCOUNTERS["independent_lab_2"]).lower())
        self.assertIn("I think it wanted us apart.", [text for _, text in RAT_ENCOUNTERS["independent_lab_4"]])
        self.assertIn("It put that there. It knew you'd believe it.", [text for _, text in RAT_ENCOUNTERS["independent_lab_6"]])

    def test_friendly_rat_does_not_follow_timeline_changes(self):
        self.game.start_scene("independent_lab_2")
        scene = self.game.dungeon
        self.game.update(.05)
        story = scene.chase.distrust
        self.assertEqual(story.npc_phases["independent_lab_2"], PRESENT)
        self.assertTrue(scene.switch_timeline(self.game))
        self.assertEqual(scene.timeline, PAST)
        self.tick(1.2)
        self.assertFalse(scene.chase.started)
        self.assertEqual(scene.chase.jump_count, 0)
        with patch.object(story.npcs["independent_lab_2"], "draw") as draw_rat:
            self.game.render_frame()
            draw_rat.assert_not_called()

    def test_editor_sections_stay_blank_and_markers_are_movable(self):
        document = validate_document(read_document())
        previous = next(room for room in document["levels"] if room["id"] == "loop_restoration")
        for index in range(1, 7):
            room = next(room for room in document["levels"] if room["id"] == "independent_lab_" + str(index))
            self.assertEqual(previous["right"], room["left"])
            self.assertEqual(previous["floor"], room["floor"])
            self.assertTrue(all(obj["type"] in ("block", "mark") for obj in room["objects"]))
            self.assertEqual(bool(room["refs"]), index in (2, 4, 6))
            previous = room

    def test_editor_playtest_uses_second_iteration_story(self):
        from editor.playtest import apply_editor_checkpoint
        for identifier in ("loop_restoration", "independent_lab_4"):
            game = Game(Keyboard(), 100, 44)
            game.start_scene("dungeon")
            with patch.dict(os.environ, {"ASCIICAT_EDITOR_LEVEL": identifier,
                                         "ASCIICAT_EDITOR_TIMELINE": "moss"}, clear=True):
                apply_editor_checkpoint(game)
            self.assertEqual(game.story_iteration, 2)
            self.assertIsNotNone(game.dungeon.chase.distrust)
            expected = "restoration" if identifier == "loop_restoration" else identifier
            self.assertEqual(game.dungeon.active_data["id"], expected)

    def test_save_resume_preserves_warning_and_conversations(self):
        from engine.ui.title_screen import configure_game
        game = Game(Keyboard(), 100, 44)
        configure_game(game, {"slot": "1", "settings": {}, "saved": {
            "section": "independent_lab_4", "timeline": PRESENT, "iteration": 2,
            "loop_message": [4893, -193], "warning_seen": True,
            "rat_encounters": ["independent_lab_2", "independent_lab_4"],
        }})
        story = game.dungeon.chase.distrust
        self.assertTrue(story.seen)
        self.assertEqual(story.encounters, {"independent_lab_2", "independent_lab_4"})
        self.assertFalse(game.dungeon.puzzles.level_objects["distrust_branch_entry"].enabled)


if __name__ == "__main__":
    unittest.main()
