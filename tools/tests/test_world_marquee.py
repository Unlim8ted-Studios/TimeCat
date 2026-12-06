"""World marquee must work even when the drag begins over terrain."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import pygame
from editor.world_tools import SpatialTools

class MarqueeTests(unittest.TestCase):
    def test_explicit_box_tool_selects_objects_over_background(self):
        records=[{'id':'background','type':'block','x':-100,'y':-100,'width':300,'height':300},
                 {'id':'box','type':'box','x':10,'y':10,'timelines':['moss']},
                 {'id':'past','type':'box','x':12,'y':10,'timelines':['lab']}]
        editor=SimpleNamespace(pg=pygame,project=SimpleNamespace(level={'objects':records},data={'graph':{'nodes':[]}}),
            playing=False,snap=.5,selection=set(),object_id=None,selected=None,nodes_visible=False,ui=None,
            regions=lambda:(pygame.Rect(0,0,800,600),None),pane_at=lambda pos:(None,'moss'),pick_world=lambda pos:pos)
        tools=SpatialTools(editor);tools.mode='marquee'
        with patch('pygame.key.get_mods',return_value=0):
            self.assertTrue(tools.pointer_down(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=(5,5)),5,5))
        self.assertEqual(tools.drag[0],'marquee')
        tools.process(pygame.event.Event(pygame.MOUSEMOTION,pos=(20,20)))
        self.assertEqual(editor.selection,{'box'})
        tools.process(pygame.event.Event(pygame.MOUSEBUTTONUP,button=1,pos=(20,20)))
        self.assertIsNone(tools.drag)
        self.assertEqual(editor.selection,{'box'})

if __name__=='__main__':unittest.main()
