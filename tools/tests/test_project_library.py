"""Project selection, release policy, publication drafts and blank campaigns."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from editor import project_library as library
from engine.content.files import read,write,ENGINE_ROOT


class ProjectLibraryTests(unittest.TestCase):
    def test_create_is_blank_and_keeps_official_content_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            root=library.create('My campaign',folder)
            data=library.metadata(root);level=read(library.resolve_level(root))['level']
            self.assertFalse(data['official']);self.assertEqual(data['name'],'My campaign')
            self.assertEqual(len(level['objects']),1)
            self.assertEqual(level['objects'][0]['type'],'block')
            self.assertNotEqual(root,ENGINE_ROOT)

    def test_release_disables_timecat_but_not_custom_projects(self):
        with tempfile.TemporaryDirectory() as folder:
            root=library.create('Custom',folder)
            with patch('engine.content.native.release_manifest',return_value={'editor':{'allow_official_project':False}}):
                entries=library.projects(folder)
                self.assertFalse(entries[0]['enabled']);self.assertTrue(entries[1]['enabled'])
                with self.assertRaises(ValueError):library.resolve_level(ENGINE_ROOT)
                self.assertEqual(library.resolve_level(root).name,'level1.timecat')
            with patch('engine.content.native.release_manifest',return_value=None):self.assertTrue(library.projects(folder)[0]['enabled'])

    def test_publication_is_only_a_local_draft_and_keeps_existing_id(self):
        with tempfile.TemporaryDirectory() as folder:
            root=library.create('Campaign',folder);metadata=library.metadata(root)
            metadata['publishing']['publication_id']='existing-id';write(root/'content/project.timecat',metadata)
            settings={'title':'My title','description':'A description','visibility':'Unlisted','allow_editing':True,'allow_redistribution':False,'require_attribution':True}
            saved=library.save_publication(root,settings)['publishing']
            self.assertEqual(saved['status'],'draft');self.assertEqual(saved['publication_id'],'existing-id')
            self.assertTrue(saved['allow_editing']);self.assertEqual(saved['visibility'],'Unlisted')
            self.assertNotIn('share_url',saved)

    def test_invalid_publication_preferences_do_not_write(self):
        with tempfile.TemporaryDirectory() as folder:
            root=library.create('Campaign',folder);path=root/'content/project.timecat';before=path.read_bytes()
            settings=library.metadata(root)['publishing'];settings['visibility']='World'
            with self.assertRaises(ValueError):library.save_publication(root,settings)
            self.assertEqual(path.read_bytes(),before)

    def test_geometry_only_save_preserves_story_and_external_metadata(self):
        import ast
        from engine.content.program import encode,decode
        from editor.project import Project
        with tempfile.TemporaryDirectory() as folder:
            root=library.create('Lazy geometry',folder);path=library.resolve_level(root)
            document=read(path);document['logic']=encode(ast.parse('sentinel = 123'))
            write(path,document);project=Project(path,geometry_only=True)
            self.assertFalse(project._materialized)
            project.checkpoint_level();project.level['right']+=20
            project.undo();self.assertEqual(project.level['right'],200)
            project.redo();self.assertEqual(project.level['right'],220)
            external=read(path);external['editor']={'external_note':'keep'};write(path,external)
            project.save();saved=read(path)
            self.assertEqual(saved['level']['right'],220)
            self.assertEqual(saved['editor']['external_note'],'keep')
            self.assertEqual(ast.dump(decode(saved['logic'])),ast.dump(decode(document['logic'])))

    def test_external_project_folders_are_remembered(self):
        with tempfile.TemporaryDirectory() as folder,tempfile.TemporaryDirectory() as external:
            root=library.create('External',external)
            with patch.dict(os.environ,{'TIMECAT_USER_ROOT':folder}):
                library.remember(root)
                self.assertIn(root,[item['root'] for item in library.projects()])
                library.remember(root)
                self.assertEqual(library.remembered_roots(),[root])

    def test_release_staging_disables_official_editor_and_removes_legacy_ui(self):
        from compiler.release import stage
        with tempfile.TemporaryDirectory() as folder:
            destination=Path(folder)/'TimeCat';legacy=Path(folder)/'TimeCat.build/source/editor'
            (legacy/'web').mkdir(parents=True)
            (legacy/'web/app.js').write_text('retired UI')
            (legacy/'server.py').write_text('retired server')
            source,manifest=stage(destination)
            self.assertFalse(manifest['editor']['allow_official_project'])
            self.assertFalse((source/'editor/web').exists());self.assertFalse((source/'editor/server.py').exists())
            self.assertTrue((source/'editor/project_picker.py').exists())
            self.assertTrue((source/'editor/publish_dialog.py').exists())
            self.assertNotIn('editor.server',(source/'main.py').read_text())

    def test_new_project_opens_and_runs_in_actual_engine(self):
        script='''
import tempfile,pygame
from editor.project_library import create,resolve_level
from editor.native import Editor
from engine.content.files import read
with tempfile.TemporaryDirectory() as folder:
 root=create('Runtime test',folder)
 app=Editor(pygame,resolve_level(root),size=(1280,800))
 app.ui.play()
 for _ in range(24):app.tick([],1/60)
 assert app.playing,app.status
 assert app.game.dungeon.custom_campaign
 assert app.game.player.y>-20
 app.game.dungeon.switch_timeline(app.game)
 app.game.render_frame()
 print('Blank campaign engine passed')
pygame.quit()
'''
        env=dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy',PYGAME_HIDE_SUPPORT_PROMPT='1')
        result=subprocess.run([sys.executable,'-c',script],cwd=ENGINE_ROOT,env=env,text=True,capture_output=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('Blank campaign engine passed',result.stdout)


class ProjectPickerTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('SDL_VIDEODRIVER','dummy');os.environ.setdefault('SDL_AUDIODRIVER','dummy')
        import pygame
        pygame.display.init();pygame.font.init()
        self.pg=pygame;self.screen=pygame.display.set_mode((1280,800))
    def tearDown(self):self.pg.quit()

    def test_disabled_official_project_cannot_open(self):
        from editor.project_picker import ProjectPicker
        with patch('engine.content.native.release_manifest',return_value={'editor':{'allow_official_project':False}}):
            picker=ProjectPicker(self.pg,self.screen)
            picker.choose(picker.items[0]);picker.tick([],1/60)
            self.assertIsNone(picker.result);self.assertTrue(picker.running)
            self.assertIn('unavailable',picker.status)

    def test_level_editor_runs_picker_before_constructing_editor(self):
        from editor.native import run_in_window
        with patch('editor.project_picker.select_project',return_value=None) as choose,patch('editor.native.Editor') as editor:
            self.assertIsNone(run_in_window(self.pg,self.screen))
        choose.assert_called_once();editor.assert_not_called()

    def test_publish_dialog_stores_preferences_without_publishing(self):
        import pygame_gui
        import pygame.freetype
        from editor.theme import apply_theme
        from editor.publish_dialog import PublishDialog
        pygame.freetype.init();manager=pygame_gui.UIManager(self.screen.get_size());apply_theme(self.pg,manager)
        with tempfile.TemporaryDirectory() as folder:
            root=library.create('UI campaign',folder)
            editor=SimpleNamespace(screen=self.screen,project=SimpleNamespace(path=library.resolve_level(root)),status='')
            widgets=SimpleNamespace(editor=editor,pg=self.pg,gui=pygame_gui,manager=manager,close=lambda:None)
            dialog=PublishDialog(widgets)
            self.assertTrue(dialog.window.get_container().get_rect().contains(dialog.result.rect))
            button=next(button for button,(key,_) in dialog.controls.items() if key=='allow_editing')
            dialog.process(self.pg.event.Event(pygame_gui.UI_BUTTON_PRESSED,ui_element=button))
            dialog.process(self.pg.event.Event(pygame_gui.UI_BUTTON_PRESSED,ui_element=dialog.submit))
            data=library.metadata(root)['publishing']
            self.assertTrue(data['allow_editing']);self.assertEqual(data['status'],'draft')
            self.assertIn('nothing uploaded',editor.status)
            dialog.close()
