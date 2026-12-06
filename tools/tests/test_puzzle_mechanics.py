"""Solution sequences for both new levels, using the shared puzzle simulation."""

import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from engine.entities import Box, Door
from engine.helpers import PAST, PRESENT


class PuzzleTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard)
        self.game.enter_dungeon()
        self.scene = self.game.dungeon
        self.scene.preview_level(self.game, "restoration")
        self.world = self.scene.puzzles
        self.player = self.game.player

    def press(self, key):
        self.game.update(0, {key})
        self.game.pressed_keys.clear()

    def stand(self, x, y=-28):
        self.player.x, self.player.y = x, y
        self.player.velocity_x = self.player.velocity_y = 0
        self.player.grounded = True
        self.player.facing_direction = 1
        self.world.refresh()

    def carry_to(self, box, x, y=-28):
        self.stand(box.x - 5, box.y)
        self.press("e")
        self.assertIs(self.world.carried, box)
        # Arrange the endpoint for circuit tests; swept carrying is tested separately.
        self.stand(x - 5, y)
        box.x, box.y = x, y + 1
        box.save()
        self.game.update(0)
        self.press("e")
        self.assertFalse(box.carried)
        self.assertAlmostEqual(box.x, x)

    def door(self, x):
        return next(door for door in self.world.doors if door.x == x)

    def test_restoration_solution_reuses_box_and_resets_future_position(self):
        box = next(box for box in self.world.boxes if box.x == 700)
        self.press("f")
        self.assertEqual(self.scene.timeline, PAST)
        self.carry_to(box, 722)
        source = box.positions[PAST]
        self.stand(748)
        self.press("f")
        self.assertEqual(self.scene.timeline, PRESENT)
        self.assertTrue(self.world.signal("return_origin"))
        self.assertFalse(self.door(975).enabled)
        self.carry_to(box, 827)
        self.assertEqual(box.positions[PAST], source)
        self.assertTrue(self.world.signal("return_middle"))
        self.assertTrue(self.door(975).enabled)
        self.assertFalse(self.door(875).enabled)
        self.stand(865)
        self.player.move(40, 0)
        self.assertGreater(self.player.x, 880)
        self.stand(930)
        self.press("f")
        self.press("f")
        self.assertEqual((box.x, box.y), source)
        self.assertTrue(self.world.signal("return_origin"))
        self.assertFalse(self.world.signal("return_middle"))
        self.assertTrue(self.door(875).enabled)
        self.assertFalse(self.door(975).enabled)
        self.stand(965)
        self.player.move(40, 0)
        self.assertGreater(self.player.x, 980)

    def test_timebox_exists_once_and_travels_only_while_held(self):
        self.scene.preview_level(self.game, "timebox")
        cube = next(box for box in self.world.boxes if box.timebox)
        self.assertTrue(cube.enabled)
        self.press("f")
        self.assertFalse(cube.enabled)
        self.press("f")
        self.carry_to(cube, 1130, -12)
        self.stand(cube.x - 5, cube.y)
        self.press("e")
        self.press("f")
        self.assertEqual(cube.timeline, PAST)
        self.assertTrue(cube.enabled)
        self.assertIs(self.world.carried, cube)
        self.assertEqual(sum(box is cube for box in self.world.boxes), 1)
        self.press("e")
        self.stand(1140, -12)
        self.press("f")
        self.assertFalse(cube.enabled)
        self.assertEqual(cube.timeline, PAST)

    def test_timebox_level_solution_and_past_lower_passage(self):
        self.scene.preview_level(self.game, "timebox")
        normal = next(box for box in self.world.boxes if box.x == 1020)
        cube = next(box for box in self.world.boxes if box.timebox)
        self.carry_to(normal, 1066)
        self.assertFalse(self.door(1080).enabled)
        self.stand(1110)
        self.press("f")
        self.assertTrue(self.door(1080).enabled)
        self.assertFalse(cube.enabled)
        # Reach the shelf in the safe past, then materialize its green cube.
        self.stand(1098, -12)
        self.player.facing_direction = -1
        self.press("f")
        self.press("e")
        self.assertIs(self.world.carried, cube)
        self.press("f")
        self.assertIs(self.world.carried, cube)
        self.stand(1090)
        cube.x, cube.y = 1095, -27
        self.game.update(0)
        self.press("e")
        self.assertTrue(self.world.signal("piston_return"))
        self.assertFalse(self.door(1080).enabled)
        # Fetch the past crate through the return door, leaving the cube on its plate.
        self.carry_to(normal, 1160)
        self.stand(1140)
        self.press("f")
        self.assertFalse(cube.enabled)
        self.press("f")
        self.stand(cube.x - 5, cube.y)
        self.press("e")
        self.press("f")
        self.assertIs(self.world.carried, cube)
        # Fetch the cube before the final present-only crate move: another
        # roundtrip after that move would restore the crate from its past pose.
        self.stand(1130)
        cube.x, cube.y = 1135, -27
        self.press("e")
        self.carry_to(normal, self.world.plates["piston_hall"].x + 2)
        self.assertTrue(self.world.signal("piston_hall"))
        self.assertFalse(
            next(
                door for door in self.world.doors if "piston_hall" in door.inputs
            ).enabled
        )
        self.stand(cube.x - 5, cube.y)
        self.press("e")
        self.stand(1224.5)
        cube.x, cube.y = 1229.5, -27
        self.game.update(0)
        self.press("f")
        self.assertEqual(self.scene.timeline, PAST)
        self.press("e")
        self.assertTrue(self.world.signal("piston_lower"))
        self.assertFalse(self.door(1080).enabled)
        piston = self.world.pistons[0]
        self.stand(1044, piston.y + piston.height)
        initial = piston.y
        for _ in range(180):
            self.game.update(1 / 120)
        self.assertLess(piston.y, initial - 10)
        self.assertLess(self.player.y, -36)
        self.assertTrue(piston.powered)
        self.stand(1315, -48)
        self.player.move(20, 0)
        self.game.update(0)
        self.assertFalse(self.scene.completed)
        self.stand(1350, -48)
        self.game.update(0)
        self.assertEqual(self.scene.active_data["id"], "archive")

    def test_swing_breaks_kills_and_resets_on_timeline_roundtrip(self):
        self.scene.preview_level(self.game, "timebox")
        swing = self.world.swings[0]
        self.stand(1100)
        for _ in range(100):
            self.game.update(1 / 120)
        self.assertTrue(swing.broken)
        self.press("f")
        self.assertFalse(swing.broken)
        self.assertTrue(swing.enabled)
        self.press("f")
        self.assertFalse(swing.broken)
        self.stand(swing.x, swing.y + 2)
        self.game.update(0)
        self.assertIsNotNone(self.game.recovery)
        self.game.update(2.4)
        self.assertAlmostEqual(self.player.x, self.scene.level.checkpoint[0])

    def test_failed_switch_rolls_back_carried_cube_and_circuits(self):
        self.scene.preview_level(self.game, "timebox")
        cube = next(box for box in self.world.boxes if box.timebox)
        self.stand(cube.x - 5, cube.y)
        self.press("e")
        # Past hallway is solid: transfer must be rejected atomically.
        self.world.block(1236, -28, 7, 32, (PAST,))
        self.stand(1237)
        cube.x, cube.y = 1242, -27
        self.game.update(0)
        self.press("f")
        self.assertEqual(self.scene.timeline, PRESENT)
        self.assertEqual(cube.timeline, PRESENT)
        self.assertIs(self.world.carried, cube)
        self.assertTrue(cube.enabled)

    def test_safe_past_climb_reaches_timebox_shelf_with_normal_jumps(self):
        self.scene.preview_level(self.game, "timebox")
        self.press("f")
        self.stand(1166)
        for frame in range(100):
            self.keyboard.held = {"d"} if frame < 62 else {"a"}
            self.game.update(1 / 120, {"space"} if frame in (0, 30, 60) else ())
        for target in (1150, 1128, 1119, 1098):
            for _ in range(360):
                distance = target - self.player.x
                self.keyboard.held = (
                    {"a"} if distance < -0.7 else {"d"} if distance > 0.7 else set()
                )
                jump = (
                    {"space"} if self.player.grounded and abs(distance) > 0.7 else set()
                )
                self.game.update(1 / 120, jump)
                if abs(target - self.player.x) < 1.5 and self.player.grounded:
                    break
        self.keyboard.held.clear()
        self.assertGreater(self.player.y, -12.1)
        # Stand beside, rather than inside, the cube before returning to the present.
        self.stand(1098, -12)
        self.player.facing_direction = -1
        self.press("f")
        self.assertEqual(self.scene.timeline, PRESENT)
        self.press("e")
        self.assertTrue(self.world.carried.timebox)

    def test_carried_cube_cannot_materialize_inside_past_hallway_wall(self):
        self.scene.preview_level(self.game, "timebox")
        cube = next(box for box in self.world.boxes if box.timebox)
        self.stand(cube.x - 5, cube.y)
        self.press("e")
        self.world.block(1236, -28, 7, 32, (PAST,))
        self.stand(1230)
        cube.x, cube.y = 1235, -27
        self.game.update(0)
        self.press("f")
        self.assertEqual(self.scene.timeline, PRESENT)
        self.assertEqual(cube.timeline, PRESENT)

    def test_preview_starts_for_both_levels_use_normal_scene_and_render(self):
        from tools.tests.pygame_preview import create_game

        for name, left in (("restoration", 680), ("timebox", 1000)):
            game = create_game(self.keyboard, 100, 42, name)
            self.assertEqual(game.stage, "dungeon")
            self.assertGreater(game.player.x, left)
            self.assertTrue(game.dungeon.button_eaten)
            game.update(1 / 120)
            self.assertTrue(game.draw())

    def test_all_chambers_share_runtime_types(self):
        for room in self.scene.chambers.values():
            self.assertIsInstance(room.box, Box)
            self.assertIsInstance(room.door, Door)
            self.assertIn(room.box, self.world.boxes)
            self.assertIn(room.plate.name, self.world.plates)


if __name__ == "__main__":
    unittest.main()
