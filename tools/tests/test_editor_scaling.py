"""Authored object sizes, movement limits and inclusion of the opening level."""

import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from engine.entities import Box
from engine.game import Game
from engine.render import Canvas, draw_entity
from editor.level_data import read_document, validate_document
from tools.tests.test_story import Keyboard


class ScalingTests(unittest.TestCase):
    def test_invisible_collision_is_solid_without_drawing_and_obeys_timeline(self):
        from engine.mechanics import PuzzleWorld
        from editor.level_data import load_level
        game = Game(Keyboard(), level_builder=lambda game: None)
        world = PuzzleWorld(SimpleNamespace(timeline="moss", can_time_travel=lambda: True), game)
        data = {"levels": [{"id": "test", "objects": [{"id": "invisible", "type": "collision", "x": 10, "y": 0, "width": 3, "height": 8, "timelines": ["moss"]}]}]}
        _, objects = load_level(world, data, "test")
        blocker = objects["invisible"]
        game.player.x, game.player.y = 0, 1
        game.player.move(20, 0)
        self.assertAlmostEqual(game.player.x, 6, places=2)
        canvas = Canvas(30, 20, 0, 0, (0, 0, 0))
        draw_entity(game, blocker, canvas)
        self.assertTrue(all(pixel == (0, 0, 0) for row in canvas.pixels for pixel in row))
        self.assertTrue(world.switch())
        self.assertFalse(blocker.enabled)

    def test_all_sections_are_authorable_and_origin_stays_out_of_dungeon(self):
        document = read_document()
        self.assertTrue({"rat_chase_6", "loop_restoration"}.issubset({room["id"] for room in document["levels"]}))
        origin = next(level for level in document["levels"] if level["id"] == "origin")
        self.assertGreater(len(origin["objects"]), 200)
        origin["checkpoint"] = [-105, 0]
        with patch("editor.level_data.read_document", return_value=document):
            game = Game(Keyboard())
            self.assertEqual(game.player.x, -105)
            game.enter_dungeon()
            self.assertEqual(len(game.dungeon.layout), len(document["levels"]) - 1)

    def test_scaled_box_draw_matches_collision_size_and_restores_dimensions(self):
        box = Box(SimpleNamespace(timeline="moss"), 2, 2)
        box.scale_x, box.scale_y = 2, 3
        box.width, box.height = 10, 15
        canvas = Canvas(30, 30, 0, 0, (0, 0, 0))
        draw_entity(None, box, canvas)
        self.assertNotEqual(canvas.pixels[8][10], (0, 0, 0))
        self.assertEqual(canvas.pixels[8][14], (0, 0, 0))
        self.assertEqual((box.width, box.height), (10, 15))

    def test_saved_scale_loads_on_physical_objects_and_rejects_invalid_values(self):
        document = read_document()
        section = next(level for level in document["levels"] if level["id"] == "timebox")
        record = next(item for item in section["objects"] if item["type"] == "box")
        record.update(scale_x=2, scale_y=1.5)
        game = Game(Keyboard())
        with patch("editor.level_data.read_document", return_value=document):
            game.enter_dungeon()
        box = game.dungeon.puzzles.level_objects[record["id"]]
        self.assertEqual((box.width, box.height), (10, 7.5))
        record["scale_x"] = 0
        with self.assertRaises(ValueError):
            validate_document(document)

    def test_outer_level_edges_enforce_full_body_movement_limit(self):
        game = Game(Keyboard(), level_builder=lambda game: None)
        game.world_left, game.world_right = -10, 20
        game.player.x = 19
        game.player.move(10, 0)
        self.assertEqual(game.player.x + game.player.width, 20)
        game.player.move(-100, 0)
        self.assertEqual(game.player.x, -10)


if __name__ == "__main__":
    unittest.main()
