"""Full-window Pygame renderer. Shapes are projected directly to display pixels.

Run tools/full_resolution.cmd --scene dungeon, or python pygame_full.py.
The terminal Canvas and its small pixel buffer are not used by this backend.
"""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import math
import os
import random
from collections import OrderedDict
from engine.helpers import clamp, mix


class ArtworkCache:
    """Render individual original SVG frames at their actual on-screen size."""

    def __init__(self, pygame):
        self.pg = pygame
        self.cache = OrderedDict()
        self.lights = OrderedDict()
        self.fonts = {}
        self.monitors = OrderedDict()

    def get(self, name, index, height):
        from render import draw_artwork, artwork_metadata
        from types import SimpleNamespace

        height = max(1, round(height))
        key = (name, index, height)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        data = artwork_metadata(name)
        width = max(1, round(data["aspect"] * height))
        surface = self.pg.Surface((width, height), self.pg.SRCALPHA)
        camera = SimpleNamespace(
            x=0, y=0, shake_time=0, visible_width=width / height, visible_height=1
        )
        canvas = NativeCanvas(self.pg, surface, camera, self)
        draw_artwork(canvas, name, index, 0, 0, width / height, 1)
        self.cache[key] = surface
        if len(self.cache) > 48:
            self.cache.popitem(last=False)
        return surface


from render.vector import VectorCommands


class NativeCanvas(VectorCommands):
    """Canvas-compatible commands backed by native Pygame drawing, not a world grid."""

    def __init__(self, pygame, surface, camera, artwork):
        import pygame.gfxdraw

        self.pg = pygame
        self.gfx = pygame.gfxdraw
        self.surface = surface
        self.artwork = artwork
        self.width, self.height = surface.get_size()
        self.x = camera.x + random.uniform(-camera.shake_time, camera.shake_time)
        self.y = camera.y + random.uniform(-camera.shake_time, camera.shake_time)
        self.world_width = camera.visible_width
        self.world_height = camera.visible_height
        self.scale = self.width / self.world_width
        self.world_units_per_pixel = 1 / self.scale
        # Every world shape shares one integer screen translation. Fractional
        # camera offsets must not change individual lines' AA coverage.
        self.pixel_origin_x = math.floor(self.x * self.scale + 0.5)
        self.pixel_origin_y = math.floor(self.y * self.scale + 0.5)
        self.x = self.pixel_origin_x / self.scale
        self.y = self.pixel_origin_y / self.scale
        self.bend = None
        self.fonts = artwork.fonts
        self.light_cache = artwork.lights

    def clear(self, color):
        self.surface.fill(color)

    def screen_position(self, x, y):
        return (
            x * self.scale - self.pixel_origin_x,
            y * self.scale - self.pixel_origin_y,
        )

    def world_position(self, x, y):
        return (self.x + x / self.scale, self.y + y / self.scale)

    def project(self, x, y):
        if self.bend is not None:
            px, py, ground, radius, amount = self.bend
            angle = (x - px) / radius
            distance = radius + y - ground
            x = x + (px + math.sin(angle) * distance - x) * amount
            y = y + (py + math.cos(angle) * distance - y) * amount
        sx, sy = self.screen_position(x, y)
        return sx, self.height - sy

    def _paint(self, bounds, color, alpha, draw):
        if alpha <= 0:
            return
        bounds = self.pg.Rect(
            math.floor(bounds[0]) - 2,
            math.floor(bounds[1]) - 2,
            max(1, math.ceil(bounds[2]) + 4),
            max(1, math.ceil(bounds[3]) + 4),
        ).clip(self.surface.get_rect())
        if not bounds.width or not bounds.height:
            return
        if alpha >= 0.999:
            draw(self.surface, color, 0, 0)
        else:
            layer = self.pg.Surface(bounds.size, self.pg.SRCALPHA)
            draw(layer, (*color, round(clamp(alpha, 0, 1) * 255)), bounds.x, bounds.y)
            self.surface.blit(layer, bounds.topleft)

    def polygon(self, points, color, alpha=1):
        if len(points) < 3:
            return
        projected = [self.project(x, y) for x, y in points]
        left = min(p[0] for p in projected)
        top = min(p[1] for p in projected)
        width = max(p[0] for p in projected) - left
        height = max(p[1] for p in projected) - top

        def draw(surface, paint, ox, oy):
            vertices = [(round(x - ox), round(y - oy)) for x, y in projected]
            self.pg.draw.polygon(surface, paint, vertices)
            if all(abs(x) < 32000 and abs(y) < 32000 for x, y in vertices):
                self.gfx.aapolygon(surface, vertices, paint)

        self._paint((left, top, width, height), color, alpha, draw)

    def stroke_path(self, points, color, alpha=1, stroke_width=1):
        if len(points)<2:return
        projected=[self.project(x,y) for x,y in points]
        width=max(1,round(stroke_width*self.scale))
        left,top=min(x for x,y in projected)-width,min(y for x,y in projected)-width
        right,bottom=max(x for x,y in projected)+width,max(y for x,y in projected)+width
        def draw(surface,paint,ox,oy):
            vertices=[(round(x-ox),round(y-oy)) for x,y in projected]
            self.pg.draw.lines(surface,paint,False,vertices,width)
            if width>1:
                for point in vertices:self.pg.draw.circle(surface,paint,point,width//2)
        self._paint((left,top,right-left,bottom-top),color,alpha,draw)

    def gradient_polygon(self, points, color, alpha=1):
        # Internal gradient bands share edges. Antialiasing each edge onto an
        # alpha surface punches transparent seams through adjacent bands.
        if len(points) < 3:return
        projected=[self.project(x,y) for x,y in points]
        left,top=min(x for x,y in projected),min(y for x,y in projected)
        right,bottom=max(x for x,y in projected),max(y for x,y in projected)
        def draw(surface,paint,ox,oy):
            self.pg.draw.polygon(surface,paint,[(round(x-ox),round(y-oy)) for x,y in projected])
        self._paint((left,top,right-left,bottom-top),color,alpha,draw)

    def polyline(self, points, color, alpha=1):
        if len(points) < 2:
            return
        projected = [self.project(x, y) for x, y in points]
        left = min(x for x, y in projected)
        top = min(y for x, y in projected)
        width = max(x for x, y in projected) - left
        height = max(y for x, y in projected) - top

        def draw(surface, paint, ox, oy):
            self.pg.draw.aalines(
                surface, paint, False, [(x - ox, y - oy) for x, y in projected]
            )

        self._paint((left, top, width, height), color, alpha, draw)

    def rectangle(self, x, y, width, height, color, alpha=1):
        if width <= 0 or height <= 0:
            return
        if self.bend is not None:
            return self.polygon(
                [(x, y), (x + width, y), (x + width, y + height), (x, y + height)],
                color,
                alpha,
            )
        sx, sy = self.project(x, y + height)
        native_width, native_height = max(1, width * self.scale), max(
            1, height * self.scale
        )

        # Pygame truncates float rectangles toward zero, which shifts seams
        # differently at the left edge. Quantize both edges consistently.
        left, top = math.floor(sx + 1e-8), math.floor(sy + 1e-8)
        right = max(left + 1, math.floor(sx + native_width + 1e-8))
        bottom = max(top + 1, math.floor(sy + native_height + 1e-8))

        def draw(surface, paint, ox, oy):
            self.pg.draw.rect(
                surface, paint, (left - ox, top - oy, right - left, bottom - top)
            )

        self._paint((left, top, right - left, bottom - top), color, alpha, draw)

    def line(self, x, y, end_x, end_y, color, alpha=1):
        first = self.project(x, y)
        last = self.project(end_x, end_y)
        weight = max(1, round(self.scale * 0.12))
        bounds = (
            min(first[0], last[0]) - weight,
            min(first[1], last[1]) - weight,
            abs(first[0] - last[0]) + weight * 2,
            abs(first[1] - last[1]) + weight * 2,
        )

        def draw(surface, paint, ox, oy):
            a = (first[0] - ox, first[1] - oy)
            b = (last[0] - ox, last[1] - oy)
            if weight == 1:
                self.pg.draw.aaline(surface, paint, a, b)
            else:
                self.pg.draw.line(surface, paint, a, b, weight)

        self._paint(bounds, color, alpha, draw)

    def circle(self, x, y, radius, color, alpha=1):
        if radius <= 0:
            return
        if self.bend is not None:
            return self.polygon(
                [
                    (
                        x + math.cos(i * math.tau / 48) * radius,
                        y + math.sin(i * math.tau / 48) * radius,
                    )
                    for i in range(48)
                ],
                color,
                alpha,
            )
        sx, sy = self.project(x, y)
        r = max(1, radius * self.scale)

        def draw(surface, paint, ox, oy):
            self.pg.draw.ellipse(
                surface, paint, (sx - r - ox, sy - r - oy, r * 2, r * 2)
            )
            if r < 16000:
                self.gfx.aaellipse(
                    surface, round(sx - ox), round(sy - oy), round(r), round(r), paint
                )

        self._paint((sx - r, sy - r, r * 2, r * 2), color, alpha, draw)

    def pixel(self, x, y, color, alpha=1):
        self.circle(x, y, max(0.12, 1 / self.scale), color, alpha)

    def screen_pixel(self, x, y, color, alpha=1):
        wx, wy = self.world_position(x, y)
        self.pixel(wx, wy, color, alpha)

    def tint(self, color, amount):
        if amount <= 0:
            return
        layer = self.pg.Surface(self.surface.get_size(), self.pg.SRCALPHA)
        layer.fill((*color, round(clamp(amount, 0, 1) * 255)))
        self.surface.blit(layer, (0, 0))

    def distort_rows(self, time, strength=1):
        source = self.surface.copy()
        for y in range(0, self.height, 3):
            offset = round(
                math.sin(y * 0.06 - time * 18)
                * (1.5 + math.sin(time * 9))
                * self.scale
                * strength
                * 0.6
            )
            self.surface.blit(source, (offset, y), (0, y, self.width, 3))

    def text_world(self, text, x, y, color, scale=0.6):
        size = max(8, round(scale * self.scale * 5))
        if size not in self.fonts:
            self.fonts[size] = self.pg.font.Font(None, size)
        image = self.fonts[size].render(text, True, color)
        sx, sy = self.project(x, y)
        self.surface.blit(image, (sx, sy - image.get_height()))

    def sprite_world(self, name, index, center_x, floor_y, height=17):
        from render import draw_artwork, artwork_metadata

        frame = artwork_metadata(name)
        width = height * frame["aspect"]
        return draw_artwork(
            self,
            name,
            index,
            center_x - width * frame["anchor_x"],
            floor_y - height * (1 - frame["anchor_y"]),
            width,
            height,
        )

    def sprite_screen(self, name, index, left, bottom, width, height):
        image = self.artwork.get(name, index, height)
        image = self.pg.transform.smoothscale(
            image, (max(1, round(width)), max(1, round(height)))
        )
        self.surface.blit(image, (round(left), round(self.height - bottom - height)))

    def masonry(self, bounds, laboratory=False, foreground=False):
        left, bottom, width, height = bounds
        if width <= 0 or height <= 0:
            return
        if self.bend is not None:
            return self.rectangle(
                left,
                bottom,
                width,
                height,
                (180, 199, 205) if laboratory else (99, 114, 111),
            )
        a = self.project(left, bottom + height)
        b = self.project(left + width, bottom)
        clip = self.pg.Rect(
            math.floor(a[0]),
            math.floor(a[1]),
            math.ceil(b[0] - a[0]) + 1,
            math.ceil(b[1] - a[1]) + 1,
        ).clip(self.surface.get_rect())
        if not clip.width or not clip.height:
            return
        original_clip = self.surface.get_clip()
        self.surface.set_clip(clip)
        try:
            cell_width, cell_height = (12, 6) if foreground else (8, 4)
            seam = (
                (117, 142, 154)
                if laboratory and foreground
                else (
                    (52, 67, 71)
                    if foreground
                    else (28, 44, 57) if laboratory else (13, 24, 20)
                )
            )
            face = (
                (201, 218, 225)
                if laboratory and foreground
                else (
                    (103, 115, 116)
                    if foreground
                    else (39, 61, 74) if laboratory else (26, 40, 32)
                )
            )
            self.rectangle(left, bottom, width, height, seam)
            mortar = max(0.24, 1.5 / self.scale)
            for row in range(
                math.floor(max(bottom, self.y) / cell_height),
                math.ceil(
                    min(bottom + height, self.y + self.world_height) / cell_height
                ),
            ):
                offset = 0 if foreground else (4 if row % 2 else 0)
                y = row * cell_height
                for column in range(
                    math.floor((max(left, self.x) + offset) / cell_width) - 1,
                    math.ceil(
                        (min(left + width, self.x + self.world_width) + offset)
                        / cell_width
                    )
                    + 1,
                ):
                    x = column * cell_width - offset
                    tint = (column * 17 + row * 13) % 7
                    self.rectangle(
                        x + mortar / 2,
                        y + mortar / 2,
                        cell_width - mortar,
                        cell_height - mortar,
                        tuple(min(255, c + tint) for c in face),
                    )
                    if foreground:
                        self.line(
                            x + 0.15,
                            y + cell_height - 0.16,
                            x + cell_width - 0.15,
                            y + cell_height - 0.16,
                            (228, 239, 242) if laboratory else (159, 175, 165),
                        )
            if foreground:
                self.line(
                    left,
                    bottom + height,
                    left + width,
                    bottom + height,
                    (231, 242, 243) if laboratory else (167, 183, 167),
                )
        finally:
            self.surface.set_clip(original_clip)

    def dirt(self, bounds):
        left, bottom, width, height = bounds
        self.rectangle(left, bottom, width, height, (65, 46, 32))
        generator = random.Random(round(left * 91 + bottom * 27))
        for _ in range(min(18, max(1, round(width * height / 12)))):
            x = left + generator.random() * width
            y = bottom + generator.random() * height
            self.circle(x, y, 0.05 + generator.random() * 0.12, (94, 77, 51), 0.7)

    def water(self, game):
        points = []
        for index in range(math.ceil(self.world_width / 0.4) + 1):
            x = self.x + index * 0.4
            y = game.water_level + math.sin(x * 0.3 + game.elapsed_time * 3) * 0.65
            points.append((x, y))
        self.polygon(
            [(self.x, self.y)] + points + [(self.x + self.world_width, self.y)],
            (27, 105, 143),
            0.42,
        )
        for a, b in zip(points, points[1:]):
            self.line(*a, *b, (133, 211, 222), 0.75)

    def terrain(self, terrain):
        points = (
            [(terrain.points[0][0], terrain.bottom)]
            + terrain.points
            + [(terrain.points[-1][0], terrain.bottom)]
        )
        self.polygon(points, (76, 58, 42))
        for index, (x, y) in enumerate(terrain.points[:-1]):
            end_x, end_y = terrain.points[index + 1]
            self.polygon(
                [(x, y), (end_x, end_y), (end_x, end_y - 2.5), (x, y - 2.5)],
                (150, 121, 76) if terrain.points[0][0] >= 570 else (112, 91, 57),
            )
            self.line(
                x,
                y,
                end_x,
                end_y,
                (210, 183, 123) if terrain.points[0][0] >= 570 else (108, 144, 69),
            )

    def planet(self, planet):
        center_x = self.x + self.world_width / 2
        center_y = self.y + self.world_height / 2
        x = center_x + (planet.x - center_x) * planet.parallax
        y = center_y + (planet.y - center_y) * planet.parallax
        radius = planet.radius
        self.circle(
            x,
            y,
            radius * 1.035,
            (126, 94, 188) if planet.purple else (78, 148, 197),
            0.15,
        )
        if radius * self.scale > max(self.width, self.height) * 1.5:
            self.circle(
                x, y, radius, (77, 49, 124) if planet.purple else (46, 109, 157)
            )
            return
        diameter = max(4, math.ceil(radius * self.scale * 2))
        layer = self.pg.Surface((diameter, diameter), self.pg.SRCALPHA)
        r = diameter / 2
        self.pg.draw.ellipse(
            layer, (87, 49, 142) if planet.purple else (39, 110, 164), layer.get_rect()
        )
        generator = random.Random(77)
        for i in range(12):
            cx = generator.uniform(-0.8, 0.8)
            cy = generator.uniform(-0.8, 0.8)
            size = generator.uniform(0.13, 0.37)
            points = []
            for j in range(24):
                angle = j * math.tau / 24
                extent = size * (1 + 0.25 * math.sin(j * 1.7 + i))
                points.append(
                    (
                        r + (cx + math.cos(angle) * extent) * r,
                        r + (cy + math.sin(angle) * extent) * r,
                    )
                )
            color = (
                (146 + i % 3 * 12, 91 + i % 3 * 9, 174 + i % 3 * 7)
                if planet.purple
                else (91 + i % 3 * 12, 150 + i % 3 * 8, 100)
            )
            self.pg.draw.polygon(layer, color, points)
        mask = self.pg.Surface(layer.get_size(), self.pg.SRCALPHA)
        self.pg.draw.ellipse(mask, (255, 255, 255, 255), mask.get_rect())
        layer.blit(mask, (0, 0), special_flags=self.pg.BLEND_RGBA_MULT)
        sx, sy = self.project(x, y)
        self.surface.blit(layer, (round(sx - r), round(sy - r)))

    def monitor(self, item, game):
        x, y = item.x, item.y
        self.rectangle(x, y, 12, 9, (43, 55, 62))
        self.rectangle(x + 1, y + 2, 10, 6, (4, 9, 12))
        if game.dungeon.timeline == "lab":
            self.text_world("OK", x + 2, y + 3, (112, 187, 165), 0.6)
        elif item.seed % 3:
            sx, sy = self.project(x + 1, y + 8)
            width, height = max(1, round(10 * self.scale)), max(
                1, round(6 * self.scale)
            )
            if self.pg.Rect(sx, sy, width, height).colliderect(self.surface.get_rect()):
                key = (width, height, item.seed)
                cache = self.artwork.monitors
                if key not in cache:
                    noise = random.Random(item.seed).randbytes(width * height)
                    data = bytes(
                        channel for value in noise for channel in (value, value, value)
                    )
                    cache[key] = self.pg.image.frombuffer(
                        data, (width, height), "RGB"
                    ).copy()
                    if len(cache) > 12:
                        cache.popitem(last=False)
                noise = cache[key]
                shift = int(game.elapsed_time * 117 + item.seed * 31) % height
                clip = self.surface.get_clip()
                self.surface.set_clip(self.pg.Rect(sx, sy, width, height).clip(clip))
                self.surface.blit(noise, (sx, sy - shift))
                self.surface.blit(noise, (sx, sy + height - shift))
                self.surface.set_clip(clip)
                self.line(x + 1, y + 1, x + 9, y + 8, (37, 46, 48))
        else:
            self.line(x + 1, y + 7, x + 9, y + 2, (101, 119, 115))
            self.line(x + 5, y + 5, x + 2, y + 2, (101, 119, 115))
        self.pixel(x + 10, y + 1, (83, 128, 83))

    def _radial(self, radius):
        radius = max(2, min(round(radius), 2000))
        if radius not in self.light_cache:
            image = self.pg.Surface((radius * 2, radius * 2))
            image.fill((0, 0, 0))
            for r in range(radius, 0, -1):
                value = round((1 - r / radius) ** 1.5 * 255)
                self.pg.draw.circle(image, (value, value, value), (radius, radius), r)
            self.light_cache[radius] = image
            if len(self.light_cache) > 12:
                self.light_cache.popitem(last=False)
        return self.light_cache[radius]

    def archive_lighting(self, scene, game):
        ambient = round(255 * (0.30 if scene.timeline == "lab" else 0.065))
        # Lighting is a smooth field, independent of geometry resolution.
        # Compute it at quarter size; keep every game shape at native resolution.
        factor = 0.25
        mask = self.pg.Surface(
            (
                max(1, math.ceil(self.width * factor)),
                max(1, math.ceil(self.height * factor)),
            )
        )
        mask.fill((ambient, ambient, ambient))

        def light(x, y, radius, strength):
            if (
                x + radius < self.x
                or x - radius > self.x + self.world_width
                or y + radius < self.y
                or y - radius > self.y + self.world_height
            ):
                return
            sx, sy = self.project(x, y)
            sx, sy = sx * factor, sy * factor
            texture = self._radial(round(radius * self.scale * factor / 2) * 2).copy()
            value = round(clamp(strength, 0, 1) * 255)
            texture.fill((value, value, value), special_flags=self.pg.BLEND_RGB_MULT)
            mask.blit(
                texture,
                (
                    round(sx - texture.get_width() / 2),
                    round(sy - texture.get_height() / 2),
                ),
                special_flags=self.pg.BLEND_RGB_MAX,
            )

        for item in scene.decorations:
            if (
                item.enabled
                and item.kind == "monitor"
                and scene.timeline != "lab"
                and item.seed % 3
            ):
                light(
                    item.x + 6,
                    item.y + 5,
                    22,
                    0.75 + 0.25 * math.sin(game.elapsed_time * 37 + item.seed),
                )
            if item.enabled and item.kind == "flashlight":
                light(item.x, item.y, 7, 0.45)
        player = game.player
        light(
            player.x + 2,
            player.y + 2,
            12 if scene.flashlight_swallow > 0 else 9,
            0.8 if scene.flashlight_swallow > 0 else 0.32,
        )
        if scene.flashlight and scene.flashlight_on:
            cone = self.pg.Surface(mask.get_size())
            cone.fill((0, 0, 0))
            cx, cy = self.project(player.x + 2, player.y + 3)
            cx, cy = cx * factor, cy * factor
            for px in range(mask.get_width()):
                distance = (px - cx) * player.facing_direction / (self.scale * factor)
                if 0 < distance < 65:
                    value = round((1 - distance / 70) * 242)
                    extent = (distance * 0.6 + 2) * self.scale * factor
                    self.pg.draw.line(
                        cone,
                        (value, value, value),
                        (px, round(cy - extent)),
                        (px, round(cy + extent)),
                    )
            mask.blit(cone, (0, 0), special_flags=self.pg.BLEND_RGB_MAX)
        if scene.lights_on:
            start = self.project(scene.return_rat.x - 42, self.y)[0] * factor
            self.pg.draw.rect(
                mask,
                (255, 255, 255),
                (max(0, start), 0, mask.get_width(), mask.get_height()),
            )
        self.surface.blit(
            self.pg.transform.smoothscale(mask, self.surface.get_size()),
            (0, 0),
            special_flags=self.pg.BLEND_RGB_MULT,
        )

    def eruption(self, sequence, game):
        from entities import Earth
        from levels.level1 import smoothstep, _SpriteCanvas

        darkness = smoothstep((game.camera.zoom - 1) / 6)
        self.clear(mix((65, 112, 125), (5, 7, 18), darkness))
        for i, (x, y) in enumerate(sequence.stars):
            self.pixel(x, y, (157, 177, 216), darkness * (0.3 + i % 4 * 0.15))
        view = sequence.purple_view(game, self)
        px, py = self.world_position(*view[:2])
        self.planet(
            Earth(
                px,
                py,
                parallax=1,
                radius=view[2] * self.world_units_per_pixel,
                purple=True,
            )
        )
        destruction = smoothstep((sequence.time - sequence.EXPLOSION_TIME) / 1.7)
        if destruction < 1:
            original = self.surface
            home = self.pg.Surface(original.get_size(), self.pg.SRCALPHA)
            self.surface = home
            self.planet(
                Earth(
                    sequence.planet_x,
                    sequence.planet_y,
                    parallax=1,
                    radius=sequence.planet_radius,
                    purple=False,
                )
            )
            amount = 1 if sequence.time >= 8 else smoothstep((game.camera.zoom - 1) / 8)
            self.bend = (
                sequence.planet_x,
                sequence.planet_y,
                sequence.ground_y,
                sequence.planet_radius,
                amount,
            )
            game._draw_entities(self, include_particles=False)
            self.bend = None
            self.surface = original
            home.set_alpha(round(255 * (1 - destruction)))
            original.blit(home, (0, 0))
        if 2 < sequence.time < 9.3:
            expansion = smoothstep((sequence.time - 2) / 4)
            width = 2 + 10 * expansion
            for multiplier, color, alpha in [
                (5, (79, 156, 241), 0.13),
                (2.5, (149, 225, 255), 0.35),
                (1, (255, 255, 247), 1),
            ]:
                self.rectangle(
                    sequence.x - width * multiplier / 2,
                    sequence.y,
                    width * multiplier,
                    max(0, self.y + self.world_height - sequence.y),
                    color,
                    alpha,
                )
            self.circle(sequence.x, sequence.y, width * 1.5, (231, 250, 255), 0.45)
        if sequence.explosion is not None:
            for particle in sequence.explosion.visible_particles(self):
                particle.draw(game, self)
            age = sequence.time - sequence.EXPLOSION_TIME
            radius = sequence.planet_radius * (1 + age * 0.7)
            points = [
                (
                    sequence.planet_x + math.cos(i * math.tau / 96) * radius,
                    sequence.planet_y + math.sin(i * math.tau / 96) * radius,
                )
                for i in range(97)
            ]
            for a, b in zip(points, points[1:]):
                self.line(*a, *b, (241, 210, 168), max(0, 0.7 - age * 0.18))
            self.tint((255, 250, 230), max(0, 1 - abs(age - 0.3) / 0.2) * 0.9)
        if sequence.time >= sequence.FLIGHT_TIME:
            progress = smoothstep((sequence.time - sequence.FLIGHT_TIME) / 8.5)
            sx = -80 + (view[0] + 80) * progress
            sy = view[1] + math.sin(progress * math.pi) * self.scale * 2
            x, y = self.world_position(sx, sy)
            size = 1 - 0.95 * smoothstep((progress - 0.65) / 0.35)
            sequence.cat.x, sequence.cat.y = x - 2, y - 1
            sequence.cat.tilt = math.sin(sequence.time * 3) * 0.12 + 0.15
            if size > 0.07:
                sequence.cat.draw(game, _SpriteCanvas(self, x, y, size))
        self.tint((2, 5, 3), smoothstep((sequence.time - 17.6) / 0.9))


def run(scene="forest", width=1280, height=720, view_width=100, max_frames=None, show_title=False):
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    try:
        import pygame
    except ImportError as error:
        raise SystemExit(
            "Run tools/full_resolution.cmd, or install pygame in your Python environment."
        ) from error
    from render.render_pygame import PygameInput, PygameRenderer, create_game

    pygame.display.init()
    pygame.font.init()
    try:
        from content.assets import set_window_icon
        set_window_icon(pygame)
        screen = pygame.display.set_mode((width, height), pygame.RESIZABLE)
        pygame.display.set_caption("TimeCat")
        artwork = ArtworkCache(pygame)
        renderer = PygameRenderer(pygame, screen)
        renderer.art_surfaces = {
            name: artwork.get(name, 0, 64) for name in ("avatar", "player_avatar")
        }
        from UI.title_screen import pygame_title,configure_game
        choice=pygame_title(pygame,screen) if show_title and max_frames is None else None
        if show_title and max_frames is None and choice is None:return
        while choice and choice.get('action')=='editor':
            from editor.native import run_in_window
            result=run_in_window(pygame,screen)
            if result is not None:return
            choice=pygame_title(pygame,pygame.display.get_surface())
            if choice is None:return
        screen=pygame.display.get_surface();renderer.screen=screen
        keyboard = PygameInput(pygame)
        viewport_height = max(
            1, height - renderer.HEADER_HEIGHT - renderer.FOOTER_HEIGHT
        )
        game = create_game(
            keyboard, view_width, view_width * viewport_height / width, scene
        )
        configure_game(game,choice)
        clock = pygame.time.Clock()
        accumulator = 0
        pending = set()
        paused = False
        running = True
        frames = 0
        frame_surface = None
        while running:
            elapsed = min(0.15, clock.tick(getattr(game,"preferences",{}).get("fps",60)) / 1000)
            events = pygame.event.get()
            step = False
            for event in events:
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    screen = pygame.display.set_mode(
                        (max(640, event.w), max(360, event.h)), pygame.RESIZABLE
                    )
                    renderer.screen = screen
                    frame_surface = None
                elif event.type == pygame.WINDOWFOCUSLOST:
                    paused = True
                    keyboard.clear()
                    pending.clear()
                elif event.type == pygame.KEYDOWN and not getattr(
                    event, "repeat", False
                ):
                    if event.key in (pygame.K_ESCAPE, pygame.K_x):
                        running = False
                    elif event.key == pygame.K_p:
                        paused = not paused
                        pending.clear()
                    elif event.key == pygame.K_PERIOD:
                        paused = True
                        step = True
                    elif event.key in (pygame.K_F1, pygame.K_F2, pygame.K_F3):
                        game = create_game(
                            keyboard,
                            view_width,
                            game.camera.viewport_height,
                            {
                                pygame.K_F1: "forest",
                                pygame.K_F2: "collapse",
                                pygame.K_F3: "dungeon",
                            }[event.key],
                        )
                        accumulator = 0
                        pending.clear()
                        paused = False
                        frame_surface = None
            if not running:
                break
            viewport = pygame.Rect(
                0,
                renderer.HEADER_HEIGHT,
                screen.get_width(),
                screen.get_height() - renderer.HEADER_HEIGHT - renderer.FOOTER_HEIGHT,
            )
            game.camera.viewport_width = view_width
            game.camera.viewport_height = view_width * viewport.height / viewport.width
            keyboard.update(events)
            mx, my = pygame.mouse.get_pos()
            keyboard.mouse_world = (
                (
                    game.camera.x + mx / viewport.width * game.camera.visible_width,
                    game.camera.y
                    + (viewport.bottom - my)
                    / viewport.height
                    * game.camera.visible_height,
                )
                if pygame.mouse.get_focused() and viewport.collidepoint(mx, my)
                else None
            )
            if not paused or step:
                pending.update(keyboard.pressed_keys)
            if paused:
                accumulator = 0
                if step:
                    game.update(1 / 120, pending)
                    pending.clear()
            else:
                accumulator += elapsed
                while accumulator >= 1 / 120:
                    game.update(1 / 120, pending)
                    pending.clear()
                    accumulator -= 1 / 120
            if frame_surface is None or not paused or step:
                frame_surface = pygame.Surface(viewport.size)
                canvas = NativeCanvas(pygame, frame_surface, game.camera, artwork)
                _, hint = game.render_frame(canvas)
            screen.fill((10, 16, 17))
            screen.blit(frame_surface, viewport.topleft)
            renderer.viewport = viewport
            screen.blit(
                renderer.font.render(
                    f"ASCIICat | FULL RESOLUTION | {game.stage.upper()} | {clock.get_fps():.0f} FPS",
                    True,
                    (198, 248, 132),
                ),
                (12, 7),
            )
            screen.blit(
                renderer.small_font.render(
                    "F1 house   F2 collapse   F3 dungeon   P pause   . step   Esc/X exit",
                    True,
                    (167, 187, 181),
                ),
                (12, 31),
            )
            screen.blit(
                renderer.small_font.render(hint, True, (216, 225, 204)),
                (12, screen.get_height() - 27),
            )
            renderer._popup(game)
            if paused:
                screen.blit(
                    renderer.font.render(
                        "PAUSED - P resume / . step", True, (246, 226, 169)
                    ),
                    (screen.get_width() - 245, 8),
                )
            pygame.display.flip()
            frames += 1
            if max_frames is not None and frames >= max_frames:
                break
    finally:
        pygame.quit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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
        ),
        default=None,
    )
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--view-width", type=float, default=100)
    options = parser.parse_args()
    if options.width < 640 or options.height < 360 or options.view_width <= 0:
        parser.error("Use a window at least 640 x 360 and a positive view width.")
    run(options.scene or "forest", options.width, options.height, options.view_width,show_title=options.scene is None)


if __name__ == "__main__":
    main()
