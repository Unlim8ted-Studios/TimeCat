"""Native rendering must never allocate or enlarge the terminal Canvas buffer."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
try:
    import pygame
except ImportError:
    pygame = None
from tools.tests.test_story import Keyboard


@unittest.skipIf(pygame is None, "Optional Pygame backend")
class NativeTests(unittest.TestCase):
    def setUp(self):
        from tools.maintenance.pygame_full import ArtworkCache

        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((800, 500))
        self.art = ArtworkCache(pygame)

    def tearDown(self):
        pygame.quit()

    def game_and_canvas(self, scene, width=800, height=400):
        from tools.tests.pygame_preview import create_game
        from tools.maintenance.pygame_full import NativeCanvas

        game = create_game(Keyboard(), 100, 100 * height / width, scene)
        return game, NativeCanvas(
            pygame, pygame.Surface((width, height)), game.camera, self.art
        )

    def test_every_scene_renders_without_terminal_canvas_or_compiled_sprites(self):
        for scene in ("forest", "dungeon", "restoration", "timebox", "archive", "boss"):
            game, canvas = self.game_and_canvas(scene)
            with patch(
                "engine.render.Canvas.__init__",
                side_effect=AssertionError("Terminal buffer used"),
            ):
                result, hint = game.render_frame(canvas)
            self.assertIs(result, canvas)
            self.assertEqual(canvas.surface.get_size(), (800, 400))
            self.assertFalse(hasattr(canvas, "pixels"))
            self.assertNotEqual(
                canvas.surface.get_at((400, 399)), pygame.Color(0, 0, 0, 255)
            )

    def test_all_boss_phases_render_with_native_shapes(self):
        from tools.maintenance.pygame_full import NativeCanvas

        game, _ = self.game_and_canvas("boss")
        game.player.x = 1990
        boss = game.dungeon.boss
        boss.actor.center_y = -51
        for _ in range(60):
            game.camera.update(game, 0.02)
        for timeline in ("moss", "lab"):
            game.dungeon.timeline = timeline
            for state in (
                "intro",
                "combat",
                "curl",
                "shell",
                "unfold",
                "escape",
                "aftermath",
            ):
                boss.state = state
                if state == "unfold":
                    boss.phase = 3
                    boss.leg_health[:4] = [0] * 4
                    boss.acid = 0.6
                canvas = NativeCanvas(
                    pygame, pygame.Surface((800, 400)), game.camera, self.art
                )
                with patch(
                    "engine.render.Canvas.__init__",
                    side_effect=AssertionError("Terminal grid used"),
                ):
                    game.render_frame(canvas)

    def test_rat_frames_are_drawn_with_primitives_without_loading_svg_images(self):
        from engine.entities import Rat, Player

        game, canvas = self.game_and_canvas("dungeon")
        with patch(
            "pygame.image.load", side_effect=AssertionError("Raster image loader used")
        ):
            for name, count in (
                ("sleep", 2),
                ("wake", 7),
                ("lever", 4),
                ("avatar", 1),
                ("player_avatar", 1),
            ):
                for index in range(count):
                    self.assertLess(index, {**Rat.frame_counts, **Player.frame_counts}[name])
                    self.art.get(name, index, 70)
                    canvas.sprite_world(name, index, 20, 0, 17)

    def test_eruption_never_captures_the_terminal_level_texture(self):
        game, canvas = self.game_and_canvas("eruption")
        sequence = game.cutscene
        for time in (0, 4, 8.5, 12, 17.9):
            sequence.time = time
            sequence.update(game, 0)
            from tools.maintenance.pygame_full import NativeCanvas

            canvas = NativeCanvas(
                pygame, pygame.Surface((800, 400)), game.camera, self.art
            )
            with patch.object(
                sequence,
                "_capture_landscape",
                side_effect=AssertionError("Raster capture used"),
            ):
                game.render_frame(canvas)
            self.assertIsNone(sequence.source)

    def test_original_svg_frames_render_at_requested_native_sizes(self):
        for name, index in (
            ("wake", 1),
            ("sleep", 1),
            ("lever", 3),
            ("avatar", 0),
            ("player_avatar", 0),
        ):
            first = self.art.get(name, index, 120)
            second = self.art.get(name, index, 360)
            self.assertEqual(second.get_height(), 360)
            self.assertGreater(
                second.get_bounding_rect().width, second.get_width() * 0.5
            )
            self.assertGreater(
                second.get_bounding_rect().height, second.get_height() * 0.7
            )
            self.assertAlmostEqual(
                second.get_width() / first.get_width(), 3, delta=0.03
            )

    def test_camera_subpixel_motion_does_not_change_world_detail_coverage(self):
        from tools.maintenance.pygame_full import NativeCanvas

        game, _ = self.game_and_canvas("dungeon")
        game.camera.zoom = 1
        game.camera.x = game.camera.y = 0

        def picture(x):
            game.camera.x = x
            surface = pygame.Surface((800, 400))
            canvas = NativeCanvas(pygame, surface, game.camera, self.art)
            canvas.clear((10, 20, 30))
            canvas.masonry((0, 0, 100, 50), True, True)
            canvas.line(2.17, 3.29, 60.11, 34.37, (187, 210, 190), 0.6)
            canvas.circle(40.31, 20.13, 7.17, (130, 150, 180))
            return surface

        first = picture(0)
        fractional = picture(0.04)  # 0.32 screen pixels, same pixel alignment.
        self.assertEqual(
            pygame.image.tostring(first, "RGB"),
            pygame.image.tostring(fractional, "RGB"),
        )
        shifted = picture(0.125)  # Exactly one screen pixel.
        self.assertEqual(
            pygame.image.tostring(first.subsurface((1, 0, 799, 400)), "RGB"),
            pygame.image.tostring(shifted.subsurface((0, 0, 799, 400)), "RGB"),
        )
        self.assertEqual(game.camera.x, 0.125)

    def test_projection_is_continuous_and_roundtrips_after_resize(self):
        for width, height in ((800, 400), (1280, 720), (1440, 600)):
            game, canvas = self.game_and_canvas("dungeon", width, height)
            first = canvas.screen_position(12.001, 2.002)
            second = canvas.screen_position(12.011, 2.012)
            self.assertGreater(second[0] - first[0], 0)
            self.assertLess(second[0] - first[0], 1)
            x, y = canvas.world_position(*first)
            self.assertAlmostEqual(x, 12.001)
            self.assertAlmostEqual(y, 2.002)
            self.assertAlmostEqual(
                canvas.world_width / canvas.world_height, width / height
            )

    def test_alpha_glitch_lighting_and_animation_share_native_surface(self):
        game, canvas = self.game_and_canvas("archive")
        scene = game.dungeon
        game.player.x = scene.return_rat.x - 10
        game.player.y = -68
        scene.lights_on = True
        canvas.rectangle(canvas.x, canvas.y, 10, 10, (255, 0, 0), 0.5)
        canvas.distort_rows(1.5)
        canvas.tint((5, 9, 12), 0.2)
        canvas.archive_lighting(scene, game)
        self.assertEqual(canvas.surface.get_size(), (800, 400))
        game, canvas = self.game_and_canvas("dungeon")
        scene = game.dungeon
        scene.button_eaten = True
        scene.rat.draw(game, canvas)

    def test_runtime_and_main_entry_point_do_not_use_preview_scaling(self):
        from tools.maintenance.pygame_full import run
        from tools.tests.pygame_preview import PygameRenderer

        with patch.object(
            PygameRenderer,
            "pixel_surface",
            side_effect=AssertionError("Preview upscaling used"),
        ):
            run("dungeon", 640, 360, max_frames=2)
        import main

        with patch("tools.maintenance.pygame_full.run") as native, patch(
            "main.KeyboardInput"
        ) as keyboard:
            main.main(
                [
                    "--pygame-full",
                    "--scene",
                    "archive",
                    "--window-width",
                    "1440",
                    "--window-height",
                    "900",
                ]
            )
        native.assert_called_once_with("archive", 1440, 900,show_title=False)
        keyboard.assert_not_called()


if __name__ == "__main__":
    unittest.main()
