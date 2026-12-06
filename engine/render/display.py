"""Shared window creation with optional SDL GPU presentation and CPU fallback.

SCALED keeps the ordinary drawing Surface used by the game and editor. SDL
uploads and presents it through an accelerated renderer; authored art still
uses the same low-resolution grid and nearest-neighbour scaling.
"""
import os

_status={'enabled':False,'active':False,'driver':'software','reason':''}


def status():
    return dict(_status)


def set_mode(pygame,size,flags=None,*,gpu=None):
    if flags is None:flags=pygame.RESIZABLE
    if gpu is None:
        from engine.ui.title_screen import read_profile
        gpu=read_profile().get('settings',{}).get('gpu',True)
    enabled=gpu is True
    _status.update(enabled=enabled,active=False,driver='software',reason='')
    # Headless/test backends cannot create accelerated renderers.
    driver=pygame.display.get_driver() if pygame.display.get_init() else os.environ.get('SDL_VIDEODRIVER','')
    if enabled and driver not in ('dummy','offscreen'):
        os.environ.setdefault('SDL_RENDER_SCALE_QUALITY','0')
        try:
            screen=pygame.display.set_mode(size,flags|pygame.SCALED,vsync=0)
            information=getattr(pygame.display,'_get_renderer_info',lambda:None)()
            if information and information[1]&2:
                _status.update(active=True,driver=information[0])
                return screen
            _status['reason']='No accelerated SDL renderer available'
        except (pygame.error,RuntimeError) as error:
            _status['reason']=str(error)
    return pygame.display.set_mode(size,flags&~pygame.SCALED)
