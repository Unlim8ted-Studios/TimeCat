"""Dragging a selected object must preserve its authored placement."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from editor.world_tools import SpatialTools, bounds, object_layer


class ObjectDragTests(unittest.TestCase):
    def test_first_and_subsequent_drag_frames_preserve_object_identity(self):
        import pygame
        record={'id':'box_1','type':'box','x':10,'y':20,'timebox':True,
                'settings':{'opened':False},'timelines':['moss']}
        original=copy.deepcopy(record)
        project=SimpleNamespace(level={'objects':[record]},checkpoint_level=Mock())
        editor=SimpleNamespace(pg=pygame,project=project,playing=False,snap=1,
                               regions=lambda:(pygame.Rect(0,0,800,600),None),
                               pick_world=lambda point:point)
        spatial=SpatialTools(editor)
        spatial.drag=('objects',{'box_1':original},(10,20),False)
        for point in [(11,20),(15,23)]:
            self.assertTrue(spatial.process(pygame.event.Event(pygame.MOUSEMOTION,pos=point)))
            self.assertEqual(record['id'],'box_1')
            self.assertEqual(record['type'],'box')
            self.assertEqual((record['x'],record['y']),point)
            self.assertEqual(record['settings'],{'opened':False})
            self.assertEqual(object_layer(record),5)
            self.assertEqual(bounds(record)[:2],point)
        self.assertEqual(original['x'],10)
        project.checkpoint_level.assert_called_once()


if __name__=='__main__':unittest.main()
