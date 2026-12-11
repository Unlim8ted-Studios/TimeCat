"""Portable content changes, browser diagnostics and audio routing."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import zipfile

from engine.web.edits import allowed,export_changes,import_changes


class EditArchiveTests(unittest.TestCase):
    def test_unsaved_changes_new_files_and_deletions_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'content/levels/level1.timecat';path.parent.mkdir(parents=True)
            old=b'{"format":"timecat","version":1,"name":"old"}';path.write_bytes(old)
            baseline={'content/levels/level1.timecat':hashlib.sha256(old).hexdigest(),'content/levels/level2.timecat':'old'}
            project=SimpleNamespace(path=path,data={'format':'timecat','version':1,'name':'unsaved'})
            data,count=export_changes(root,baseline,[project]);self.assertEqual(count,2)
            other=root/'content/levels/level2.timecat';other.write_bytes(old)
            self.assertEqual(import_changes(root,data),2)
            self.assertEqual(json.loads(path.read_bytes())['name'],'unsaved');self.assertFalse(other.exists())

    def test_traversal_and_non_content_files_are_rejected_before_writes(self):
        for name in ('../main.py','/tmp/x.timecat','content/levels/../../x.timecat','content/levels\\x.timecat','engine/main.timecat'):
            self.assertFalse(allowed(name))
        with tempfile.TemporaryDirectory() as directory:
            raw=io.BytesIO()
            with zipfile.ZipFile(raw,'w') as archive:archive.writestr('../oops.timecat','{}')
            with self.assertRaises(ValueError):import_changes(directory,raw.getvalue())

    def test_invalid_deletions_are_rejected(self):
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as archive:archive.writestr('changes.json',json.dumps({'deleted':['../main.py']}))
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):import_changes(directory,raw.getvalue())


class BrowserAudioTests(unittest.TestCase):
    def test_browser_music_and_environment_do_not_start_decoder_threads(self):
        from engine.scene_audio import SceneAudio
        game=SimpleNamespace();audio=SceneAudio(game)
        with patch.dict('os.environ',{'TIMECAT_WEB':'1'}),patch('engine.web.audio.play') as play,patch('engine.web.audio.command') as command,patch('threading.Thread') as thread:
            audio.music('rats.wav');audio.play('raining.mp3');audio.muffle_environment();audio.fade_environment();audio.stop_music()
            self.assertEqual(play.call_count,2);thread.assert_not_called()
            self.assertIn(unittest.mock.call('muffle'),command.call_args_list)

    def test_generated_sound_has_valid_pcm_header(self):
        import wave
        from engine.scene_audio import scene_sound_wav
        with wave.open(io.BytesIO(scene_sound_wav('dial_click')),'rb') as data:
            self.assertEqual(data.getnchannels(),1);self.assertEqual(data.getsampwidth(),2);self.assertGreater(data.getnframes(),0)


class WebBuildTests(unittest.TestCase):
    def test_modes_and_private_credentials_are_rejected(self):
        from compiler.html import build,firebase_config
        with self.assertRaises(ValueError):build('test.html',dev=True,playtest=True)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'credentials.json';path.write_text('{"private_key":"secret"}')
            with self.assertRaises(ValueError):firebase_config(path)
        self.assertEqual(firebase_config(None),{})

    def test_artifact_contains_engine_content_editor_and_config(self):
        import re
        from compiler.html import build
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'content/levels').mkdir(parents=True);(root/'content/entities').mkdir()
            (root/'content/project.timecat').write_text('{"format":"timecat","version":1,"id":"test"}')
            (root/'content/levels/level1.timecat').write_text('{"format":"timecat","version":1,"id":"one"}')
            package=root/'vendor';package.mkdir();(package/'__init__.py').write_text('')
            spec=SimpleNamespace(submodule_search_locations=[str(package)])
            with patch('compiler.html.importlib.util.find_spec',return_value=spec),patch('compiler.html.shutil.which',return_value='ffmpeg'):
                output=build(root/'result.html',root=root,dev=True)
            text=output.read_text(encoding='utf-8')
            payload=re.search(r'<textarea id="timecat-payload" hidden>(.*?)</textarea>',text,re.S)[1]
            with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as archive:
                names=archive.namelist();config=json.loads(archive.read('web-build.json'))
                self.assertTrue(config['dev']);self.assertEqual(config['firebase'],{})
                self.assertIn('engine/web/runtime.py',names);self.assertIn('editor/native.py',names)
                self.assertIn('content/levels/level1.timecat',names)
                self.assertFalse(any('tools/tests' in name or 'procedural_animation' in name for name in names))
            self.assertIn('data-python="python3.12"',text);self.assertNotIn('@@PAYLOAD@@',text)


class TelemetryTests(unittest.TestCase):
    def test_progress_death_and_timeline_are_recorded_without_raw_keys(self):
        from engine.web.telemetry import PlaytestRecorder
        events=[];record=PlaytestRecorder(events.append,'test')
        player=SimpleNamespace(x=10,y=20,grounded=True)
        scene=SimpleNamespace(active_data={'id':'test'},timeline='lab',boss=SimpleNamespace(state='breach'))
        game=SimpleNamespace(dungeon=scene,player=player,recovery=None)
        record.sample(game,.016,{'f','private-text'})
        game.recovery=SimpleNamespace(reason='boss');record.sample(game,.2)
        kinds=[e['event'] for e in events]
        self.assertIn('checkpoint',kinds);self.assertIn('death',kinds);self.assertIn('time_travel_attempt',kinds)
        self.assertNotIn('private-text',json.dumps(events));self.assertNotIn('private-text',record.actions)


if __name__=='__main__':unittest.main()
