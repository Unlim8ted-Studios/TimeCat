"""Live preview must render unsaved data without mutating files or global state."""

import base64
import copy
import struct
import unittest
from types import SimpleNamespace

from engine.game import Game
from engine.mechanics import PuzzleWorld
from editor.rendering import EditorRenderer
from editor.level_data import load_level, read_document, validate_document
from tools.tests.test_story import Keyboard


class LiveEditorTests(unittest.TestCase):
    def test_live_view_renders_unsaved_ground_changes_without_mutating_document(self):
        renderer = EditorRenderer()
        document = read_document()
        original = copy.deepcopy(document)
        request = {"document": document, "level": "origin", "timeline": "moss", "time": 0,
                   "camera": {"x": 150, "y": -10, "world_width": 100, "world_height": 50, "pixels": 120}}
        first = renderer.render(request)
        self.assertEqual(document, original)
        origin = next(section for section in document["levels"] if section["id"] == "origin")
        terrain = next(item for item in origin["objects"] if item.get("entity_class") == "Terrain")
        terrain["settings"]["points"] = [[x, y+12] for x,y in terrain["settings"]["points"]]
        second = renderer.render(request)
        self.assertNotEqual(first["image"], second["image"])
        png = base64.b64decode(second["image"].split(",", 1)[1])
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (120, 60))
        self.assertEqual(len(renderer.cache), 2)

    def test_new_terrain_profile_has_real_surface_collision(self):
        game = Game(Keyboard(), level_builder=lambda game: None)
        world = PuzzleWorld(SimpleNamespace(timeline="moss"), game)
        record = {"id": "ground", "type": "terrain", "x": 0, "y": -10,
                  "points": [[0, 0], [10, 5], [20, 0]], "bottom": -10}
        load_level(world, {"levels": [{"id": "test", "objects": [record]}]}, "test")
        self.assertAlmostEqual(game.surface(5), 2.5)
        self.assertAlmostEqual(game.surface(10), 5)

    def test_terrain_requires_increasing_x_and_a_bottom_below_the_surface(self):
        document = read_document()
        item = {"id": "test_terrain", "type": "terrain", "x": 0, "y": -10,
                "points": [[0, 0], [10, 2]], "bottom": -10}
        document["levels"][0]["objects"].append(item)
        validate_document(document)
        item["points"].reverse()
        with self.assertRaises(ValueError):
            validate_document(document)


if __name__ == "__main__":
    unittest.main()
