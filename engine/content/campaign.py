"""Story-independent campaigns using TimeCat's existing physics and graph engine."""
from types import SimpleNamespace
import importlib
from engine.mechanics import PuzzleWorld


def update_game(game,dt):game.dungeon.update(game,dt)

def update_camera(game,camera,dt):
    from engine.helpers import follow_camera
    follow_camera(game,camera,dt)


class CampaignSession:
    custom_campaign=True
    story_locked=False
    acquiring=False
    popup=False
    dialogue=None
    finale=None
    flashlight=False
    flashlight_swallow=pickup_time=0
    completed=False
    switch_blocked=False
    button_eaten=time_unlocked=gap_seen=rat_spoken=True

    def __init__(self,game,document):
        from engine.content.levels import level_files
        from engine.content.files import ROOT,read
        from editor.level_data import load_level
        self.game=game;self.layout=document['levels'];self.active_data=self.layout[0]
        self.timeline='moss';self.level_entries={};self.room_time=0
        self.chase=SimpleNamespace(frozen=False,timeline_changed=lambda:None,camera=lambda camera,dt:False)
        self.boss=SimpleNamespace(active=False)
        self.button=SimpleNamespace(eaten=True);self.rat=SimpleNamespace(sleeping=False)
        self.handlers={read(path)['level']['id']:importlib.import_module('levels.'+path.stem) for path in level_files(ROOT/'content/levels')}
        self.puzzles=PuzzleWorld(self,game)
        game.dungeon=self
        for data in self.layout:load_level(self.puzzles,document,data['id'])
        game.world_left=min(data['left'] for data in self.layout);game.world_right=max(data['right'] for data in self.layout)
        self.puzzles.respawn(game,tuple(self.active_data['checkpoint']));self.puzzles.refresh()

    def locate(self,game):
        from engine.helpers import section_bounds
        candidates=[]
        for data in self.layout:
            left,bottom,right,top=section_bounds(data)
            if left<=game.player.x<right and bottom-6<=game.player.y<=top+6:candidates.append(data)
        if candidates:self.active_data=min(candidates,key=lambda data:abs(game.player.y-data['floor']))
        self.level_entries.setdefault(self.active_data['id'],self.timeline)

    def can_time_travel(self):return not getattr(self,'node_time_locked',False)
    def switch_timeline(self,game):
        from engine.content.graph import emit_event
        result=self.puzzles.switch()
        if result:emit_event(self,game,'time_travel',payload={'timeline':self.timeline})
        return result

    def update(self,game,dt):
        from engine.content.graph import emit_event
        self.locate(game)
        if getattr(self,'_graph_level',None)!=self.active_data['id']:
            self._graph_level=self.active_data['id'];emit_event(self,game,'initialize')
        emit_event(self,game,'update',dt)
        if self.dialogue:
            self.dialogue.update(game,dt)
            if self.dialogue.finished:self.dialogue=None;self.popup=False
        if game.key_pressed('f') or game.key_pressed('q'):self.switch_timeline(game)
        if game.key_pressed('r') or game.player.y<self.active_data['floor']-50:self.puzzles.respawn(game,tuple(self.active_data['checkpoint']))
        self.puzzles.update(dt)

    def draw_background(self,game,canvas):
        callback=getattr(self.handlers.get(self.active_data['id']),'timecat_graph_draw',None)
        if callback:callback(self,game,0,canvas=canvas)
    def draw_overlay(self,game,canvas):pass
    def hint(self):return self.puzzles.hint()
    def popup_text(self):return self.dialogue.paragraphs() if self.dialogue else []


def project_document():
    from engine.content.files import ROOT,read
    path=ROOT/'content/project.timecat'
    if not path.exists() or read(path).get('official',False):return None
    from editor.level_data import read_document
    return read_document(ROOT/'content/levels')


def initialize_game(game,document):
    game.dungeon=CampaignSession(game,document);game.enter_stage('dungeon')
    game.player.sleep_amount=0
    game.camera.x=game.player.x-30;game.camera.y=game.player.y-10
