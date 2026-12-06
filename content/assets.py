"""Shared locations for source assets and packaged application artwork."""
from content.files import ENGINE_ROOT


def audio_path(name):
    from content.files import ROOT
    from pathlib import Path
    if Path(name).name != name:
        raise ValueError('Audio names must be filenames')
    for root in dict.fromkeys((ROOT,ENGINE_ROOT)):
        for folder in ('audio','music','SFX'):
            path=root/'assets'/folder/name
            if path.is_file():return path
            # Music is organized into album/scene folders in authoring projects.
            directory=root/'assets'/folder
            if directory.is_dir():
                matches=sorted(directory.rglob(name))
                if matches:return matches[0]
    return ROOT/'assets/audio'/name


def set_window_icon(pygame):
    path=ENGINE_ROOT/'assets/icons/timecat.png'
    if path.is_file():
        pygame.display.set_icon(pygame.image.load(str(path)))
