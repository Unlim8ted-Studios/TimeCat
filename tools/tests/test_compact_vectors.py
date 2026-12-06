"""Compact SVG geometry, atlas import, and moving selected library entities."""

import ast
from pathlib import Path
import tempfile
import unittest

import engine.entities as entities
from engine.render import Canvas, RotatedCanvas
from editor.art_library import entries, load_class, preview, promote
from tools.artwork.convert_svg import convert
from tools.artwork.import_art_library import SOURCE, frames
from editor.python_artwork import DrawingPreview
from tools.artwork.svg_paths import path_commands
from engine.render.vector import flatten_path


class VectorTests(unittest.TestCase):
    def test_local_coordinates_and_combined_outline_match_world_drawing(self):
        source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M10 10 C20 90 80 90 90 10 Z" fill="#dd9966" stroke="#443322" stroke-width="2"/><ellipse cx="50" cy="50" rx="12" ry="8" fill="red"/></svg>'
        result = convert(source, "draw_test")
        self.assertEqual(result["code"].count("'C'"), 1)
        self.assertIn("stroke=", result["code"])
        generated = Canvas(100, 60, 0, 0, (0, 0, 0))
        reference = Canvas(100, 60, 0, 0, (0, 0, 0))
        namespace = {}
        exec(result["code"], namespace)
        namespace["draw_test"](generated, 7, 9, 80, 30)
        commands = [("M", 15, 36), ("C", 23, 12, 71, 12, 79, 36), ("Z",)]
        reference.path(commands, (221, 153, 102))
        reference.path(commands, (68, 51, 34), fill=False, stroke_width=0.02 * (80 * 30) ** 0.5)
        reference.ellipse(47, 24, 9.6, 2.4, (255, 0, 0))
        self.assertEqual(generated.pixels, reference.pixels)

    def test_svg_keeps_ellipse_and_bezier_commands(self):
        result = convert('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><ellipse cx="50" cy="50" rx="40" ry="20"/><path d="M0 0 C10 50 80 10 100 100" fill="none" stroke="red"/></svg>', "draw_test")
        self.assertIn("art.ellipse(", result["code"])
        self.assertIn("('C',", result["code"])
        self.assertLess(len(result["code"]), 700)
        namespace = {}
        exec(result["code"], namespace)
        canvas = Canvas(100, 100, 0, 0, (0, 0, 0))
        namespace["draw_test"](canvas, 0, 0, 100, 100)
        self.assertEqual(canvas.pixels[50][50], (0, 0, 0))  # default fill is black
        self.assertTrue(any(pixel != (0, 0, 0) for row in canvas.pixels for pixel in row))

    def test_arc_and_smooth_controls_preserve_endpoints(self):
        commands = path_commands("M0 0 Q10 20 20 0 T40 0 S50 10 60 0 A10 10 0 0 1 80 0")
        self.assertEqual(commands[2], ("Q", 30, -20, 40, 0))
        self.assertEqual(commands[3][1:3], (40, 0))  # S reflects only C or S
        self.assertEqual(commands[-1][-2:], (80, 0))

    def test_tessellation_is_cached_independent_of_camera_origin(self):
        commands = (("M", 0, 0), ("C", 0, 10, 10, 10, 10, 0))
        flatten_path.cache_clear()
        canvas = Canvas(40, 30, 0, 0, (0, 0, 0))
        canvas.path(commands, (255, 255, 255), fill=False)
        canvas.x = 0.3
        canvas.path(commands, (255, 255, 255), fill=False)
        self.assertGreater(flatten_path.cache_info().hits, 0)

    def test_compound_path_retains_hole_and_rotates(self):
        canvas = Canvas(40, 40, 0, 0, (0, 0, 0))
        commands = (("M", 3, 3), ("L", 30, 3), ("L", 30, 30), ("L", 3, 30), ("Z",), ("M", 10, 10), ("L", 10, 20), ("L", 20, 20), ("L", 20, 10), ("Z",))
        RotatedCanvas(canvas, 15, 15, 90).path(commands, (255, 255, 255))
        self.assertEqual(canvas.pixels[15][15], (0, 0, 0))
        self.assertTrue(any(pixel != (0, 0, 0) for row in canvas.pixels for pixel in row))

    def test_original_frame_counts_and_atlas_partition(self):
        self.assertEqual(len(frames(SOURCE / "rat/wakeup.png.svg")), 7)
        self.assertEqual(len(frames(SOURCE / "Environment/gate/gate opening spritsheet.png.svg")), 4)
        self.assertEqual(entities.Rat.frame_counts["wake"], 7)
        library = entries()
        self.assertGreater(len(library), 300)
        self.assertFalse(any(name.startswith("ArtBoss") for name in library))
        self.assertFalse(any("PlayerSprites" in name for name in library))
        self.assertEqual(library["ArtEnvironmentGateGateOpeningSpritsheet"][0]["frames"], 4)
        self.assertIn("ArtEnvironmentCheeseAssetsPart01", library)

    def test_every_imported_entity_has_nonempty_draw_output(self):
        for name, (metadata, _, _) in entries().items():
            with self.subTest(name=name):
                cls = load_class(name)
                actor = cls(0, 0, width=metadata["aspect"], height=1)
                canvas = DrawingPreview(metadata["aspect"])
                actor.draw(None, canvas)
                self.assertTrue(canvas.shapes)
                if metadata["animated"]:
                    result = preview(name)
                    self.assertEqual(len(result["animation"]), metadata["frames"])

    def test_promote_moves_only_selected_class_with_backups(self):
        name = "ArtPromotionTest"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            active = root / "entities.py"
            library = root / "unused_entities.py"
            active.write_text("# Existing game entities stay here.\n", encoding="utf-8")
            definition = '''\nclass ArtPromotionTest(Entity):
    _asset_entry = {"label": "Test", "source": "test.svg", "frames": 1, "animated": False, "aspect": 1}
    def draw(self, game, canvas):
        canvas.ellipse(self.x, self.y, 2, 1, (10, 20, 30))
'''
            library.write_text("from engine.entities import Entity\n" + definition, encoding="utf-8")
            try:
                self.assertEqual(promote([name], active, library), [name])
                self.assertIn("class " + name, active.read_text())
                self.assertNotIn("class " + name, library.read_text())
                self.assertEqual(len(list((root / ".backups").glob("*.py"))), 2)
                self.assertEqual(promote([name], active, library), [])
                self.assertTrue(callable(getattr(entities, name).draw))
                ast.parse(active.read_text())
            finally:
                if hasattr(entities, name):
                    delattr(entities, name)


if __name__ == "__main__":
    unittest.main()
