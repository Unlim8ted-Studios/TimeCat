from engine.render.vector import VectorCommands
import math
import random
import shutil
import sys
import time
from functools import lru_cache
from engine.helpers import mix


from engine.render.vector import VectorCommands


@lru_cache(maxsize=16384)
def _blend_pixel(previous,color,alpha):
    """Reuse repeated silk, foliage and particle blends without changing pixels."""
    return mix(previous,color,alpha)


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
                color if alpha == 1 else _blend_pixel(tuple(self.pixels[y][x]),tuple(color),alpha)
            )

    def pixel(self, x, y, color, alpha=1):
        self.screen_pixel(*self.screen_position(x, y), color, alpha)

    def terrain(self,terrain):
        """Rasterize a height field with its authored spans and shade methods.

        The node graph retains all material rules; the engine runs the pixel
        traversal directly rather than evaluating a graph for each coordinate.
        """
        scale=self.world_units_per_pixel
        first=max(0,math.ceil((terrain.bottom-self.y)/scale))
        last=min(self.height,math.ceil((max(y for x,y in terrain.points)-self.y)/scale))
        world_x=[self.x+x*scale for x in range(self.width)]
        surfaces=[terrain.surface(x) for x in world_x]
        for row in range(first,last):
            world_y=self.y+row*scale
            for left,right in terrain.spans(world_y):
                begin=max(0,math.ceil((left-self.x)/scale))
                end=min(self.width,math.ceil((right-self.x)/scale))
                for column in range(begin,end):
                    self.screen_pixel(column,row,terrain.shade(world_x[column],world_y,surfaces[column]))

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
                        colors[previous] = _blend_pixel(previous, tuple(color), alpha)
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

    def ballistic_tiles(self, tiles, age):
        """Draw delayed falling rectangular fragments with viewport culling."""
        right=self.x+self.world_width;top=self.y+self.world_height
        for x,y,width,height,delay,drift,gravity,color in tiles:
            elapsed=max(0,age-delay)
            x+=drift*elapsed;y-=gravity*elapsed*elapsed
            if x+width<self.x or x>right or y<self.y or y-height>top:continue
            self.rectangle(x,y-height,width,height,color)

    def tint(self, color, amount):
        # Grid artwork repeats colors heavily. Blend each distinct color once
        # rather than allocating a channel generator for every screen pixel.
        palette = {pixel: mix(pixel, color, amount) for pixel in
                   {tuple(pixel) for row in self.pixels for pixel in row}}
        self.pixels = [
            [palette[tuple(pixel)] for pixel in row] for row in self.pixels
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
        self._region_state=None
        self._region_applied_offset=(0,0)
        self._region_shake=(0,0)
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

    def create_canvas(self, background, *, world_grid=False, output_size=None):
        width,height=self.viewport_width,self.viewport_height
        units=self.zoom
        if world_grid:
            # Pygame reveals additional world pixels when zooming out. Avoid
            # drawing more samples than the output window can display.
            units=1
            if output_size:
                units=max(1,self.visible_width/max(1,output_size[0]),self.visible_height/max(1,output_size[1]))
            width=max(1,math.ceil(self.visible_width/units))
            height=max(1,math.ceil(self.visible_height/units))
        return Canvas(
            width,
            height,
            self.x + random.uniform(-self.shake_time, self.shake_time) + self._region_shake[0],
            self.y + random.uniform(-self.shake_time, self.shake_time) + self._region_shake[1],
            background,
            world_units_per_pixel=units,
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
    if foreground:
        return draw_solid_material(canvas, bounds, laboratory)
    left, bottom, width, height = bounds
    if width <= 0 or height <= 0:
        return
    face, joint = (
        ((29, 45, 57), (39, 57, 70))
        if laboratory
        else ((19, 31, 25), (28, 42, 34))
    )
    canvas.rectangle(left, bottom, width, height, face)
    # Sparse, world-aligned joints keep the back wall behind the room's objects.
    right, top = left + width, bottom + height
    for row in range(math.floor(bottom / 6), math.ceil(top / 6)):
        y = row * 6
        if not bottom <= y < top:
            continue
        offset = 7 if row % 2 else 0
        first = math.floor((left + offset) / 14)
        last = math.ceil((right + offset) / 14)
        for column in range(first, last):
            if (column * 7 + row * 5) % 4 != 0:
                continue
            x = column * 14 - offset
            start = max(left, x)
            end = min(right, x + 6 + (column + row) % 3)
            if start < end:
                canvas.rectangle(start, y, end - start, min(1, top - y), joint)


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
    columns=[]
    for sx in range(max(0,math.floor(start_x)),min(canvas.width,math.ceil(end_x))):
        wx=canvas.x+(sx+.5)*scale
        if left<=wx<left+width:columns.append((sx,wx%12<rim,left+width-wx<rim,wx-left<rim))
    if not columns:return
    face_tints=[tuple(channel+tint for channel in face) for tint in range(7)]
    direct=getattr(canvas,'pixels',None);row_patterns={}
    for sy in range(max(0,math.floor(start_y)),min(canvas.height,math.ceil(end_y))):
        wy=canvas.y+(sy+.5)*scale
        if not bottom<=wy<bottom+height:continue
        panel_y=wy%6
        row_color=seam if panel_y<rim else highlight if panel_y>6-rim else face_tints[(math.floor(wy/6)*3)%7]
        upper=bottom+height-wy<rim;lower=wy-bottom<rim
        row=direct[sy] if direct is not None else None
        if row is not None:
            # Tall past-room walls repeat a handful of panel rows. Build each
            # pattern once, then copy the row in C instead of shading every
            # world pixel in Python on every frame.
            key=(row_color,upper,lower);pattern=row_patterns.get(key)
            if pattern is None:
                pattern=[highlight if upper or right_edge else seam if lower or left_edge or joint else row_color for _,joint,right_edge,left_edge in columns]
                row_patterns[key]=pattern
            first=columns[0][0];row[first:first+len(pattern)]=pattern
            continue
        for sx,joint,right_edge,left_edge in columns:
            color=highlight if upper or right_edge else seam if lower or left_edge or joint else row_color
            if row is not None:row[sx]=color
            else:canvas.screen_pixel(sx,sy,color)


def draw_dirt(canvas, bounds):
    if hasattr(canvas, "dirt"):
        return canvas.dirt(bounds)
    from engine.render.dirt_texture import color_at
    left, bottom, width, height = bounds
    sx, sy = canvas.screen_position(left, bottom)
    ex, ey = canvas.screen_position(left + width, bottom + height)
    for y in range(max(0, math.floor(sy)), min(canvas.height, math.ceil(ey))):
        for x in range(max(0, math.floor(sx)), min(canvas.width, math.ceil(ex))):
            wx, wy = canvas.world_position(x, y)
            color = color_at(wx,wy)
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
    from engine.render.lighting import apply_archive
    apply_archive(canvas,scene,game,sources,past)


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
    from engine.entities import Rat, Player
    return {**Rat.frame_metadata, **Player.frame_metadata}[name]


def draw_artwork(canvas, name, index, x, y, width, height):
    from engine.entities import Rat, Player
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
    if type(entity).__name__ in getattr(canvas,'visual_replacements',()):return
    if id(entity) in getattr(canvas,'painterly_hidden_entities',()):return
    if getattr(entity,'material',None)=='dirt' and not getattr(entity,'tunnel_dirt',False):
        from engine.render.dirt_blocks import draw
        draw(canvas,entity);return
    if getattr(entity,'polygon_points',None):
        from engine.polygon_solids import draw
        timeline=getattr(getattr(entity,'world',None),'timeline','moss')
        draw(canvas,entity,timeline=='lab');return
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
        variant=getattr(entity,'artwork_variant',None)
        if variant:
            import engine.entities as entities
            owner=getattr(entities,getattr(entity,'artwork_definition',''),type(entity))
            resource=getattr(owner,'_artwork_resources',{}).get(variant)
            if resource is not None:
                from engine.content.vector_artwork import draw
                from types import SimpleNamespace
                bounds=SimpleNamespace(x=entity.x,y=entity.y,width=getattr(entity,'art_width',entity.width),height=getattr(entity,'art_height',entity.height))
                draw(canvas,resource,getattr(entity,'frame',0),bounds,timeline)
                return
        if getattr(entity,"slippery",False):
            draw_slippery_surface(canvas,(entity.x,entity.y,entity.width,entity.height))
            return
        if name:
            import engine.entities as entities
            drawing=getattr(entities,name,None)
            if drawing is not None and getattr(drawing,'_asset_entry',None):
                from engine.content.drawing import sprite
                sprite(canvas,name,getattr(entity,'frame',0),(entity.x,entity.y),(getattr(entity,'art_width',entity.width),getattr(entity,'art_height',entity.height)),game=game)
            elif drawing is not None and getattr(drawing,"_editor_art",False):
                drawing.draw(entity,game,canvas)
            else:entity.draw(game,canvas)
        else:
            native=getattr(entity,'_graph_native_callbacks',{}).get('draw')
            if native is not None:native(entity,game=game,canvas=canvas)
            else:entity.draw(game,canvas)
    finally:
        entity.width,entity.height=width,height




def draw_slippery_surface(canvas, bounds):
    """Smooth blue glazed panels with bright, diagonal reflection bands."""
    x,y,w,h=bounds
    canvas.rectangle(x,y,w,h,(74,123,144))
    canvas.line(x,y+h,x+w,y+h,(193,237,243))
    canvas.line(x,y,x,y+h,(133,202,218))
    for offset in range(2,math.ceil(w),6):
        span=min(2,w-offset,h)
        if span>0:canvas.line(x+offset,y+h-span,x+offset+span,y+h,(147,209,224))
