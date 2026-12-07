"""Campaign order persists without renaming level files or IDs."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engine.content.levels import level_files
from editor.level_order import save_order

class CampaignOrderTests(unittest.TestCase):
    def test_explicit_order_and_unlisted_rooms(self):
        with TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'content/levels';folder.mkdir(parents=True)
            project=root/'content/project.timecat';project.write_text(json.dumps({'format':'timecat','version':1,'kind':'project','name':'test'}))
            for number in (1,2,12):(folder/f'level{number}.timecat').write_text('{}')
            save_order(root,[folder/'level12.timecat',folder/'level1.timecat'])
            self.assertEqual([p.name for p in level_files(folder)],['level12.timecat','level1.timecat','level2.timecat'])
            self.assertTrue((folder/'level12.timecat').exists())
