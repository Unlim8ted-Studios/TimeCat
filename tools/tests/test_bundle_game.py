"""The export must work with no project modules or level files on disk."""

import ast
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.maintenance.bundle_game import ROOT, build


class BundleTests(unittest.TestCase):
    @unittest.skipIf(importlib.util.find_spec("pygame") is None, "Optional Pygame backend")
    def test_native_renderer_runs_from_export(self):
        script = '''
import os, runpy, sys
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
namespace = runpy.run_path(sys.argv[1], run_name="export")
import pygame
create_game = namespace["create_game"]
NativeCanvas = namespace["NativeCanvas"]
ArtworkCache = namespace["ArtworkCache"]
class Input:
    mouse_world = None
    shift_held = False
    def down(self, key): return False
    def just_pressed(self, key): return False
pygame.display.init()
pygame.font.init()
pygame.display.set_mode((800, 400))
artwork = ArtworkCache(pygame)
for scene in ("forest", "collapse", "dungeon", "restoration", "timebox", "archive", "boss"):
    game = create_game(Input(), 100, 50, scene)
    canvas = NativeCanvas(pygame, pygame.Surface((800, 400)), game.camera, artwork)
    result, hint = game.render_frame(canvas)
    assert result is canvas
pygame.quit()
print("Native export OK")
'''
        with tempfile.TemporaryDirectory() as directory:
            output = build(Path(directory) / "engine/game.py")
            result = subprocess.run(
                [sys.executable, "-I", "-c", script, str(output)],
                cwd=directory, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Native export OK", result.stdout)

    def test_export_runs_all_scenes_outside_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            output = build(Path(directory) / "engine/game.py")
            result = subprocess.run(
                [sys.executable, "-I", str(output), "--bundle-check"],
                cwd=directory, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Bundle OK: 14 scenes; 38 authored sections.", result.stdout)
            self.assertEqual([path.name for path in Path(directory).iterdir()], ["engine/game.py"])

    def test_includes_native_preview_but_no_editor_or_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            output = build(Path(directory) / "engine/game.py")
            tree = ast.parse(output.read_text(encoding="utf-8"))
            source = output.read_text(encoding="utf-8")
            self.assertIn("# levels/level8.py", source)
            self.assertIn("# engine/render/render_full.py", source)
            self.assertNotIn("_SOURCES =", source)
            self.assertNotIn("MetaPathFinder", source)
            self.assertNotIn("sys.meta_path", source)
            self.assertNotIn("# editor/server.py", source)
            definitions = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
            self.assertIn("game_Game", definitions)
            self.assertIn("Player", definitions)
            self.assertIn("levels_level8_SpiderBossEncounter", definitions)
            self.assertFalse(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "exec" for node in ast.walk(tree)))

    def test_cannot_overwrite_game_source(self):
        with self.assertRaises(ValueError):
            build(ROOT / "main.py")


if __name__ == "__main__":
    unittest.main()
