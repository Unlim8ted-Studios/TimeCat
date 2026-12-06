"""Route geometry must survive snapshot replacement, save and reload."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from editor.world_tools import SpatialTools

class RouteEditingTests(unittest.TestCase):
    def test_drag_uses_half_unit_grid_and_current_record(self):
        import pygame
        stale={'id':'wire','type':'wire','route':[[0,0],[1,1],[3,0]]}
        live=copy.deepcopy(stale)
        editor=SimpleNamespace(pg=pygame,project=SimpleNamespace(level={'objects':[live]}),playing=False,snap=4,
            regions=lambda:(pygame.Rect(0,0,800,600),None),pick_world=lambda point:point)
        tools=SpatialTools(editor);tools.drag=('wire_point',stale,1)
        tools.process(pygame.event.Event(pygame.MOUSEMOTION,pos=(1.24,2.76)))
        self.assertEqual(live['route'][1],[1,3]);self.assertEqual(stale['route'][1],[1,1])
        tools.process(pygame.event.Event(pygame.MOUSEMOTION,pos=(1.6,2.4)))
        self.assertEqual(live['route'][1],[1.5,2.5])

    def test_object_motion_preserves_custom_route_and_unrelated_wires(self):
        plate={'id':'plate','type':'plate','x':0,'y':0}
        door={'id':'door','type':'door','x':30,'y':0}
        wire={'id':'wire','type':'wire','source':'plate','target':'door','route':[[2,4],[10,8],[32,3]]}
        other={'id':'other','type':'wire','source':'unknown','target':'door','route':[[1,1],[8,2],[29,7]]}
        objects=[plate,door,wire,other]
        editor=SimpleNamespace(project=SimpleNamespace(level={'objects':objects}))
        tools=SpatialTools(editor);tools._route_drag_baseline=copy.deepcopy(objects)
        original=copy.deepcopy(plate);plate['x']=5;plate['y']=2
        tools.sync_routes({'plate':original})
        self.assertEqual(wire['route'],[[7,6],[10,8],[32,3]])
        self.assertEqual(other['route'],[[1,1],[8,2],[29,7]])
        plate['x']=6
        tools.sync_routes({'plate':original})
        self.assertEqual(wire['route'][0],[8,6])

    def test_route_and_layer_save_reload_and_undo(self):
        from editor.project import Project
        source=next(p for p in Path('content/levels').glob('*.timecat') if any(o['type']=='wire' for o in json.loads(p.read_text())['level']['objects']))
        with TemporaryDirectory() as directory:
            target=Path(directory)/'level1.timecat';target.write_bytes(source.read_bytes())
            project=Project(target,geometry_only=True)
            wire=next(o for o in project.level['objects'] if o['type']=='wire')
            original=copy.deepcopy(wire['route']);identifier=wire['id']
            project.checkpoint_level();wire['route'][1]=[12.5,7.5];wire['layer']=9
            with patch('editor.level_data.validate_document'):
                project.save()
            restored=Project(target);record=next(o for o in restored.level['objects'] if o['id']==identifier)
            self.assertEqual(record['route'][1],[12.5,7.5]);self.assertEqual(record['layer'],9)
            project.undo();record=next(o for o in project.level['objects'] if o['id']==identifier)
            self.assertEqual(record['route'],original)

class PlaytestZoomTests(unittest.TestCase):
    def test_wheel_zoom_is_available_during_play(self):
        import pygame
        from editor.native import Editor
        pygame.display.init();self.addCleanup(pygame.display.quit)
        from engine.render import Camera
        editor=SimpleNamespace(pg=pygame,input_text=None,palette=None,timeline_panel=None,
            spatial=SimpleNamespace(process=lambda event:False),playing=True,
            regions=lambda:(pygame.Rect(0,0,800,600),None),game=SimpleNamespace(camera=Camera(80,36)))
        Editor.handle(editor,pygame.event.Event(pygame.MOUSEWHEEL,y=1,pos=(200,200)))
        self.assertAlmostEqual(editor.game.camera.zoom,.9)
        Editor.handle(editor,pygame.event.Event(pygame.MOUSEWHEEL,y=-1,pos=(200,200)))
        self.assertAlmostEqual(editor.game.camera.zoom,1)

    def test_play_starts_at_game_scale_instead_of_editor_scale(self):
        import pygame
        from editor.widgets import Widgets
        from engine.render import Camera
        camera=Camera(200,150,zoom=4)
        editor=SimpleNamespace(project=SimpleNamespace(level=None),play_from_cursor=False,play_mode='Pygame',
            game=SimpleNamespace(camera=camera),rebuild=Mock(),regions=lambda:(pygame.Rect(0,0,800,450),None))
        ui=SimpleNamespace(editor=editor,save=Mock())
        Widgets.play(ui)
        self.assertEqual(camera.zoom,1);self.assertEqual(camera.viewport_height,36)
        self.assertEqual(camera.viewport_width,64);self.assertTrue(editor.playing)

if __name__=='__main__':unittest.main()
