"""Small procedural scene sounds; Pygame is optional and imported by the runner.

Sound callbacks can replace playback. Headless and terminal runs still expose
the same named events without requiring an audio device.
"""

import array
import io
import math
import random
import sys
import wave
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
_EDITOR_SILENCE=ContextVar('timecat_editor_silence',default=False)


def scene_sound_wav(name):
    rate = 22050
    duration = {"rat_chuckle": .9, "rat_laughter": 1.1, "rat_screech": 1.3,
                "box_smash": .45, "rat_gag": .7, "rat_land": .2,
                "electronics": .2, "dial_click": .12, "chase_pulse": 1.1,
                "vent_break": .5, "explosion": 1.4, "alarm": 1.2,
                "distant_fighting": 2, "ending_theme": 12, "opening_theme": 6, "muffled_heartbeat": 1.6, "component_extract": .6}.get(name, .2)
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
        elif name in ("ending_theme", "opening_theme"):
            notes = (220, 261.63, 293.66, 329.63, 293.66, 261.63, 196, 220)
            beat = 1.5 if name == "ending_theme" else .75
            note = notes[int(t / beat) % len(notes)]
            value = (.32 * math.sin(math.tau * note * t) + .1 * math.sin(math.tau * note * 1.5 * t)) * math.exp(-(t % beat) * 1.2)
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
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(rate)
        stream.writeframes(samples.tobytes())
    return output.getvalue()


class SceneAudio:
    _music_channel = None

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

    def play(self, name, loops=0, volume=1, pitch=1):
        if _EDITOR_SILENCE.get() or getattr(self.game,'_editor_muted',False):return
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
            if key not in self.cache:
                from compiler.audio import official_audio
                from content.files import ROOT,ENGINE_ROOT
                data=official_audio(name)
                path=ROOT/"audio"/name
                if not path.is_file():path=ENGINE_ROOT/"audio"/name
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
        except pygame.error:
            pass

    def stop(self):
        for channel in self.channels:
            channel.stop()
        self.channels = []
        self.channel = None

    def music(self, filename, volume=.5):
        if _EDITOR_SILENCE.get() or getattr(self.game,'_editor_muted',False):return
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
            path = Path(__file__).resolve().parent / "audio" / filename
            if data is not None or path.is_file():
                if data is not None:
                    self._music_bytes=io.BytesIO(data)
                    pygame.mixer.music.load(self._music_bytes,"ogg")
                else:pygame.mixer.music.load(str(path))
                pygame.mixer.music.set_volume(volume)
                pygame.mixer.music.play(-1, fade_ms=900)
            else:
                fallback = ("ending_theme" if "sad" in filename else "opening_theme") if "BeachDance" in filename else "chase_pulse"
                self.play(fallback, loops=-1)
                SceneAudio._music_channel = self.channel
        except pygame.error:
            pass

    @staticmethod
    def stop_music():
        pygame = sys.modules.get("pygame")
        if pygame is not None and pygame.mixer.get_init():
            if SceneAudio._music_channel is not None:
                SceneAudio._music_channel.stop()
            pygame.mixer.music.stop()
        SceneAudio._music_channel = None

    @staticmethod
    def freeze_world():
        pygame = sys.modules.get("pygame")
        if pygame is not None and pygame.mixer.get_init():
            pygame.mixer.pause()
            pygame.mixer.music.pause()

    @staticmethod
    def release_world():
        pygame = sys.modules.get("pygame")
        if pygame is not None and pygame.mixer.get_init():
            pygame.mixer.stop()
            pygame.mixer.unpause()
            pygame.mixer.music.stop()
        SceneAudio._music_channel = None
