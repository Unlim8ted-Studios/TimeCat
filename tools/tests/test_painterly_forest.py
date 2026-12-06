"""Presentation regressions for the full-resolution forest and storm."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[2]


class ForestIntegrationTests(unittest.TestCase):
    def test_native_background_skips_old_parallax_drawing(self):
        from engine.game import Game
        from levels.level1 import OriginIntro
        from engine.render import Canvas
        game=Game(None)
        canvas=Canvas(80,36,0,0,(0,0,0))
        canvas.polygon=Mock()
        game._draw_entities=Mock()
        OriginIntro.draw_landscape(game,canvas,include_backdrop=False)
        canvas.polygon.assert_not_called()
        game._draw_entities.assert_called_once()

    def test_painted_furnishings_follow_live_entities_without_changing_them(self):
        from engine.game import Game
        from tools.artwork.art_studies.forest.house import furnishings
        game=Game(None)
        house=next(e for e in game.entities if type(e).__name__=='WarmHouse')
        prop=next(e for e in game.entities if type(e).__name__=='HouseProp')
        original=(prop.x,prop.y,prop.width,prop.height)
        before,hidden=furnishings(game,house)
        self.assertIn(id(prop),hidden)
        self.assertEqual((prop.x,prop.y,prop.width,prop.height),original)
        prop.x+=1.5
        after,_=furnishings(game,house)
        self.assertNotEqual(before,after)
        prop.dead=True
        removed,hidden=furnishings(game,house)
        self.assertNotIn(id(prop),hidden)
        self.assertEqual(len(removed),len(before)-1)

    def test_painterly_house_materials_have_no_white_nan_blocks(self):
        import numpy as np
        from engine.game import Game
        from tools.artwork.art_studies.forest.house import furnishings
        from tools.artwork.art_studies.forest.gpu import GPUForest
        game=Game(None)
        house=next(e for e in game.entities if type(e).__name__=='WarmHouse')
        objects,_=furnishings(game,house)
        forest=GPUForest(320,180)
        try:
            image=forest.render_house(480,270,objects=objects,uv_bounds=(.0,.06,.46,.5))
            self.assertLess(int(np.all(image[:,:,:3]==255,axis=2).sum()),2)
            self.assertGreater(float(image[:,:,:3].std()),10.)
        finally:
            forest.close()

    def test_all_storm_emitters_travel_left(self):
        from engine.effects import storm_systems
        game=SimpleNamespace(camera=SimpleNamespace(x=20,y=0,visible_width=80,visible_height=36))
        for system in storm_systems():
            self.assertLess(max(system.particle_settings['velocity_x']),0)
            if system.name!='rain':
                self.assertGreater(system.position(game)[0],game.camera.x+game.camera.visible_width)

    def test_screen_shake_is_visible_and_respects_reduced_motion(self):
        from tools.artwork.art_studies.forest.presentation import shake_offset
        game=SimpleNamespace(camera=SimpleNamespace(shake_time=1.1),storm_intensity=1.,elapsed_time=0.,preferences={})
        offsets=[]
        for frame in range(60):
            game.elapsed_time=frame/60
            offsets.append(shake_offset(game,1080))
        self.assertGreater(max(abs(x) for x,y in offsets),12)
        self.assertGreater(len(set(offsets)),30)
        game.preferences['reduced_motion']=True
        self.assertEqual(shake_offset(game,1080),(0,0))

    def test_forest_camera_places_cat_near_foreground(self):
        from engine.game import Game
        from levels.level1 import update_camera
        game=Game(None)
        game.cutscene=None
        game.player.x=100
        for _ in range(180):
            update_camera(game,game.camera,1/60)
        feet_from_bottom=(game.player.y-game.camera.y)/game.camera.visible_height
        self.assertAlmostEqual(feet_from_bottom,.14,delta=.01)

    def test_large_house_uses_visible_crop_instead_of_legacy_fallback(self):
        import numpy as np
        import pygame
        from tools.artwork.art_studies.forest import adapter
        calls=[]
        def render_house(width,height,*args,**kwargs):
            calls.append((width,height,kwargs['uv_bounds']))
            return np.full((height,width,4),180,dtype='uint8')
        renderer=SimpleNamespace(backend='GPU',render_house=render_house)
        canvas=SimpleNamespace(pg=pygame,width=1920,height=1080,surface=pygame.Surface((1920,1080)),
            project=lambda x,y:(x*40,1080-y*40))
        house=SimpleNamespace(x=-20,y=-5,width=140,height=65)
        with patch.object(adapter,'_cached',renderer):
            self.assertTrue(adapter.draw_house(canvas,SimpleNamespace(),house))
        self.assertEqual(calls[0][:2],(1920,1080))
        self.assertNotEqual(calls[0][2],(0,0,1,1))

    def test_storm_does_not_recede_when_walking_home(self):
        from engine.game import Game
        from levels.level1 import OriginIntro
        game = Game(None)
        game.storm = True
        game.storm_intensity = .85
        game.player.x = -400
        for _ in range(30):
            OriginIntro.update_atmosphere(game, 1/60)
        self.assertGreaterEqual(game.storm_intensity, .85)

    def test_lightning_plays_authored_thunder(self):
        from engine.game import Game
        from levels.level1 import OriginIntro
        game = Game(None)
        game.storm = True
        sounds = []
        game.on_sound = sounds.append
        with patch('random.random', return_value=0):
            OriginIntro.update_atmosphere(game, .1)
        self.assertGreater(game.flash_time, .2)
        self.assertIn('storm-thunder.mp3', sounds)

    def test_music_lookup_finds_real_nested_track(self):
        from engine.content.assets import audio_path
        self.assertTrue(audio_path('BeachDance-happy.wav').is_file())

    def test_missing_music_does_not_synthesize_replacement(self):
        import pygame
        from engine.scene_audio import SceneAudio
        audio = SceneAudio(SimpleNamespace())
        with patch.object(pygame.display, 'get_init', return_value=True), \
             patch.object(pygame.mixer, 'get_init', return_value=True), \
             patch.object(SceneAudio, 'stop_music'), \
             patch('compiler.audio.official_audio', return_value=None), \
             patch.object(audio, 'play') as synthesized:
            audio.music('not-a-real-track.wav')
        synthesized.assert_not_called()

    def test_lightning_and_wind_render_without_flattening_scene(self):
        import numpy as np
        from tools.artwork.art_studies.forest.gpu import GPUForest
        from tools.artwork.art_studies.forest.reference import Camera
        forest = GPUForest(320, 180)
        try:
            calm = forest.render(Camera(-2, 0), 0, atmosphere={'storm':0, 'sunlight':1})
            dark = forest.render(Camera(-2, 0), 1, atmosphere={'storm':1, 'sunlight':0})
            flash = forest.render(Camera(-2, 0), 1, atmosphere={'storm':1, 'sunlight':0, 'flash':.3})
            self.assertEqual(calm.shape, (180, 320, 3))
            self.assertGreater(float(calm.std()), 10)
            self.assertGreater(float(flash.mean()), float(dark.mean())+15)
            self.assertFalse(np.array_equal(calm, dark))
        finally:
            forest.close()


if __name__ == '__main__':
    unittest.main()
