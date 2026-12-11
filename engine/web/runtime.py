"""Cooperative browser game/editor loop sharing the desktop simulation."""
import asyncio
import base64
import json
from pathlib import Path
import time
import traceback

from engine.web import host


async def run():
    import os
    import pygame
    from engine.content.files import ROOT
    config=json.loads((ROOT/'web-build.json').read_text())
    baseline=json.loads((ROOT/'web-baseline.json').read_text())
    if config['dev']:
        saved=str(host().saved_edits())
        if saved:
            from engine.web.edits import import_changes
            try:import_changes(ROOT,base64.b64decode(saved))
            except Exception as error:host().note('edits_restore_error',str(error))
    from engine.render.render_pygame import PygameInput,PygameRenderer,create_game
    from engine.web.telemetry import PlaytestRecorder
    from engine.web import audio
    from engine.ui.pause_menu import PauseMenu
    from engine.content.levels import level_files
    from engine.content.files import read
    pygame.display.init();pygame.font.init()
    window=__import__('platform').window
    size=(max(640,int(window.innerWidth)),max(360,int(window.innerHeight)-74))
    screen=pygame.display.set_mode(size,pygame.RESIZABLE)
    keyboard=PygameInput(pygame);renderer=PygameRenderer(pygame,screen)
    game=create_game(keyboard,100,42,config['scene'])
    game.preferences={'fps':60,'gpu':False,'sound_volume':.6,'music_volume':.5}
    recorder=PlaytestRecorder(lambda data:host().push_event(json.dumps(data)),config['buildId']) if config['mode']=='playtest' else None
    editor=None;pause=None;cached=None;accumulator=0;previous=time.monotonic();last_persist=previous;persisted_stamp=None

    def edits(download=False):
        nonlocal persisted_stamp
        if not config['dev']:return
        stamp=tuple((str(p.path),p.edit_version,p.dirty) for p in editor.projects.values()) if editor else ()
        if not download and stamp==persisted_stamp:return
        if editor and editor.ui:editor.ui.flush_fields(strict=True)
        from engine.web.edits import export_changes
        projects=list(editor.projects.values()) if editor else []
        raw,count=export_changes(ROOT,baseline,projects)
        encoded=base64.b64encode(raw).decode('ascii');host().persist_edits(encoded);persisted_stamp=stamp
        if download:host().download('TimeCat-changes.zip',encoded,'application/zip');host().status('Exported '+str(count)+' changed files')

    host().ready()
    try:
        while True:
            now=time.monotonic();raw_elapsed=now-previous;elapsed=min(.15,raw_elapsed);previous=now
            events=pygame.event.get();command=str(host().next_command())
            wanted=(max(640,int(window.innerWidth)),max(360,int(window.innerHeight)-74))
            if wanted!=size:
                size=wanted;screen=pygame.display.set_mode(size,pygame.RESIZABLE);renderer.screen=screen
                if editor:editor.screen=screen
            if command=='menu' and editor is not None and bool(host().editing):
                try:edits()
                except Exception as error:host().note('edits_save_error',str(error))
                host().editing=False
                soundtrack=getattr(game,'soundtrack',None)
                if soundtrack is not None:soundtrack.cue=None;soundtrack.track=None
            if command=='export':
                try:edits(True)
                except Exception as error:host().error('Could not export edits: '+str(error))
            if command=='editor' and config['dev']:
                if editor is None:
                    from engine.web.editor_support import install
                    install()
                    from editor.native import Editor
                    section=getattr(getattr(game,'dungeon',None),'active_data',{}).get('id','origin')
                    path=next((p for p in level_files(ROOT/'content/levels') if read(p)['level']['id']==section),ROOT/'content/levels/level1.timecat')
                    editor=Editor(pygame,path,screen=screen)
                editor.running=True;host().editing=True;host().status('Editor ready - export changes to keep your work');audio.command('release');keyboard.clear()
            if editor is not None and bool(host().editing):
                editor.tick(events,elapsed)
                if not editor.running:
                    edits();host().editing=False;host().show_menu();cached=None
                    soundtrack=getattr(game,'soundtrack',None)
                    if soundtrack is not None:soundtrack.cue=None;soundtrack.track=None
                if now-last_persist>8:
                    try:edits()
                    except Exception as error:host().note('edits_save_error',str(error))
                    last_persist=now
                await asyncio.sleep(0);continue
            if not bool(host().started):
                accumulator=0;keyboard.clear();await asyncio.sleep(0);continue
            if command=='pause' and pause is None:pause=PauseMenu(pygame,game);audio.command('pause',True)
            for event in events:
                if event.type==pygame.QUIT:host().show_menu()
                elif pause:
                    action=pause.process(event)
                    if action:
                        pause.close();pause=None;audio.command('pause',False);keyboard.clear();accumulator=0
                        if action in ('main_menu','quit'):host().show_menu()
                        elif action=='restart':
                            if game.dungeon:game.dungeon.reset_current_level(game)
                            else:game.reset()
                elif event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
                    pause=PauseMenu(pygame,game);audio.command('pause',True);keyboard.clear()
            keyboard.update([] if pause else events)
            if pause is None:
                accumulator+=elapsed;pressed=set(keyboard.pressed_keys)
                while accumulator>=1/60:
                    game.update(1/60,pressed);pressed.clear();accumulator-=1/60
                if recorder:recorder.sample(game,raw_elapsed,keyboard.pressed_keys)
                cached=renderer.frame(game)
            else:accumulator=0
            if cached is None:cached=renderer.frame(game)
            renderer.draw(game,*cached,paused=pause is not None,fps=round(1/max(.001,elapsed)),present=pause is None)
            if pause:pause.draw(screen);pygame.display.flip()
            if game.dungeon:host().checkpoint(game.dungeon.active_data.get('name',''))
            else:host().checkpoint('Forest')
            # Browser audio and input callbacks run when this task yields.
            await asyncio.sleep(0)
    except Exception:
        message=traceback.format_exc();host().error(message)
        while True:await asyncio.sleep(.1)
    finally:
        audio.command('release')
