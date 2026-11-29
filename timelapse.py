"""A trapped cat searches, scratches, tires and sleeps as the room ages."""

import math

from collisions import horizontal_limit, support_height
from entities import Decoration, Tail
from helpers import clamp


def draw_curled_cat(canvas, player, time, breathing=True):
    x, y = player.x, player.y
    breath = math.sin(time * 3) * .07 if breathing else 0
    fur = player.color
    light = player.fur_color((213, 145, 83))
    dark = player.fur_color((133, 79, 43))
    canvas.ellipse(x + 1.8, y + 1.35, 2.5, 1.35 + breath, fur)
    canvas.ellipse(x + 1.8, y + 1.1, 1.7, .8 + breath, light)
    for index in range(20):
        angle = .25 + index / 19 * math.pi * 1.65
        canvas.circle(x + 1.5 + math.cos(angle) * 2.2,
                      y + 1.1 + math.sin(angle) * .85, .35, dark)
    canvas.ellipse(x + 3.3, y + 1.35, 1.1, .95, light)
    canvas.polygon([(x + 2.6, y + 1.8), (x + 2.7, y + 2.8), (x + 3.3, y + 2)], fur)
    canvas.line(x + 3.3, y + 1.6, x + 3.9, y + 1.5, (77, 46, 31))
    canvas.line(x + 2.9, y + .3, x + 4, y + .3, light)


class TrappedTimelapse:
    duration = 9.0

    def __init__(self, game):
        self.origin = (game.player.x, game.player.y)
        self.direction = game.player.facing_direction
        self.clock = self.scratching = 0
        self.behavior = "search"
        self.marks = []
        self.plants = [entity for entity in game.entities
                       if isinstance(entity, Decoration) and entity.kind == "plant"]

    def update(self, game, real_delta, progress):
        player = game.player
        speed = 1 + 180 * progress * progress
        self.clock += real_delta * speed
        game.elapsed_time += real_delta * speed
        for plant in self.plants:
            plant.timelapse_age = clamp((progress - .15) / .7, 0, 1)
        remaining = real_delta * min(speed, 25)
        while remaining > 0:
            step = min(.04, remaining)
            remaining -= step
            if progress < .7:
                self.search(game, step)
            else:
                self.behavior = "sleep" if progress < .94 else "still"
                player.sleep_amount = clamp((progress - .7) / .12, 0, 1)
                player.velocity_x = player.velocity_y = player.wall_contact = 0
                player.scratch_amount = 0
                player.tilt = -.12 * clamp((progress - .92) / .08, 0, 1)
            for entity in game.entities:
                if isinstance(entity, (Decoration, Tail)) and not entity.dead:
                    entity.update(game, step)
            for system in game.particle_systems:
                system.update(game, step)

    def search(self, game, step):
        player = game.player
        player.sleep_amount = 0
        if self.scratching > 0:
            self.behavior = "scratch"
            self.scratching -= step
            player.velocity_x = 0
            player.wall_contact = self.direction
            player.scratch_amount = 1
            player.tilt = self.direction * .12
            if self.scratching <= 0:
                self.direction *= -1
                player.wall_contact = player.scratch_amount = 0
            return
        self.behavior = "search"
        player.tilt = 0
        player.facing_direction = self.direction
        desired = self.direction * 7 * step
        allowed = horizontal_limit(game, player, desired)
        floor = support_height(game, player.x + allowed, player.width, player.y + .7)
        edge = floor is None or abs(floor - player.y) > 1
        far = abs(player.x + allowed - self.origin[0]) > 26
        if abs(allowed) < abs(desired) * .2:
            self.scratching = 1.1
            wall_x = player.x + (player.width if self.direction > 0 else 0)
            self.marks.append((wall_x, player.y + 1.5))
            self.marks = self.marks[-12:]
        elif edge or far:
            self.direction *= -1
            player.velocity_x = 0
        else:
            player.move(allowed, 0)
            player.velocity_x = self.direction * 7
            player.grounded = True

    def draw(self, game, canvas, progress):
        for x, y in self.marks:
            for index in range(3):
                canvas.line(x + index * .15, y + index * .6,
                            x + .3 + index * .15, y - .7 + index * .6,
                            (170, 158, 130), .6)
        # Light cycles and rust take the place of a clock or temporal graphics.
        shade = (.5 + .5 * math.sin(self.clock * .15)) * .14
        canvas.tint((9, 14, 17), shade)
        for solid in game.solids:
            if solid.dead or not getattr(solid, "enabled", True):
                continue
            if solid.x > canvas.x + canvas.world_width or solid.x + solid.width < canvas.x:
                continue
            if solid.height > 7:
                x = max(canvas.x + 2, solid.x + solid.width * .37)
                canvas.line(x, solid.y + solid.height - 1,
                            x + .5, solid.y + solid.height - 1 - progress * 5,
                            (111, 77, 43), progress * .45)

    def restore(self, game):
        for plant in self.plants:
            plant.timelapse_age = 0
        game.player.sleep_amount = game.player.scratch_amount = game.player.wall_contact = 0
