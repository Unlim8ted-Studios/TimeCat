"""Shared monitor views, recorded actors and rotating floor geometry."""
import math
import random

from entities import Entity, Player, Rat
from helpers import clamp
from render import lettering
from vector import VectorCommands


class SceneView(VectorCommands):
    """Draw a 100 by 56 scene into a monitor or the full viewport."""
    def __init__(self, canvas, x, y, width, height):
        self.canvas = canvas
        self.adapter = canvas.local(x, y, width / 100, height / 56)
        self.world_units_per_pixel = canvas.world_units_per_pixel / (width / 100)

    def screen_position(self, x, y):
        return self.canvas.screen_position(*self.adapter.point(x, y))

    def screen_pixel(self, *args):
        self.canvas.screen_pixel(*args)

    def pixel(self, x, y, color, alpha=1):
        self.canvas.pixel(*self.adapter.point(x, y), color, alpha)

    def line(self, *args): self.adapter.line(*args)
    def rectangle(self, *args): self.adapter.rectangle(*args)
    def polygon(self, *args): self.adapter.polygon(*args)
    def circle(self, x, y, radius, color, alpha=1): self.adapter.ellipse(x, y, radius, radius, color, alpha)
    def ellipse(self, *args, **kwargs): self.adapter.ellipse(*args, **kwargs)
    def path(self, *args, **kwargs): self.adapter.path(*args, **kwargs)


def mini_spider(canvas, x, y, time, repair=False):
    x = clamp(x, 14, 86)
    for index in range(8):
        side = -1 if index < 4 else 1
        reach = 7 + index % 4 * 2
        foot = (x + side * reach + math.sin(time * 5 + index), y - 6)
        knee = (x + side * reach * .7, y + 2 + math.sin(time * 4 + index))
        canvas.line(x + side * 3, y, *knee, (113, 139, 148))
        canvas.line(*knee, *foot, (113, 139, 148))
    canvas.ellipse(x, y, 5, 4, (89, 117, 127))
    for dx in (-2, 0, 2): canvas.circle(x + dx, y + 1, .45, (96, 226, 220))
    if repair:
        canvas.line(x + 4, y, x + 10, y - 2 + math.sin(time * 9), (177, 190, 194))
        canvas.circle(x + 10, y - 2, .8, (180, 95, 48))


class SurveillanceFilm:
    duration = 22

    def __init__(self, game, scene):
        self.game, self.scene = game, scene
        self.cat = Player(game)
        self.rat = Rat(scene.puzzles, 0, 0, sleeping=False)

    def laboratory(self, view):
        view.rectangle(0, 0, 100, 56, (65, 91, 106))
        for x in range(0, 100, 12):
            view.line(x, 8, x, 50, (90, 119, 131), .5)
        view.rectangle(0, 0, 100, 8, (192, 208, 212))
        view.rectangle(37, 8, 8, 7, (115, 150, 158))
        view.rectangle(63, 8, 30, 17, (80, 116, 130))
        for x in range(66, 92, 5): view.circle(x, 22, .6, (103, 235, 207))
        lettering(view, "NOVEMBER 11", 3, 48, (202, 230, 225), .65)

    def catastrophe(self, view, time):
        t = time
        self.laboratory(view)
        if t < 3:
            mini_spider(view, 77, 14, t, repair=True)
        if 2.5 < t < 3.1:
            view.polygon([(20, 56), (16, 42), (24, 42), (18, 30), (29, 46), (23, 46)], (246, 254, 231))
        if t >= 3:
            for i in range(8):
                fall = max(0, t - 3 - i * .06)
                x, y = 16 + i * 1.6, max(8, 50 - 30 * fall * fall)
                view.rectangle(x, y, 2, 2, (109, 119, 116))
        cat = self.cat
        cat.grounded = True
        cat.sleep_amount = cat.tilt = 0
        if 3 < t < 10:
            cat.x = 21 if t < 4.2 else min(34, 21 + (t - 4.2) * 4)
            cat.y = max(8, 48 - 32 * max(0, t - 3) ** 2)
            cat.velocity_x = 4 if 4.2 < t < 7.5 else 0
            cat.eating_time = 1 if 7.5 < t < 9.5 else 0
            cat.draw(self.game, view)
        if t < 8.4:
            view.circle(41, 16, .8, (166, 248, 213))
        elif t < 9.7:
            p = clamp((t - 8.4) / 1.3, 0, 1)
            view.circle(41 - p * 4, 16 - p * 5, .8 * (1 - .7 * p), (166, 248, 213))
        if t >= 10:
            reduced = getattr(self.game, "preferences", {}).get("reduced_motion", False)
            flash = .16 if reduced else (.36 if math.sin(t * 14) > 0 else .04)
            view.rectangle(0, 8, 100, 48, (177, 19, 23), flash)
            mini_spider(view, 94 - min(25, (t - 10) * 8), 14, t, repair=True)
            running = t < 12.5
            rat_x = -8 + clamp((t - 10) / 2.5, 0, 1) * 67
            frame = ("wake", 0) if running else ("lever", int(t * 6) % 4)
            self.rat.draw(self.game, view, frame=frame,
                          bounds=(rat_x, 8 + (abs(math.sin(t * 12)) * .3 if running else 0), 9, 12))
            for i in range(8):
                lift = max(0, t - 12) * (1 + i % 3)
                x, y = 9 + i * 10, 8 + lift + math.sin(t * 4 + i) * lift * .1
                view.rectangle(x, y, 2.5, 2, (123, 147, 150))
        if 16 < t < 19:
            p = t - 16
            view.circle(76, 20, p * 10, (240, 176, 73), max(0, .6 - p * .2))
            for i in range(16):
                angle = i * math.tau / 16
                view.line(76, 20, 76 + math.cos(angle) * p * 16, 20 + math.sin(angle) * p * 12, (232, 177, 95), .7)
        if t > 17:
            rng = random.Random(int(t * 24))
            for _ in range(int((t - 17) * 22)):
                x, y = rng.randrange(100), rng.randrange(56)
                view.rectangle(x, y, rng.randrange(1, 12), .35, (183, 196, 192), .5)
        if t >= 21:
            view.rectangle(0, 0, 100, 56, (3, 8, 10))

    def return_component(self, view, time):
        self.laboratory(view)
        t = time
        x = 78 if t < 1 else 78 - clamp((t - 1) / 3, 0, 1) * 37
        mini_spider(view, x, 14, t, repair=True)
        if t < 1:
            view.circle(78, 9, .8, (166, 248, 213))
        elif t < 4.5:
            view.circle(x - 3, 13, .8, (166, 248, 213))
        else:
            view.circle(41, 16, .8, (166, 248, 213))
        if t < 4.5:
            view.rectangle(0, 8, 100, 48, (175, 30, 27), .12)

    def peaceful(self, view, time, rat_view=False):
        self.laboratory(view)
        t = time % 12
        spider_x = 20 + t * 4
        mini_spider(view, spider_x, 14, t, repair=t > 9)
        rat_x = 78 - min(t, 8) * 4
        aside = 3 if 5 < t < 8 else 0
        self.rat.draw(self.game, view, frame=("wake", 0), bounds=(rat_x, 8 + aside, 9, 12))


class RotatingIsland(Entity):
    solid = True

    def __init__(self, center_x, floor, width=64):
        super().__init__(center_x - width / 2, floor - 4, width, 4, 4)
        self.cx, self.base_y, self.span = center_x, floor, width
        self.cy, self.angle = floor, 0
        self.enabled = False

    def surface_height(self, x):
        half = self.span * math.cos(self.angle) / 2
        if abs(x - self.cx) > half:
            return None
        return self.cy + math.tan(self.angle) * (x - self.cx)

    def body_overlap(self, x, y, width, height, clearance):
        for index in range(5):
            px = x + .1 + (width - .2) * index / 4
            top = self.surface_height(px)
            if top is not None and y + clearance < top and y + height > top - 4:
                return min(width, max(0, top - y - clearance))
        return 0

    def tick(self, player, time, index, sink=0):
        old = self.surface_height(player.x + player.width / 2)
        carried = self.enabled and player.grounded and old is not None and abs(player.y - old) < .8
        self.angle = math.sin(time * .8 + index * 1.1) * .23
        self.cy = self.base_y - sink
        half = abs(math.cos(self.angle)) * self.span / 2
        self.x, self.width = self.cx - half, half * 2
        vertical = abs(math.sin(self.angle)) * self.span / 2
        self.y, self.height = self.cy - vertical - 4, vertical * 2 + 4
        if carried:
            new = self.surface_height(player.x + player.width / 2)
            if new is not None:
                player.y = new

    def draw(self, game, canvas):
        dx = math.cos(self.angle) * self.span / 2
        dy = math.sin(self.angle) * self.span / 2
        points = [(self.cx - dx, self.cy - dy), (self.cx + dx, self.cy + dy),
                  (self.cx + dx, self.cy + dy - 4), (self.cx - dx, self.cy - dy - 4)]
        canvas.polygon(points, (91, 108, 113))
        canvas.line(*points[0], *points[1], (178, 199, 191))
        for offset in (-16, 0, 16):
            x = self.cx + math.cos(self.angle) * offset
            y = self.cy + math.sin(self.angle) * offset
            canvas.line(x, y, x, y - 3, (49, 65, 68))
