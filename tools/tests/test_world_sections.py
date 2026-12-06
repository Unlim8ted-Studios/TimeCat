"""Movable sections, flat level ownership and ordinary Python artwork."""
import ast
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from engine.game import Game
from tools.tests.test_story import Keyboard
from editor.level_data import read_document
from tools.artwork.convert_svg import convert
from engine.render import Canvas


def translate(data,dx,dy):
    data['left']+=dx;data['right']+=dx;data['floor']+=dy
    data['checkpoint']=[data['checkpoint'][0]+dx,data['checkpoint'][1]+dy]
    for item in data['objects']:
        item['x']+=dx;item['y']+=dy
        for key,delta in (('floor',dy),('trigger_x',dx)):
            if key in item:item[key]+=delta
        if item.get('checkpoint'):item['checkpoint']=[item['checkpoint'][0]+dx,item['checkpoint'][1]+dy]
        if item.get('route'):item['route']=[[x+dx,y+dy] for x,y in item['route']]
        if item.get('trapped_region'):
            left,right,floor=item['trapped_region'];item['trapped_region']=[left+dx,right+dx,floor+dy]


class WorldSectionTests(unittest.TestCase):
    def game(self,document):
        with patch('editor.level_data.read_document',return_value=document):
            game=Game(Keyboard(),100,44);game.enter_dungeon()
        return game

    def test_moved_boss_fight_uses_its_new_floor_and_world_position(self):
        document=read_document();data=next(l for l in document['levels'] if l['id']=='boss');translate(data,500,120)
        game=self.game(document);scene=game.dungeon;scene.preview_level(game,'boss');boss=scene.boss
        self.assertEqual((game.player.x,game.player.y),tuple(data['checkpoint']))
        shift=data['checkpoint'][0]-2432
        game.player.x=2442+shift;game.update(.02)
        for _ in range(220):game.update(.02)
        self.assertEqual(boss.state,'combat');self.assertAlmostEqual(boss.actor.center_y,112,delta=1)
        game.player.x,game.player.y=2460+shift,data['floor']
        self.assertTrue(scene.switch_timeline(game))
        self.assertEqual(boss.phase,2);self.assertEqual(boss.actor.center_y,69)
        for index in range(4):
            self.assertTrue(boss.damage_leg(index));self.assertTrue(boss.damage_leg(index))
        for _ in range(90):game.update(.02)
        self.assertEqual(boss.state,'shell')
        self.assertTrue(scene.switch_timeline(game));self.assertEqual(boss.phase,3)
        for _ in range(110):game.update(.02)
        boss.begin_attack('acid');boss.resolve_attack();self.assertGreater(boss.acid,0)
        boss.draw_background(Canvas(100,44,2430+shift,data['floor']-8,(0,0,0),1.5))
        boss.draw_overlay(Canvas(100,44,2430+shift,data['floor']-8,(0,0,0),1.5))
        boss.change_state('escape')
        for _ in range(200):game.update(.02)
        for _ in range(80):
            if boss.state=='aftermath':break
            game.update(.2,{'enter'})
        self.assertEqual(boss.state,'aftermath');self.assertFalse(boss.wall.enabled)
        game.player.x,game.player.y=data['right']-15,data['floor'];game.update(.02)
        self.assertTrue(boss.rat_conversation_done);self.assertFalse(boss.wall.enabled)

    def test_vertical_room_selection_and_archive_lock_follow_moved_section(self):
        document=read_document();archive=next(l for l in document['levels'] if l['id']=='archive');translate(archive,-1000,150)
        game=self.game(document);scene=game.dungeon;scene.preview_level(game,'archive')
        game.player.x,game.player.y=scene.return_rat.x-20,archive['floor']
        scene.locate(game)
        self.assertEqual(scene.active_data['id'],'archive')
        self.assertFalse(scene.can_time_travel());self.assertFalse(scene.boss.active)
        self.assertEqual(scene.return_rat.x,next(item['x'] for item in archive['objects'] if item['id']==archive['refs']['rat']))

    def test_intro_arrival_and_button_acquisition_follow_new_origin(self):
        document=read_document();translate(document['levels'][0],100,100)
        game=self.game(document);scene=game.dungeon
        self.assertEqual(scene.arrival.floor,100)
        game.enter_stage('dungeon')
        game.player.x,game.player.y=scene.button.x,scene.button.y
        scene.update(game,.02)
        self.assertTrue(scene.acquiring)
        for _ in range(200):game.update(.02)
        self.assertTrue(scene.button_eaten);self.assertAlmostEqual(game.player.y,100,delta=.1)

    def test_story_and_tools_are_in_the_requested_locations(self):
        for index in range(1,8):self.assertTrue(Path(f'levels/level{index}.timecat').exists())
        self.assertTrue(Path('content/levels/level8.timecat').exists())
        self.assertFalse(Path('story/levels').exists());self.assertFalse(Path('story/cutscenes').exists())
        for name in ('edit_levels.cmd','preview.cmd','pygame_full.py'):
            self.assertTrue((Path('tools')/name).exists());self.assertFalse(Path(name).exists())
        self.assertTrue(Path('editor/native.py').exists());self.assertFalse(Path('editor/index.html').exists())
        boss=__import__('compiler.generate',fromlist=['generated_source']).generated_source('levels.level8');self.assertIn('class SpiderBossEncounter',boss)
        self.assertNotIn('class SpiderBossEncounter',Path('mechanics.py').read_text())

    def test_svg_converter_emits_direct_drawing_code(self):
        result=convert('<svg viewBox="0 0 10 10"><rect x="1" y="2" width="6" height="3" fill="#223344"/><line x1="0" y1="0" x2="10" y2="10" stroke="red"/></svg>','draw_test')
        self.assertIn('art.rectangle(',result['code']);self.assertIn('art.line(',result['code'])
        self.assertNotIn('shapes',result['code'])
        namespace={};exec(result['code'],namespace)
        namespace['draw_test'](Canvas(20,20,0,0,(0,0,0)),0,0,10,10)
        self.assertNotIn('class SVGEntity',__import__('compiler.generate',fromlist=['generated_source']).generated_source('entities'))
        self.assertFalse(any(Path('assets').rglob('*.svg')))
        self.assertFalse((Path('assets')/'rat'/'rat_sprites.json').exists())

    def test_launcher_uses_native_editor(self):
        from editor.__main__ import main
        with patch('editor.native.main') as launch:main([])
        launch.assert_called_once_with([])
