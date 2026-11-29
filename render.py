from vector import VectorCommands
import math
import random
import shutil
import sys
import time
from helpers import mix


from vector import VectorCommands


class Canvas(VectorCommands):
    """Rasterize world shapes directly into a terminal-sized pixel buffer."""

    def __init__(self, width, height, x, y, background, world_units_per_pixel=1):
        self.width = width
        self.height = height
        self.world_units_per_pixel = max(0.25, float(world_units_per_pixel))
        # Snap only the rendered view; simulation and camera following stay smooth.
        self.x = (
            math.floor(float(x) / self.world_units_per_pixel + 0.5)
            * self.world_units_per_pixel
        )
        self.y = (
            math.floor(float(y) / self.world_units_per_pixel + 0.5)
            * self.world_units_per_pixel
        )
        self.pixels = [[background] * width for _ in range(height)]

    @property
    def world_width(self):
        return self.width * self.world_units_per_pixel

    @property
    def world_height(self):
        return self.height * self.world_units_per_pixel

    def screen_position(self, x, y):
        return (
            (x - self.x) / self.world_units_per_pixel,
            (y - self.y) / self.world_units_per_pixel,
        )

    def world_position(self, screen_x, screen_y):
        return (
            self.x + screen_x * self.world_units_per_pixel,
            self.y + screen_y * self.world_units_per_pixel,
        )

    def screen_pixel(self, x, y, color, alpha=1):
        x, y = math.floor(x), math.floor(y)
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y][x] = (
                color if alpha == 1 else mix(self.pixels[y][x], color, alpha)
            )

    def pixel(self, x, y, color, alpha=1):
        self.screen_pixel(*self.screen_position(x, y), color, alpha)

    def _screen_rectangle(self, x, y, width, height, color, alpha):
        left, bottom = max(0, math.floor(x)), max(0, math.floor(y))
        right = min(self.width, max(math.floor(x) + (width > 0), math.floor(x + width)))
        top = min(
            self.height, max(math.floor(y) + (height > 0), math.floor(y + height))
        )
        if right <= left or top <= bottom or alpha <= 0:
            return
        if alpha >= 1:
            fill = [color] * (right - left)
            for row in self.pixels[bottom:top]:
                row[left:right] = fill
        else:
            # Repeated solid colors are common in materials; blend each once.
            colors = {}
            for row in self.pixels[bottom:top]:
                for index in range(left, right):
                    previous = row[index]
                    if previous not in colors:
                        colors[previous] = mix(previous, color, alpha)
                    row[index] = colors[previous]

    def rectangle(self, x, y, width, height, color, alpha=1):
        screen_x, screen_y = self.screen_position(x, y)
        self._screen_rectangle(
            screen_x,
            screen_y,
            width / self.world_units_per_pixel,
            height / self.world_units_per_pixel,
            color,
            alpha,
        )

    def line(self, x, y, end_x, end_y, color, alpha=1):
        x, y = self.screen_position(x, y)
        end_x, end_y = self.screen_position(end_x, end_y)
        delta_x, delta_y = end_x - x, end_y - y
        # Clip before rasterizing so off-screen line length adds no pixel work.
        start_fraction, end_fraction = 0, 1
        for direction, distance in (
            (-delta_x, x),
            (delta_x, self.width - 1 - x),
            (-delta_y, y),
            (delta_y, self.height - 1 - y),
        ):
            if direction == 0:
                if distance < 0:
                    return
                continue
            fraction = distance / direction
            if direction < 0:
                start_fraction = max(start_fraction, fraction)
            else:
                end_fraction = min(end_fraction, fraction)
            if start_fraction > end_fraction:
                return
        end_x, end_y = x + delta_x * end_fraction, y + delta_y * end_fraction
        x, y = x + delta_x * start_fraction, y + delta_y * start_fraction
        steps = max(1, math.ceil(max(abs(end_x - x), abs(end_y - y))))
        for index in range(steps + 1):
            self.screen_pixel(
                x + (end_x - x) * index / steps,
                y + (end_y - y) * index / steps,
                color,
                alpha,
            )

    def circle(self, x, y, radius, color, alpha=1):
        x, y = self.screen_position(x, y)
        radius /= self.world_units_per_pixel
        for pixel_y in range(
            max(0, math.floor(y - radius)), min(self.height, math.floor(y + radius) + 1)
        ):
            half_width = math.sqrt(max(0, radius * radius - (pixel_y - y) ** 2))
            self._screen_rectangle(
                x - half_width, pixel_y, 2 * half_width + 1, 1, color, alpha
            )

    def polygon(self, points, color, alpha=1):
        if not points:
            return
        points = [self.screen_position(x, y) for x, y in points]
        for screen_y in range(
            max(0, math.floor(min(point[1] for point in points))),
            min(self.height, math.floor(max(point[1] for point in points)) + 1),
        ):
            intersections = []
            for (start_x, start_y), (end_x, end_y) in zip(
                points, points[1:] + points[:1]
            ):
                if min(start_y, end_y) <= screen_y < max(start_y, end_y):
                    intersections.append(
                        start_x
                        + (screen_y - start_y) * (end_x - start_x) / (end_y - start_y)
                    )
            intersections.sort()
            for left, right in zip(intersections[::2], intersections[1::2]):
                self._screen_rectangle(
                    left, screen_y, right - left + 1, 1, color, alpha
                )

    def tint(self, color, amount):
        self.pixels = [
            [mix(pixel, color, amount) for pixel in row] for row in self.pixels
        ]

    def distort_rows(self, time, strength=1):
        for row_index, row in enumerate(self.pixels):
            offset = round(
                math.sin(row_index * 0.7 - time * 18) * (1.5 + math.sin(time * 9)) * strength
            )
            if offset:
                self.pixels[row_index] = row[-offset:] + row[:-offset]

    def render(self):
        output = []
        for y in range(self.height - 1, -1, -2):
            row = []
            last_colors = None
            for x in range(self.width):
                top = self.pixels[y][x]
                bottom = self.pixels[max(0, y - 1)][x]
                if (top, bottom) != last_colors:
                    row.append(
                        "\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm" % (*top, *bottom)
                    )
                    last_colors = (top, bottom)
                row.append("\u2580")
            output.append("".join(row) + "\x1b[0m")
        return "\r\n".join(output)


class Camera:
    """viewport, zoom factor, following position, and screen shake."""

    def __init__(self, width, height, zoom=1):
        self.viewport_width = width
        self.viewport_height = height
        self.zoom = zoom
        self.reset()

    @property
    def zoom(self):
        return self._zoom

    @zoom.setter
    def zoom(self, value):
        self._zoom = max(0.25, float(value))

    @property
    def visible_width(self):
        return self.viewport_width * self.zoom

    @property
    def visible_height(self):
        return self.viewport_height * self.zoom

    def reset(self):
        self.x = 0
        self.y = -8
        self.shake_time = 0
        self.node_locked=False
        self.node_follow=None

    def update(self, game, delta_time):
        if getattr(self,'node_locked',False):return
        target=getattr(self,'node_follow',None)
        if target is not None and not target.dead:
            offset=getattr(self,'node_offset',(0,0));self.x=target.x+offset[0]-self.visible_width/2;self.y=target.y+offset[1]-self.visible_height/2
            return
        finale = getattr(game.dungeon, "finale", None)
        if finale is not None and finale.camera(self, delta_time):
            return
        chase = getattr(game.dungeon, "chase", None)
        if chase is not None and chase.camera(self, delta_time):
            return
        from levels import current_level
        current_level(game).update_camera(game, self, delta_time)

    def create_canvas(self, background):
        return Canvas(
            self.viewport_width,
            self.viewport_height,
            self.x + random.uniform(-self.shake_time, self.shake_time),
            self.y + random.uniform(-self.shake_time, self.shake_time),
            background,
            world_units_per_pixel=self.zoom,
        )


def viewport_preview(width, rows):
    """Center the sizing instructions inside the selected viewport."""
    lines = [
        "Choose your viewport",
        "Left/Right: width | Up/Down: height | Enter: play | X: exit",
        "Note that in some cases there might be input lag (cough cough codehs)...",
        f"{width} columns x {rows} terminal rows ({width} x {rows * 2} game pixels)",
    ]
    if width < max(map(len, lines)):
        lines = [
            "Choose your viewport",
            "Left/Right: width",
            "Up/Down: height",
            "Enter: play",
            "X: exit",
            f"{width} x {rows * 2} pixels",
        ]
    lines = lines[:rows]
    top = max(0, (rows - len(lines)) // 2)
    frame_style = "\x1b[38;2;170;170;170;48;2;170;170;170m"
    text_style = "\x1b[30;48;2;170;170;170m"
    reset = "\x1b[0m"
    output = [frame_style + "\u2588" * width + reset for _ in range(rows)]
    for index, line in enumerate(lines):
        line = line[:width]
        left = (width - len(line)) // 2
        right = width - left - len(line)
        output[top + index] = (
            frame_style
            + "\u2588" * left
            + text_style
            + line
            + frame_style
            + "\u2588" * right
            + reset
        )
    return output


def viewport_limits():
    terminal_size = shutil.get_terminal_size((160, 48))
    maximum_width = min(100, max(2, terminal_size.columns - 1))
    maximum_rows = min(21, max(2, terminal_size.lines - 4))
    return maximum_width, maximum_rows


def choose_viewport_size(keyboard):
    """Resize a terminal rectangle, then return width and pixel height."""
    maximum_width, maximum_rows = viewport_limits()
    width = maximum_width
    rows = maximum_rows
    repeat_at = {}
    previous_frame = None
    confirm_ready = False

    while True:
        keyboard.update()
        if keyboard.down("escape") or keyboard.down("x"):
            return None
        if not keyboard.down("enter"):
            confirm_ready = True
        if confirm_ready and keyboard.just_pressed("enter"):
            return width, rows * 2

        maximum_width, maximum_rows = viewport_limits()
        minimum_width = min(20, maximum_width)
        minimum_rows = min(6, maximum_rows)
        now = time.monotonic()
        for key in ("left", "right", "up", "down"):
            if not keyboard.down(key):
                repeat_at.pop(key, None)
                continue
            fresh = key not in repeat_at
            if fresh or now >= repeat_at[key]:
                width += (key == "right") - (key == "left")
                rows += (key == "down") - (key == "up")
                repeat_at[key] = now + (0.3 if fresh else 0.06)

        width = max(minimum_width, min(maximum_width, width))
        rows = max(minimum_rows, min(maximum_rows, rows))
        frame = (width, rows, maximum_width, maximum_rows)
        if frame != previous_frame:
            output = viewport_preview(width, rows)
            sys.stdout.write("\x1b[H\x1b[J" + "\r\n".join(output))
            sys.stdout.flush()
            previous_frame = frame
        time.sleep(0.02)


def draw_masonry(canvas, bounds, laboratory=False, foreground=False):
    if hasattr(canvas, "masonry"):
        return canvas.masonry(bounds, laboratory, foreground)
    if foreground:
        return draw_solid_material(canvas, bounds, laboratory)
    left, bottom, width, height = bounds
    scale = canvas.world_units_per_pixel
    start_x, start_y = canvas.screen_position(left, bottom)
    end_x, end_y = canvas.screen_position(left + width, bottom + height)
    mortar = max(0.65, scale * 1.05)
    base = (
        ((211, 225, 230) if foreground else (46, 66, 81))
        if laboratory
        else ((48, 57, 47) if foreground else (25, 39, 31))
    )
    seam = (
        ((126, 150, 164) if foreground else (30, 46, 60))
        if laboratory
        else ((27, 35, 29) if foreground else (14, 25, 20))
    )
    for screen_y in range(
        max(0, math.floor(start_y)), min(canvas.height, math.ceil(end_y))
    ):
        world_y = canvas.y + (screen_y + 0.5) * scale
        if not bottom <= world_y < bottom + height:
            continue
        row = math.floor(world_y / 4)
        horizontal = world_y % 4
        for screen_x in range(
            max(0, math.floor(start_x)), min(canvas.width, math.ceil(end_x))
        ):
            world_x = canvas.x + (screen_x + 0.5) * scale
            if not left <= world_x < left + width:
                continue
            shifted_x = world_x + (4 if row % 2 else 0)
            vertical = shifted_x % 8
            column = math.floor(shifted_x / 8)
            tint = (column * 17 + row * 13) % 7
            is_seam = (
                min(horizontal, 4 - horizontal) < mortar / 2
                or min(vertical, 8 - vertical) < mortar / 2
            )
            color = (
                seam if is_seam else tuple(min(255, channel + tint) for channel in base)
            )
            canvas.screen_pixel(screen_x, screen_y, color)


def draw_solid_material(canvas, bounds, laboratory=False):
    if hasattr(canvas, "masonry"):
        return canvas.masonry(bounds, laboratory, True)
    """Solid surfaces are beveled slate/concrete panels, never background brick."""
    left, bottom, width, height = bounds
    scale = canvas.world_units_per_pixel
    start_x, start_y = canvas.screen_position(left, bottom)
    end_x, end_y = canvas.screen_position(left + width, bottom + height)
    face = (201, 218, 225) if laboratory else (103, 115, 116)
    seam = (126, 150, 164) if laboratory else (54, 69, 73)
    highlight = (229, 241, 244) if laboratory else (163, 178, 169)
    rim = max(0.65, scale * 1.1)
    for sy in range(max(0, math.floor(start_y)), min(canvas.height, math.ceil(end_y))):
        wy = canvas.y + (sy + 0.5) * scale
        if not bottom <= wy < bottom + height:
            continue
        for sx in range(
            max(0, math.floor(start_x)), min(canvas.width, math.ceil(end_x))
        ):
            wx = canvas.x + (sx + 0.5) * scale
            if not left <= wx < left + width:
                continue
            panel_x, panel_y = wx % 12, wy % 6
            tint = (math.floor(wx / 12) * 7 + math.floor(wy / 6) * 3) % 7
            color = tuple(channel + tint for channel in face)
            if panel_x < rim or panel_y < rim:
                color = seam
            elif panel_y > 6 - rim:
                color = highlight
            # A continuous light lip separates the physical silhouette from recesses.
            if left + width - wx < rim or bottom + height - wy < rim:
                color = highlight
            elif wx - left < rim or wy - bottom < rim:
                color = seam
            canvas.screen_pixel(sx, sy, color)


def draw_dirt(canvas, bounds):
    if hasattr(canvas, "dirt"):
        return canvas.dirt(bounds)
    left, bottom, width, height = bounds
    sx, sy = canvas.screen_position(left, bottom)
    ex, ey = canvas.screen_position(left + width, bottom + height)
    for y in range(max(0, math.floor(sy)), min(canvas.height, math.ceil(ey))):
        for x in range(max(0, math.floor(sx)), min(canvas.width, math.ceil(ex))):
            wx, wy = canvas.world_position(x, y)
            seed = (math.floor(wx) * 127 + math.floor(wy) * 73) % 31
            color = (57 + seed // 3, 41 + seed // 5, 29 + seed // 7)
            if seed == 3:
                color = (83, 75, 55)
            canvas.screen_pixel(x, y, color)


FONT = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!?-=+./:'",
        [
            "010101111101101",
            "110101110101110",
            "011100100100011",
            "110101101101110",
            "111100110100111",
            "111100110100100",
            "011100101101011",
            "101101111101101",
            "111010010010111",
            "001001001101010",
            "101101110101101",
            "100100100100111",
            "101111111101101",
            "101111111111101",
            "010101101101010",
            "110101110100100",
            "010101101111011",
            "110101110101101",
            "011100010001110",
            "111010010010010",
            "101101101101111",
            "101101101101010",
            "101101111111101",
            "101101010101101",
            "101101010010010",
            "111001010100111",
            "111101101101111",
            "010110010010111",
            "110001010100111",
            "110001010001110",
            "101101111001001",
            "111100110001110",
            "011100111101111",
            "111001010010010",
            "111101111101111",
            "111101111001110",
            "010010010000010",
            "110001010000010",
            "000000111000000",
            "000111000111000",
            "000010111010000",
            "000000000000010",
            "001001010100100",
            "000010000010000",
            "010010000000000",
        ],
    )
)


def lettering(canvas, text, x, y, color=(160, 184, 174), scale=0.6):
    if hasattr(canvas, "text_world"):
        return canvas.text_world(text, x, y, color, scale)
    size = max(1, round(scale / canvas.world_units_per_pixel))
    sx, sy = canvas.screen_position(x, y)
    for index, character in enumerate(text.upper()):
        glyph = FONT.get(character, "0" * 15)
        for bit, value in enumerate(glyph):
            if value == "1":
                for dx in range(size):
                    for dy in range(size):
                        canvas.screen_pixel(
                            sx + index * 4 * size + bit % 3 * size + dx,
                            sy + (4 - bit // 3) * size + dy,
                            color,
                        )


class RoomCanvas(VectorCommands):
    """Draw chamber artwork in local coordinates within the continuous world."""

    def __init__(self, canvas, room):
        self.canvas, self.room = canvas, room

    def line(self, x, y, end_x, end_y, *args):
        self.canvas.line(
            x + self.room.origin,
            y + self.room.floor,
            end_x + self.room.origin,
            end_y + self.room.floor,
            *args,
        )

    def rectangle(self, x, y, *args):
        self.canvas.rectangle(x + self.room.origin, y + self.room.floor, *args)

    def circle(self, x, y, *args):
        self.canvas.circle(x + self.room.origin, y + self.room.floor, *args)

    def polygon(self, points, *args):
        self.canvas.polygon(
            [(x + self.room.origin, y + self.room.floor) for x, y in points], *args
        )

    def compound_polygon(self, contours, *args):
        self.canvas.compound_polygon([tuple((x + self.room.origin, y + self.room.floor) for x,y in points) for points in contours], *args)


def draw_screen(canvas, name, index, left, bottom, width, height):

    if hasattr(canvas, "sprite_screen"):
        return canvas.sprite_screen(name, index, left, bottom, width, height)
    x, y = canvas.world_position(left, bottom)
    return draw_artwork(
        canvas,
        name,
        index,
        x,
        y,
        width * canvas.world_units_per_pixel,
        height * canvas.world_units_per_pixel,
    )


def draw_world(canvas, name, index, center_x, floor_y, height=17):

    if hasattr(canvas, "sprite_world"):
        return canvas.sprite_world(name, index, center_x, floor_y, height)
    data = artwork_metadata(name)
    width = height * data["aspect"]
    return draw_artwork(
        canvas,
        name,
        index,
        center_x - width * data["anchor_x"],
        floor_y - height * (1 - data["anchor_y"]),
        width,
        height,
    )


def dark_archive(scene, game, canvas):
    if hasattr(canvas, "archive_lighting"):
        return canvas.archive_lighting(scene, game)
    past = scene.timeline == "lab"
    sources = []
    for item in scene.decorations:
        if item.enabled and item.kind == "monitor" and not past and item.seed % 3:
            flicker = 0.75 + 0.25 * math.sin(game.elapsed_time * 37 + item.seed)
            sources.append((item.x + 6, item.y + 5, 22, flicker))
        if item.enabled and item.kind == "flashlight":
            sources.append((item.x, item.y, 7, 0.45))
    sources = [
        (x, y, radius, strength)
        for x, y, radius, strength in sources
        if x + radius >= canvas.x
        and x - radius <= canvas.x + canvas.world_width
        and y + radius >= canvas.y
        and y - radius <= canvas.y + canvas.world_height
    ]
    player = game.player
    for py, row in enumerate(canvas.pixels):
        for px, color in enumerate(row):
            wx, wy = canvas.world_position(px + 0.5, py + 0.5)
            intensity = 0.30 if past else 0.065
            for x, y, radius, strength in sources:
                distance = math.hypot(wx - x, (wy - y) * 1.2)
                intensity = max(
                    intensity, max(0, 1 - distance / radius) ** 1.5 * strength
                )
            distance = math.hypot(wx - player.x - 2, wy - player.y - 2)
            if scene.flashlight_swallow > 0:
                intensity = max(intensity, max(0, 1 - distance / 12) * 0.8)
            intensity = max(intensity, max(0, 1 - distance / 9) * 0.32)
            if scene.flashlight and scene.flashlight_on:
                dx, dy = (
                    wx - player.x - 2
                ) * player.facing_direction, wy - player.y - 3
                radius = math.hypot(dx, dy)
                if dx > 0 and abs(dy) < dx * 0.6 + 2 and radius < 65:
                    intensity = max(intensity, max(0, 1 - radius / 70) * 0.95)
            if scene.lights_on and wx > scene.return_rat.x - 42:
                intensity = 1
            row[px] = tuple(int(channel * min(1, intensity)) for channel in color)


def terminal_cells(canvas):
    """One final cell per terminal position, so UI is never painted twice."""
    rows = []
    for y in range(canvas.height - 1, -1, -2):
        rows.append(
            [
                (
                    canvas.pixels[y][x],
                    canvas.pixels[y - 1][x] if y > 0 else (0, 0, 0),
                    chr(0x2580),
                )
                for x in range(canvas.width)
            ]
        )
    return rows


def encode_terminal_cells(rows):
    output = []
    for row in rows:
        previous = None
        characters = []
        for foreground, background, character in row:
            if (foreground, background) != previous:
                characters.append(
                    "\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm"
                    % (*foreground, *background)
                )
                previous = (foreground, background)
            characters.append(character)
        output.append("".join(characters) + "\x1b[0m")
    return "\r\n".join(output)


def silk_thread(canvas, points, color, alpha):
    """Batch fine silk curves on native backends; retain terminal support."""
    if hasattr(canvas, "polyline"):
        return canvas.polyline(points, color, alpha)
    for start, end in zip(points, points[1:]):
        canvas.line(*start, *end, color, alpha)


class RotatedCanvas(VectorCommands):
    """Rotate primitive artwork around an entity without changing simulation."""

    _hooks = {
        "terrain",
        "planet",
        "masonry",
        "dirt",
        "monitor",
        "sprite_world",
        "sprite_screen",
        "text_world",
        "archive_lighting",
        "eruption",
    }

    def __init__(self, canvas, x, y, degrees):
        self.canvas, self.x, self.y = canvas, x, y
        angle = math.radians(degrees)
        self.cos, self.sin = math.cos(angle), math.sin(angle)

    def __getattr__(self, name):
        if name in self._hooks:
            raise AttributeError(name)
        return getattr(self.canvas, name)

    def point(self, x, y):
        dx, dy = x - self.x, y - self.y
        return (
            self.x + dx * self.cos - dy * self.sin,
            self.y + dx * self.sin + dy * self.cos,
        )

    def pixel(self, x, y, *args):
        self.canvas.pixel(*self.point(x, y), *args)

    def screen_pixel(self, x, y, *args):
        self.pixel(*self.canvas.world_position(x, y), *args)

    def line(self, x, y, end_x, end_y, *args):
        self.canvas.line(*self.point(x, y), *self.point(end_x, end_y), *args)

    def polygon(self, points, *args):
        self.canvas.polygon([self.point(x, y) for x, y in points], *args)

    def compound_polygon(self, contours, *args):
        self.canvas.compound_polygon([tuple(self.point(x,y) for x,y in points) for points in contours], *args)

    def polyline(self, points, *args):
        points = [self.point(x, y) for x, y in points]
        if hasattr(self.canvas, "polyline"):
            self.canvas.polyline(points, *args)
        else:
            for start, end in zip(points, points[1:]):
                self.canvas.line(*start, *end, *args)

    def rectangle(self, x, y, width, height, *args):
        self.polygon(
            [(x, y), (x + width, y), (x + width, y + height), (x, y + height)], *args
        )

    def circle(self, x, y, radius, *args):
        self.canvas.circle(*self.point(x, y), radius, *args)


def draw_dungeon_materials(scene, game, canvas):
    laboratory = scene.timeline == "lab" or getattr(scene, "restored", False)
    draw_masonry(
        canvas,
        (canvas.x, canvas.y, canvas.world_width, canvas.world_height),
        laboratory,
    )
    for room in scene.layout:
        floor, left, right = room["floor"], room["left"], room["right"]
        for x in range(int(left) + 16, int(right), 36):
            if x + 18 < canvas.x or x - 18 > canvas.x + canvas.world_width:
                continue
            ceiling = floor + (
                29
                if room["id"]
                in ("dungeon_intro", "collapsed_light", "past_gate", "restoration")
                else 32
            )
            if laboratory:
                canvas.line(x - 9, ceiling - 3, x + 10, ceiling - 3, (64, 97, 112))
                canvas.rectangle(x - 4, ceiling - 4, 9, 1, (198, 240, 234))
                canvas.polygon(
                    [
                        (x - 4, ceiling - 4),
                        (x + 5, ceiling - 4),
                        (x + 19, floor),
                        (x - 18, floor),
                    ],
                    (126, 192, 187),
                    0.055,
                )
            else:
                canvas.line(x - 4, ceiling - 2, x - 3, ceiling - 7, (46, 69, 52))
                canvas.line(x - 3, ceiling - 7, x - 6, ceiling - 10, (66, 88, 55))


def artwork_metadata(name):
    from entities import Rat, Player
    return {**Rat.frame_metadata, **Player.frame_metadata}[name]


def draw_artwork(canvas, name, index, x, y, width, height):
    from entities import Rat, Player
    actor = object.__new__(Player if name.startswith("player_avatar") else Rat)
    actor.draw(None, canvas, frame=(name, index), bounds=(x, y, width, height))


class ScaledCanvas(VectorCommands):
    """Scale an entity's drawing around its origin while retaining canvas queries."""
    def __init__(self, canvas, x, y, scale_x, scale_y):
        self.canvas=canvas
        self.origin_x,self.origin_y=x,y
        self.scale_x,self.scale_y=scale_x,scale_y
        self.adapter=canvas.local(x*(1-scale_x),y*(1-scale_y),scale_x,scale_y)
        self.width,self.height=canvas.width,canvas.height
        self.world_units_per_pixel=canvas.world_units_per_pixel/max(scale_x,scale_y)
        self.x=x+(canvas.x-x)/scale_x
        self.y=y+(canvas.y-y)/scale_y
        self.world_width=canvas.world_width/scale_x
        self.world_height=canvas.world_height/scale_y

    def screen_position(self,x,y):return self.canvas.screen_position(*self.adapter.point(x,y))
    def world_position(self,x,y):
        a,b=self.canvas.world_position(x,y)
        return self.origin_x+(a-self.origin_x)/self.scale_x,self.origin_y+(b-self.origin_y)/self.scale_y
    def screen_pixel(self,x,y,color,alpha=1):self.canvas.screen_pixel(x,y,color,alpha)
    def pixel(self,x,y,color,alpha=1):self.canvas.pixel(*self.adapter.point(x,y),color,alpha)
    def line(self,*args):self.adapter.line(*args)
    def rectangle(self,*args):self.adapter.rectangle(*args)
    def polygon(self,*args):self.adapter.polygon(*args)
    def path(self,*args,**kwargs):self.adapter.path(*args,**kwargs)
    def ellipse(self,*args,**kwargs):self.adapter.ellipse(*args,**kwargs)
    def circle(self,x,y,radius,color,alpha=1):self.adapter.ellipse(x,y,radius,radius,color,alpha)


def draw_entity(game, entity, canvas):
    """Apply authored transforms without changing collision dimensions during play."""
    sx,sy=getattr(entity,"scale_x",1),getattr(entity,"scale_y",1)
    width,height=entity.width,entity.height
    try:
        if sx!=1 or sy!=1:
            canvas=ScaledCanvas(canvas,entity.x,entity.y,sx,sy)
            entity.width,entity.height=width/sx,height/sy
        angle=getattr(entity,"art_rotation",0)
        if angle:
            pivot=getattr(entity,"art_rotation_pivot",(entity.x+entity.width/2,entity.y+entity.height/2))
            canvas=RotatedCanvas(canvas,*pivot,angle)
        timeline=getattr(getattr(entity,"world",None),"timeline",getattr(getattr(game,"dungeon",None),"timeline","moss"))
        name=getattr(entity,"artwork_past" if timeline=="lab" else "artwork_present",None) or getattr(entity,"artwork",None)
        if name:
            import entities
            drawing=getattr(entities,name,None)
            if drawing is not None and getattr(drawing,"_editor_art",False):
                drawing.draw(entity,game,canvas)
            else:entity.draw(game,canvas)
        else:entity.draw(game,canvas)
    finally:
        entity.width,entity.height=width,height


class TerminalOutput:
    """Write only changed complete rows, with periodic full refreshes as repair."""
    def __init__(self, stream=None):
        import re
        self.stream=stream if stream is not None else sys.stdout
        self.row_pattern=re.compile(r"\x1b\[(\d+);1f")
        self.previous={}
        self.last_full=0
        self.force_full=True
        self.console_state=None
        self._enable_vt()

    def _enable_vt(self):
        import os
        if os.name!="nt" or self.stream is not sys.stdout or not self.stream.isatty():return
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.GetStdHandle.argtypes=[wintypes.DWORD]
        kernel.GetStdHandle.restype=wintypes.HANDLE
        kernel.GetConsoleMode.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        kernel.SetConsoleMode.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        handle=kernel.GetStdHandle(-11 & 0xffffffff)
        mode=wintypes.DWORD()
        if kernel.GetConsoleMode(handle,ctypes.byref(mode)):
            if kernel.SetConsoleMode(handle,mode.value|0x0004|0x0008) or kernel.SetConsoleMode(handle,mode.value|0x0004):
                self.console_state=(kernel,handle,mode.value)

    def invalidate(self):
        self.force_full=True
        self.previous={}

    def write(self,frame):
        prefix="\x1b[?2026h\x1b[?7l\x1b[H"
        suffix="\x1b[0m\x1b[?7h\x1b[?2026l"
        if not frame.startswith(prefix) or not frame.endswith(suffix):
            self.stream.write(frame);self.stream.flush();self.invalidate();return
        payload=frame[len(prefix):-len(suffix)]
        matches=list(self.row_pattern.finditer(payload))
        now=time.monotonic()
        full=self.force_full or now-self.last_full>=1.5
        rows={}
        output=["\x1b[?2026h\x1b[?7l"]
        for index,match in enumerate(matches):
            row=int(match.group(1))
            text=payload[match.end():matches[index+1].start() if index+1<len(matches) else len(payload)]
            rows[row]=text
            if full or self.previous.get(row)!=text:
                output.append(f"\x1b[{row};1f\x1b[0m"+text)
        output.append(suffix)
        if len(output)>2:
            self.stream.write("".join(output))
            self.stream.flush()
        self.previous=rows
        self.force_full=False
        if full:self.last_full=now

    def close(self):
        if self.console_state is not None:
            kernel,handle,mode=self.console_state
            kernel.SetConsoleMode(handle,mode)
            self.console_state=None
