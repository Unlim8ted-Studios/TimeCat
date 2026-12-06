"""Puzzle state, physical gates, and directional historical changes."""

import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from engine.render import Canvas


class CausalityTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard)
        self.game.enter_dungeon()
        self.game.enter_stage("dungeon")
        self.scene = self.game.dungeon
        self.scene.button_eaten = True
        self.scene.enter_chamber(self.game, 2)
        self.room = self.scene.chamber

    def press(self, key):
        self.game.update(0, {key})
        self.game.pressed_keys.clear()

    def test_walking_into_room_keeps_player_camera_and_entities(self):
        game = Game(self.keyboard)
        game.enter_dungeon()
        game.enter_stage("dungeon")
        scene = game.dungeon
        scene.button_eaten = True
        game.player.x, game.player.y = 278, 0
        game.player.grounded = True
        game.camera.x = 250
        box = scene.chambers[2].box
        self.keyboard.held = {"d"}
        previous_x = game.player.x
        for _ in range(240):
            game.update(1 / 120)
            self.assertGreaterEqual(game.player.x, previous_x)
            self.assertLess(game.player.x - previous_x, 0.31)
            previous_x = game.player.x
        self.assertEqual(scene.chamber_number, 2)
        self.assertLess(game.player.y, 0)
        self.assertIs(scene.chamber.box, box)
        self.assertIn(box, game.entities)
        self.assertEqual(scene.timeline, "moss")
        self.assertGreater(game.camera.x, 250)

    def test_fixture_box_is_grounded_in_both_timelines(self):
        for timeline in ("lab", "moss"):
            x, y = self.room.box.positions[timeline]
            self.assertEqual(x, self.room.origin + 80)
            self.assertEqual(y, self.room.floor)
        self.assertLessEqual(self.room.door.height, self.game.player.height * 2)

    def test_arrival_ledge_and_present_box_trapped(self):
        self.assertEqual(self.game.player.y, self.room.floor + 14)
        self.game.player.x, self.game.player.y = self.room.origin + 76, self.room.floor
        self.press("e")
        self.assertTrue(self.room.box.trapped)
        self.assertFalse(self.room.box.carried)

    def test_past_movement_frees_descendant_and_future_does_not_write_back(self):
        self.press("f")
        self.game.player.x, self.game.player.y = self.room.origin + 75, self.room.floor
        self.press("e")
        self.assertTrue(self.room.box.carried)
        self.game.player.x = self.room.origin + 108
        self.room.box.x = self.game.player.x + 5
        self.game.update(0)
        self.press("e")
        past = self.room.box.positions["lab"]
        self.press("f")
        self.assertEqual(self.scene.timeline, "moss")
        self.assertFalse(self.room.box.trapped)
        self.assertEqual(self.room.box.x, past[0])
        self.game.player.x, self.game.player.y = self.room.box.x - 5, self.room.floor
        self.press("e")
        self.game.player.x = self.room.origin + 125
        self.room.box.x = self.game.player.x + 5
        self.game.update(0)
        self.press("e")
        self.assertEqual(self.room.box.positions["lab"], past)
        self.assertNotEqual(self.room.box.positions["moss"], past)

    def test_plate_releases_when_cat_leaves_but_box_holds_it(self):
        player = self.game.player
        player.x, player.y = self.room.plate_x, self.room.floor
        self.game.update(0)
        self.assertTrue(self.room.powered)
        self.assertFalse(self.room.door.enabled)
        player.x = self.room.origin + 140
        self.game.update(0)
        self.assertFalse(self.room.powered)
        self.assertTrue(self.room.door.enabled)
        self.room.box.x, self.room.box.y = self.room.plate_x, self.room.floor
        self.room.box.save()
        self.game.update(0)
        self.assertTrue(self.room.powered)
        player.x = self.room.origin + 145
        player.move(40, 0)
        self.assertGreater(player.x, self.room.origin + 160)

    def test_past_exit_is_unfinished_wall_even_with_box_on_plate(self):
        self.press("f")
        self.room.box.x, self.room.box.y = self.room.plate_x, self.room.floor
        self.room.box.save()
        self.game.player.x, self.game.player.y = self.room.origin + 145, self.room.floor
        self.game.update(0)
        self.assertFalse(self.room.has_mechanism)
        self.assertTrue(
            any(
                block.enabled
                and block.x == self.room.door.x
                and block.y == self.room.door.y
                for block in self.scene.puzzles.blocks
            )
        )
        self.game.player.move(30, 0)
        self.assertLess(self.game.player.x, self.room.origin + 155)

    def test_followup_present_solution_does_not_open_past_gate(self):
        self.scene.enter_chamber(self.game, 3)
        room = self.scene.chamber
        room.box.x, room.box.y = room.plate_x, room.floor
        room.box.save()
        self.game.player.x, self.game.player.y = room.origin + 70, room.floor
        self.press("f")
        self.assertEqual(room.box.x, room.origin + 55)
        self.game.update(0)
        self.assertFalse(room.powered)
        self.assertTrue(room.door.enabled)
        # Moving the source box instead opens the gate and updates its descendant.
        room.box.x, room.box.y = room.plate_x, room.floor
        room.box.save()
        self.game.update(0)
        self.assertTrue(room.powered)
        self.assertFalse(room.door.enabled)
        self.assertEqual(room.box.positions["moss"], (room.plate_x, room.floor))

    def test_both_chambers_render_in_both_timelines_and_complete_in_order(self):
        for number in (2, 3):
            self.scene.enter_chamber(self.game, number)
            for timeline in ("moss", "lab"):
                self.scene.timeline = timeline
                self.scene.chamber.apply_timeline(self.game)
                canvas, hint = self.game.render_frame()
                self.assertIsInstance(canvas, Canvas)
                self.assertIn("E:", hint)
        self.game.player.x = 675
        self.game.update(0)
        self.assertFalse(self.scene.completed)
        self.game.player.x = 690
        self.game.update(0)
        self.assertEqual(self.scene.level.name, "Restoration")


if __name__ == "__main__":
    unittest.main()
