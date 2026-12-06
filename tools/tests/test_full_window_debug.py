"""Full-window presentation, debug navigation and optimized physics contracts."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch


class WindowAndDebugTests(unittest.TestCase):
    def setUp(self):
        self.environment=patch.dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy');self.environment.start()
        import pygame
        self.pg=pygame;pygame.display.init();pygame.font.init();self.screen=pygame.display.set_mode((1280,720))

    def tearDown(self):self.pg.quit();self.environment.stop()

    def test_game_fills_window_and_keeps_grid_pixels_approximately_square(self):
        from engine.game import Game
        from engine.render.render_pygame import PygameRenderer
        game=Game(SimpleNamespace(down=lambda key:False));renderer=PygameRenderer(self.pg,self.screen)
        for size in ((1280,720),(900,700),(640,360)):
            renderer.screen=self.pg.display.set_mode(size)
            canvas,hint=renderer.frame(game);renderer.draw(game,canvas,hint)
            self.assertEqual(renderer.viewport,self.pg.Rect(0,0,*size))
            self.assertLessEqual(abs(size[0]/canvas.width-size[1]/canvas.height),.5)
            self.assertEqual(canvas.height,__import__("math").ceil(game.camera.visible_height))
            self.assertEqual(canvas.world_units_per_pixel,1)

    def test_level_selector_search_keyboard_and_controls(self):
        from engine.ui.debug_panel import DebugPanel
        game=SimpleNamespace(dungeon=SimpleNamespace(layout=[{'id':'rat_chase_6','name':'Rat chase six'},{'id':'boss','name':'Spider chamber'}]))
        panel=DebugPanel(self.pg,game)
        panel.process(self.pg.event.Event(self.pg.TEXTINPUT,text='rat_chase_6'))
        self.assertEqual(panel.filtered(),[('rat_chase_6','Rat chase six')])
        self.assertEqual(panel.process(self.pg.event.Event(self.pg.KEYDOWN,key=self.pg.K_RETURN)),('level','rat_chase_6'))
        panel.draw(self.screen,game,60)
        step=next(rect for rect,action in panel.buttons if action=='step')
        self.assertEqual(panel.process(self.pg.event.Event(self.pg.MOUSEBUTTONDOWN,button=1,pos=step.center)),('step',None))
        self.assertEqual(panel.process(self.pg.event.Event(self.pg.KEYDOWN,key=self.pg.K_ESCAPE)),('resume',None))
        panel.close()

    def test_editor_reuses_cached_object_art_when_camera_zooms(self):
        import engine.render as render
        from engine.game import Game
        from engine.mechanics import PuzzleWorld
        from engine.entities import Fan
        from editor.scene_view import draw_artwork
        game=Game(SimpleNamespace(down=lambda key:False),level_builder=lambda game:None)
        scene=SimpleNamespace(game=game,timeline='lab',active_data={'id':'test'},handlers={});game.dungeon=scene
        world=PuzzleWorld(scene,game);scene.puzzles=world;world.level_objects['fan']=Fan(world,10,2)
        game.camera=SimpleNamespace(x=0,y=-4,visible_width=40,visible_height=24)
        editor=SimpleNamespace(pg=self.pg,screen=self.screen,game=game,preview_timeline='lab',spatial=SimpleNamespace(drag=None),world_screen=lambda x,y:(x*10,240-(y+4)*10))
        record={'id':'fan','type':'actor','x':10,'y':2}
        with patch('engine.render.draw_entity',wraps=render.draw_entity) as draw:
            draw_artwork(editor,self.screen.get_rect(),record)
            game.camera.visible_width=35
            draw_artwork(editor,self.screen.get_rect(),record)
        self.assertEqual(draw.call_count,1)


class PhysicsContractTests(unittest.TestCase):
    def test_particle_integration_matches_constant_acceleration(self):
        from engine.game import Game
        from engine.entities import Particle
        game=Game(SimpleNamespace(down=lambda key:False),level_builder=lambda game:None)
        particle=Particle(2,50,velocity_x=7,velocity_y=8,gravity=10,lifetime=3,angle=.2,rotation_speed=3)
        for _ in range(60):particle.update(game,1/60)
        self.assertAlmostEqual(particle.x,9,places=10)
        self.assertAlmostEqual(particle.y,53,places=10)
        self.assertAlmostEqual(particle.velocity_y,-2,places=10)
        self.assertAlmostEqual(particle.angle,3.2,places=10)

    def test_spring_converges_and_keeps_authored_graph(self):
        from engine.game import Game
        from engine.entities import Grass
        from engine.content.files import ROOT,read
        graph=read(ROOT/'content/entities/scenery/grass.timecat')['graphs']['update']
        self.assertTrue(any(n['op']=='animation.spring' for n in graph['nodes']))
        game=Game(SimpleNamespace(down=lambda key:False),level_builder=lambda game:None);game.storm=True;game.player.x=-100
        grass=Grass(5,0,0)
        for _ in range(300):grass.update(game,1/60)
        self.assertAlmostEqual(grass.bend,1.8,places=4)
        self.assertAlmostEqual(grass.speed,0,places=4)


if __name__=='__main__':unittest.main()
