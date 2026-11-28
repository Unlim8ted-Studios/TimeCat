"""Editor save safety and the shared data consumed by the game."""

import copy
import http.client
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from editor.server import make_server
from editor.level_data import DATA_PATH, read_document, validate_document
from game import Game
from tools.tests.test_story import Keyboard


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "levels.py"
        from editor.level_source import generate_builders
        self.path.write_text(generate_builders(read_document()), encoding="utf-8")
        self.server = make_server(0, self.path)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()

    def request(self, method, path, body=None, origin=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        headers = {"Content-Type": "application/json"}
        if origin is not None:
            headers["Origin"] = origin
        connection.request(
            method, path, json.dumps(body) if body is not None else None, headers
        )
        response = connection.getresponse()
        status = response.status
        data = response.read()
        connection.close()
        return status, data

    def test_html_and_current_level_document_are_served(self):
        status, html = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Level workshop", html)
        status, data = self.request("GET", "/api/level")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(data)["levels"]), len(read_document()["levels"]))

    def test_save_is_atomic_keeps_backup_and_game_uses_edited_geometry(self):
        document = read_document(self.path)
        intro = document["levels"][0]
        bridge = next(
            item for item in intro["objects"] if item["id"] == intro["refs"]["bridge"]
        )
        bridge["x"] += 2
        bridge["width"] -= 2
        status, _ = self.request("PUT", "/api/level", document)
        self.assertEqual(status, 200)
        self.assertTrue(self.path.with_suffix(".py.bak").exists())
        edited = read_document(self.path)
        with patch("editor.level_data.read_document", return_value=edited):
            game = Game(Keyboard())
            game.enter_dungeon()
        self.assertEqual(game.dungeon.bridge.x, bridge["x"])
        self.assertEqual(game.dungeon.bridge.width, bridge["width"])

    def test_invalid_circuit_and_cross_origin_write_leave_map_unchanged(self):
        before = self.path.read_bytes()
        document = read_document(self.path)
        door = next(
            item
            for level in document["levels"]
            for item in level["objects"]
            if item["type"] == "door"
        )
        door["inputs"] = ["not_a_real_plate"]
        status, _ = self.request("PUT", "/api/level", document)
        self.assertEqual(status, 400)
        self.assertEqual(self.path.read_bytes(), before)
        status, _ = self.request(
            "PUT", "/api/level", read_document(self.path), "https://elsewhere.example"
        )
        self.assertEqual(status, 403)
        self.assertEqual(self.path.read_bytes(), before)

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
