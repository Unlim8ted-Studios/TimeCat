"""Moving cached rooms must defer story parsing and preserve it when saving."""
import unittest
import copy
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from engine.content.files import read,write
from editor.project import Project

class LazyMapProjectTests(unittest.TestCase):
    def test_geometry_open_is_lazy_and_save_preserves_external_story_edits(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'level1.timecat'
            level={'id':'room','name':'Room','left':0,'right':100,'floor':0,'checkpoint':[12,0],
                'objects':[{'id':'floor','type':'block','x':0,'y':-8,'width':100,'height':8}]}
            document={'format':'timecat','version':1,'kind':'level','level':level,'story':{'note':'original'},'graph':{'nodes':[],'links':[]}}
            write(path,document)
            with patch('editor.project.read_with_revision',side_effect=AssertionError('Drag must not parse story')):
                project=Project.from_geometry(path,level)
                project.checkpoint_level();project.level['left']=10
            self.assertFalse(project._materialized)
            changed=read(path);changed['story']['note']='external story edit';write(path,changed)
            with patch('editor.level_data.validate_document'):project.save()
            saved=read(path)
            self.assertEqual(saved['level']['left'],10)
            self.assertEqual(saved['story']['note'],'external story edit')
            project.undo();self.assertEqual(project.level['left'],0)

if __name__=='__main__':unittest.main()
