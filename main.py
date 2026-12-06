import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
if os.name == "nt":
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("timecat.game.1.0")
    
import sys, time
import argparse
from engine.game import Game
from engine.ui.keyboard import KeyboardInput
from engine.render import choose_viewport_size
from engine.timing import STEP


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Play TimeCat.")
    parser.add_argument(
        "--scene",
        choices=(
            "forest",
            "collapse",
            "eruption",
            "dungeon",
            "restoration",
            "timebox",
            "archive",
            "boss",
            "deep_lab_1",
            "deep_lab_2",
            "deep_lab_3",
            "deep_lab_4",
            "deep_lab_5",
            "final_boss",
            "rat_chase_1",
            "rat_chase_2",
            "rat_chase_3",
            "rat_chase_4",
            "rat_chase_5",
            "rat_chase_6",
            "loop_dungeon_intro",
            "loop_collapsed_light",
            "loop_past_gate",
            "loop_restoration",
            "warning",
            "independent_lab_1",
            "independent_lab_2",
            "independent_lab_3",
            "independent_lab_4",
            "independent_lab_5",
            "independent_lab_6",
            "interference",
            "experimental_lab_1",
            "experimental_lab_2",
            "experimental_lab_3",
            "experimental_lab_4",
            "experimental_lab_5",
            "temporal_core",
            "surveillance",
            "truth",
            "ending",


        ),
        default=None,
        help="Start at a scene for previewing.",
    )
    parser.add_argument(
        "--pygame",
        action="store_true",
        help="Use the default grid-based Pygame renderer.",
    )
    parser.add_argument(
        "--pygame-full",
        action="store_true",
        help="Use a large Pygame window while preserving the pixel grid.",
    )
    parser.add_argument(
        "--window-width", type=int, default=1280, help="Pygame window width."
    )
    parser.add_argument(
        "--window-height", type=int, default=720, help="Pygame window height."
    )
    parser.add_argument(
        "--width", type=int, default=100, help="Pygame test viewport width in pixels."
    )
    parser.add_argument(
        "--height", type=int, default=42, help="Pygame test viewport height in pixels."
    )
    parser.add_argument(
        "--scale", type=int, default=8, help="Initial Pygame window pixel scale."
    )
    parser.add_argument("--terminal", action="store_true", help="Use the terminal renderer.")
    options = parser.parse_args(arguments)
    if options.terminal and (options.pygame or options.pygame_full):
        parser.error("Choose a single renderer.")
    if options.pygame_full:
        if options.pygame:
            parser.error("Choose --pygame or --pygame-full.")
        if options.window_width < 640 or options.window_height < 360:
            parser.error("Full-resolution windows must be at least 640 x 360.")
        from engine.render.render_full import run

        run(options.scene or "forest", options.window_width, options.window_height, show_title=options.scene is None)
        return
    if not options.terminal:
        if options.width < 20 or options.height < 12 or not 1 <= options.scale <= 32:
            parser.error(
                "Pygame requires width >= 20, height >= 12, and scale between 1 and 32."
            )
        try:
            import pygame
            from engine.render.render_pygame import run_preview
            run_preview(options.scene or "forest", options.width, options.height, options.scale, show_title=options.scene is None)
            return
        except (ImportError, pygame.error if "pygame" in locals() else ImportError) as error:
            print("Pygame unavailable; using terminal: " + str(error), file=sys.stderr)
    keyboard = KeyboardInput()
    from engine.render import TerminalOutput
    terminal_output = TerminalOutput()
    try:
        sys.stdout.write("\x1b[?1049h\x1b[2J\x1b[?25l")
        sys.stdout.flush()
        viewport_size = choose_viewport_size(keyboard)
        if viewport_size is None:
            return
        width, height = viewport_size
        from engine.ui.title_screen import terminal_title,configure_game
        choice=terminal_title(keyboard) if options.scene is None else None
        if options.scene is None and choice is None:return
        sys.stdout.write("\x1b[2J")
        game = Game(keyboard, width, height)
        game.start_scene(options.scene or "forest")
        configure_game(game,choice)
        import os

        if os.environ.get("ASCIICAT_EDITOR_LEVEL"):
            from editor.playtest import apply_editor_checkpoint

            apply_editor_checkpoint(game)
        previous_time = time.monotonic()
        accumulator = 0
        next_frame_time = previous_time
        pending_presses = set()
        sys.stdout.write("\x1b[2J\x1b[?25l")
        sys.stdout.flush()
        while True:
            keyboard.update()
            pending_presses.update(keyboard.pressed_keys)
            if keyboard.down("x"):
                break
            now = time.monotonic()
            accumulator += min(0.15, now - previous_time)
            previous_time = now
            while accumulator >= STEP:
                game.update(STEP, pending_presses)
                pending_presses.clear()
                accumulator -= STEP
            if now >= next_frame_time:
                from engine.render import viewport_limits

                limit_width, limit_rows = viewport_limits()
                if (
                    game.camera.viewport_width > limit_width
                    or game.camera.viewport_height > limit_rows * 2
                ):
                    game.camera.viewport_width = min(
                        game.camera.viewport_width, limit_width
                    )
                    game.camera.viewport_height = min(
                        game.camera.viewport_height, limit_rows * 2
                    )
                    sys.stdout.write("\x1b[2J")
                    terminal_output.invalidate()
                terminal_output.write(game.draw())
                next_frame_time = time.monotonic() + 1 / getattr(game,"preferences",{}).get("fps",25)
            time.sleep(0.002)
    finally:
        keyboard.close()
        sys.stdout.write("\x1b[?2026l\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l\r\n")
        sys.stdout.flush()
        terminal_output.close()


if __name__ == "__main__":
    main()
