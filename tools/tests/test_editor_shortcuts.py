"""Held clipboard shortcuts execute once, and release re-arms them."""
import unittest
import pygame
from editor.shortcuts import ClipboardKeys

class ClipboardShortcutTests(unittest.TestCase):
    def test_one_paste_for_eight_keydown_events(self):
        keys=ClipboardKeys()
        events=[pygame.event.Event(pygame.KEYDOWN,key=pygame.K_v,mod=pygame.KMOD_CTRL) for _ in range(8)]
        self.assertEqual(sum(keys.accept(pygame,event) for event in events),1)
        keys.accept(pygame,pygame.event.Event(pygame.KEYUP,key=pygame.K_v,mod=pygame.KMOD_CTRL))
        self.assertTrue(keys.accept(pygame,events[0]))

    def test_focus_loss_releases_latch_and_typing_keeps_working(self):
        keys=ClipboardKeys()
        event=pygame.event.Event(pygame.KEYDOWN,key=pygame.K_d,mod=pygame.KMOD_CTRL)
        self.assertTrue(keys.accept(pygame,event));self.assertFalse(keys.accept(pygame,event))
        keys.accept(pygame,pygame.event.Event(pygame.WINDOWFOCUSLOST))
        self.assertTrue(keys.accept(pygame,event))
        letter=pygame.event.Event(pygame.KEYDOWN,key=pygame.K_v,mod=0,repeat=True)
        self.assertTrue(keys.accept(pygame,letter))

if __name__=='__main__':unittest.main()
