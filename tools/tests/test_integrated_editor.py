"""Production renderer ownership and integrated editor regression checks."""
import os
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
import unittest
from unittest.mock import patch

class IntegratedEditorTests(unittest.TestCase):
    def test_editor_and_game_share_display(self):
        import pygame
        from engine.render.render_pygame import run_preview
        from editor.native import Editor
        screens = []
        initialize = Editor.__init__
        def record(editor, *args, **kwargs):
            screens.append(kwargs['screen'])
            initialize(editor, *args, **kwargs)
            self.assertIs(editor.screen, screens[-1])
        batches = [[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F4)], [],
                   [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F4)],
                   [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F4)],
                   [pygame.event.Event(pygame.QUIT)]]
        with patch.object(Editor, '__init__', record), patch.object(pygame.event, 'get', side_effect=batches):
            run_preview(scene='dungeon')
        self.assertEqual(len(screens), 1, 'Reopening must retain the editor and its drafts')

    def test_runtime_imports_come_from_render_package(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        for directory in ('render', 'editor', 'compiler'):
            for path in (root / directory).glob('*.py'):
                self.assertNotIn('from tools.tests', path.read_text(encoding='utf-8-sig'), str(path))
