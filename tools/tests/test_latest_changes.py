"""Arrival, portraits, flashlight controls and stable dialogue engine.ui."""

import ast
import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch
from engine.game import Game
from tools.tests.test_story import Keyboard
from editor.level_data import read_document
from engine.render import Canvas
from engine.collisions import overlap_depth
from engine.helpers import PAST, PRESENT


class LatestTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard, 100, 42)
        self.game.enter_dungeon()
        self.scene = self.game.dungeon

    def press(self, key):
        self.game.update(0, {key})
        self.game.pressed_keys.clear()

    def test_first_entrance_falls_through_roof_and_lands(self):
        self.assertGreater(self.game.player.y, 35)
        self.assertEqual(overlap_depth(self.game, self.game.player.x, 28, 4, 4, 0), 0)
        previous = self.game.player.y
        self.game.update(0.5)
        self.assertLess(self.game.player.y, previous)
        self.assertEqual(self.game.stage, "awakening")
        for _ in range(140):
            self.game.update(1 / 120)
        self.assertEqual(self.game.stage, "dungeon")
        self.assertAlmostEqual(self.game.player.y, 0)
        self.assertTrue(self.game.player.grounded)
        self.assertFalse(self.scene.button_eaten)

    def test_rat_moves_right_and_stays_hidden_until_eating(self):
        self.game.enter_stage("dungeon")
        self.assertGreater(self.scene.rat.x, self.scene.button.button_x + 60)
        canvas = Canvas(200, 80, 0, -8, (0, 0, 0))
        with patch.object(canvas, "polygon", wraps=canvas.polygon) as draw:
            self.scene.rat.draw(self.game, canvas)
            draw.assert_not_called()
            self.scene.button_eaten = True
            self.scene.rat.draw(self.game, canvas)
            self.assertGreater(draw.call_count, 0)
        cheese = [item for item in self.scene.decorations if item.kind == "cheese"]
        self.assertGreaterEqual(
            sum(item.x < self.scene.rat.x - 30 for item in cheese), 2
        )
        self.assertGreaterEqual(
            sum(abs(item.x - self.scene.rat.x) < 20 for item in cheese), 4
        )

    def test_repeated_scenery_is_removed(self):
        props = [
            item
            for level in read_document()["levels"]
            for item in level["objects"]
            if item["type"] == "decoration"
        ]
        self.assertLessEqual(sum(item.get("kind") == "desk" for item in props), 3)
        self.assertLessEqual(sum(item.get("kind") == "writing" for item in props), 2)
        self.assertGreater(sum(item.get("kind") == "plant" for item in props), 5)

    def test_flashlight_animation_notice_and_toggle(self):
        self.scene.preview_level(self.game, "archive")
        pickup = self.scene.puzzles.level_objects[
            self.scene.active_data["refs"]["flashlight"]
        ]
        self.game.player.x, self.game.player.y = pickup.x, pickup.y
        self.game.update(0)
        self.assertGreater(self.scene.flashlight_swallow, 1)
        self.assertTrue(self.game.controls_locked)
        self.assertFalse(self.scene.popup)
        self.game.update(0.6)
        self.assertGreater(self.scene.flashlight_swallow, 0)
        self.game.update(0.7)
        self.assertTrue(self.scene.popup)
        self.assertIn("Press L", " ".join(self.scene.popup_text()))
        self.press("l")
        self.assertFalse(self.scene.popup)
        self.assertTrue(self.scene.flashlight_on)
        self.press("l")
        self.assertFalse(self.scene.flashlight_on)
        self.press("l")
        self.assertTrue(self.scene.flashlight_on)

    def test_final_rat_area_blocks_time_and_is_solid_in_the_past(self):
        self.scene.preview_level(self.game, "archive")
        self.game.player.x, self.game.player.y = self.scene.return_rat.x - 20, -68
        self.assertFalse(self.scene.switch_timeline(self.game))
        self.assertFalse(self.scene.puzzles.switch())
        self.assertEqual(self.scene.timeline, PRESENT)
        self.scene.timeline = PAST
        for block in self.scene.puzzles.blocks:
            block.enabled = PAST in block.timelines
        self.assertGreater(overlap_depth(self.game, self.game.player.x, -68, 4, 4), 0)
        canvas = Canvas(100, 50, 1825, -75, (7, 9, 11))
        with patch.object(canvas, "polygon", wraps=canvas.polygon) as draw:
            self.scene.return_rat.draw(self.game, canvas)
            draw.assert_not_called()
        self.assertFalse(
            any(
                self.scene.return_rat.x - 35 <= door.x < 1920 and PAST in door.timelines
                for door in self.scene.puzzles.doors
            )
        )

    def test_terminal_dialogue_is_composed_once(self):
        self.game.enter_stage("dungeon")
        self.scene.button_eaten = True
        from levels.level2 import start_rat_introduction as start

        self.scene.dialogue = start(self.scene)
        self.scene.popup = True
        self.scene.dialogue.revealed = 20
        frame = self.game.draw()
        self.assertIn("Cat", frame)
        self.assertIn(chr(0x2580), frame)
        self.assertEqual(len(re.findall(r"\x1b\[[0-9;]*H", frame)), 1)
        from engine.render import terminal_cells

        canvas, _ = self.game.render_frame()
        first = terminal_cells(canvas)
        self.game._overlay_cells(first)
        self.scene.dialogue.revealed = 1000
        second = terminal_cells(canvas)
        self.game._overlay_cells(second)
        self.assertEqual(first[0], second[0])

    def test_entity_definitions_are_centralized(self):
        root = Path(__file__).resolve().parents[1]
        self.assertFalse((root / "story" / "dungeon").exists())
        for path in [*root.glob("*.py"), *(root / "story").rglob("*.py")]:
            if path.name == "entities.py":
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ClassDef):
                    self.assertFalse(
                        any(
                            isinstance(base, ast.Name)
                            and base.id
                            in ("Entity", "Particle", "TimelineBlock", "DungeonBlock")
                            for base in node.bases
                        ),
                        str(path),
                    )


class NativeDialogueTests(unittest.TestCase):
    def test_portraits_and_panel_size_are_stable_during_typewriter(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        try:
            import pygame
        except ImportError:
            self.skipTest("Optional Pygame renderer")
        from tools.tests.pygame_preview import PygameRenderer
        from levels.level2 import start_rat_introduction as start

        pygame.display.init()
        pygame.font.init()
        try:
            game = Game(Keyboard(), 100, 42)
            game.enter_dungeon()
            game.enter_stage("dungeon")
            scene = game.dungeon
            scene.button_eaten = True
            scene.dialogue = start(scene)
            scene.popup = True
            renderer = PygameRenderer(pygame, pygame.display.set_mode((1000, 600)))
            canvas, hint = game.render_frame()
            scene.dialogue.revealed = 2
            renderer.draw(game, canvas, hint)
            first = tuple(renderer.last_popup_rect)
            scene.dialogue.revealed = 1000
            renderer.draw(game, canvas, hint)
            self.assertEqual(tuple(renderer.last_popup_rect), first)
            scene.dialogue.index = 1
            renderer.draw(game, canvas, hint)
            self.assertEqual(tuple(renderer.last_popup_rect), first)
            self.assertIn("player_avatar", renderer.art_surfaces)
            self.assertIn("avatar", renderer.art_surfaces)
        finally:
            pygame.quit()


if __name__ == "__main__":
    unittest.main()
