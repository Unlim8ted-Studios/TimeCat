"""Gesture-unlocked Web Audio playback, without decoder threads or SDL music."""
import base64
from engine.web import host

_registered=set()


def play(game,name,loops=0,volume=1,pitch=1,music=False):
    try:
        from engine.content.assets import audio_path
        if name not in _registered:
            path=audio_path(name)
            if path.is_file():data=path.read_bytes()
            else:
                from engine.scene_audio import scene_sound_wav
                data=scene_sound_wav(name)
            host().audio.register(name,base64.b64encode(data).decode('ascii'))
            _registered.add(name)
        preferences=getattr(game,'preferences',{})
        volume*=preferences.get('music_volume',.5) if music else preferences.get('sound_volume',.6)
        host().audio.play(name,int(loops),max(0,min(1,volume)),max(.1,min(4,pitch)),music)
    except Exception as error:
        host().note('audio_unavailable',str(error)[:250])


def command(name,*arguments):
    try:getattr(host().audio,name)(*arguments)
    except Exception:pass
