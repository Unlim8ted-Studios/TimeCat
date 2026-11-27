"""Python-builder editing, vector import, configurable circuits and playtest API."""

import ast
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from tools.level_editor import make_server
from tools.level_data import DATA_PATH, read_document, load_level, validate_document
from tools.level_source import (
    read_source,
    update_source,
    generate_builders,
    save_source,
    revision,
)
from tools.svg_shapes import compile_svg
from tools.entity_catalog import catalog, create_actor
from game import Game
from tools.tests.test_story import Keyboard


class WorkshopTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "levels.py"
        self.path.write_text(generate_builders(read_document()), encoding="utf-8")
        self.server = make_server(0, self.path)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()

    def api(self, method, path, data=None, headers=None):
        client = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        client.request(
            method,
            path,
            json.dumps(data) if data is not None else None,
            {"Content-Type": "application/json", **(headers or {})},
        )
        response = client.getresponse()
        body = response.read()
        status = response.status
        client.close()
        return status, body

    def test_python_source_preserves_unrelated_text_and_makes_backups(self):
        text = self.path.read_text()
        text = (
            text.replace(
                "def build_timebox(level):",
                "# A handwritten comment must survive.\ndef build_timebox(level):",
            )
            + "\n# End note.\n"
        )
        self.path.write_text(text)
        document = read_document(self.path)
        document["levels"][0]["objects"][0]["x"] += 1
        expected = revision(self.path)
        save_source(self.path, document, expected)
        after = self.path.read_text()
        self.assertIn("# A handwritten comment must survive.", after)
        self.assertTrue(after.endswith("# End note.\n"))
        self.assertIn("level.block(", after)
        self.assertNotIn("LEVEL_DOCUMENT =", after)
        self.assertTrue(self.path.with_suffix(".py.bak").exists())
        self.assertEqual(len(list((self.path.parent / ".backups").glob("*.py"))), 1)
        self.assertEqual(read_document(self.path), document)
        with self.assertRaises(FileExistsError):
            save_source(self.path, document, expected)

    def test_add_delete_objects_and_new_level_roundtrip(self):
        document = read_document(self.path)
        document["levels"][1]["objects"].append(
            {
                "id": "test_art",
                "type": "decoration",
                "kind": "art",
                "artwork": "avatar",
                "x": 400,
                "y": -14,
                "width": 5,
                "height": 5,
            }
        )
        document["levels"][1]["objects"] = [
            item for item in document["levels"][1]["objects"] if item["type"] != "mark"
        ]
        document["levels"].append(
            {
                "id": "custom",
                "name": "Extra",
                "left": 2260,
                "right": 2460,
                "floor": -68,
                "checkpoint": [2268, -68],
                "objects": [],
                "refs": {},
            }
        )
        text = update_source(self.path.read_text(), document)
        self.path.write_text(text)
        self.assertEqual(read_document(self.path), document)
        self.assertIn("def build_custom(level):", text)
        with patch("tools.level_data.read_document", return_value=document):
            game = Game(Keyboard())
            game.enter_dungeon()
            game.dungeon.preview_level(game, "custom")
        self.assertEqual(game.player.x, 2268)

    def test_revision_conflict_returns_409_without_overwriting(self):
        document = read_document(self.path)
        status, body = self.api("GET", "/api/meta")
        self.assertEqual(status, 200)
        version = json.loads(body)["revision"]
        self.path.write_text(self.path.read_text() + "\n# External editor change.\n")
        status, _ = self.api("PUT", "/api/level", document, {"If-Match": version})
        self.assertEqual(status, 409)
        self.assertIn("External editor change.", self.path.read_text())

    def test_svg_import_uses_primitives_with_transforms_curves_and_gradients(self):
        svg = '<svg viewBox="0 0 20 20"><defs><linearGradient id="g"><stop stop-color="#ff0000"/><stop offset="1" stop-color="#0000ff"/></linearGradient></defs><g transform="translate(2 1)"><rect width="8" height="10" fill="url(#g)"/><path d="M0 0 Q8 0 8 8 A4 4 0 0 1 0 8 Z" fill="none" stroke="#ffffff"/></g></svg>'
        status, body = self.api("POST", "/api/svg", {"svg": svg})
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertGreater(len(result["shapes"]), 2)
        self.assertEqual(
            {shape["kind"] for shape in result["shapes"]}, {"polygon", "line"}
        )
        self.assertGreaterEqual(
            min(point[0] for shape in result["shapes"] for point in shape["points"]),
            0.09,
        )
        with self.assertRaises(ValueError):
            compile_svg('<svg><image href="anything"/></svg>')

    def test_catalog_actors_construct_and_rotated_piston_uses_saved_config(self):
        game = Game(Keyboard())
        game.enter_dungeon()
        world = game.dungeon.puzzles
        for entry in catalog():
            if entry["kind"] == "actor":
                item = create_actor(
                    world,
                    {
                        "id": "test_" + entry["class"],
                        "entity_class": entry["class"],
                        "x": 720,
                        "y": -28,
                        "settings": {
                            key: value
                            for key, value in entry["defaults"].items()
                            if value is not None
                        },
                    },
                )
                self.assertIsNotNone(item)
        document = read_document(self.path)
        test_level = {
            "id": "test",
            "name": "Test",
            "left": 2300,
            "right": 2400,
            "floor": 0,
            "checkpoint": [2302, 0],
            "objects": [
                {
                    "id": "test_plate",
                    "type": "plate",
                    "name": "test_input",
                    "x": 2305,
                    "y": 0,
                },
                {
                    "id": "test_piston",
                    "type": "piston",
                    "x": 2320,
                    "y": 0,
                    "floor": 2,
                    "source": "test_input",
                    "inputs": ["test_input"],
                    "rotation": 90,
                    "travel": 20,
                    "starts_extended": True,
                    "active_timelines": ["lab", "moss"],
                },
                {
                    "id": "test_emitter",
                    "type": "particles",
                    "x": 2320,
                    "y": 10,
                    "rate": 3,
                    "source": "test_input",
                    "particle_settings": {"color": [120, 160, 130]},
                },
                {
                    "id": "test_wire",
                    "type": "wire",
                    "x": 2305,
                    "y": 0,
                    "source": "test_input",
                    "target": "test_piston",
                    "route": [[2305, 0], [2310, 7], [2320, 0]],
                },
            ],
        }
        document["levels"].append(test_level)
        validate_document(document)
        _, objects = load_level(world, document, "test")
        piston = objects["test_piston"]
        self.assertAlmostEqual(piston.x, 2345)
        self.assertAlmostEqual(piston.width, 4)
        self.assertAlmostEqual(piston.height, 14)
        world.external_signals["unused"] = False
        self.assertEqual(
            world.level_objects["test_wire"].route, [[2305, 0], [2310, 7], [2320, 0]]
        )
        self.assertTrue(callable(objects["test_emitter"].enabled))

    def test_svg_can_replace_box_art_without_changing_box_physics(self):
        game = Game(Keyboard())
        document = read_document(self.path)
        level = document["levels"][1]
        level["objects"].append(
            {
                "id": "custom_box",
                "type": "box",
                "x": 400,
                "y": -14,
                "artwork": "avatar",
                "art_width": 7,
                "art_height": 7,
            }
        )
        validate_document(document)
        with patch("tools.level_data.read_document", return_value=document):
            game.enter_dungeon()
        box = game.dungeon.puzzles.level_objects["custom_box"]
        self.assertTrue(box.solid)
        self.assertEqual((box.width, box.height), (5, 5))
        self.assertEqual((box.art_width, box.art_height), (7, 7))
        self.assertEqual(box.artwork, "avatar")

    def test_playtest_launch_passes_source_timeline_and_spawn(self):
        process = SimpleNamespace(pid=42, poll=lambda: None)
        with patch(
            "tools.level_editor.subprocess.Popen", return_value=process
        ) as launch:
            status, _ = self.api(
                "POST",
                "/api/playtest",
                {
                    "level": "timebox",
                    "timeline": "lab",
                    "spawn": [1100, -28],
                    "mode": "native",
                },
            )
        self.assertEqual(status, 200)
        arguments = launch.call_args
        self.assertIn("--pygame", arguments.args[0])
        self.assertNotIn("--pygame-full", arguments.args[0])
        self.assertEqual(arguments.kwargs["env"]["ASCIICAT_EDITOR_TIMELINE"], "lab")
        self.assertEqual(
            arguments.kwargs["env"]["ASCIICAT_LEVEL_SOURCE"], str(self.path)
        )
        self.assertEqual(
            json.loads(arguments.kwargs["env"]["ASCIICAT_EDITOR_SPAWN"]), [1100, -28]
        )

    def test_modular_editor_assets_and_vector_rat_endpoint(self):
        for path in (
            "/editor/app.js",
            "/editor/state.js",
            "/editor/scene.js",
            "/editor/inspector.js",
            "/editor/editor.css",
        ):
            self.assertEqual(self.api("GET", path)[0], 200)
        status, body = self.api("GET", "/api/art?name=sleep")
        self.assertEqual(status, 200)
        self.assertGreater(len(json.loads(body)["shapes"]), 10)
        self.assertEqual(self.api("GET", "/editor/../../game.py")[0], 404)
