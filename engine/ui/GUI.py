"""Shared scene composition and terminal HUD."""

import textwrap
from engine.helpers import mix


class UI:
    def _overlay_cells(self, cells):
        from engine.render import Canvas, draw_screen, terminal_cells

        if self.dungeon is None or not self.dungeon.popup:
            return
        foreground, background, border = (228, 231, 191), (19, 31, 23), (144, 166, 106)
        total_rows, total_width = len(cells), len(cells[0])
        dialogue = self.dungeon.dialogue
        if dialogue is not None:
            width = min(84, total_width - 2)
            portrait = width >= 36 and total_rows >= 7
            padding = 13 if portrait else 3
            text_width = max(6, width - padding - 3)
            largest = max(
                len(textwrap.wrap(text, text_width) or [""])
                for _, text in dialogue.lines
            )
            height = min(total_rows, max(7 if portrait else 4, largest + 4))
            top = 0
            speaker, text = dialogue.lines[dialogue.index]
            full = textwrap.wrap(text, text_width) or [""]
            remaining = int(dialogue.revealed)
            visible = []
            for line in full:
                visible.append(line[: max(0, remaining)])
                remaining -= len(line) + 1
            content = [speaker] + visible
            footer = "Enter / Space: continue"
        else:
            width = min(64, total_width - 2)
            padding = 2
            portrait = False
            text_width = max(6, width - 4)
            content = [
                line
                for paragraph in self.dungeon.popup_text()
                for line in (textwrap.wrap(paragraph, text_width) or [""])
            ]
            height = min(total_rows, len(content) + 2)
            top = max(0, (total_rows - height) // 2)
            footer = None
        left = max(0, (total_width - width) // 2)
        for row in range(height):
            for column in range(width):
                character = (
                    "-"
                    if row in (0, height - 1)
                    else "|" if column in (0, width - 1) else " "
                )
                if row in (0, height - 1) and column in (0, width - 1):
                    character = "+"
                cells[top + row][left + column] = (
                    border if character != " " else foreground,
                    background,
                    character,
                )
        if portrait:
            panel = Canvas(10, 10, 0, 0, background)
            draw_screen(
                panel,
                "avatar" if speaker == "Rat" else "player_avatar",
                0,
                0,
                0,
                10,
                10,
            )
            for row, values in enumerate(terminal_cells(panel)):
                for column, cell in enumerate(values):
                    cells[top + 1 + row][left + 2 + column] = cell
        for index, line in enumerate(content[: max(0, height - 2)]):
            for column, character in enumerate(line[:text_width]):
                cells[top + 1 + index][left + padding + column] = (
                    foreground,
                    background,
                    character,
                )
        if footer is not None:
            for column, character in enumerate(footer[:text_width]):
                cells[top + height - 2][left + padding + column] = (
                    foreground,
                    background,
                    character,
                )

    def render_frame(self, canvas=None):
        """Produce pixels and HUD text independently of the output backend."""
        background = (
            ((115, 137, 149) if (self.dungeon.timeline == "lab" or getattr(self.dungeon, "restored", False)) else (13, 24, 18))
            if self.dungeon is not None
            else (65, 112, 125)
        )
        if canvas is None:
            canvas = self.camera.create_canvas(background)
        elif hasattr(canvas, "clear"):
            canvas.clear(background)
        if self.cutscene is not None and getattr(self.cutscene, "renders_scene", False) and hasattr(canvas, "eruption"):
            self.cutscene.draw(self, canvas)
            return canvas, ""
        if self.dungeon is not None:
            self.dungeon.draw_background(self, canvas)
            from engine.render.background_transition import transition
            transition(self.dungeon,self,canvas)
            from engine.render.laboratory import draw_decay
            draw_decay(self.dungeon,self,canvas,layer='vegetation')
            self._draw_entities(canvas)
            draw_decay(self.dungeon,self,canvas)
            self.dungeon.draw_overlay(self, canvas)
        else:
            from levels.level1 import OriginIntro
            OriginIntro.draw_landscape(self, canvas, include_particles=True,include_backdrop=not getattr(canvas,'has_procedural_background',False))
        if self.storm_intensity > 0.001 and not getattr(canvas,'has_procedural_background',False):
            canvas.tint((5, 9, 17), 0.68 * self.storm_intensity)
        if self.flash_time and self.cutscene is None:
            canvas.rectangle(
                canvas.x,
                canvas.y,
                canvas.world_width,
                canvas.world_height,
                (210, 235, 240),
                min(0.75, self.flash_time * 2),
            )
        if self.cutscene is not None:
            self.cutscene.draw(self, canvas)
            hint = ""
        elif self.dungeon is not None:
            hint = self.dungeon.hint()
            if self.stage == "awakening":
                hint = ""
                darkness = max(0, 0.35 - self.stage_time / 1.2)
                canvas.tint((2, 5, 3), darkness)
        else:
            from levels.level1 import hint as level_hint
            hint = level_hint(self)
            if self.elapsed_time < 1:
                canvas.rectangle(
                    canvas.x,
                    canvas.y,
                    canvas.world_width,
                    canvas.world_height,
                    (12, 17, 23),
                    1 - self.elapsed_time,
                )
        finale = getattr(self.dungeon, "finale", None)
        hide_hud = finale is not None and finale.active and finale.state in ("recording", "trapped", "ending", "credits", "done")
        if self.dungeon is not None and not self.dungeon.chase.frozen and not hide_hud:
            date = "November 11" if self.dungeon.timeline == "lab" else "November 12"
            power = " [F]" if self.dungeon.button_eaten and self.dungeon.time_unlocked else ""
            hint = date + power + (" | " + hint if hint else "")
        if self.recovery is not None:
            self.recovery.draw(self, canvas)
            hint = (
                ""
                if self.recovery.softlock
                else "Returning to the checkpoint..."
            )
        from engine.time_travel import draw_destination_ghost
        draw_destination_ghost(self,canvas)
        return canvas, hint

    def draw(self):
        from engine.render import terminal_cells, encode_terminal_cells

        canvas, hint = self.render_frame()
        cells = terminal_cells(canvas)
        self._overlay_cells(cells)
        rows = encode_terminal_cells(cells).split("\r\n")
        # Synchronized output avoids displaying a partially repainted frame.
        # Address rows explicitly so wrapping/resizing cannot shift later rows.
        frame = "\x1b[?2026h\x1b[?7l\x1b[H"
        frame += "".join(
            f"\x1b[{index+1};1f" + row + "\x1b[K" for index, row in enumerate(rows)
        )
        frame += (
            f"\x1b[{len(rows)+1};1f\x1b[0m"
            + hint[: self.camera.viewport_width].ljust(self.camera.viewport_width)
            + "\x1b[K"
        )
        return frame + "\x1b[0m\x1b[?7h\x1b[?2026l"
