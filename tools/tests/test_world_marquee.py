"""World marquee must work even when the drag begins over terrain."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import pygame
from editor.world_tools import SpatialTools

class MarqueeTests(unittest.TestCase):
    def test_default_drag_selects_objects_over_background(self):
        records=[{'id':'background','type':'block','x':-100,'y':-100,'width':300,'height':300},
                 {'id':'box','type':'box','x':10,'y':10,'timelines':['moss']},
                 {'id':'past','type':'box','x':12,'y':10,'timelines':['lab']}]
        editor=SimpleNamespace(pg=pygame,project=SimpleNamespace(level={'objects':records,'left':-1000,'right':1000},data={'graph':{'nodes':[]}}),
            playing=False,snap=.5,selection=set(),object_id=None,selected=None,nodes_visible=False,ui=None,
            regions=lambda:(pygame.Rect(0,0,800,600),None),pane_at=lambda pos:(None,'moss'),pick_world=lambda pos:pos,selected_object=lambda:None,world_screen=lambda x,y:(x,y))
        tools=SpatialTools(editor)
        with patch('pygame.key.get_mods',return_value=0):
            self.assertTrue(tools.pointer_down(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=(5,5)),5,5))
        self.assertEqual(tools.drag[0],'pending_selection')
        tools.process(pygame.event.Event(pygame.MOUSEMOTION,pos=(20,20)))
        self.assertEqual(editor.selection,{'box'})
        tools.process(pygame.event.Event(pygame.MOUSEBUTTONUP,button=1,pos=(20,20)))
        self.assertIsNone(tools.drag)
        self.assertEqual(editor.selection,{'box'})

    def test_click_still_selects_background_and_shift_drag_adds(self):
        background={'id':'background','type':'block','x':-100,'y':-100,'width':300,'height':300}
        box={'id':'box','type':'box','x':10,'y':10,'timelines':['moss']}
        records=[background,box]
        editor=SimpleNamespace(pg=pygame,project=SimpleNamespace(level={'objects':records,'left':-1000,'right':1000},data={'graph':{'nodes':[]}}),
            playing=False,snap=1,selection=set(),object_id=None,selected=None,nodes_visible=False,ui=None,
            regions=lambda:(pygame.Rect(0,0,800,600),None),pane_at=lambda pos:(None,'moss'),pick_world=lambda pos:pos,selected_object=lambda:None,world_screen=lambda x,y:(x,y))
        tools=SpatialTools(editor)
        click=pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=(5,5))
        with patch('pygame.key.get_mods',return_value=0):tools.pointer_down(click,5,5)
        tools.process(pygame.event.Event(pygame.MOUSEBUTTONUP,button=1,pos=(5,5)))
        self.assertEqual(editor.selection,{'background'})
        editor.selection={'existing'}
        with patch('pygame.key.get_mods',return_value=pygame.KMOD_SHIFT):tools.pointer_down(click,5,5)
        tools.process(pygame.event.Event(pygame.MOUSEMOTION,pos=(20,20)))
        self.assertEqual(editor.selection,{'existing','box'})

    def test_selection_coordinates_stay_in_original_timeline_pane(self):
        editor=SimpleNamespace(game=SimpleNamespace(camera=SimpleNamespace(x=0,y=0,visible_width=100,visible_height=50)),
            world_panes=lambda:[(pygame.Rect(0,0,400,200),'moss'),(pygame.Rect(0,201,400,200),'lab')],
            regions=lambda:(pygame.Rect(0,0,400,401),None))
        tools=SpatialTools(editor)
        self.assertEqual(tools.selection_point((200,300),'moss'),(50,-25))

class WorldMapSelectionTests(unittest.TestCase):
    def test_map_marquee_group_move_and_undo(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from engine.content.files import write
        from editor.project import Project
        from editor.map_selection import history
        with TemporaryDirectory() as folder:
            projects={};sections=[]
            for index,left in enumerate((0,120)):
                path=Path(folder)/f'level{index+1}.timecat'
                level={'id':str(index),'name':str(index),'left':left,'right':left+100,'floor':0,'checkpoint':[left+12,0],
                    'objects':[{'id':'floor','type':'block','x':left,'y':-8,'width':100,'height':8}]}
                write(path,{'format':'timecat','version':1,'kind':'level','level':level,'graph':{'nodes':[],'links':[]}})
                project=Project(path,geometry_only=True);projects[path.resolve()]=project;sections.append((path,project.level))
            editor=SimpleNamespace(pg=pygame,project=next(iter(projects.values())),projects=projects,playing=False,ui=None,
                regions=lambda:(pygame.Rect(0,0,800,600),None),activate_world=lambda:None)
            editor.open_path=lambda path,rebuild=False:setattr(editor,'project',projects[path.resolve()])
            tools=SpatialTools(editor);tools.map=True;tools.map_zoom=1;tools.map_origin=[-50,-50]
            tools.sections=lambda:[(p.path,p.level) for p in projects.values()]
            start=tools.map_screen(-5,-20);end=tools.map_screen(230,45)
            with patch('pygame.key.get_mods',return_value=0):
                tools.process(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=start))
            tools.process(pygame.event.Event(pygame.MOUSEMOTION,pos=end))
            tools.process(pygame.event.Event(pygame.MOUSEBUTTONUP,button=1,pos=end))
            self.assertEqual(tools.map_selection,set(projects))
            start=tools.map_screen(40,10);end=tools.map_screen(50,15)
            with patch('pygame.key.get_mods',return_value=0):
                tools.process(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=start))
            self.assertEqual(tools.drag[0],'sections')
            tools.process(pygame.event.Event(pygame.MOUSEMOTION,pos=end))
            tools.process(pygame.event.Event(pygame.MOUSEBUTTONUP,button=1,pos=end))
            self.assertEqual([p.level['left'] for p in projects.values()],[10,130])
            self.assertEqual([p.level['floor'] for p in projects.values()],[5,5])
            self.assertTrue(history(tools))
            self.assertEqual([p.level['left'] for p in projects.values()],[0,120])
            self.assertTrue(history(tools,redo=True))
            self.assertEqual([p.level['left'] for p in projects.values()],[10,130])

if __name__=='__main__':unittest.main()
