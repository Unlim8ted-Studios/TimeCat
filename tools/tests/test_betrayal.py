"""Authored continuation, playable door handoff, and the silent betrayal."""

import copy
import io
import unittest
import wave

from editor.level_data import read_document, validate_document
from editor.level_source import builder_document, generate_builders
from engine.game import Game
from engine.scene_audio import scene_sound_wav
from tools.tests.test_story import Keyboard


class BetrayalTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard, 100, 44)
        self.game.start_scene("final_boss")
        self.scene = self.game.dungeon
        self.sequence = self.scene.betrayal
        self.player = self.game.player
        self.sounds = []
        self.game.on_sound = self.sounds.append

    def tick(self, seconds, render=False):
        for _ in range(round(seconds / .05)):
            self.game.update(.05)
            if render:
                self.game.render_frame()

    def finish_dialogue(self):
        self.assertIsNotNone(self.scene.dialogue)
        while self.scene.dialogue is not None:
            self.game.update(.25, {"enter"})

    def enter_investigation(self):
        self.player.x, self.player.y = self.sequence.anchors["remains"].x - 12, self.sequence.floor
        self.game.update(.05, {"e"})
        self.assertEqual(self.sequence.state, "enter")
        self.tick(5)
        self.assertEqual(self.scene.dialogue.lines[0], ("Rat", "You actually did it."))
        self.finish_dialogue()
        self.tick(3)
        self.assertIn("get that door open", self.scene.dialogue.lines[0][1])
        self.finish_dialogue()
        self.assertEqual(self.sequence.state, "investigate")
        self.assertFalse(self.game.controls_locked)

    def test_authored_sections_roundtrip_with_story_references_intact(self):
        document = read_document()
        rooms=[data for data in document['levels'] if data['id'].startswith('deep_lab_')]
        self.assertTrue(rooms)
        for room in rooms:self.assertTrue(room['objects'])
        final=next(data for data in document['levels'] if data['id']=='final_boss')
        identifiers={obj['id'] for obj in final['objects']}
        self.assertTrue(set(final['refs'].values()).issubset(identifiers))
        parsed = builder_document(generate_builders(document))
        validate_document(parsed)
        self.assertEqual(len(parsed['levels']),len(document['levels']))

    def test_first_escape_opens_route_instead_of_ending_game(self):
        self.scene.preview_level(self.game, "boss")
        self.scene.boss.finish_aftermath()
        self.scene.boss.update(.05)
        barrier = self.scene.puzzles.level_objects["boss_far_wall"]
        self.assertFalse(barrier.enabled)
        self.assertEqual(tuple(barrier.timelines), ("lab",))
        self.assertFalse(self.scene.completed)
        self.player.x = self.scene.active_data["right"] + 1
        self.scene.locate(self.game)
        self.assertEqual(self.scene.active_data["id"], "deep_lab_1")

    def test_door_waits_for_editor_puzzle_and_actual_investigation(self):
        self.enter_investigation()
        self.tick(4)
        door = self.sequence.anchors["exit"]
        self.player.x = door.x - 8
        self.game.update(.05, {"e"})
        self.assertEqual(self.sequence.state, "investigate")
        self.assertFalse(door.powered)
        # An editor-authored pressure plate is the entire door puzzle here.
        plate = self.scene.puzzles.plate("authored_exit_solution", door.x - 10, door.y)
        door.inputs = (plate.name,)
        self.tick(.2)
        self.assertTrue(door.powered)
        self.assertEqual(self.scene.dialogue.lines[0], ("Cat", "I think I've got it."))

    def test_full_betrayal_hides_recording_and_ends_on_all_fours(self):
        self.enter_investigation()
        self.tick(3.2)
        self.assertTrue(self.sequence.recording_found)
        self.player.x = self.sequence.anchors["exit"].x - 9
        self.tick(1)
        self.scene.puzzles.external_signals["betrayal_door_solved"] = True
        self.tick(.1)
        self.finish_dialogue()
        self.tick(2)
        self.assertEqual(self.scene.dialogue.lines, [("Cat", "Rat?")])
        self.finish_dialogue()
        origin = self.game.camera.x
        self.tick(.5)
        self.assertIn("rat_chuckle", self.sounds)
        self.assertLess(self.game.camera.x, origin)
        self.tick(7)
        self.assertIn("rat_laughter", self.sounds)
        self.assertIn("rat_screech", self.sounds)
        # Exercise every pose through the actual renderer, with no subtitles
        # or dialogue disclosing the recording or the rat's intentions.
        states = set()
        for _ in range(500):
            states.add(self.sequence.state)
            self.game.update(.05)
            self.game.render_frame()
            self.assertIsNone(self.scene.dialogue)
            if self.sequence.state == "silence":
                before = len(self.sounds)
                self.tick(.3)
                self.assertEqual(len(self.sounds), before)
            if self.sequence.state == "finished":
                break
        self.assertEqual(self.sequence.state, "finished")
        self.assertTrue({"grab_box", "lift_box", "smash", "retrieve", "adjust", "swallow", "silence", "lunge"}.issubset(states))
        self.assertTrue(self.sequence.box_broken)
        self.assertTrue(self.sequence.component_swallowed)
        self.assertTrue(self.scene.rat_hostile)
        self.assertTrue(self.scene.rat_can_time_travel)
        self.assertFalse(self.game.controls_locked)
        self.assertAlmostEqual(self.sequence.rat.y, self.sequence.floor)
        self.assertIn("box_smash", self.sounds)
        self.assertIn("dial_click", self.sounds)
        self.assertIn("rat_gag", self.sounds)

    def test_room_and_story_marks_can_be_moved_in_editor(self):
        document = copy.deepcopy(read_document())
        data = next(room for room in document["levels"] if room["id"] == "final_boss")
        expected_floor=data['floor']+80
        expected_remains=next(obj['x'] for obj in data['objects'] if obj['id']==data['refs']['remains'])+1000
        data["left"] += 1000
        data["right"] += 1000
        data["floor"] += 80
        data["checkpoint"] = [data["checkpoint"][0] + 1000, data["checkpoint"][1] + 80]
        data["bounds_polygon"]=[[x+1000,y+80] for x,y in data.get("bounds_polygon",[])]
        for obj in data["objects"]:
            obj["x"] += 1000
            obj["y"] += 80
        self.game.enter_dungeon()
        from levels.level2 import enter
        enter(self.game, document=document)
        self.game.dungeon.preview_level(self.game, "final_boss")
        sequence = self.game.dungeon.betrayal
        self.assertEqual(sequence.floor, expected_floor)
        self.assertEqual(sequence.anchors["remains"].x, expected_remains)
        self.game.dungeon.puzzles.external_signals["final_spider_defeated"] = True
        self.game.update(.05)
        self.assertEqual(sequence.state, "enter")

    def test_restart_restores_box_and_passive_rat(self):
        self.enter_investigation()
        self.sequence.box_broken = self.sequence.component_swallowed = True
        self.scene.rat_hostile = True
        self.scene.reset_current_level(self.game)
        self.assertEqual(self.sequence.state, "waiting")
        self.assertFalse(self.sequence.box_broken)
        self.assertFalse(self.scene.rat_hostile)
        self.assertFalse(self.scene.puzzles.external_signals["betrayal_door_solved"])

    def test_procedural_rat_sounds_are_playable_pcm(self):
        for sound in ("rat_chuckle", "rat_laughter", "rat_screech", "box_smash", "rat_gag", "rat_land"):
            with wave.open(io.BytesIO(scene_sound_wav(sound)), "rb") as stream:
                self.assertEqual(stream.getnchannels(), 1)
                self.assertEqual(stream.getsampwidth(), 2)
                self.assertGreater(stream.getnframes(), 1000)


if __name__ == "__main__":
    unittest.main()
