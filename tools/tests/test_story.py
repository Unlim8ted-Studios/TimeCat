import math
import re
import unittest
from unittest.mock import patch

from engine.collisions import overlap_depth, support_height
from engine.entities import DungeonBlock
from engine.entities import Terrain
from engine.game import Game
from engine.render import Canvas


class Keyboard:
    shift_held = False

    def __init__(self):
        self.held = set()

    def down(self, key):
        return key in self.held


class CollisionTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(Keyboard(), level_builder=lambda game: None)
        self.player = self.game.player
        self.player.x = self.player.y = 0

    def wall(self, left=10, right=30, roughness=0):
        self.game.add_terrain([(left, 10), (right, 10)], roughness=roughness)

    def test_fast_movement_stops_at_left_face_instead_of_tunneling(self):
        self.wall()
        self.player.velocity_x = 500
        motion = self.player.move(70, 0)
        self.assertTrue(motion.wall_hit)
        self.assertAlmostEqual(self.player.x, 6, places=2)
        self.assertEqual(self.player.velocity_x, 0)

    def test_right_face_blocks_movement_from_the_other_direction(self):
        self.wall()
        self.player.x = 40
        self.player.move(-40, 0)
        self.assertAlmostEqual(self.player.x, 30, places=2)

    def test_thin_cliff_cannot_be_skipped(self):
        self.wall(right=10.1)
        self.player.move(100, 0)
        self.assertAlmostEqual(self.player.x, 6, places=2)

    def test_ragged_wall_is_resolved_without_penetrating_body(self):
        self.wall(roughness=3)
        self.player.move(30, 0)
        self.assertLess(
            overlap_depth(self.game, self.player.x, self.player.y, 4, 4), 1e-4
        )
        self.assertLess(self.player.x, 10)

    def test_falling_lands_on_surface_and_rising_hits_underside(self):
        self.wall()
        self.player.x, self.player.y = 12, 30
        self.player.velocity_y = -100
        result = self.player.move(0, -80)
        self.assertTrue(result.grounded)
        self.assertEqual(self.player.y, 10)
        self.game.terrain[0].bottom = -10
        self.player.y = -20
        self.player.velocity_y = 30
        self.player.move(0, 30)
        self.assertAlmostEqual(self.player.y, -14)

    def test_walkable_slope_does_not_stop_horizontal_movement(self):
        self.game.add_terrain([(0, 0), (40, 8)], roughness=0)
        self.player.x = 4
        self.player.y = support_height(self.game, 4, 4)
        self.player.grounded = True
        self.player.move(20, -0.1)
        self.assertAlmostEqual(self.player.x, 24)
        self.assertAlmostEqual(self.player.y, support_height(self.game, 24, 4))

    def test_solid_ceiling_does_not_become_the_floor(self):
        self.game.add(DungeonBlock(0, -10, 60, 10))
        self.game.add(DungeonBlock(0, 20, 60, 5))
        self.player.x, self.player.y = 10, 10
        self.player.velocity_y = -30
        result = self.player.move(0, -20)
        self.assertTrue(result.grounded)
        self.assertAlmostEqual(self.player.y, 0)

    def test_partially_embedded_player_can_move_out_of_wall(self):
        self.wall()
        self.player.x = 8
        self.player.move(-6, 0)
        self.assertAlmostEqual(self.player.x, 2)


class StoryTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard)

    def test_fractional_zoom_keeps_buffer_size_fixed(self):
        self.game.camera.zoom = 1.25
        canvas = self.game.camera.create_canvas((0, 0, 0))
        self.assertEqual(canvas.world_units_per_pixel, 1.25)
        self.assertEqual((canvas.width, canvas.height), (80, 36))

    def test_flight_stays_in_space_when_camera_zooms_back_in(self):
        self.game.enter_stage("eruption")
        self.game.cutscene.time = 14
        self.game.cutscene.update(self.game, 0)
        canvas, _ = self.game.render_frame()
        colors = [color for row in canvas.pixels for color in row]
        self.assertLess(sum(sum(color) / 3 for color in colors) / len(colors), 50)

    def test_purple_planet_stays_fully_inside_cutscene_viewport(self):
        for width, height in ((80, 36), (100, 42), (20, 12)):
            game = Game(self.keyboard, width, height)
            game.enter_stage("eruption")
            sequence = game.cutscene
            for time in (0, 3, 8, 10, 14, 17.7):
                sequence.time = time
                sequence.update(game, 0)
                canvas = game.camera.create_canvas((0, 0, 0))
                x, y, radius = sequence.purple_view(game, canvas)
                self.assertGreaterEqual(x - radius, 1)
                self.assertGreaterEqual(y - radius, 1)
                self.assertLessEqual(x + radius, width - 1)
                self.assertLessEqual(y + radius, height - 1)

    def test_cat_enters_from_left_and_shrinks_into_planet(self):
        self.game.enter_stage("eruption")
        sequence = self.game.cutscene
        positions, sizes = [], []
        for time in (sequence.FLIGHT_TIME, 14, 17.7):
            sequence.time = time
            sequence.update(self.game, 0)
            canvas = self.game.camera.create_canvas((0, 0, 0))
            planet = sequence.purple_view(self.game, canvas)
            x, y, scale = sequence.flight_sprite(canvas, planet)
            screen_x, screen_y = canvas.screen_position(x, y)
            positions.append(screen_x)
            sizes.append(scale)
            self.assertAlmostEqual(screen_y, planet[1], delta=2.1)
        self.assertLess(positions[0], 0)
        self.assertLess(positions[0], positions[1])
        self.assertLess(positions[1], positions[2])
        self.assertLess(sizes[-1], sizes[1] * 0.2)

    def test_cutscene_zoom_and_flight_have_continuous_camera_boundaries(self):
        self.game.enter_stage("eruption")
        sequence = self.game.cutscene
        for boundary in (8.0, sequence.FLIGHT_TIME):
            sequence.time = boundary - 0.001
            sequence.update(self.game, 0)
            before = (self.game.camera.x, self.game.camera.y, self.game.camera.zoom)
            sequence.update(self.game, 0.002)
            after = (self.game.camera.x, self.game.camera.y, self.game.camera.zoom)
            self.assertLess(math.dist(before, after), 2)

    def test_planet_reveal_explosion_and_flight_draw_without_text(self):
        self.game.enter_stage("eruption")
        sequence = self.game.cutscene
        for time in (0, 3.5, 8, 8.8, 12, 17.5):
            sequence.time = time
            sequence.update(self.game, 0)
            frame = self.game.draw()
            plain = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", frame)
            self.assertFalse(re.search(r"[A-Za-z]", plain))
        self.assertIsNotNone(sequence.explosion)
        self.assertGreater(len(sequence.explosion.particles), 0)
        self.assertIsNotNone(sequence.source)

    def test_cutscene_arrives_in_dungeon_and_unlocks_after_waking(self):
        self.game.enter_stage("eruption")
        self.game.update(18.5)
        self.assertIsNone(self.game.cutscene)
        self.assertIsNotNone(self.game.dungeon)
        self.assertEqual(self.game.stage, "awakening")
        self.assertTrue(self.game.controls_locked)
        self.game.update(1.7)
        self.assertEqual(self.game.stage, "dungeon")
        self.assertFalse(self.game.controls_locked)
        self.assertFalse(
            any(isinstance(entity, Terrain) for entity in self.game.entities)
        )

    def dungeon(self):
        self.game.enter_dungeon()
        self.game.enter_stage("dungeon")
        return self.game.dungeon

    def test_button_scene_floats_and_crashes_without_teaching_time_early(self):
        world = self.dungeon()
        self.game.player.x = 23
        self.game.pressed_keys = {"e"}
        world.update(self.game, 0)
        self.game.pressed_keys.clear()
        self.assertTrue(world.acquiring)
        for _ in range(20):
            world.update(self.game, 0.1)
        self.assertTrue(world.button.eaten)
        self.assertGreater(self.game.player.y, 2)
        self.assertTrue(any(prop.y > 2 for prop in world.props))
        self.assertTrue(self.game.draw())
        for _ in range(21):
            world.update(self.game, 0.1)
        self.assertTrue(world.crashed)
        self.assertEqual(world.timeline, "moss")
        self.assertFalse(world.bridge.enabled)
        self.assertIn("November 12", self.game.render_frame()[1])
        self.assertFalse(world.popup)
        self.assertFalse(world.time_unlocked)
        self.assertAlmostEqual(self.game.player.y, 0)

    def test_arrival_is_pristine_and_restart_restores_november_11(self):
        world = self.dungeon()
        self.assertEqual(world.timeline, "lab")
        self.assertTrue(world.bridge.enabled)
        self.assertIn("November 11", self.game.render_frame()[1])
        self.game.player.x = 23
        world.update(self.game, 0)
        world.update(self.game, 4)
        self.assertEqual(world.timeline, "moss")
        world.reset_current_level(self.game)
        self.assertEqual(world.timeline, "lab")
        self.assertTrue(world.bridge.enabled)
        self.assertFalse(world.button.eaten)
        self.assertFalse(world.time_unlocked)

    def test_eating_is_automatic_in_reach(self):
        world = self.dungeon()
        self.game.player.x = 23
        world.update(self.game, 0)
        self.assertTrue(world.acquiring)
        self.assertFalse(world.time_unlocked)

    def test_time_switch_is_locked_until_rat_exit_has_collapsed(self):
        world = self.dungeon()
        world.puzzles.reset_level(world.layout[0], "moss")
        world.button_eaten = True
        self.game.player.x = (
            world.puzzles.level_objects[world.layout[0]["refs"]["collapse"]].trigger_x
            + 1
        )
        self.game.update(0, {"f"})
        self.assertEqual(world.timeline, "moss")
        world.rat_spoken = True
        self.game.update(1)
        self.game.update(0)
        self.assertTrue(world.time_unlocked)
        self.assertTrue(world.popup)
        self.game.update(0, {"f"})
        self.assertEqual(world.timeline, "lab")
        self.assertTrue(world.bridge.enabled)

    def test_popup_dismissal_before_the_rat_does_not_swap(self):
        world = self.dungeon()
        world.puzzles.reset_level(world.layout[0], "moss")
        world.button_eaten = world.popup = True
        self.game.player.x = 23
        self.game.update(0, {"f"})
        self.assertFalse(world.popup)
        self.assertEqual(world.timeline, "moss")
        self.assertFalse(world.time_unlocked)

    def test_no_props_float_over_present_gap(self):
        world = self.dungeon()
        self.assertFalse(any(68 < prop.x < 140 for prop in world.props))

    def test_lab_foreground_is_visibly_brighter_than_background(self):
        from engine.render import draw_masonry

        background = Canvas(24, 16, 0, 0, (0, 0, 0))
        foreground = Canvas(24, 16, 0, 0, (0, 0, 0))
        draw_masonry(background, (0, 0, 24, 16), True)
        draw_masonry(foreground, (0, 0, 24, 16), True, True)
        for background_row, foreground_row in zip(background.pixels, foreground.pixels):
            for dark, light in zip(background_row, foreground_row):
                self.assertGreater(sum(light) - sum(dark), 200)

    def test_switch_cannot_materialize_door_inside_player(self):
        world = self.dungeon()
        world.puzzles.reset_level(world.layout[0], "moss")
        self.game.player.x = world.gate.x
        self.assertFalse(world.switch_timeline(self.game))
        self.assertEqual(world.timeline, "moss")
        self.assertFalse(world.gate.enabled)

    def test_dungeon_has_checkpoint_and_exit(self):
        world = self.dungeon()
        self.game.player.x, self.game.player.y = 146, 0
        world.update(self.game, 0)
        self.game.player.y = -80
        world.update(self.game, 0)
        self.assertIsNotNone(self.game.recovery)
        self.game.update(2.4)
        self.assertEqual(self.game.player.x, world.layout[0]["checkpoint"][0])
        self.game.player.x = 285
        world.update(self.game, 0)
        self.assertEqual(world.chamber_number, 2)

    def test_lab_bridge_crosses_gap_but_door_requires_moss(self):
        world = self.dungeon()
        world.puzzles.reset_level(world.layout[0], "moss")
        player = self.game.player
        self.assertIsNone(support_height(self.game, world.bridge.x + 10, 4, 1))
        world.gap_seen = world.time_unlocked = world.rat_spoken = (
            world.power_hint_shown
        ) = True
        world.puzzles.external_signals["rat_lever"] = True
        self.assertTrue(world.switch_timeline(self.game))
        self.assertEqual(support_height(self.game, world.bridge.x + 10, 4, 1), 0)
        player.x, player.y = world.bridge.x - 10, 0
        player.grounded = True
        self.keyboard.held = {"d"}
        for _ in range(1200):
            self.game.update(1 / 120)
        self.assertGreater(player.x, world.bridge.x + world.bridge.width)
        self.assertLessEqual(player.x + player.width, world.gate.x + 0.01)
        self.game.update(1 / 120, {"f"})  # Locked until the button is eaten.
        self.assertEqual(world.timeline, "lab")
        world.button_eaten = True
        self.game.update(1 / 120, {"f"})
        self.assertEqual(world.timeline, "moss")
        for _ in range(1200):
            self.game.update(1 / 120)
            if world.chamber_number == 2:
                break
        self.assertEqual(world.chamber_number, 2)

    def test_acquisition_zooms_in_without_growing_pixel_buffer(self):
        world = self.dungeon()
        self.game.player.x = 23
        self.game.update(0.01, {"e"})
        for _ in range(30):
            self.game.update(1 / 60)
        self.assertLess(self.game.camera.zoom, 0.65)
        canvas, _ = self.game.render_frame()
        self.assertEqual((canvas.width, canvas.height), (80, 36))

    def test_masonry_is_anchored_to_world_when_camera_moves(self):
        from engine.render import draw_masonry

        first = Canvas(32, 24, 0.25, 0.25, (0, 0, 0))
        second = Canvas(32, 24, 1.25, 0.25, (0, 0, 0))
        for canvas in (first, second):
            draw_masonry(canvas, (-10, -10, 100, 100))
        for row in range(24):
            self.assertEqual(first.pixels[row][1:], second.pixels[row][:-1])
        for offset in (0, 0.25, 0.5, 0.75):
            canvas = Canvas(32, 24, offset, offset, (0, 0, 0))
            draw_masonry(canvas, (-10, -10, 100, 100))
            seam = (14, 25, 20)
            self.assertGreaterEqual(
                sum(all(pixel == seam for pixel in row) for row in canvas.pixels), 5
            )


if __name__ == "__main__":
    unittest.main()
