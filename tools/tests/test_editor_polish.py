"""Real SVG rendering, readable native docs, editor navigation and blueprints."""
import io
import os
import unittest
from unittest.mock import patch
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')


class EditorPolishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pygame
        from content.files import ROOT
        from editor.native import Editor
        cls.pg=pygame;cls.app=Editor(pygame,ROOT/'levels/level2.timecat',size=(1920,1080))

    def test_default_is_schematic_and_static_artwork_is_cached(self):
        app=self.app
        self.assertFalse(app.game_view)
        from editor.scene_view import draw_scene
        app._scene_images={}
        with patch('editor.scene_view.draw_scene',wraps=draw_scene) as draw:
            app.draw();app.draw()
            self.assertEqual(draw.call_count,2)
            app.project.checkpoint();app.draw()
            self.assertEqual(draw.call_count,4)
        app.project.dirty=False

    def test_main_menu_cancel_preserves_unsaved_work(self):
        app=self.app;app.running=True;app.project.dirty=True
        app.main_menu()
        self.assertTrue(app.running)
        self.assertTrue(app.exit_to_menu)
        app.ui.update(.016)
        self.assertEqual(app.ui.modal.close_window_button.text,'X')
        app.ui.cancel_exit()
        self.assertFalse(app.exit_to_menu)
        self.assertTrue(app.project.dirty)
        app.project.dirty=False
        app.main_menu();self.assertFalse(app.running);self.assertTrue(app.exit_to_menu)
        app.running=True;app.exit_to_menu=False

    def test_svg_viewbox_text_clipping_and_multiline_docs(self):
        from editor.svg_renderer import surface
        from editor.documentation import render
        source='''<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="100 100 200 100">
<rect x="100" y="100" width="200" height="100" fill="black"/>
<clipPath id="clip"><rect x="200" y="120" width="40" height="40"/></clipPath>
<rect x="190" y="110" width="100" height="70" fill="red" clip-path="url(#clip)"/>
<text x="110" y="150" fill="white" font-size="25">Cat</text></svg>'''
        image=surface(self.pg,source,400)
        self.assertEqual(image.get_size(),(400,200))
        self.assertEqual(tuple(image.get_at((210,50)))[:3],(255,0,0))
        self.assertEqual(tuple(image.get_at((180,50)))[:3],(0,0,0))
        self.assertTrue(any(image.get_at((x,y))[0]>150 for x in range(20,95) for y in range(55,100)))
        markup=render('# Readable heading\n\n'+source,native=True)
        self.assertIn('pixel_size="24"',markup);self.assertIn('<img',markup)
        self.assertNotIn('&lt;rect',markup)

    def test_guide_is_scrollable_and_svg_fits_the_text_column(self):
        app=self.app;app.ui.open_docs();viewer=app.ui.docs
        viewer.open('01-getting-started.md')
        self.assertEqual(len(viewer.sections),1)
        self.assertIn('<svg',viewer.sections[0])
        self.assertLess(max(100,viewer.body.rect.w-120),viewer.body.rect.w)
        app.ui.update(.016);self.assertEqual(viewer.window.close_window_button.text,'X')
        viewer.close()

    def test_unique_manual_door_preserves_engine_type(self):
        import ast
        from compiler.blueprints import entity_tree
        from editor.project import clone_definition
        from content.files import ROOT,read
        from entities import Door
        data=clone_definition(read(ROOT/'entities/puzzles/door.timecat'),'UniqueManualDoor')
        namespace={};exec(compile(ast.fix_missing_locations(ast.Module(body=entity_tree(data),type_ignores=[])),'<unique-door>','exec'),namespace)
        door=namespace['UniqueManualDoor'](self.app.game.dungeon.puzzles,100,100)
        self.assertIsInstance(door,Door)
        door.evaluate(self.app.game)
        self.assertFalse(door.powered)

    def test_puzzle_blueprints_have_no_generated_implementation(self):
        from content.files import ROOT,read
        from entities import PressurePlate,Door
        for filename in ('door','pressure_plate'):
            data=read(ROOT/'entities/puzzles'/(filename+'.timecat'))
            self.assertNotIn('logic',data)
            self.assertEqual(data['blueprint']['authoring'],'manual')
        app=self.app;world=app.game.dungeon.puzzles
        plate=PressurePlate(world,'manual_test',100,100)
        app.game.player.x=102;app.game.player.y=100
        self.assertTrue(plate.weighs(app.game.player))
        plate.sample(app.game);self.assertTrue(plate.pressed)


if __name__=='__main__':unittest.main()
