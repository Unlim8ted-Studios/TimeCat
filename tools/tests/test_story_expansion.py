"""Story order, physical props, death resets, and the archive solution."""

import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from engine.helpers import PAST, PRESENT, overlaps
from editor.level_data import read_document
from engine.collisions import support_height


class ExpansionTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard, 100, 42)
        self.game.enter_dungeon()
        self.game.enter_stage("dungeon")
        self.scene = self.game.dungeon
        self.world = self.scene.puzzles
        self.player = self.game.player

    def press(self, key):
        self.game.update(0, {key})
        self.game.pressed_keys.clear()

    def stand(self, x, y):
        if self.world.carried is not None:
            self.world.carried.x += x - self.player.x
            self.world.carried.y += y - self.player.y
        self.player.x, self.player.y = x, y
        self.player.velocity_x = self.player.velocity_y = 0
        self.player.grounded = True
        self.player.facing_direction = 1

    def finish_dialogue(self):
        while self.scene.dialogue is not None:
            dialogue = self.scene.dialogue
            dialogue.revealed = len(dialogue.lines[dialogue.index][1])
            dialogue.time = 0.3
            self.game.update(0, {"enter"})
        self.game.pressed_keys.clear()

    def test_automatic_swallow_rat_lever_then_delayed_time_tutorial(self):
        self.stand(23, 0)
        self.game.update(0)
        self.assertTrue(self.scene.acquiring)
        self.assertFalse(
            any(
                block.x == 27 and block.y == 0 and block.width == 5
                for block in self.world.blocks
            )
        )
        for _ in range(500):
            self.game.update(1 / 120)
        self.assertTrue(self.scene.button_eaten)
        self.assertFalse(self.scene.popup)
        self.assertFalse(self.scene.time_unlocked)
        self.stand(self.scene.rat.x - 9, 0)
        self.game.update(0)
        self.assertIsNotNone(self.scene.dialogue)
        self.assertEqual(self.scene.dialogue.lines[0][0], "Cat")
        self.assertTrue(self.game.controls_locked)
        self.finish_dialogue()
        self.assertTrue(self.scene.rat_spoken)
        self.assertFalse(self.scene.time_unlocked)
        self.game.update(1)
        self.assertTrue(self.world.external_signals["rat_lever"])
        door = self.world.level_objects["rat_exit"]
        self.assertFalse(door.enabled)
        self.stand(
            self.world.level_objects[self.scene.layout[0]["refs"]["collapse"]].trigger_x
            + 1,
            0,
        )
        self.keyboard.held = {"d"}
        for _ in range(125):
            self.game.update(1 / 120)
        self.assertTrue(self.scene.time_unlocked)
        self.assertLess(self.player.x, self.scene.bridge.x)
        self.keyboard.held.clear()
        self.assertTrue(self.scene.popup)
        self.assertIn("Press F", " ".join(self.scene.popup_text()))
        self.press("f")
        self.assertEqual(self.scene.timeline, PAST)

    def test_death_restores_current_level_boxes_doors_and_platform(self):
        self.scene.preview_level(self.game, "timebox")
        box = next(
            box
            for box in self.world.boxes
            if not box.timebox and box.initial_state[0] == 1020
        )
        box.x = 1160
        box.save()
        cube = next(
            box
            for box in self.world.boxes
            if box.timebox and box.initial_state[0] < 1345
        )
        cube.x, cube.y, cube.timeline = 1229, -28, PAST
        swing = self.world.swings[0]
        swing.broken = True
        swing.y = -28
        door = next(door for door in self.world.doors if door.x == 1080)
        door.latched[PAST] = True
        self.player.y = -100
        self.game.update(0)
        self.assertIsNotNone(self.game.recovery)
        self.game.update(2.4)
        self.assertEqual((self.player.x, self.player.y), (1008, -28))
        self.assertEqual(box.positions[PRESENT], (1020, -28))
        self.assertEqual((cube.x, cube.y, cube.timeline), cube.initial_state)
        self.assertFalse(swing.broken)
        self.assertFalse(any(door.latched.values()))

    def test_broken_spike_platform_lands_instead_of_tunneling(self):
        self.scene.preview_level(self.game, "timebox")
        self.stand(1100, -28)
        swing = self.world.swings[0]
        for _ in range(360):
            self.game.update(1 / 120)
        self.assertTrue(swing.broken)
        enabled = swing.enabled
        swing.enabled = False
        floor = support_height(self.game, swing.x, swing.width, swing.y + 0.1)
        swing.enabled = enabled
        self.assertAlmostEqual(swing.y, floor)
        self.assertTrue(swing.enabled)

    def test_piston_button_has_no_door_outputs(self):
        data = read_document()
        for level in data["levels"]:
            for item in level["objects"]:
                if item["type"] == "door":
                    self.assertNotIn("piston_lower", item.get("inputs", []))
                    self.assertNotIn("piston_lower", item.get("latch_inputs", []))
        wires = [wire for wire in self.world.wires if wire.source == "piston_lower"]
        self.assertEqual(len(wires), 1)
        self.assertIn(wires[0].target, self.world.pistons)

    def test_mouse_carry_is_bounded_swept_and_box_can_be_pushed_after_drop(self):
        self.scene.preview_level(self.game, "timebox")
        box = next(box for box in self.world.boxes if box.initial_state[0] == 1020)
        self.stand(1015, -28)
        self.press("e")
        self.keyboard.mouse_world = (1017, -16)
        self.game.update(0.1)
        self.assertGreater(box.y, -25)
        self.assertLessEqual(
            (
                (box.x + 2.5 - self.player.x - 2) ** 2
                + (box.y + 2.5 - self.player.y - 2) ** 2
            )
            ** 0.5,
            10.1,
        )
        self.world.block(1024, -28, 1, 20)
        self.keyboard.mouse_world = (1050, -23)
        self.game.update(0.1)
        self.assertLessEqual(box.x + 5, 1024.01)
        self.keyboard.mouse_world = None
        box.x, box.y = 1020, -27
        self.press("e")
        self.assertFalse(box.carried)
        # Remove only the temporary test wall and verify real push movement.
        self.world.blocks[-1].enabled = False
        old = box.x
        self.player.move(2, 0)
        self.assertGreater(box.x, old)
        self.assertLessEqual(self.player.x + self.player.width, box.x + 0.02)

    def test_archive_solution_requires_present_access_past_piston_and_future_tunnel(
        self,
    ):
        self.scene.preview_level(self.game, "archive")
        self.game.update(0)
        self.assertTrue(self.scene.archive_entered)
        cube = self.world.level_objects["archive_timebox"]
        self.stand(1505, -48)
        self.press("e")
        self.assertIs(self.world.carried, cube)
        self.stand(1360, -48)
        self.game.update(0)
        self.press("f")
        self.assertEqual(self.scene.timeline, PAST)
        self.press("e")
        self.assertTrue(self.world.signal("archive_release"))
        self.stand(1374, -48)
        self.press("f")
        self.assertEqual(self.scene.timeline, PRESENT)
        self.assertFalse(cube.enabled)
        self.stand(1493, -48)
        self.press("f")
        self.assertEqual(self.scene.timeline, PAST)
        for _ in range(150):
            self.game.update(1 / 120)
        self.assertAlmostEqual(self.player.y, -68, delta=0.1)
        self.press("f")
        self.assertEqual(self.scene.timeline, PRESENT)
        self.stand(1543, -68)
        for _ in range(100):
            self.game.update(1 / 120)
        self.assertTrue(self.world.level_objects["archive_tunnel_collapse"].enabled)
        self.press("f")
        self.assertEqual(self.scene.timeline, PRESENT)
        self.stand(1624, -68)
        self.game.update(0)
        self.assertTrue(self.scene.flashlight)
        self.assertTrue(self.world.level_objects["archive_flashlight"].collected)
        self.game.update(1.3)
        self.assertTrue(self.scene.popup)
        self.press("enter")
        self.stand(1830, -68)
        self.game.update(0.01)
        self.assertTrue(self.scene.lights_on)
        self.assertTrue(self.game.controls_locked)
        self.game.update(0.7)
        self.assertIsNotNone(self.scene.dialogue)
        self.assertEqual(
            self.scene.dialogue.lines[0], ("Cat", "What are you doing here?")
        )
        self.finish_dialogue()
        self.assertFalse(self.scene.completed)
        self.assertTrue(self.scene.puzzles.external_signals["rat_exit_open"])

    def test_webs_respond_to_character_and_creepy_level_reset_restores_pickup(self):
        self.scene.preview_level(self.game, "archive")
        web = next(item for item in self.scene.decorations if item.kind == "web")
        self.stand(web.x + 3, web.y)
        self.player.velocity_x = 20
        web.update(self.game, 0.1)
        self.assertLess(self.player.velocity_x, 20)
        self.assertNotEqual(web.bend, 0)
        self.scene.flashlight = True
        self.world.level_objects["archive_flashlight"].collected = True
        self.scene.reset_current_level(self.game)
        self.assertFalse(self.scene.flashlight)
        self.assertFalse(self.world.level_objects["archive_flashlight"].collected)
        self.assertEqual(self.player.x, 1350)

    def test_cat_can_walk_the_entire_rough_tunnel_without_jumping(self):
        self.scene.preview_level(self.game, "archive")
        self.stand(1536, -68)
        self.keyboard.held = {"d"}
        heights = []
        for _ in range(2100):
            self.game.update(
                1 / 120,
                (
                    {"enter"}
                    if self.scene.popup and self.scene.popup_reason == "flashlight"
                    else ()
                ),
            )
            if self.player.grounded:
                heights.append(self.player.y)
            if self.player.x >= 1815:
                break
        self.keyboard.held.clear()
        self.assertGreaterEqual(self.player.x, 1815)
        self.assertGreater(max(heights) - min(heights), 0.8)
        self.assertTrue(self.scene.flashlight)
        self.assertFalse(self.scene.return_started)

    def test_scene_and_all_decorations_render_in_both_timelines(self):
        for name in ("dungeon", "restoration", "timebox", "archive"):
            if name != "dungeon":
                self.scene.preview_level(self.game, name)
            for timeline in (PRESENT, PAST):
                self.scene.timeline = timeline
                for decoration in self.scene.decorations:
                    decoration.update(self.game, 0)
                frame, hint = self.game.render_frame()
                self.assertEqual(len(frame.pixels), 42)
                self.assertEqual(len(frame.pixels[0]), 100)


if __name__ == "__main__":
    unittest.main()
