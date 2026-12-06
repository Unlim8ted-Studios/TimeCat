"""Rebuilding inspector containers preserves pixel offsets, including resize."""
import os
import unittest
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')

class InspectorScrollTests(unittest.TestCase):
    def test_scroll_survives_container_rebuild_and_manager_update(self):
        import pygame,pygame_gui
        from editor.scroll_state import offset,restore
        pygame.init();self.addCleanup(pygame.quit)
        pygame.display.set_mode((800,600));manager=pygame_gui.UIManager((800,600))
        original=pygame_gui.elements.UIScrollingContainer(pygame.Rect(0,0,260,300),manager)
        original.set_scrollable_area_dimensions((230,1500));restore(original,700)
        manager.update(.02);saved=offset(original);original.kill()
        rebuilt=pygame_gui.elements.UIScrollingContainer(pygame.Rect(0,0,260,350),manager)
        rebuilt.set_scrollable_area_dimensions((230,1500));restore(rebuilt,saved)
        manager.update(.02)
        self.assertAlmostEqual(offset(rebuilt),saved,delta=1)
        rebuilt.set_scrollable_area_dimensions((230,400));restore(rebuilt,saved)
        manager.update(.02)
        self.assertLessEqual(offset(rebuilt),400-rebuilt._view_container.rect.height)

if __name__=='__main__':unittest.main()
