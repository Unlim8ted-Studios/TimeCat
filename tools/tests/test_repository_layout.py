"""Repository structure, asset resolution and compiler-facing paths."""
import unittest
from pathlib import Path
from engine.content.files import ENGINE_ROOT,project_root,read
from engine.content.assets import audio_path

class RepositoryLayoutTests(unittest.TestCase):
    def test_content_and_runtime_are_separated(self):
        for folder in ('engine/content','engine/render','engine/ui','content/levels','content/entities','content/story','content/audio','content/branding','content/docs/editor','content/docs/scripting','content/docs/modding','content/docs/examples','tools/migration','tools/artwork','tools/maintenance','tools/tests'):
            self.assertTrue((ENGINE_ROOT/folder).is_dir(),folder)
        self.assertEqual(project_root(ENGINE_ROOT/'content/levels/level1.timecat'),ENGINE_ROOT)
        self.assertTrue(read(ENGINE_ROOT/'content/project.timecat')['official'])
        self.assertFalse((ENGINE_ROOT/'game.py').exists())
    def test_docs_links_and_audio_lookup(self):
        from editor import documentation
        for folder in ('editor','scripting','modding','examples'):
            self.assertEqual((ENGINE_ROOT/'docs'/folder).resolve(),(ENGINE_ROOT/'content/docs'/folder).resolve())
        self.assertTrue(audio_path('raining.mp3').is_file())
        self.assertTrue(audio_path('BeachDance-happy.wav').is_file())
        self.assertTrue(any(page['path'].startswith('modding/') for page in documentation.catalog()))
    def test_moved_tools_import(self):
        from tools.maintenance import format_timecat,audit_content
        from tools.artwork import convert_svg
        from tools.migration import migrate_timecat
        self.assertTrue(callable(format_timecat.main))

if __name__=='__main__':unittest.main()
