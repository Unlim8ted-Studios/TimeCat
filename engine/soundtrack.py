"""Coordinate streamed scene music and weather continuity across room transitions."""
from engine.scene_audio import SceneAudio

class Soundtrack:
    def __init__(self,game):
        self.game=game;self.audio=SceneAudio(game);self.cue=None;self.lab_room=None;self.entered_lab=False;self.mechanisms={};self.rat_rooms=set()

    def update(self):
        game=self.game
        if getattr(game,'_editor_muted',False) or getattr(game.dungeon,'custom_campaign',False):return
        scene=game.dungeon
        self.effects(scene)
        cue='happy'
        if scene is None:
            cue='fall' if game.stage=='collapse' else 'rain' if game.storm or game.storm_intensity>.01 else 'happy'
        else:
            cue='lab'
            room=scene.active_data['id']
            if not self.entered_lab:
                self.entered_lab=True;self.lab_room=room
                for audio in list(getattr(game,'_audio_instances',())):audio.muffle_environment()
            elif room!=self.lab_room:
                for audio in list(getattr(game,'_audio_instances',())):audio.fade_environment()
                self.lab_room=room
            boss=getattr(scene,'boss',None);betrayal=getattr(scene,'betrayal',None)
            if boss is not None and boss.active:
                cue='boss_intro' if boss.state=='intro' or (getattr(boss,'cinematic_pursuit',False) and boss.state in ('waiting','breach') and boss.time<3) else 'boss'
                if getattr(boss,'cinematic_pursuit',False):
                    if boss.state in ('escape','rat_arrival'):cue='victory'
                    elif boss.state=='aftermath':cue='lab'
            if betrayal is not None and betrayal.state=='combat':cue='boss'
            if betrayal is not None and getattr(betrayal,'active',False):
                state=betrayal.state
                if state in ('enter','climb') or (state=='dialogue' and not betrayal.recording_found):
                    cue='victory'
                if state in ('chuckle','laughter','descend','grab_box','lift_box','smash','retrieve','adjust','swallow','silence','lunge'):
                    cue='betrayal_quiet'
                if state=='finished':cue='rats'
            if getattr(getattr(scene,'chase',None),'active',False):cue='rats'
        if cue==self.cue:return
        self.cue=cue
        if cue=='betrayal_quiet':
            self.audio.stop_music()
            callback=getattr(game,'on_sound',None)
            if callback:callback('music:stop')
            self.track=None
            return
        tracks={'happy':'BeachDance-happy.wav','rain':'BeachDance-mysterious.wav',
                'fall':'lab-ambience-mysterious.wav','lab':'lab-ambience-mysterious.wav',
                'boss_intro':'LabBossIntro.wav','boss':'LabBossLoop.wav','victory':'LabBossOutro.wav','rats':'rats.wav'}
        # Keep the laboratory bed running across the fall/arrival boundary.
        if cue!='lab' or not self.entered_lab or getattr(self,'track',None)!=tracks[cue]:
            self.audio.music(tracks[cue],.65 if cue in ('boss','rats') else .45,**({'loops':0} if cue=='victory' else {}))
        self.track=tracks[cue]
        if cue=='fall':
            self.audio.play('storm-thunder.mp3',volume=1)
            self.audio.play('rocks-falling.mp3',volume=.9)
            self.audio.play('earth-crumble.wav',volume=.75)

    def effects(self,scene):
        if scene is None:return
        world=getattr(scene,'puzzles',None)
        if world is not None:
            for entity in [*getattr(world,'plates',{}).values(),*getattr(world,'doors',[])]:
                plate=hasattr(entity,'pressed')
                value=bool(entity.pressed if plate else getattr(entity,'powered',False))
                key=(id(entity),getattr(scene,'timeline','moss'))
                old=self.mechanisms.get(key,value)
                if value!=old:
                    if plate and value:self.audio.play('button-press.mp3',volume=.65)
                    elif not plate and not value:self.audio.play('guillotine-door-closing.mp3',volume=.65)
                self.mechanisms[key]=value
        dialogue=getattr(scene,'dialogue',None)
        if dialogue and dialogue.lines and dialogue.lines[dialogue.index][0].casefold()=='rat':
            room=scene.active_data['id']
            if room not in self.rat_rooms:
                self.rat_rooms.add(room)
                if len(self.rat_rooms)==2:self.audio.play('lights-turning-on-heavy.mp3',volume=.85)
