"""Menu, timeline artwork, class replacement, and non-latching circuits."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from title_screen import TitleMenu,configure_game,autosave_checkpoint,read_profile
from entities import Entity,Calendar
from editor.object_art import compile_art
from editor.python_artwork import replace_class_artwork
from editor.level_data import read_document
from game import Game
from render import Canvas,draw_entity
from tools.tests.test_story import Keyboard


class RequestedUpdateTests(unittest.TestCase):
    def test_softlock_distinguishes_lost_timebox_from_resettable_present_box(self):
        from mechanics import SoftlockWatch
        for timebox,expected in ((False,False),(True,True)):
            game=Game(Keyboard());game.enter_dungeon();game.dungeon.preview_level(game,"restoration")
            data=game.dungeon.active_data;world=game.dungeon.puzzles
            box=world.box(data["left"]+15,data["floor"],timebox=timebox)
            box.level_id=data["id"];box.y=-1000
            watch=SoftlockWatch()
            for _ in range(18):watch.update(game,.25)
            self.assertEqual(game.recovery is not None,expected)
            if expected:
                self.assertIn("box",game.recovery.detail)
                _,hint=game.render_frame(Canvas(100,42,game.player.x-10,game.player.y-10,(0,0,0)))
                self.assertIn("SOFTLOCK",hint)
                self.assertIn("resetting checkpoint",hint)

    def test_mouse_moves_carried_box_without_aiming_cat(self):
        keyboard=Keyboard();game=Game(keyboard);game.enter_dungeon();game.dungeon.preview_level(game,"timebox")
        world=game.dungeon.puzzles;data=game.dungeon.active_data
        box=world.box(data["left"]+12,data["floor"]+8)
        player=game.player;player.x,player.y=box.x-4,box.y-2
        world.carried=box;box.carried=True;player.facing_direction=-1;player.tilt=0
        keyboard.mouse_world=(player.x+3,player.y+7)
        before=(box.x,box.y)
        world.sync_boxes(.1)
        self.assertNotEqual((box.x,box.y),before)
        player.update(game,.01)
        self.assertEqual(player.facing_direction,-1)
        self.assertLess(abs(player.tilt),.05)

    def test_pygame_title_accepts_keyboard_and_mouse(self):
        import os,threading,time
        import pygame
        from title_screen import pygame_title
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{"SDL_VIDEODRIVER":"dummy","ASCIICAT_PROFILE":str(Path(directory)/"profile.json")}):
            pygame.display.init();pygame.font.init()
            try:
                for mouse in (False,True):
                    screen=pygame.display.set_mode((800,600))
                    pygame.event.clear()
                    def choose():
                        time.sleep(.12)
                        event=pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=(300,240)) if mouse else pygame.event.Event(pygame.KEYDOWN,key=pygame.K_RETURN)
                        pygame.event.post(event)
                    worker=threading.Thread(target=choose);worker.start()
                    result=pygame_title(pygame,screen);worker.join()
                    self.assertEqual(result["slot"],"1")
            finally:pygame.quit()

    def test_title_keyboard_navigation_settings_and_inactive_editor(self):
        menu=TitleMenu({"settings":{},"saves":{}})
        menu.key("down");menu.key("down");menu.key("enter")
        self.assertEqual(menu.page,"settings")
        menu.key("left");self.assertEqual(menu.settings["fps"],30)
        menu.key("escape");menu.key("down");menu.key("down");menu.key("down");menu.key("enter")
        self.assertFalse(menu.done);self.assertEqual(menu.page,"title")
        menu.key("up");menu.key("up");menu.key("up");menu.key("enter")
        self.assertTrue(menu.done);self.assertEqual(menu.result["slot"],"1")

    def test_saves_load_the_selected_chamber_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory,patch.dict("os.environ",{"ASCIICAT_PROFILE":str(Path(directory)/"profile.json")}):
            game=Game(Keyboard());game.enter_dungeon();game.dungeon.preview_level(game,"timebox")
            choice={"slot":"2","saved":None,"settings":{}}
            configure_game(game,choice);autosave_checkpoint(game)
            saved=read_profile()["saves"]["2"]
            restored=Game(Keyboard());configure_game(restored,{**choice,"saved":saved})
            self.assertEqual(restored.dungeon.active_data["id"],"timebox")
            self.assertEqual((restored.player.x,restored.player.y),tuple(restored.dungeon.active_data["checkpoint"]))

    def test_entry_door_has_no_persistent_latch(self):
        document=read_document();section=next(x for x in document["levels"] if x["id"]=="timebox")
        door=next(x for x in section["objects"] if x["id"]=="object_061")
        self.assertFalse(door.get("latch"));self.assertFalse(door.get("latch_inputs"))
        game=Game(Keyboard());game.enter_dungeon();world=game.dungeon.puzzles
        item=next(x for x in world.doors if x.editor_id=="object_061")
        with patch.object(world,"signal",return_value=True):item.evaluate(game);self.assertTrue(item.powered)
        with patch.object(world,"signal",return_value=False):item.evaluate(game);self.assertFalse(item.powered)

    def test_class_replacement_preserves_constructor_and_other_timeline(self):
        source="""class Example(Entity):
    def __init__(self,world,x,y):
        super().__init__(x,y,8,10)
        self.world=world
    def draw(self,game,canvas):
        canvas.rectangle(self.x,self.y,self.width,self.height,(1,2,3))
"""
        result=compile_art({"aspect":.8,"timeline":"lab","replace_class":"Example","shapes":[{"kind":"polygon","points":[[0,0],[1,0],[1,1],[0,1]],"color":[100,200,50]}]})
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"entities.py";path.write_text(source,encoding="utf-8")
            replace_class_artwork({result["name"]:result},path)
            namespace={"Entity":Entity};exec(path.read_text(encoding="utf-8"),namespace)
            world=SimpleNamespace(timeline="lab");item=namespace["Example"](world,0,0)
            for timeline,color in (("lab",(100,200,50)),("moss",(1,2,3))):
                world.timeline=timeline;canvas=Canvas(12,14,0,0,(0,0,0));item.draw(None,canvas)
                self.assertEqual(canvas.pixels[3][3],color)
            self.assertTrue(list((path.parent/".backups").glob("*.py")))

    def test_temporal_instance_art_switches_without_changing_class(self):
        import entities
        world=SimpleNamespace(timeline="lab");item=Calendar(world,0,0)
        class Drawing:
            _editor_art=True
            def draw(self,game,canvas):canvas.rectangle(0,0,8,10,(250,20,80))
        item.artwork_past="test_drawing"
        with patch.object(entities,"test_drawing",Drawing,create=True):
            canvas=Canvas(10,12,0,0,(0,0,0));draw_entity(None,item,canvas)
            self.assertEqual(canvas.pixels[3][3],(250,20,80))
            world.timeline="moss";other=Canvas(10,12,0,0,(0,0,0));draw_entity(None,item,other)
            self.assertNotEqual(other.pixels[3][3],(250,20,80))
        self.assertIs(type(item),Calendar)

if __name__=="__main__":unittest.main()
