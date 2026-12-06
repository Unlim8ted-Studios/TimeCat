"""Per-object artwork uses editable primitives and keeps the original entity intact."""

import ast
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from engine.game import Game
from engine.mechanics import PuzzleWorld
from engine.render import Canvas
from editor.rendering import EditorRenderer
from editor.level_data import read_document, load_level, validate_document
from editor.object_art import capture_object, compile_art
from editor.python_artwork import save_artwork
from tools.tests.test_story import Keyboard


class ObjectArtTests(unittest.TestCase):
    def test_calendar_dates_remain_distinct_at_eight_by_ten_pixels(self):
        from engine.entities import Calendar
        world=SimpleNamespace(timeline="lab")
        calendar=Calendar(world,0,0)
        expected={"lab":["0100010","1100110","0100010","0100010","1110111"],
                  "moss":["0100110","1100001","0100010","0100100","1110111"]}
        for timeline,rows in expected.items():
            world.timeline=timeline
            canvas=Canvas(8,10,0,0,(0,0,0))
            calendar.draw(None,canvas)
            actual=["".join("1" if canvas.pixels[y][x]==(25,27,23) else "0" for x in range(7)) for y in range(4,-1,-1)]
            self.assertEqual(actual,rows)

    def test_calendar_timeline_art_has_identical_paper_size_and_position(self):
        from engine.entities import Calendar
        from editor.object_art import ArtCapture
        world=SimpleNamespace(timeline="lab")
        calendar=Calendar(world,12,20,width=8,height=10)
        variants=[]
        for timeline in ("lab","moss"):
            world.timeline=timeline
            canvas=ArtCapture(12,20,8,10)
            calendar.draw(None,canvas)
            variants.append(canvas.shapes)
            commands=canvas.shapes[0]["commands"]
            xs=[c[i] for c in commands for i in range(1,len(c),2)]
            ys=[c[i] for c in commands for i in range(2,len(c),2)]
            self.assertAlmostEqual(min(xs),0,places=5)
            self.assertAlmostEqual(max(xs),1,places=5)
            self.assertAlmostEqual(min(ys),0,places=5)
            self.assertAlmostEqual(max(ys),1,places=5)
        self.assertNotEqual(variants[0],variants[1])

    def test_piston_svg_variants_follow_pose_without_changing_collision(self):
        from engine.entities import Piston
        world=SimpleNamespace(timeline="lab")
        piston=Piston(world,0,0,"test")
        images=[]
        for timeline in ("lab","moss"):
            world.timeline=timeline
            canvas=Canvas(100,100,-30,-30,(0,0,0),.5)
            piston.draw(None,canvas)
            images.append(canvas.pixels)
        self.assertNotEqual(images[0],images[1])
        self.assertTrue(any(pixel!=(0,0,0) for row in images[0] for pixel in row))
        for axis in ("vertical","horizontal"):
            piston.axis=axis
            for rotation in (0,90,180,270):
                piston.rotation=rotation
                original=(piston.x,piston.y,piston.width,piston.height)
                piston.draw(None,Canvas(100,100,-30,-30,(0,0,0)))
                self.assertEqual(original,(piston.x,piston.y,piston.width,piston.height))

    def test_colored_block_draws_but_has_no_collision(self):
        game=Game(Keyboard(),level_builder=lambda game:None)
        world=PuzzleWorld(SimpleNamespace(timeline="moss"),game)
        record={"id":"paint","type":"color_block","x":2,"y":0,"width":8,"height":6,"color":[20,80,140],"timelines":["moss"]}
        _,objects=load_level(world,{"levels":[{"id":"test","objects":[record]}]},"test")
        block=objects["paint"]
        self.assertNotIn(block,game.solids)
        canvas=Canvas(20,10,0,0,(0,0,0))
        block.draw(game,canvas)
        self.assertEqual(canvas.pixels[2][4],(20,80,140))
        game.player.x=0
        game.player.move(15,0)
        self.assertAlmostEqual(game.player.x,15)

    def test_capture_edit_and_compile_does_not_modify_warm_house(self):
        source=__import__("compiler.generate",fromlist=["generated_source"]).generated_source("entities")
        house=next(node for node in ast.parse(source).body if isinstance(node,ast.ClassDef) and node.name=="WarmHouse")
        original=ast.get_source_segment(source,house)
        document=read_document()
        origin=next(section for section in document["levels"] if section["id"]=="origin")
        target=next(item for item in origin["objects"] if item.get("entity_class")=="HouseProp")
        result=capture_object(EditorRenderer(),{"document":document,"level":"origin","object":target["id"],"timeline":"moss"},{})
        self.assertTrue(result["shapes"])
        result["shapes"][0]["color"]=[10,200,70]
        compiled=compile_art(result)
        self.assertIn("(10, 200, 70)",compiled["code"])
        self.assertIn("art.",compiled["code"])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"entities.py"
            path.write_text(source,encoding="utf-8")
            save_artwork({compiled["name"]:compiled},path)
            written=path.read_text(encoding="utf-8")
            tree=ast.parse(written)
            generated=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==compiled["name"])
            self.assertTrue(any(isinstance(node,ast.FunctionDef) and node.name=="draw" for node in generated.body))
            saved_house=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=="WarmHouse")
            self.assertEqual(ast.get_source_segment(written,saved_house),original)
            self.assertTrue(list((Path(directory)/".backups").glob("*.py")))
        self.assertEqual(__import__("compiler.generate",fromlist=["generated_source"]).generated_source("entities"),source)

    def test_art_coordinates_and_block_colors_are_validated(self):
        with self.assertRaises(ValueError):
            compile_art({"shapes":[{"kind":"polygon","points":[[0,"bad"],[1,0],[1,1]],"color":[1,2,3]}]})
        document=read_document()
        document["levels"][0]["objects"].append({"id":"bad_color","type":"color_block","x":0,"y":0,"width":3,"height":2,"color":[999,0,0]})
        with self.assertRaises(ValueError):
            validate_document(document)


if __name__=="__main__":
    unittest.main()
