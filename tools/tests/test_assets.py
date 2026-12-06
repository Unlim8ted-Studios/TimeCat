"""Source asset locations, release artwork and identifier searches."""
import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from engine.content.files import ENGINE_ROOT
from engine.content.assets import audio_path
from editor.search import matches,object_matches


class AssetTests(unittest.TestCase):
    def test_official_audio_moved_without_changing_playback_names(self):
        self.assertFalse((ENGINE_ROOT/'audio').exists())
        self.assertGreaterEqual(len(list((ENGINE_ROOT/'assets').rglob('*.wav'))),8)
        path=audio_path('LabBossLoop.wav')
        self.assertTrue(path.is_relative_to(ENGINE_ROOT/'assets'))
        with path.open('rb') as stream:self.assertEqual(stream.read(4),b'RIFF')

    def test_project_audio_overrides_official_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'content/audio').mkdir(parents=True)
            custom=root/'content/audio/LabBossLoop.wav';custom.write_bytes(b'custom')
            with patch('engine.content.files.ROOT',root):self.assertEqual(audio_path(custom.name),custom)
        with self.assertRaises(ValueError):audio_path('../LabBossLoop.wav')

    def test_icon_has_editable_source_and_multiple_windows_sizes(self):
        folder=ENGINE_ROOT/'content/branding/icons'
        self.assertTrue((folder/'timecat.svg').is_file())
        png=(folder/'timecat.png').read_bytes()
        self.assertEqual(struct.unpack('>II',png[16:24]),(256,256))
        data=(folder/'timecat.ico').read_bytes()
        self.assertEqual(struct.unpack('<HHH',data[:6]),(0,1,7))

    def test_search_matches_identifiers_and_multiple_words(self):
        self.assertTrue(matches('PISTON past','PistonPast'))
        self.assertTrue(matches('logic and','logic.and'))
        self.assertTrue(object_matches('door 01',{'id':'door_01','type':'actor','entity_class':'Door'}))
        self.assertFalse(matches('plate cat','Pressure plate'))


if __name__=='__main__':unittest.main()
