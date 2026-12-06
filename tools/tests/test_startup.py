import io
import os
import re
import unittest
from unittest.mock import patch

import main
import engine.render as render
from engine.ui.keyboard import KeyboardInput


class ScriptedKeyboard:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.held = set()
        self.pressed_keys = set()
        self.closed = False

    def update(self):
        held = set(next(self.frames))
        self.pressed_keys = held - self.held
        self.held = held

    def down(self, key):
        return key in self.held

    def just_pressed(self, key):
        return key in self.pressed_keys

    def close(self):
        self.closed = True


class StartupTests(unittest.TestCase):
    def choose(self, frames, terminal=(80, 24)):
        keyboard = ScriptedKeyboard(frames)
        with patch(
            "engine.render.shutil.get_terminal_size", return_value=os.terminal_size(terminal)
        ):
            with patch("engine.render.time.sleep"), patch(
                "engine.render.sys.stdout", new_callable=io.StringIO
            ) as output:
                size = render.choose_viewport_size(keyboard)
        return size, output.getvalue()

    def test_arrows_resize_and_height_converts_to_game_pixels(self):
        size, output = self.choose([set(), {"left", "up"}, set(), {"enter"}])
        self.assertEqual(size, (78, 38))
        self.assertIn("78 columns x 19 terminal rows", output)
        self.assertIn("48;2;170;170;170m", output)

    def test_viewport_stays_inside_terminal(self):
        size, _ = self.choose([set(), {"right", "down"}, set(), {"enter"}], (30, 12))
        self.assertEqual(size, (29, 16))

    def test_launch_enter_must_be_released_before_confirmation(self):
        size, _ = self.choose([{"enter"}, {"enter"}, set(), {"left"}, {"enter"}])
        self.assertEqual(size[0], 78)

    def test_escape_cancels(self):
        size, _ = self.choose([{"escape"}])
        self.assertIsNone(size)

    def test_main_passes_selected_dimensions_to_game_and_restores_keyboard(self):
        keyboard = ScriptedKeyboard([{"x"}])
        with patch("main.KeyboardInput", return_value=keyboard), patch(
            "main.choose_viewport_size", return_value=(45, 28)
        ), patch("main.Game") as game, patch(
            "main.sys.stdout", new_callable=io.StringIO
        ):
            main.main(["--terminal","--scene","forest"])
        game.assert_called_once_with(keyboard, 45, 28)
        self.assertTrue(keyboard.closed)

    def test_pygame_mode_bypasses_terminal_input_and_setup(self):
        with patch("main.KeyboardInput") as keyboard, patch(
            "main.choose_viewport_size"
        ) as setup, patch("engine.render.render_pygame.run_preview") as preview:
            main.main(
                [
                    "--pygame",
                    "--scene",
                    "dungeon",
                    "--width",
                    "80",
                    "--height",
                    "36",
                    "--scale",
                    "6",
                ]
            )
        keyboard.assert_not_called()
        setup.assert_not_called()
        preview.assert_called_once_with("dungeon", 80, 36, 6,show_title=False)

    def test_instructions_are_centered_inside_the_selected_dimensions(self):
        for width, rows in ((100, 21), (40, 12), (20, 6)):
            with self.subTest(width=width, rows=rows):
                plain = [
                    re.sub(r"\x1b\[[0-9;]*m", "", line)
                    for line in render.viewport_preview(width, rows)
                ]
                self.assertEqual(len(plain), rows)
                self.assertTrue(all(len(line) == width for line in plain))
                title = next(line for line in plain if "Choose your viewport" in line)
                left = title.index("Choose your viewport")
                self.assertLessEqual(
                    abs(left - (width - left - len("Choose your viewport"))), 1
                )

    def test_instructions_have_black_text_and_gray_background(self):
        preview = "".join(render.viewport_preview(100, 21))
        self.assertIn("\x1b[30;48;2;170;170;170m", preview)
        self.assertTrue(preview.endswith("\x1b[0m"))

    def test_unix_arrows_can_arrive_in_separate_reads(self):
        keyboard = KeyboardInput.__new__(KeyboardInput)
        keyboard._input_buffer = ""
        keyboard._escape_deadline = 0
        chunks = iter(["\x1b[", "C\x1b[A\r"])
        keyboard._read_characters = lambda: iter(next(chunks))
        with patch("engine.ui.keyboard.time.monotonic", return_value=10):
            self.assertEqual(list(keyboard._read_keys()), [])
            self.assertEqual(list(keyboard._read_keys()), ["right", "up", "enter"])


if __name__ == "__main__":
    unittest.main()
