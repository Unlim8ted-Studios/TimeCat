"""Small procedural scene sounds; Pygame is optional and imported by the runner.

Sound callbacks can replace playback. Headless and terminal runs still expose
the same named events without requiring an audio device.
"""

import array
import io
import math
import random
import sys
import struct
from contextlib import contextmanager
from contextvars import ContextVar
_EDITOR_SILENCE=ContextVar('timecat_editor_silence',default=False)


def scene_sound_wav(name):
    rate = 22050
    duration = {"rat_chuckle": .9, "rat_laughter": 1.1, "rat_screech": 1.3,
                "box_smash": .45, "rat_gag": .7, "rat_land": .2,
                "electronics": .2, "dial_click": .12, "chase_pulse": 1.1,
                "vent_break": .5, "explosion": 1.4, "alarm": 1.2,
                "distant_fighting": 2, "muffled_heartbeat": 1.6, "component_extract": .6}.get(name, .2)
    samples = array.array("h")
    rng = random.Random(name)
    phase = 0
    for index in range(int(rate * duration)):
        t = index / rate
        envelope = min(1, t * 60) * min(1, (duration - t) * 20)
        if name == "muffled_heartbeat":
            beat = t % .8
            envelope *= .55 * math.exp(-(beat / .055) ** 2) + .32 * math.exp(-((beat - .17) / .05) ** 2)
            value = math.sin(math.tau * 58 * t) * .65
        elif name == "component_extract":
            value = (rng.uniform(-.45, .45) + math.sin(t * 420) * .3) * math.exp(-t * 6)
        elif name == "distant_fighting":
            value = (rng.uniform(-.12, .12) + .13 * math.sin(t * 83)) * (.3 + .7 * max(0, math.sin(t * 11)))
        elif name == "alarm":
            value = math.sin(math.tau * (440 + 120 * math.sin(t * 5)) * t) * .3
        elif name in ("box_smash", "rat_land", "vent_break", "explosion"):
            value = rng.uniform(-1, 1) * math.exp(-t * 12)
            if name == "explosion":
                value += .4 * math.sin(t * 69) * math.exp(-t * 3)
        else:
            frequency = {"rat_chuckle": 340, "rat_laughter": 740,
                         "rat_screech": 2200, "rat_gag": 180,
                         "electronics": 1200, "dial_click": 400, "chase_pulse": 110}.get(name, 500)
            frequency *= 1 + .25 * math.sin(t * 29) + .1 * math.sin(t * 83)
            phase += math.tau * frequency / rate
            pulse = max(0, math.sin(t * (28 if name == "rat_laughter" else 18)))
            value = (math.sin(phase) + .3 * math.sin(phase * 2.03)) * pulse * .55
            if name in ("rat_gag", "rat_screech"):
                value += rng.uniform(-.2, .2)
        samples.append(int(max(-1, min(1, value * envelope)) * 12000))
    if sys.byteorder != "little":
        samples.byteswap()
    raw=samples.tobytes()
    # PCM WAV header, also available in the browser's reduced standard library.
    return (b'RIFF'+struct.pack('<I',36+len(raw))+b'WAVEfmt '+struct.pack('<IHHIIHH',16,1,1,rate,rate*2,2,16)+b'data'+struct.pack('<I',len(raw))+raw)



class SceneAudio:
    _music_channel = None
    _prewarmed = {}
    _warming = set()

    @classmethod
    def prewarm(cls,pygame):
        """Decode large environmental clips while the title screen is open."""
        from engine.web import enabled
        if enabled():return
        if pygame.display.get_driver() in ('dummy','offscreen'):return
        try:
            if not pygame.mixer.get_init():pygame.mixer.init()
        except pygame.error:return
        from engine.content.files import ROOT
        root=str(ROOT)
        if root in cls._warming:return
        cls._warming.add(root)
        from engine.content.assets import audio_path
        paths=[(name,audio_path(name)) for name in ('raining.mp3','storm-thunder.mp3','thunder.mp3','earth-crumble.wav','rocks-falling.mp3')]
        def load():
            for name,path in paths:
                try:
                    if path.is_file() and pygame.mixer.get_init():cls._prewarmed[(root,name)]=pygame.mixer.Sound(str(path))
                except (pygame.error,OSError):pass
        import threading
        threading.Thread(target=load,name='timecat-audio-prewarm',daemon=True).start()

    @staticmethod
    @contextmanager
    def silenced():
        token=_EDITOR_SILENCE.set(True)
        try:yield
        finally:_EDITOR_SILENCE.reset(token)

    def __init__(self, game):
        self.game = game
        self.channel = None
        self.channels = []
        self.cache = {}
        self.playing = {}
        self.pending = set()
        self.generation = 0
        self.environment_muffled = False
        import weakref
        if game is not None:
            if not hasattr(game,'_audio_instances'):game._audio_instances=weakref.WeakSet()
            game._audio_instances.add(self)

    def muffle_environment(self):
        """Replace outside weather with a quiet low-pass version underground."""
        self.environment_muffled=True
        from engine.web import enabled
        if enabled():
            from engine.web.audio import command
            command('muffle');return
        pygame=sys.modules.get('pygame')
        if pygame is None or not pygame.mixer.get_init():return
        generation=self.generation
        for name,(channel,sound,loops,volume) in list(self.playing.items()):
            if name not in ('raining.mp3','storm-thunder.mp3','thunder.mp3'):continue
            channel.set_volume(.18)
            def filter_sound(channel=channel,sound=sound,loops=loops,volume=volume):
                try:
                    import numpy as np
                    rate,fmt,channels=pygame.mixer.get_init()
                    if fmt!=-16:return
                    samples=np.frombuffer(sound.get_raw(),dtype=np.int16).reshape(-1,channels)
                    window=max(1,int(rate/700))
                    sums=np.vstack((np.zeros((1,channels)),np.cumsum(samples,axis=0,dtype=np.float64)))
                    filtered=(sums[window:]-sums[:-window])/window
                    muffled=pygame.mixer.Sound(buffer=np.ascontiguousarray(filtered,dtype=np.int16).tobytes())
                    if generation==self.generation and channel.get_busy():
                        channel.play(muffled,loops=loops,fade_ms=250);channel.set_volume(volume*.3)
                except (ImportError,ValueError,pygame.error):pass
            import threading
            threading.Thread(target=filter_sound,name='timecat-weather-muffle',daemon=True).start()

    def fade_environment(self,milliseconds=3000):
        from engine.web import enabled
        if enabled():
            from engine.web.audio import command
            command('fade_environment',milliseconds);return
        self.generation+=1
        for name,(channel,*_) in self.playing.items():
            if name in ('raining.mp3','storm-thunder.mp3','thunder.mp3','earth-crumble.wav','rocks-falling.mp3'):
                channel.fadeout(milliseconds)

    def play(self, name, loops=0, volume=1, pitch=1):
        if name in ('opening_theme','ending_theme','chase_pulse'):return
        if _EDITOR_SILENCE.get() or getattr(self.game,'_editor_muted',False):return
        from engine.web import enabled
        if enabled():
            from engine.web.audio import play
            play(self.game,name,loops,volume,pitch);return
        callback = getattr(self.game, "on_sound", None)
        if callback is not None:
            callback(name)
            return
        pygame = sys.modules.get("pygame")
        if pygame is None or not pygame.display.get_init():
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pitch=round(max(.1,min(4,pitch)),3)
            key=name if pitch==1 else (name,pitch)
            if pitch==1 and key not in self.cache:
                from engine.content.files import ROOT
                warmed=self._prewarmed.get((str(ROOT),name))
                if warmed is not None:self.cache[key]=warmed
            if key not in self.cache:
                # A direct level start can beat title-screen prewarming. Never
                # decode a long environmental recording on the simulation thread.
                if pitch == 1 and name in ('raining.mp3','storm-thunder.mp3','thunder.mp3','earth-crumble.wav','rocks-falling.mp3'):
                    if key in self.pending:return
                    self.pending.add(key)
                    generation=self.generation
                    def load_environment():
                        try:
                            from compiler.audio import official_audio
                            from engine.content.assets import audio_path
                            data=official_audio(name)
                            sound=pygame.mixer.Sound(file=io.BytesIO(data)) if data is not None else pygame.mixer.Sound(str(audio_path(name)))
                            self.cache[key]=sound
                            if generation==self.generation:
                                self.play(name,loops,volume,pitch)
                                if self.environment_muffled:self.muffle_environment()
                        except (pygame.error,OSError):pass
                        finally:self.pending.discard(key)
                    import threading
                    threading.Thread(target=load_environment,name='timecat-environment-audio',daemon=True).start()
                    return
                from compiler.audio import official_audio
                data=official_audio(name)
                from engine.content.assets import audio_path
                path=audio_path(name)
                if data is None: data=path.read_bytes() if path.is_file() else scene_sound_wav(name)
                sound=pygame.mixer.Sound(file=io.BytesIO(data))
                if pitch!=1:
                    rate,fmt,channels=pygame.mixer.get_init()
                    frame_size=abs(fmt)//8*channels
                    raw=sound.get_raw();count=len(raw)//frame_size
                    raw=b''.join(raw[int(i*pitch)*frame_size:(int(i*pitch)+1)*frame_size] for i in range(int(count/pitch)))
                    sound=pygame.mixer.Sound(buffer=raw)
                self.cache[key]=sound
            volume *= getattr(self.game, "preferences", {}).get("sound_volume", .6)
            self.cache[key].set_volume(max(0, min(1, volume)))
            self.channels = [channel for channel in self.channels if channel.get_busy()]
            self.channel = self.cache[key].play(loops=loops)
            if self.channel is not None:
                self.channels.append(self.channel)
                self.playing[name]=(self.channel,self.cache[key],loops,volume)
                if name in ('storm-thunder.mp3','thunder.mp3','thunder-1.mp3') and getattr(self.game,'dungeon',None) is None:
                    self.game.flash_time=max(getattr(self.game,'flash_time',0),.45)
        except pygame.error:
            pass

    def stop(self):
        from engine.web import enabled
        if enabled():
            from engine.web.audio import command
            command('stop');return
        self.generation += 1
        for channel in self.channels:
            channel.stop()
        self.channels = []
        self.channel = None

    def music(self, filename, volume=.5, loops=-1):
        if _EDITOR_SILENCE.get() or getattr(self.game,'_editor_muted',False):return
        from engine.web import enabled
        if enabled():
            from engine.web.audio import play
            play(self.game,filename,loops,volume,music=True);return
        callback = getattr(self.game, "on_sound", None)
        if callback:
            callback("music:" + filename)
            return
        pygame = sys.modules.get("pygame")
        if pygame is None or not pygame.display.get_init():
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            SceneAudio.stop_music()
            from compiler.audio import official_audio
            data=official_audio(filename)
            from engine.content.assets import audio_path
            path = audio_path(filename)
            if data is not None or path.is_file():
                if data is not None:
                    self._music_bytes=io.BytesIO(data)
                    pygame.mixer.music.load(self._music_bytes,"ogg")
                else:pygame.mixer.music.load(str(path))
                pygame.mixer.music.set_volume(volume*getattr(self.game,'preferences',{}).get('music_volume',1.))
                pygame.mixer.music.play(loops, fade_ms=900)
        except pygame.error:
            pass

    @staticmethod
    def stop_music():
        from engine.web import enabled
        if enabled():
            from engine.web.audio import command
            command('stop_music');return
        pygame = sys.modules.get("pygame")
        if pygame is not None and pygame.mixer.get_init():
            if SceneAudio._music_channel is not None:
                SceneAudio._music_channel.stop()
            pygame.mixer.music.stop()
        SceneAudio._music_channel = None

    @staticmethod
    def freeze_world():
        from engine.web import enabled
        if enabled():
            from engine.web.audio import command
            command('pause',True);return
        pygame = sys.modules.get("pygame")
        if pygame is not None and pygame.mixer.get_init():
            pygame.mixer.pause()
            pygame.mixer.music.pause()

    @staticmethod
    def release_world():
        from engine.web import enabled
        if enabled():
            from engine.web.audio import command
            command('release');return
        pygame = sys.modules.get("pygame")
        if pygame is not None and pygame.mixer.get_init():
            pygame.mixer.stop()
            pygame.mixer.unpause()
            pygame.mixer.music.stop()
        SceneAudio._music_channel = None
