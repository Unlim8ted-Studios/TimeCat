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


def scene_sound_wav(name):
    rate = 22050
    duration = {"rat_chuckle": .9, "rat_laughter": 1.1, "rat_screech": 1.3,
                "box_smash": .45, "rat_gag": .7, "rat_land": .2,
                "electronics": .2, "dial_click": .12}.get(name, .2)
    samples = array.array("h")
    rng = random.Random(name)
    phase = 0
    for index in range(int(rate * duration)):
        t = index / rate
        envelope = min(1, t * 60) * min(1, (duration - t) * 20)
        if name in ("box_smash", "rat_land"):
            value = rng.uniform(-1, 1) * math.exp(-t * 12)
        else:
            frequency = {"rat_chuckle": 340, "rat_laughter": 740,
                         "rat_screech": 2200, "rat_gag": 180,
                         "electronics": 1200, "dial_click": 400}.get(name, 500)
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
    def __init__(self, game):
        self.game = game
        self.channel = None
        self.cache = {}

    def play(self, name):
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
            if name not in self.cache:
                self.cache[name] = pygame.mixer.Sound(file=io.BytesIO(scene_sound_wav(name)))
            volume = getattr(self.game, "preferences", {}).get("sound_volume", .6)
            self.cache[name].set_volume(max(0, min(1, volume)))
            self.channel = self.cache[name].play()
        except pygame.error:
            pass

    def stop(self):
        if self.channel is not None:
            self.channel.stop()
            self.channel = None
