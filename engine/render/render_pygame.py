"""Grid-based Pygame renderer. The terminal game does not import Pygame.

Run: python main.py --pygame --scene forest
~ opens debug tools and the level selector. Escape opens the pause menu.
"""

from engine.render.display import set_mode

import os

from engine.game import Game
from engine.timing import STEP


class PygameInput:
    """Use physical held-key state and queued key-down edges, without repeats."""

    def __init__(self, pygame):
        self.pygame = pygame
        self.held_keys = set()
        self.pressed_keys = set()
        self.shift_held = False
        self.mouse_world = None
        self.suppressed_keys=set()
        self.bindings = {
            "a": (pygame.K_a, pygame.K_LEFT),
            "d": (pygame.K_d, pygame.K_RIGHT),
            "w": (pygame.K_w, pygame.K_UP),
            "s": (pygame.K_s, pygame.K_DOWN),
            "space": (pygame.K_SPACE,),
            "f": (pygame.K_f,),
            "q": (pygame.K_q,),
            "j": (pygame.K_j,),
            "e": (pygame.K_e,),
            "l": (pygame.K_l,),
            "r": (pygame.K_r,),
            "x": (pygame.K_x,),
            "enter": (pygame.K_RETURN, pygame.K_KP_ENTER),
            "escape": (pygame.K_ESCAPE,),
        }

    def clear(self):
        self.held_keys.clear()
        self.pressed_keys.clear()
        self.shift_held = False

    def suppress(self,events=()):
        physical=self.pygame.key.get_pressed()
        self.suppressed_keys.update(name for name,keys in self.bindings.items() if any(physical[key] for key in keys))
        for event in events:
            if event.type==self.pygame.KEYDOWN:
                self.suppressed_keys.update(name for name,keys in self.bindings.items() if event.key in keys)
        self.clear()

    def update(self, events):
        pygame = self.pygame
        if not pygame.key.get_focused():
            self.clear()
            return
        physical = pygame.key.get_pressed()
        held = {
            name
            for name, keys in self.bindings.items()
            if any(physical[key] for key in keys)
        }
        self.suppressed_keys.intersection_update(held)
        held.difference_update(self.suppressed_keys)
        pressed = held - self.held_keys
        for event in events:
            if event.type == pygame.KEYDOWN and not getattr(event, "repeat", False):
                pressed.update(
                    name
                    for name, keys in self.bindings.items()
                    if event.key in keys and name not in self.held_keys
                )
        self.pressed_keys = pressed-self.suppressed_keys
        self.held_keys = held
        self.shift_held = bool(physical[pygame.K_LSHIFT] or physical[pygame.K_RSHIFT])

    def down(self, key):
        return key in self.held_keys

    def just_pressed(self, key):
        return key in self.pressed_keys


def create_game(keyboard, width, height, scene):
    game = Game(keyboard, width, height)
    game.start_scene(scene)
    if os.environ.get("ASCIICAT_EDITOR_LEVEL"):
        from editor.playtest import apply_editor_checkpoint
        apply_editor_checkpoint(game)
    return game


class PygameRenderer:
    HEADER_HEIGHT = 54
    FOOTER_HEIGHT = 40

    def __init__(self, pygame, screen):
        self.pygame = pygame
        self.screen = screen
        self.font = pygame.font.Font(None, 21)
        self.small_font = pygame.font.Font(None, 18)
        self.popup_font = pygame.font.Font(None, 23)
        self.pixel_bytes = b""
        self.art_surfaces = {}
        self.viewport = pygame.Rect(0, 0, 1, 1)

    def pixel_surface(self, canvas):
        self.world_view=(canvas.x,canvas.y,canvas.world_width,canvas.world_height)
        if hasattr(canvas,'surface'):return canvas.surface
        # Canvas has Y up; window images have Y down.
        from engine.render.pixel_buffer import rgb_bytes
        self.pixel_bytes = rgb_bytes(canvas)
        return self.pygame.image.frombuffer(
            self.pixel_bytes, (canvas.width, canvas.height), "RGB"
        )

    def frame(self,game,size=None):
        """Use native resolution when an authored visual explicitly requests it."""
        if size is None and hasattr(getattr(game,'camera',None),'viewport_height'):
            window_width,window_height=self.screen.get_size()
            game.camera.viewport_width=max(1,round(game.camera.viewport_height*window_width/max(1,window_height)))
        if not any(getattr(e,'native_visuals',False) and not e.dead and getattr(e,'enabled',True) for e in getattr(game,'entities',())):
            game._forest_gpu_visuals=False
            return game.render_frame(game.camera.create_canvas((0,0,0),world_grid=True,output_size=size or self.screen.get_size()))
        from engine.render.render_full import NativeCanvas,ArtworkCache
        try:import numpy,cv2
        except ImportError:return game.render_frame(game.camera.create_canvas((0,0,0),world_grid=True,output_size=size or self.screen.get_size()))
        if size is None:
            available=self.screen.get_size()
            aspect=game.camera.visible_width/game.camera.visible_height
            width=min(available[0],round(available[1]*aspect));size=(width,max(1,round(width/aspect)))
        size=tuple(map(int,size))
        if getattr(self,'_native_size',None)!=size:
            self._native_surface=self.pygame.Surface(size);self._native_size=size
        if not hasattr(self,'_native_artwork'):self._native_artwork=ArtworkCache(self.pygame)
        forest=any(getattr(e,'screen_space',False) and getattr(e,'native_visuals',False) and not e.dead for e in game.entities)
        camera=game.camera
        if forest:
            from types import SimpleNamespace
            # Apply one screen-space shake after composition. World-space camera
            # jitter would move the cat much farther than the distant forest.
            camera=SimpleNamespace(x=camera.x,y=camera.y,visible_width=camera.visible_width,visible_height=camera.visible_height,shake_time=0)
        canvas=NativeCanvas(self.pygame,self._native_surface,camera,self._native_artwork)
        canvas.visual_replacements={name for e in game.entities if getattr(e,'native_visuals',False) and not e.dead for name in getattr(e,'replaces_visuals',[])}
        canvas.has_procedural_background=any(getattr(e,'screen_space',False) and getattr(e,'native_visuals',False) and not e.dead for e in game.entities)
        result=game.render_frame(canvas)
        if forest:
            from tools.artwork.art_studies.forest.presentation import apply_shake
            apply_shake(self.pygame,canvas.surface,game)
        return result

    @staticmethod
    def fit_viewport(window_size, pixel_size):
        return (0,0,max(1,window_size[0]),max(1,window_size[1]))

    def _wrapped_lines(self, text, maximum_width, font=None):
        font = font or self.popup_font
        lines = []
        current = ""
        for word in text.split():
            candidate = (current + " " + word).strip()
            if current and font.size(candidate)[0] > maximum_width:
                lines.append(current)
                current = word
            else:
                current = candidate
        return lines + ([current] if current else [])

    def _popup(self, game):
        self.last_popup_rect = None
        if game.dungeon is None or not game.dungeon.popup:
            return
        pygame = self.pygame
        width = min(620, max(100, self.screen.get_width() - 32))
        dialogue = game.dungeon.dialogue
        portrait = dialogue is not None
        text_padding = 82 if portrait else 18
        available = width - text_padding - 18
        font = self.popup_font

        def reserved_rows(selected_font):
            if dialogue is not None:
                return max(
                    2 + len(self._wrapped_lines(text, available, selected_font))
                    for _, text in dialogue.lines
                )
            return sum(
                len(self._wrapped_lines(text, available, selected_font))
                for text in game.dungeon.popup_text()
            )

        reserve = reserved_rows(font)
        line_height = font.get_linesize() + 6
        if reserve * line_height + 32 > self.screen.get_height() - 24:
            font = self.small_font
            line_height = font.get_linesize() + 4
            reserve = reserved_rows(font)
        if dialogue is not None:
            speaker, text = dialogue.lines[dialogue.index]
            full = self._wrapped_lines(text, available, font)
            remaining = int(dialogue.revealed)
            visible = []
            for line in full:
                visible.append(line[: max(0, remaining)])
                remaining -= len(line) + 1
            lines = (
                [speaker]
                + visible
                + [""] * (reserve - len(visible) - 2)
                + ["Enter / Space: continue"]
            )
        else:
            lines = [
                line
                for paragraph in game.dungeon.popup_text()
                for line in self._wrapped_lines(paragraph, available, font)
            ]
        panel = pygame.Rect(0, 0, width, reserve * line_height + 32)
        panel.center = self.viewport.center
        if dialogue is not None:
            panel.top = self.viewport.top + 8
        panel.clamp_ip(self.screen.get_rect().inflate(-16, -16))
        self.last_popup_rect = panel.copy()
        pygame.draw.rect(self.screen, (19, 31, 23), panel, border_radius=8)
        pygame.draw.rect(self.screen, (144, 166, 106), panel, 2, border_radius=8)
        if portrait:

            name = (
                "avatar"
                if dialogue.lines[dialogue.index][0] == "Rat"
                else "player_avatar"
            )
            if name not in self.art_surfaces:
                from engine.render import Canvas,draw_artwork,artwork_metadata
                size=26
                portrait_canvas=Canvas(size,size,0,0,(19,31,23))
                width=size*artwork_metadata(name)['aspect']
                draw_artwork(portrait_canvas,name,0,(size-width)/2,0,width,size)
                portrait_image=self.pixel_surface(portrait_canvas).copy()
                self.art_surfaces[name]=portrait_image
            self.screen.blit(
                pygame.transform.scale(self.art_surfaces[name], (52, 52)),
                (panel.x + 16, panel.y + 18),
            )
        for index, line in enumerate(lines):
            color = (237, 216, 153) if index == 0 else (228, 231, 191)
            self.screen.blit(
                font.render(line, True, color),
                (panel.x + text_padding, panel.y + 16 + index * line_height),
            )

    def draw(self, game, canvas, hint, paused=False, fps=0, *, present=True):
        pygame = self.pygame
        self.screen.fill((10, 16, 17))
        image = self.pixel_surface(canvas)
        self.viewport = pygame.Rect(
            self.fit_viewport(self.screen.get_size(), image.get_size())
        )
        self.screen.blit(
            pygame.transform.scale(image, self.viewport.size), self.viewport
        )
        if hint:
            text=self.small_font.render(hint,True,(216,225,204))
            rect=text.get_rect(bottomleft=(12,self.screen.get_height()-10))
            shade=pygame.Surface(rect.inflate(12,8).size,pygame.SRCALPHA);shade.fill((10,16,17,175))
            self.screen.blit(shade,rect.inflate(12,8));self.screen.blit(text,rect)
        self._popup(game)
        if present:pygame.display.flip()


def run_preview(scene="forest", width=100, height=42, scale=8, show_title=False, *, window_size=None,max_frames=None):
    try:
        while _run_preview_session(scene,width,height,scale,show_title,keep_window=True,window_size=window_size,max_frames=max_frames)=='main_menu':
            show_title=True
    finally:
        import sys
        pygame=sys.modules.get('pygame')
        if pygame is not None:pygame.quit()


def _run_preview_session(scene="forest", width=100, height=42, scale=8, show_title=False, *, keep_window=False,window_size=None,max_frames=None):
    try:
        import pygame
    except ImportError as error:
        raise SystemExit(
            "Pygame is optional. Run preview.cmd to use the local preview environment, "
            "or install it in your active environment with: "
            "python -m pip install pygame"
        ) from error

    pygame.display.init()
    pygame.font.init()

    from engine.content.assets import set_window_icon
    set_window_icon(pygame)

    try:
        screen=pygame.display.get_surface() if keep_window else None
        if screen is None:screen = set_mode(pygame,
            window_size or (
                width * scale,
                height * scale
                + PygameRenderer.HEADER_HEIGHT
                + PygameRenderer.FOOTER_HEIGHT,
            ),
            pygame.RESIZABLE,
        )
        pygame.display.set_caption("TimeCat")
        from engine.scene_audio import SceneAudio
        SceneAudio.prewarm(pygame)
        renderer = PygameRenderer(pygame, screen)
        keyboard = PygameInput(pygame)
        from engine.ui.title_screen import pygame_title,configure_game
        choice=pygame_title(pygame,screen) if show_title else None
        if show_title and choice is None:return
        while choice and choice.get('action')=='editor':
            from editor.native import run_in_window
            result=run_in_window(pygame,screen)
            if result is not None:return
            choice=pygame_title(pygame,pygame.display.get_surface())
            if choice is None:return
        screen=pygame.display.get_surface();renderer.screen=screen
        game = create_game(keyboard, width, height, scene)
        configure_game(game,choice)
        clock = pygame.time.Clock()
        accumulator = 0
        pending_presses = set()
        paused = False
        pause_menu = None
        debug_panel = None
        editor_requested = False
        running = True
        cached_frame = None
        workspace = None
        editing = False
        timestep = STEP
        frame_count=0
        while running:
            elapsed = min(0.15, clock.tick(getattr(game,"preferences",{}).get("fps",60)) / 1000)
            events = pygame.event.get()
            toggle = editor_requested or (editing and any(event.type == pygame.KEYDOWN and event.key == pygame.K_F4
                         and not getattr(event, "repeat", False) for event in events))
            editor_requested=False
            if toggle:
                events = [event for event in events if not (event.type in (pygame.KEYDOWN, pygame.KEYUP) and event.key == pygame.K_F4)]
                if workspace is None:
                    from editor.native import Editor
                    from engine.content.files import ROOT, read
                    scene_data = getattr(getattr(game, "dungeon", None), "active_data", {})
                    path = next((path for path in sorted((ROOT / 'content/levels').glob("*.timecat"))
                                 if read(path).get("level", {}).get("id") == scene_data.get("id","origin")), ROOT / 'content/levels/level1.timecat')
                    workspace = Editor(pygame, path, screen=screen)
                editing = not editing
                if editing:workspace.follow_game(game)
                keyboard.clear();pending_presses.clear();accumulator = 0
                from engine.scene_audio import SceneAudio
                SceneAudio.stop_music()
                if pygame.mixer.get_init():pygame.mixer.stop()
                pygame.display.set_caption("TimeCat | World + Nodes | F4 to play" if editing else "TimeCat")
                cached_frame = None
            if (not editing and workspace is not None
                    and any(event.type == pygame.QUIT or event.type == pygame.KEYDOWN
                            and event.key == pygame.K_x for event in events)
                    and any(project.dirty for project in workspace.projects.values())):
                # Let the editor's Save/Discard/Cancel dialog guard retained drafts.
                editing = True
                workspace.close()
                events = []
            if editing:
                workspace.screen = pygame.display.get_surface()
                workspace.tick(events, elapsed)
                if not workspace.running:
                    if workspace.exit_to_menu:return "main_menu"
                    running = False
                continue
            step = False
            switched_scene = False
            input_consumed=False
            for event in events:
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    screen = set_mode(pygame,
                        (max(320, event.w), max(200, event.h)), pygame.RESIZABLE
                    )
                    renderer.screen = screen
                elif event.type == pygame.WINDOWFOCUSLOST:
                    paused = True
                    if pause_menu is None and debug_panel is None:
                        from engine.ui.pause_menu import PauseMenu
                        pause_menu=PauseMenu(pygame,game)
                    pending_presses.clear()
                    keyboard.clear()
                elif event.type==pygame.KEYDOWN and (event.key==pygame.K_BACKQUOTE or getattr(event,'unicode','')=='~'):
                    input_consumed=True
                    if debug_panel is None:
                        if pause_menu is not None:pause_menu.close();pause_menu=None
                        from engine.ui.debug_panel import DebugPanel
                        debug_panel=DebugPanel(pygame,game);paused=True
                    else:debug_panel.close();debug_panel=None;paused=False
                    keyboard.clear();pending_presses.clear();accumulator=0
                elif debug_panel is not None:
                    command=debug_panel.process(event)
                    if command:
                        input_consumed=True
                        action,value=command
                        keyboard.clear();pending_presses.clear();accumulator=0
                        if action=='step':step=True
                        elif action=='level':
                            preferences=dict(getattr(game,'preferences',{}))
                            game=create_game(keyboard,width,height,value);game.preferences=preferences
                            debug_panel.close();debug_panel=None;paused=False;switched_scene=True;cached_frame=None
                        elif action=='editor':
                            debug_panel.close();debug_panel=None;paused=False;editor_requested=True
                        elif action=='resume':debug_panel.close();debug_panel=None;paused=False
                elif pause_menu is not None:
                    action=pause_menu.process(event)
                    if action:
                        input_consumed=True
                        pause_menu.close();pause_menu=None;paused=False
                        keyboard.clear();pending_presses.clear();accumulator=0
                        if action=='main_menu':
                            from engine.scene_audio import SceneAudio
                            SceneAudio.release_world();return 'main_menu'
                        if action=='quit':running=False
                        if action=='restart':
                            if game.dungeon:game.dungeon.reset_current_level(game)
                            else:game.reset()
                            cached_frame=None
                elif event.type == pygame.KEYDOWN and not getattr(
                    event, "repeat", False
                ):
                    if event.key==pygame.K_ESCAPE:
                        from engine.ui.pause_menu import PauseMenu
                        pause_menu=PauseMenu(pygame,game);paused=True
                        pending_presses.clear();keyboard.clear();accumulator=0
                    elif event.key==pygame.K_x:
                        running = False
            if not running:
                break
            if input_consumed:keyboard.suppress(events)
            elif pause_menu is not None or debug_panel is not None:keyboard.clear()
            else:keyboard.update(events)
            mouse_x, mouse_y = pygame.mouse.get_pos()
            view = renderer.viewport
            if (
                pygame.mouse.get_focused()
                and view.width > 1
                and view.collidepoint(mouse_x, mouse_y)
            ):
                keyboard.mouse_world = (
                    renderer.world_view[0] + (mouse_x-view.x)/view.width*renderer.world_view[2],
                    renderer.world_view[1] + (view.bottom-mouse_y)/view.height*renderer.world_view[3],
                )
            else:
                keyboard.mouse_world = None
            if not paused or step:
                pending_presses.update(keyboard.pressed_keys)
            if paused:
                accumulator = 0
                if step:
                    game.update(timestep, pending_presses)
                    pending_presses.clear()
            else:
                accumulator += 0 if switched_scene else elapsed
                while accumulator >= timestep:
                    game.update(timestep, pending_presses)
                    pending_presses.clear()
                    accumulator -= timestep
            if cached_frame is None or not paused or step or switched_scene:
                cached_frame = renderer.frame(game)
            canvas, hint = cached_frame
            renderer.draw(game, canvas, hint, paused, clock.get_fps(),present=pause_menu is None and debug_panel is None)
            if pause_menu is not None:
                pause_menu.draw(screen);pygame.display.flip()
            elif debug_panel is not None:
                debug_panel.draw(screen,game,clock.get_fps());pygame.display.flip()
            frame_count+=1
            if max_frames is not None and frame_count>=max_frames:break
    finally:
        if not keep_window:pygame.quit()
