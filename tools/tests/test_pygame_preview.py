import importlib.util
import os
import unittest
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

if importlib.util.find_spec("pygame"):
    import pygame
else:
    pygame = None

from tools.tests.pygame_preview import PygameInput, PygameRenderer, create_game, run_preview
from render import Canvas


@unittest.skipIf(pygame is None, "Pygame preview is an optional dependency")
class PygamePreviewTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy"})
        self.environment.start()
        pygame.display.init()
        pygame.font.init()
        self.screen = pygame.display.set_mode((800, 500))
        self.keyboard = PygameInput(pygame)

    def tearDown(self):
        pygame.quit()
        self.environment.stop()

    def update_keys(self, physical, events=(), focused=True):
        state = defaultdict(bool, {key: True for key in physical})
        with patch.object(pygame.key, "get_pressed", return_value=state), patch.object(
            pygame.key, "get_focused", return_value=focused
        ):
            self.keyboard.update(events)

    def test_simultaneous_movement_jump_and_shift_have_independent_edges(self):
        self.update_keys({pygame.K_d, pygame.K_LSHIFT})
        self.assertTrue(self.keyboard.down("d"))
        self.assertTrue(self.keyboard.shift_held)
        self.update_keys({pygame.K_d, pygame.K_LSHIFT, pygame.K_SPACE})
        self.assertEqual(self.keyboard.pressed_keys, {"space"})
        self.update_keys({pygame.K_d, pygame.K_LSHIFT, pygame.K_SPACE})
        self.assertFalse(self.keyboard.pressed_keys)
        self.update_keys({pygame.K_d})
        self.assertTrue(self.keyboard.down("d"))
        self.assertFalse(self.keyboard.down("space"))
        self.assertFalse(self.keyboard.shift_held)

    def test_short_tap_survives_key_release_between_render_frames(self):
        events = [
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e),
            pygame.event.Event(pygame.KEYUP, key=pygame.K_e),
        ]
        self.update_keys(set(), events)
        self.assertFalse(self.keyboard.down("e"))
        self.assertTrue(self.keyboard.just_pressed("e"))

    def test_arrow_aliases_and_focus_loss(self):
        self.update_keys({pygame.K_RIGHT, pygame.K_UP})
        self.assertTrue(self.keyboard.down("d"))
        self.assertTrue(self.keyboard.down("w"))
        self.update_keys({pygame.K_RIGHT, pygame.K_UP}, focused=False)
        self.assertFalse(self.keyboard.held_keys)
        self.assertFalse(self.keyboard.pressed_keys)

    def test_pixels_are_upright_and_preserve_rgb_values(self):
        renderer = PygameRenderer(pygame, self.screen)
        canvas = Canvas(2, 2, 0, 0, (0, 0, 0))
        canvas.pixels = [[(255, 0, 0), (0, 255, 0)], [(0, 0, 255), (255, 255, 255)]]
        surface = renderer.pixel_surface(canvas)
        self.assertEqual(tuple(surface.get_at((0, 0)))[:3], (0, 0, 255))
        self.assertEqual(tuple(surface.get_at((1, 1)))[:3], (0, 255, 0))

    def test_window_resizing_preserves_pixel_aspect(self):
        for window in ((800, 500), (1270, 720), (320, 200)):
            x, y, width, height = PygameRenderer.fit_viewport(window, (100, 42))
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, PygameRenderer.HEADER_HEIGHT)
            self.assertLessEqual(x + width, window[0])
            self.assertLessEqual(y + height, window[1] - PygameRenderer.FOOTER_HEIGHT)
            self.assertAlmostEqual(width / height, 100 / 42, delta=0.04)

    def test_every_scene_and_native_popup_render_without_ansi_conversion(self):
        renderer = PygameRenderer(pygame, self.screen)
        for scene in ("forest", "eruption", "dungeon"):
            with self.subTest(scene=scene):
                game = create_game(self.keyboard, 80, 36, scene)
                canvas, hint = game.render_frame()
                renderer.draw(game, canvas, hint)
        game.dungeon.popup = True
        renderer.draw(game, canvas, "")
        self.assertGreater(renderer.viewport.width, 0)

    def test_pause_single_step_scene_switch_and_close(self):
        canvas = Canvas(80, 36, 0, 0, (1, 2, 3))
        first = SimpleNamespace(
            stage="hike",
            dungeon=None,
            update=Mock(),
            render_frame=Mock(return_value=(canvas, "")),
        )
        second = SimpleNamespace(
            stage="awakening",
            dungeon=None,
            update=Mock(),
            render_frame=Mock(return_value=(canvas, "")),
        )
        frames = [
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p)],
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_PERIOD)],
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F3)],
            [pygame.event.Event(pygame.QUIT)],
        ]
        clock = Mock()
        clock.tick.return_value = 16
        clock.get_fps.return_value = 60
        with patch(
            "tools.tests.pygame_preview.create_game", side_effect=[first, second]
        ) as create, patch.object(PygameRenderer, "draw"), patch.object(
            pygame.event, "get", side_effect=frames
        ), patch.object(
            pygame.time, "Clock", return_value=clock
        ), patch.object(
            pygame.key, "get_focused", return_value=True
        ), patch.object(
            pygame.key, "get_pressed", return_value=defaultdict(bool)
        ):
            run_preview()
        first.update.assert_called_once_with(1 / 120, set())
        second.update.assert_not_called()
        self.assertEqual(create.call_args_list[1].args[-1], "dungeon")
        self.assertFalse(pygame.display.get_init())


if __name__ == "__main__":
    unittest.main()
