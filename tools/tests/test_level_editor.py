"""Editor save safety and the shared data consumed by the game."""

import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from editor.level_data import DATA_PATH, read_document, validate_document
from engine.game import Game
from tools.tests.test_story import Keyboard


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "levels.py"
        from editor.level_source import generate_builders
        self.path.write_text(generate_builders(read_document()), encoding="utf-8")
    def tearDown(self):self.directory.cleanup()

    def test_only_native_editor_is_distributed(self):
        self.assertTrue(Path('editor/native.py').exists())
        self.assertFalse(Path('editor/index.html').exists())
        self.assertFalse(Path('editor/web').exists())

    def test_save_is_atomic_keeps_backup_and_game_uses_edited_geometry(self):
        document = read_document(self.path)
        intro = document["levels"][0]
        bridge = next(
            item for item in intro["objects"] if item["id"] == intro["refs"]["bridge"]
        )
        bridge["x"] += 2
        bridge["width"] -= 2
        from editor.level_source import save_source
        validate_document(document);save_source(self.path,document)
        self.assertTrue(self.path.with_suffix(".py.bak").exists())
        edited = read_document(self.path)
        with patch("editor.level_data.read_document", return_value=edited):
            game = Game(Keyboard())
            game.enter_dungeon()
        self.assertEqual(game.dungeon.bridge.x, bridge["x"])
        self.assertEqual(game.dungeon.bridge.width, bridge["width"])

    def test_invalid_circuit_leaves_map_unchanged(self):
        before = self.path.read_bytes()
        document = read_document(self.path)
        door = next(
            item
            for level in document["levels"]
            for item in level["objects"]
            if item["type"] == "door"
        )
        door["inputs"] = ["not_a_real_plate"]
        with self.assertRaises(ValueError):validate_document(document)
        self.assertEqual(self.path.read_bytes(),before)

    def test_missing_story_object_and_invalid_physics_values_are_rejected(self):
        document = read_document(self.path)
        intro = document["levels"][0]
        intro["objects"] = [
            item for item in intro["objects"] if item["id"] != intro["refs"]["button"]
        ]
        with self.assertRaises(ValueError):
            validate_document(document)
        document = read_document(self.path)
        block = next(
            item for item in document["levels"][0]["objects"] if item["type"] == "block"
        )
        block["width"] = float("nan")
        with self.assertRaises(ValueError):
            validate_document(document)


if __name__ == "__main__":
    unittest.main()
