"""Shared locations for source assets and packaged application artwork."""
from engine.content.files import ENGINE_ROOT


def audio_path(name):
    from engine.content.files import ROOT
    from pathlib import Path
    if Path(name).name != name:
        raise ValueError('Audio names must be filenames')
    for root in dict.fromkeys((ROOT,ENGINE_ROOT)):
        directory=root/'content/audio'
        direct=directory/name
        if direct.is_file():return direct
        if directory.is_dir():
            matches=sorted(directory.rglob(name))
            if matches:return matches[0]
    return ROOT/'content/audio'/name


def set_window_icon(pygame):
    path=ENGINE_ROOT/'content/branding/icons/timecat.png'
    if path.is_file():
        pygame.display.set_icon(pygame.image.load(str(path)))
