"""Grid-based Pygame renderer. The terminal game does not import Pygame.

Run: python main.py --pygame --scene eruption
F4: toggle the integrated editor. F1/F2/F3: switch scenes. P: pause. Period: advance one simulation step.
"""

import os

from game import Game


class PygameInput:
    """Use physical held-key state and queued key-down edges, without repeats."""

    def __init__(self, pygame):
        self.pygame = pygame
        self.held_keys = set()
        self.pressed_keys = set()
        self.shift_held = False
        self.mouse_world = None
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
        pressed = held - self.held_keys
        for event in events:
            if event.type == pygame.KEYDOWN and not getattr(event, "repeat", False):
                pressed.update(
                    name
                    for name, keys in self.bindings.items()
                    if event.key in keys and name not in self.held_keys
                )
        self.pressed_keys = pressed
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
        # Canvas has Y up; window images have Y down.
        self.pixel_bytes = bytes(
            channel
            for row in reversed(canvas.pixels)
            for pixel in row
            for channel in pixel
        )
        return self.pygame.image.frombuffer(
            self.pixel_bytes, (canvas.width, canvas.height), "RGB"
        )

    @staticmethod
    def fit_viewport(window_size, pixel_size):
        available_width = max(1, window_size[0])
        available_height = max(
            1,
            window_size[1]
            - PygameRenderer.HEADER_HEIGHT
            - PygameRenderer.FOOTER_HEIGHT,
        )
        scale = min(available_width / pixel_size[0], available_height / pixel_size[1])
        if scale >= 1:
            scale = max(1, int(scale))
        width, height = max(1, int(pixel_size[0] * scale)), max(
            1, int(pixel_size[1] * scale)
        )
        return (
            (available_width - width) // 2,
            PygameRenderer.HEADER_HEIGHT + (available_height - height) // 2,
            width,
            height,
        )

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
                from render import Canvas,draw_artwork,artwork_metadata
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

    def draw(self, game, canvas, hint, paused=False, fps=0):
        pygame = self.pygame
        self.screen.fill((10, 16, 17))
        image = self.pixel_surface(canvas)
        self.viewport = pygame.Rect(
            self.fit_viewport(self.screen.get_size(), image.get_size())
        )
        self.screen.blit(
            pygame.transform.scale(image, self.viewport.size), self.viewport
        )
        title = f"TimeCat | GRID | {game.stage.upper()} | {fps:.0f} FPS"
        self.screen.blit(self.font.render(title, True, (198, 248, 132)), (12, 7))
        controls = (
            "F1 house   F2 collapse   F3 dungeon   P pause   . step   Esc/X exit"
        )
        self.screen.blit(
            self.small_font.render(controls, True, (167, 187, 181)), (12, 31)
        )
        self.screen.blit(
            self.small_font.render(hint, True, (216, 225, 204)),
            (12, self.screen.get_height() - 27),
        )
        self._popup(game)
        if paused:
            label = self.font.render(
                "PAUSED - P to resume, . to step", True, (246, 226, 169)
            )
            box = label.get_rect(
                center=(self.screen.get_width() // 2, self.HEADER_HEIGHT + 16)
            )
            pygame.draw.rect(self.screen, (10, 16, 17), box.inflate(16, 10))
            self.screen.blit(label, box)
        pygame.display.flip()


def run_preview(scene="forest", width=100, height=42, scale=8, show_title=False):
    while _run_preview_session(scene,width,height,scale,show_title)=='main_menu':
        show_title=True


def _run_preview_session(scene="forest", width=100, height=42, scale=8, show_title=False):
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

    from content.assets import set_window_icon
    set_window_icon(pygame)

    try:
        screen = pygame.display.set_mode(
            (
                width * scale,
                height * scale
                + PygameRenderer.HEADER_HEIGHT
                + PygameRenderer.FOOTER_HEIGHT,
            ),
            pygame.RESIZABLE,
        )
        pygame.display.set_caption("TimeCat")
        renderer = PygameRenderer(pygame, screen)
        keyboard = PygameInput(pygame)
        from UI.title_screen import pygame_title,configure_game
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
        running = True
        cached_frame = None
        workspace = None
        editing = False
        timestep = 1 / 120
        while running:
            elapsed = min(0.15, clock.tick(getattr(game,"preferences",{}).get("fps",60)) / 1000)
            events = pygame.event.get()
            toggle = any(event.type == pygame.KEYDOWN and event.key == pygame.K_F4
                         and not getattr(event, "repeat", False) for event in events)
            if toggle:
                events = [event for event in events if not (event.type in (pygame.KEYDOWN, pygame.KEYUP) and event.key == pygame.K_F4)]
                if workspace is None:
                    from editor.native import Editor
                    from content.files import ROOT, read
                    scene_data = getattr(getattr(game, "dungeon", None), "active_data", {})
                    path = next((path for path in sorted((ROOT / 'assets/levels').glob("*.timecat"))
                                 if read(path).get("level", {}).get("id") == scene_data.get("id")), ROOT / 'assets/levels/level2.timecat')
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
                            and event.key in (pygame.K_ESCAPE, pygame.K_x) for event in events)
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
            for event in events:
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    screen = pygame.display.set_mode(
                        (max(320, event.w), max(200, event.h)), pygame.RESIZABLE
                    )
                    renderer.screen = screen
                elif event.type == pygame.WINDOWFOCUSLOST:
                    paused = True
                    pending_presses.clear()
                    keyboard.clear()
                elif event.type == pygame.KEYDOWN and not getattr(
                    event, "repeat", False
                ):
                    if event.key in (pygame.K_ESCAPE, pygame.K_x):
                        running = False
                    elif event.key == pygame.K_p:
                        paused = not paused
                        pending_presses.clear()
                    elif event.key == pygame.K_PERIOD:
                        paused = True
                        step = True
                    elif event.key in (pygame.K_F1, pygame.K_F2, pygame.K_F3):
                        next_scene = {
                            pygame.K_F1: "forest",
                            pygame.K_F2: "collapse",
                            pygame.K_F3: "dungeon",
                        }[event.key]
                        game = create_game(keyboard, width, height, next_scene)
                        pending_presses.clear()
                        accumulator = 0
                        paused = False
                        switched_scene = True
            if not running:
                break
            keyboard.update(events)
            mouse_x, mouse_y = pygame.mouse.get_pos()
            view = renderer.viewport
            if (
                pygame.mouse.get_focused()
                and view.width > 1
                and view.collidepoint(mouse_x, mouse_y)
            ):
                screen_x = (mouse_x - view.x) * width / view.width
                screen_y = (view.bottom - mouse_y) * height / view.height
                keyboard.mouse_world = (
                    game.camera.x + screen_x * game.camera.zoom,
                    game.camera.y + screen_y * game.camera.zoom,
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
                cached_frame = game.render_frame()
            canvas, hint = cached_frame
            renderer.draw(game, canvas, hint, paused, clock.get_fps())
    finally:
        pygame.quit()
