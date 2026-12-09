"""Regression coverage for the authored forest collapse and cold rain loading."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import threading

class ForestCollapseTests(unittest.TestCase):
    def test_scenery_falls_and_folds_inward_and_ground_opens(self):
        from engine.game import Game
        game=Game(SimpleNamespace(down=lambda key:False))
        game.player.x=180;game.player.y=game.surface(180)
        game.enter_stage('collapse');fall=game.cutscene
        self.assertGreater(len(fall.scenery),0);self.assertGreater(len(fall.turf),0)
        self.assertIsNone(game.surface(fall.x))
        trees=[entity for entity in fall.scenery if type(entity).__name__=='Tree']
        before=[entity.y for entity in trees]
        for _ in range(30):game.update(1/60)
        self.assertTrue(all(entity.y<y for entity,y in zip(trees,before)))
        self.assertLess(trees[0].art_rotation,0)
        self.assertGreater(trees[-1].art_rotation,0)
        self.assertTrue(all(getattr(grass,'soil_slab',None) is not None for grass in fall.turf))

    def test_cold_rain_loading_does_not_block_and_stop_cancels_playback(self):
        from engine.scene_audio import SceneAudio
        started=threading.Event();release=threading.Event();finished=threading.Event()
        sound=SimpleNamespace(play=lambda **kw:self.fail('Stopped audio must not play'))
        def decode(*args,**kwargs):
            started.set();release.wait(2);return sound
        pygame=SimpleNamespace(display=SimpleNamespace(get_init=lambda:True),mixer=SimpleNamespace(get_init=lambda:(44100,-16,2),Sound=decode),error=RuntimeError)
        audio=SceneAudio(SimpleNamespace());audio._prewarmed={}
        with patch.dict('sys.modules',pygame=pygame),patch('compiler.audio.official_audio',return_value=b'audio'):
            audio.play('raining.mp3')
            self.assertTrue(started.wait(1));audio.stop();release.set()
            for thread in threading.enumerate():
                if thread.name=='timecat-environment-audio':thread.join(2)
            self.assertIn('raining.mp3',audio.cache)
            self.assertFalse(audio.pending)


    def test_ballistic_tiles_preserve_original_pixel_output(self):
        from engine.render import Canvas
        tiles=[(x,8,1.5,1.5,.1,-2,12,[82,63,44]) for x in range(-10,30)]
        for age in (0,.3,1,2):
            actual=Canvas(50,30,-5,-10,(0,0,0));expected=Canvas(50,30,-5,-10,(0,0,0))
            actual.ballistic_tiles(tiles,age)
            for x,y,w,h,delay,drift,gravity,color in tiles:
                t=max(0,age-delay);x+=drift*t;y-=gravity*t*t
                if x+w<expected.x or x>expected.x+expected.world_width or y<expected.y or y-h>expected.y+expected.world_height:continue
                expected.rectangle(x,y-h,w,h,color)
            self.assertEqual(actual.pixels,expected.pixels)

    def test_soundtrack_transitions_and_weather_handoff(self):
        from engine.soundtrack import Soundtrack
        game=SimpleNamespace(dungeon=None,stage='hike',storm=False,storm_intensity=0)
        with patch('engine.soundtrack.SceneAudio') as cls:
            soundtrack=Soundtrack(game);soundtrack.update()
            cls.return_value.music.assert_called_with('BeachDance-happy.wav',.45)
            game.storm=True;soundtrack.update()
            cls.return_value.music.assert_called_with('BeachDance-mysterious.wav',.45)
            game.stage='collapse';soundtrack.update()
            self.assertTrue(any(call.args==('storm-thunder.mp3',) for call in cls.return_value.play.call_args_list))
            weather=SimpleNamespace(muffle_environment=lambda:None,fade_environment=lambda:None)
            from unittest.mock import Mock
            weather.muffle_environment=Mock();weather.fade_environment=Mock();game._audio_instances=[weather]
            game.dungeon=SimpleNamespace(active_data={'id':'intro'},boss=None,betrayal=None)
            soundtrack.update();weather.muffle_environment.assert_called_once()
            game.dungeon.active_data={'id':'next'};soundtrack.update();weather.fade_environment.assert_called_once()
            game.dungeon.boss=SimpleNamespace(active=True,state='intro');soundtrack.update()
            cls.return_value.music.assert_called_with('LabBossIntro.wav',.45)
            game.dungeon.boss.state='combat';soundtrack.update()
            cls.return_value.music.assert_called_with('LabBossLoop.wav',.65)
            game.dungeon.betrayal=SimpleNamespace(state='laughter',active=True);soundtrack.update()
            cls.return_value.stop_music.assert_called_once()
            game.dungeon.betrayal.state='finished';soundtrack.update()
            cls.return_value.music.assert_called_with('rats.wav',.65)

class SoundEffectTests(unittest.TestCase):
    def test_mechanisms_and_second_rat_encounter_are_edge_triggered(self):
        from engine.soundtrack import Soundtrack
        plate=SimpleNamespace(pressed=False);door=SimpleNamespace(powered=True)
        scene=SimpleNamespace(puzzles=SimpleNamespace(plates={'p':plate},doors=[door]),timeline='moss',dialogue=None,active_data={'id':'first'})
        game=SimpleNamespace(dungeon=scene)
        with patch('engine.soundtrack.SceneAudio') as audio:
            cues=Soundtrack(game);cues.effects(scene)
            plate.pressed=True;door.powered=False;cues.effects(scene);cues.effects(scene)
            audio.return_value.play.assert_any_call('button-press.mp3',volume=.65)
            audio.return_value.play.assert_any_call('guillotine-door-closing.mp3',volume=.65)
            self.assertEqual(audio.return_value.play.call_count,2)
            scene.dialogue=SimpleNamespace(lines=[('Rat','Hello')],index=0)
            cues.effects(scene);scene.active_data={'id':'second'};cues.effects(scene);cues.effects(scene)
            audio.return_value.play.assert_called_with('lights-turning-on-heavy.mp3',volume=.85)
            self.assertEqual(audio.return_value.play.call_count,3)

    def test_dialogue_voices_once_per_line(self):
        from engine.mechanics import Dialogue
        events=[];game=SimpleNamespace(on_sound=events.append,key_pressed=lambda key:False,preferences={})
        dialogue=Dialogue([('Cat','Hello'),('Rat','Hi')])
        dialogue.update(game,.05);dialogue.update(game,.05)
        dialogue.index=1;dialogue.update(game,.05)
        self.assertEqual(events,['cat-talking-placeholder.wav','rat-talking-placeholder.wav'])

if __name__=='__main__':unittest.main()
