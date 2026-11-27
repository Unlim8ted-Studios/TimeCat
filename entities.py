"""World actors, scenery, puzzle objects and particle entities."""

import math
import random
from helpers import clamp, mix, PAST, PRESENT, BOTH, overlaps
from collisions import support_height, overlap_depth, move_on_terrain
from render import (
    draw_masonry,
    draw_dirt,
    draw_world,
    lettering,
    RoomCanvas,
    silk_thread,
)


class Entity:

    def __init__(self, x, y, width=1, height=1, layer=0):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.velocity_x = 0
        self.velocity_y = 0
        self.layer = layer
        self.dead = False

    def update(self, game, delta_time):
        return None

    def draw(self, game, canvas):
        return None


class ArtworkEntity(Entity):
    """Shared placement and animation clock; subclasses own their drawing code."""
    def __init__(self, x, y, width=None, height=16, fps=6, loop=True, frame=0, layer=3):
        if width is None:
            width = self._asset_entry["aspect"] * height
        super().__init__(x, y, width, height, layer)
        self.fps, self.loop, self.frame = fps, loop, frame
        self.animation_time = 0

    def update(self, game, delta_time):
        self.animation_time += delta_time


class Terrain(Entity):
    def __init__(self, points, depth=100, roughness=3):
        self.points = points
        self.bottom = -depth
        self.roughness = roughness
        super().__init__(
            points[0][0] - roughness,
            self.bottom,
            points[-1][0] - points[0][0] + 2 * roughness,
            max(y for x, y in points) - self.bottom,
            2,
        )

    def surface(self, x):
        for (start_x, start_y), (end_x, end_y) in zip(self.points, self.points[1:]):
            if start_x <= x <= end_x:
                return start_y + (end_y - start_y) * (x - start_x) / (end_x - start_x)
        return None

    def edge_at(self, y, right=False):
        x, top = self.points[-1 if right else 0]
        fade = clamp((top - y) / 5, 0, 1)
        return x + round(
            self.roughness
            * fade
            * (0.65 * math.sin(y * 0.35 + x) + 0.35 * math.sin(y * 0.8))
        )

    def spans(self, y):
        # Horizontal soil spans, including the ragged cliff faces.
        if y < self.bottom:
            return []
        spans = []
        for (start_x, start_y), (end_x, end_y) in zip(self.points, self.points[1:]):
            if y >= max(start_y, end_y):
                continue
            left, right = start_x, end_x
            if y > min(start_y, end_y):
                crossing_x = start_x + (y - start_y) * (end_x - start_x) / (
                    end_y - start_y
                )
                if start_y < end_y:
                    left = crossing_x
                else:
                    right = crossing_x
            if spans and left <= spans[-1][1] + 1e-6:
                spans[-1] = (spans[-1][0], right)
            else:
                spans.append((left, right))
        if spans:
            if y < self.points[0][1]:
                spans[0] = (self.edge_at(y), spans[0][1])
            if y < self.points[-1][1]:
                spans[-1] = (spans[-1][0], self.edge_at(y, True))
        return spans

    def draw(self, game, canvas):
        if hasattr(canvas, "terrain"):
            return canvas.terrain(self)
        scale = canvas.world_units_per_pixel
        first_row = max(0, math.ceil((self.bottom - canvas.y) / scale))
        last_row = min(
            canvas.height,
            math.ceil((max(point[1] for point in self.points) - canvas.y) / scale),
        )
        for screen_y in range(first_row, last_row):
            _, world_y = canvas.world_position(0, screen_y)
            for left, right in self.spans(world_y):
                first_column = max(0, math.ceil((left - canvas.x) / scale))
                last_column = min(canvas.width, math.ceil((right - canvas.x) / scale))
                for screen_x in range(first_column, last_column):
                    world_x, _ = canvas.world_position(screen_x, screen_y)
                    surface = self.surface(world_x)
                    depth = surface - world_y if surface is not None else 4
                    color = (
                        (218, 185, 123)
                        if self.points[0][0] >= 570 and depth <= 5
                        else (
                            (91, 119, 61)
                            if depth <= 1
                            else (99, 78, 51) if depth <= 3 else (70, 53, 40)
                        )
                    )
                    if (
                        depth > 3
                        and (round(world_x) * 17 + round(world_y) * 31) % 19 == 0
                    ):
                        color = (111, 91, 65)
                    canvas.screen_pixel(screen_x, screen_y, color)


class Branch(Entity):
    def __init__(self, x, y, length=12, angle=25):
        super().__init__(x, y, length, length, 3)
        self.length = length
        self.angle = math.radians(angle)

    def draw(self, game, canvas):
        x, y = self.x, self.y
        delta_x = math.cos(self.angle) * self.length
        delta_y = math.sin(self.angle) * self.length
        color = (113, 80, 49)
        normal_x, normal_y = -math.sin(self.angle) * 2, math.cos(self.angle) * 2
        canvas.polygon(
            [
                (x - normal_x, y - normal_y),
                (x + normal_x, y + normal_y),
                (x + delta_x, y + delta_y),
            ],
            color,
        )
        canvas.line(x, y, x + delta_x, y + delta_y, color)
        canvas.line(
            x + delta_x * 0.5,
            y + delta_y * 0.5,
            x + delta_x * 0.7,
            y + delta_y * 0.7 + 4,
            color,
        )


class Grass(Entity):

    def __init__(self, x, y, seed):
        super().__init__(x, y, 5, 5, 4)
        random_generator = random.Random(seed)
        self.blades = [
            (
                random_generator.uniform(0, 4),
                random_generator.uniform(1.5, 4.5),
                random_generator.uniform(-0.7, 0.7),
            )
            for _ in range(7)
        ]
        self.bend = 0
        self.speed = 0

    def update(self, game, delta_time):
        player = game.player
        distance = self.x + 2 - player.x - 2
        contact = abs(distance) < 5 and abs(player.y - self.y) < 4
        target = (clamp(player.velocity_x / 9, -2, 2) if contact else 0) + (
            1.8 if game.storm else 0
        )
        self.speed += (target - self.bend) * 35 * delta_time
        self.speed *= math.exp(-7 * delta_time)
        self.bend += self.speed * delta_time

    def draw(self, game, canvas):
        for index, (x, blade_height, base_bend) in enumerate(self.blades):
            sway = (
                self.bend
                + math.sin(
                    game.elapsed_time * (5 if game.storm else 2) + self.x + index
                )
                * (0.9 if game.storm else 0.3)
                + base_bend
            )
            canvas.line(
                self.x + x,
                self.y,
                self.x + x + sway * 0.35,
                self.y + blade_height * 0.55,
                (48, 83, 43),
            )
            canvas.line(
                self.x + x + sway * 0.35,
                self.y + blade_height * 0.55,
                self.x + x + sway,
                self.y + blade_height,
                (100, 137, 65),
            )


class Tree(Entity):
    def __init__(self, x, y, size=10, seed=0, layer=-2):
        super().__init__(x, y, size, size, layer)
        self.seed = seed

    def draw(self, game, canvas):
        x, y, size = self.x, self.y, self.width
        random_generator = random.Random(self.seed)

        sway = math.sin(game.elapsed_time * 3 + self.seed) * (
            game.storm_factor * 4 if game.storm else 0.4
        ) + (4 * game.storm_factor if game.storm else 0)
        canvas.polygon(
            [
                (x - 1, y),
                (x + 2, y),
                (x + sway + 1, y + size),
                (x + sway - 1, y + size),
            ],
            (72, 54, 42),
        )
        canvas.line(x, y + size * 0.45, x + sway - 5, y + size * 0.8, (91, 69, 47))
        canvas.line(x, y + size * 0.55, x + sway + 6, y + size * 0.85, (91, 69, 47))
        for index in range(5):
            canvas.circle(
                x + random_generator.uniform(-size * 0.3, size * 0.3) + sway,
                y + size + random_generator.uniform(-3, 3),
                size * 0.28,
                (
                    35 + random_generator.randrange(20),
                    65 + random_generator.randrange(30),
                    49,
                ),
            )


class Rock(Entity):
    def __init__(self, x, y, size=10, layer=-2):
        super().__init__(x, y, size, size, layer)

    def draw(self, game, canvas):
        x, y, size = self.x, self.y, self.width
        canvas.polygon(
            [
                (x, y),
                (x + size, y),
                (x + size * 0.8, y + size * 0.45),
                (x + size * 0.25, y + size * 0.6),
            ],
            (73, 78, 76),
        )


class LightBeam(Entity):
    def __init__(self, x, y, size=10, layer=-2):
        super().__init__(x, y, size, size, layer)

    def draw(self, game, canvas):
        x, y, size = self.x, self.y, self.width
        canvas.polygon(
            [(x, y + size), (x + 3, y + size), (x - 9, y), (x - 18, y)],
            (190, 184, 130),
            0.1,
        )


class Starfish(Entity):
    def __init__(self, x, y, seed):
        super().__init__(x, y, 5, 5, 4)
        random_generator = random.Random(seed)
        self.color = random_generator.choice(
            [(235, 115, 83), (245, 183, 94), (197, 104, 157), (255, 210, 145)]
        )
        self.angle = random_generator.random() * math.tau

    def draw(self, game, canvas):
        x, y = self.x, self.y
        radius = 2.2
        points = [
            (
                x
                + math.cos(self.angle + index * math.pi / 5)
                * radius
                * (1 if index % 2 == 0 else 0.42),
                y
                + math.sin(self.angle + index * math.pi / 5)
                * radius
                * (1 if index % 2 == 0 else 0.42),
            )
            for index in range(10)
        ]

        canvas.polygon(points, self.color)
        canvas.pixel(x, y, (255, 235, 185))


class Volcano(Entity):
    def __init__(self, x, y):
        super().__init__(x, y, 100, 55, -3)

    def draw(self, game, canvas):
        x, y = self.x, self.y
        canvas.polygon(
            [
                (x, y),
                (x + 22, y + 19),
                (x + 39, y + 47),
                (x + 48, y + 52),
                (x + 58, y + 49),
                (x + 76, y + 19),
                (x + 100, y),
            ],
            (65, 58, 69),
        )
        canvas.polygon(
            [(x + 39, y + 47), (x + 48, y + 52), (x + 46, y + 24), (x + 23, y)],
            (99, 77, 78),
        )
        canvas.polygon(
            [
                (x + 48, y + 52),
                (x + 58, y + 49),
                (x + 76, y + 19),
                (x + 100, y),
                (x + 60, y + 12),
            ],
            (46, 44, 58),
        )
        if game.stage == "eruption":
            for index in range(3):
                canvas.line(
                    x + 51 + index, y + 49, x + 57 + index, y + 30, (255, 105, 36)
                )
                canvas.line(
                    x + 57 + index, y + 30, x + 74 + index, y + 8, (235, 65, 24)
                )
            for index in range(12):
                plume_height = (game.stage_time * 12 + index * 4) % 65
                canvas.circle(
                    x
                    + 51
                    + math.sin(index * 4 + plume_height * 0.1) * plume_height * 0.3,
                    y + 51 + plume_height,
                    3 + plume_height * 0.16,
                    (91, 67, 73),
                    0.35,
                )


class Earth(Entity):
    """A colorful, stylized globe with a softly sampled circular edge."""

    def __init__(self, x, y, parallax=0.15, radius=14, purple=True):
        super().__init__(x, y, radius * 2, radius * 2, -7)
        self.parallax = parallax
        self.radius = radius
        self.purple = purple

    @staticmethod
    def surface_color(normal_x, normal_y, normal_z, purple=False):
        # Warp the patterns on the sphere so coasts do not form straight bands.
        warped_x = normal_x + 0.3 * math.sin(normal_y * 4 + normal_z * 3)
        warped_y = normal_y + 0.22 * math.sin(normal_x * 5 - normal_z * 2)
        terrain = (
            math.sin(warped_x * 4.3 + normal_z * 1.7) * 0.55
            + math.cos(warped_y * 6.1 - normal_z * 2.3) * 0.35
            + math.sin((warped_x + warped_y) * 9.7) * 0.18
        )
        # Broad color patches keep the globe readable at terminal resolution.
        ocean = (91, 54, 145) if purple else (41, 111, 166)
        land = (
            ((143, 91, 173) if terrain < 0.55 else (179, 119, 186))
            if purple
            else ((91, 153, 95) if terrain < 0.55 else (130, 169, 99))
        )
        color = mix(ocean, land, clamp((terrain - 0.12) * 7, 0, 1))

        ice = clamp((abs(normal_y) - 0.82 + terrain * 0.035) * 9, 0, 1)
        color = mix(color, (221, 197, 237) if purple else (195, 221, 218), ice * 0.8)
        clouds = math.sin(
            normal_x * 12 + normal_y * 6 + 2 * math.sin(normal_y * 5)
        ) + math.cos(normal_y * 15 - normal_z * 7 + normal_x * 4)
        color = mix(
            color,
            (230, 208, 244) if purple else (209, 228, 224),
            clamp((clouds - 1.25) * 0.8, 0, 0.45),
        )

        # Gentle, stepped shading gives a painted look without a deep night side.
        sunlight = max(0, -normal_x * 0.55 + normal_y * 0.45 + normal_z * 0.7)
        illumination = 0.72 if sunlight < 0.3 else 0.87 if sunlight < 0.65 else 1
        return mix((34, 17, 54) if purple else (19, 36, 54), color, illumination)

    def draw(self, game, canvas):
        if hasattr(canvas, "planet"):
            return canvas.planet(self)
        if self.radius <= 0:
            return
        center_x = canvas.x + canvas.world_width / 2
        center_y = canvas.y + canvas.world_height / 2
        x = center_x + (self.x - center_x) * self.parallax
        y = center_y + (self.y - center_y) * self.parallax
        pixel_size = canvas.world_units_per_pixel
        halo_width = max(0.8, pixel_size * 0.5)
        extent = self.radius + halo_width + pixel_size / 2
        left, bottom = canvas.screen_position(x - extent, y - extent)
        right, top = canvas.screen_position(x + extent, y + extent)

        for screen_y in range(
            max(0, math.floor(bottom)), min(canvas.height, math.ceil(top))
        ):
            for screen_x in range(
                max(0, math.floor(left)), min(canvas.width, math.ceil(right))
            ):
                world_x, world_y = canvas.world_position(screen_x + 0.5, screen_y + 0.5)
                offset_x, offset_y = world_x - x, world_y - y
                distance = math.hypot(offset_x, offset_y)
                if distance > self.radius + halo_width + pixel_size / 2:
                    continue
                coverage = clamp((self.radius - distance) / pixel_size + 0.5, 0, 1)
                if distance > self.radius:
                    glow = clamp(1 - (distance - self.radius) / halo_width, 0, 1)
                    if glow:
                        canvas.screen_pixel(
                            screen_x,
                            screen_y,
                            (145, 90, 201) if self.purple else (81, 140, 178),
                            glow * 0.18,
                        )
                if coverage <= 0:
                    continue

                # Clamp edge samples onto the sphere, keeping the silhouette smooth.
                normal_scale = max(self.radius, distance)
                normal_x = offset_x / normal_scale
                normal_y = offset_y / normal_scale
                normal_z = math.sqrt(max(0, 1 - normal_x**2 - normal_y**2))
                color = self.surface_color(normal_x, normal_y, normal_z, self.purple)
                canvas.screen_pixel(screen_x, screen_y, color, coverage)


class DungeonBlock(Entity):
    solid = True

    def __init__(self, x, y, width, height, moss=True):
        super().__init__(x, y, width, height, 2)
        self.moss = moss
        self.enabled = True

    def draw(self, game, canvas):
        from render import draw_masonry

        laboratory = game.dungeon is not None and game.dungeon.timeline == "lab"
        if getattr(self, "material", "slab") == "dirt":
            from render import draw_dirt

            return draw_dirt(canvas, (self.x, self.y, self.width, self.height))
        draw_masonry(
            canvas,
            (self.x, self.y, self.width, self.height),
            laboratory,
            foreground=True,
        )
        if self.moss and not laboratory:
            canvas.line(
                self.x,
                self.y + self.height,
                self.x + self.width,
                self.y + self.height,
                (100, 133, 63),
            )


class LooseObject(Entity):
    def __init__(self, x, y, seed):
        super().__init__(x, y, 4, 4, 4)
        self.base_x, self.base_y = x, y
        self.seed = seed
        self.visible = True

    def draw(self, game, canvas):
        if self.visible:
            canvas.polygon(
                [
                    (self.x, self.y),
                    (self.x + 4, self.y),
                    (self.x + 3, self.y + 3),
                    (self.x + 1, self.y + 4),
                ],
                (113, 99, 70),
            )
            canvas.line(self.x + 1, self.y + 3, self.x + 3, self.y + 3, (163, 141, 95))


class ButtonPedestal(Entity):
    def __init__(self, x, y):
        super().__init__(x, y, 6, 7, 5)
        self.eaten = False
        self.button_x, self.button_y = x + 2.5, y + 4

    def draw(self, game, canvas):
        canvas.polygon(
            [
                (self.x, self.y),
                (self.x + 5, self.y),
                (self.x + 4, self.y + 3),
                (self.x + 1, self.y + 3),
            ],
            (103, 111, 84),
        )
        canvas.line(self.x, self.y + 3, self.x + 5, self.y + 3, (164, 173, 119))
        if not self.eaten:
            x, y = self.button_x, self.button_y
            progress = game.dungeon.pickup_time
            size = 1.0
            if progress is not None:
                fraction = clamp(progress / 0.65, 0, 1)
                mouth_x, mouth_y = game.player.transform_point(3, 1.6)
                x += (mouth_x - x) * fraction
                y += (mouth_y - y) * fraction
                if progress > 0.65:
                    swallow = clamp((progress - 0.65) / 0.5, 0, 1)
                    throat_x, throat_y = game.player.transform_point(0.5, 0.8)
                    x += (throat_x - x) * swallow
                    y += (throat_y - y) * swallow
                    size = 1 - swallow * 0.85
            canvas.circle(x, y, 4, (243, 113, 68), 0.10)
            canvas.rectangle(
                x - 3 * size, y - 0.8 * size, 6 * size, 1.4 * size, (35, 43, 48)
            )
            canvas.rectangle(
                x - 2.6 * size, y - 0.3 * size, 5.2 * size, 1.2 * size, (150, 163, 159)
            )
            canvas.circle(x, y + 1 * size, 2.1 * size, (135, 26, 32))
            canvas.circle(x, y + 1.6 * size, 1.8 * size, (238, 47, 49))
            canvas.line(
                x - 1.2 * size,
                y + 2.7 * size,
                x + 0.6 * size,
                y + 2.7 * size,
                (255, 172, 139),
            )
            if size > 0.6:
                canvas.line(x, y + 2.5 * size, x, y + 1.3 * size, (255, 233, 202))
                canvas.line(
                    x - 1 * size,
                    y + 1.8 * size,
                    x - 1 * size,
                    y + 0.7 * size,
                    (255, 233, 202),
                )
                canvas.line(
                    x - 1 * size,
                    y + 0.7 * size,
                    x + 1 * size,
                    y + 0.7 * size,
                    (255, 233, 202),
                )
                canvas.line(
                    x + 1 * size,
                    y + 0.7 * size,
                    x + 1 * size,
                    y + 1.8 * size,
                    (255, 233, 202),
                )


class TimelineBlock(DungeonBlock):
    def __init__(self, world, x, y, width, height, timelines=BOTH):
        super().__init__(x, y, width, height)
        self.world, self.timelines = world, tuple(timelines)
        self.enabled = world.timeline in self.timelines


class Box(Entity):
    solid = True

    def __init__(
        self, world, x, y, timebox=False, timeline=PRESENT, trapped_region=None
    ):
        super().__init__(x, y, 5, 5, 5)
        self.world = world
        self.positions = {PAST: (x, y), PRESENT: (x, y)}
        self.timebox, self.timeline = timebox, timeline
        self.carried = False
        self.enabled = not timebox or timeline == world.timeline
        self.trapped_region = trapped_region
        self.initial_state = (x, y, timeline)
        self.grounded = False

    @property
    def trapped(self):
        if self.trapped_region is None or self.world.timeline != PRESENT:
            return False
        left, right, floor = self.trapped_region
        return left < self.x < right and self.y <= floor + 1

    def save(self):
        if not self.timebox:
            self.positions[self.world.timeline] = (self.x, self.y)
            if self.world.timeline == PAST:
                self.positions[PRESENT] = (self.x, self.y)

    def draw(self, game, canvas):
        if not self.enabled:
            return
        base, light, edge = (
            ((22, 112, 61), (80, 231, 135), (9, 62, 37))
            if self.timebox
            else ((123, 79, 40), (210, 159, 87), (91, 57, 31))
        )
        height = 3 if self.trapped else 5
        canvas.rectangle(self.x, self.y, 5, height, edge)
        canvas.rectangle(self.x + 0.5, self.y + 0.5, 4, height - 1, base)
        canvas.line(self.x, self.y, self.x + 5, self.y + height, light)
        canvas.line(self.x, self.y + height, self.x + 5, self.y, light)
        if self.timebox:
            canvas.circle(self.x + 2.5, self.y + 2.5, 0.8, (172, 255, 195))


class PressurePlate(Entity):
    def __init__(self, world, name, x, y, timelines=BOTH):
        super().__init__(x, y, 9, 2, 7)
        self.world, self.name, self.timelines = world, name, tuple(timelines)
        self.pressed = False
        self.weight_mode = "any"
        self.travel = 0.0
        self.enabled = world.timeline in self.timelines

    def weighs(self, item):
        return (
            item.x + item.width > self.x + 0.5
            and item.x < self.x + self.width - 0.5
            and abs(item.y - self.y) < 0.9
        )

    def sample(self, game):
        self.enabled = self.world.timeline in self.timelines
        self.pressed = self.enabled and (
            (self.weight_mode == "any" and self.weighs(game.player))
            or any(
                box.enabled and not box.carried and self.weighs(box)
                for box in self.world.boxes
            )
        )

    def draw(self, game, canvas):
        if not self.enabled:
            return
        canvas.rectangle(self.x, self.y - 0.3, 9, 1.5, (34, 43, 48))
        canvas.rectangle(self.x + 0.5, self.y, 8, 1, (84, 99, 106))
        tread_y = self.y + 1.1 - self.travel * 0.95
        canvas.rectangle(self.x + 1, tread_y, 7, 0.6, (176, 191, 166))
        canvas.line(
            self.x + 2,
            tread_y + 0.6,
            self.x + 7,
            tread_y + 0.6,
            (132, 252, 167) if self.pressed else (200, 99, 70),
        )


class Door(TimelineBlock):
    draw_when_disabled = True

    def __init__(self, world, x, y, inputs=(), timelines=BOTH, latch=False):
        super().__init__(world, x, y, 5, 7, timelines)
        self.inputs, self.latch = tuple(inputs), latch
        self.latch_inputs = ()
        self.normally_open = False
        self.broken = False
        self.latched = {PAST: False, PRESENT: False}
        self.powered = False
        self.open_amount = 0.0

    def evaluate(self, game):
        active = self.world.timeline in self.timelines
        signal = any(self.world.signal(name) for name in self.inputs)
        if (self.latch and signal) or any(
            self.world.signal(name) for name in self.latch_inputs
        ):
            self.latched[self.world.timeline] = True
        self.powered = active and (
            self.normally_open or signal or self.latched[self.world.timeline]
        )
        # Missing door means unfinished solid wall, configured as a separate block.
        self.enabled = active and not self.powered
        if self.enabled and overlaps(self, game.player):
            self.enabled = False  # Never close a door through the cat.

    def draw(self, game, canvas):
        if self.world.timeline not in self.timelines:
            return
        color = (116, 242, 170) if self.powered else (211, 107, 79)
        if self.broken:
            canvas.line(self.x - 0.5, self.y, self.x - 0.5, self.y + 7, (126, 149, 155))
            canvas.line(
                self.x - 0.5, self.y + 7, self.x + 5, self.y + 6, (126, 149, 155)
            )
            canvas.polygon(
                [
                    (self.x + 4, self.y),
                    (self.x + 6, self.y + 1),
                    (self.x + 4, self.y + 5),
                    (self.x + 3, self.y + 4),
                ],
                (64, 84, 91),
            )
            canvas.line(self.x + 4, self.y + 6, self.x + 2, self.y + 4, (156, 118, 70))
            return
        # Recessed frame, inset steel panel, window, latch and threshold.
        canvas.rectangle(self.x - 0.6, self.y, 6.2, 7.8, (34, 45, 52))
        canvas.rectangle(self.x - 0.3, self.y + 0.3, 5.6, 7.3, (126, 149, 155))
        canvas.rectangle(self.x, self.y + 0.4, 5, 6.7, (13, 23, 28))
        height = 6.6 * (1 - self.open_amount)
        base = self.y + 0.5 + 6.6 - height
        canvas.rectangle(self.x + 0.2, base, 4.6, height, (77, 99, 106))
        if height > 4:
            canvas.rectangle(self.x + 0.8, base + height - 2.2, 3.3, 1.2, (21, 46, 54))
            canvas.line(
                self.x + 1,
                base + height - 1,
                self.x + 3.8,
                base + height - 1,
                (147, 187, 189),
            )
            canvas.rectangle(self.x + 3.8, base + 2, 0.5, 1.2, (207, 190, 130))
            canvas.line(self.x + 1, base + 0.8, self.x + 3, base + 0.8, (46, 65, 73))
        canvas.rectangle(self.x, self.y + 7.3, 5, 0.5, color)
        canvas.line(self.x - 0.5, self.y, self.x + 5.5, self.y, (170, 185, 168))


class Wire(Entity):
    def __init__(self, world, source, target, timelines=BOTH, route=None):
        plate = world.plates[source]
        super().__init__(
            min(plate.x, target.x),
            min(plate.y, target.y) - 5,
            abs(target.x - plate.x) + 10,
            abs(target.y - plate.y) + 15,
            4,
        )
        self.world, self.source, self.target, self.timelines = (
            world,
            source,
            target,
            tuple(timelines),
        )
        self.route = route or [
            (plate.x + 4, plate.y),
            (plate.x + 4, plate.y - 3),
            (target.x + 2.5, plate.y - 3),
            (target.x + 2.5, target.y + 5),
        ]
        xs, ys = zip(*self.route)
        self.x, self.y = min(xs) - 1, min(ys) - 1
        self.width, self.height = max(xs) - self.x + 1, max(ys) - self.y + 1

    def draw(self, game, canvas):
        if self.world.timeline not in self.timelines:
            return
        color = (115, 242, 176) if self.world.signal(self.source) else (80, 98, 102)
        for start, end in zip(self.route, self.route[1:]):
            canvas.line(*start, *end, color)


class Piston(TimelineBlock):
    def __init__(self, world, x, floor, source, axis="vertical"):
        super().__init__(world, x, floor - 2, 14, 4)
        self.floor, self.source = floor, source
        self.anchor_x, self.axis = x, axis
        self.powered = False
        self.rotation = 0
        self.starts_extended = False
        self.travel = 16 if axis == "horizontal" else 15
        self.speed = 12
        self.active_timelines = (PAST,)
        self.inputs = (source,)
        self.signal_mode = "any"

    def target_pose(self):
        signals = [self.world.signal(source) for source in self.inputs]
        powered = all(signals) if self.signal_mode == "all" else any(signals)
        if self.signal_mode == "inverted":
            powered = not powered
        powered = self.world.timeline in self.active_timelines and powered
        self.powered = powered
        moved = not powered if self.starts_extended else powered
        angle = math.radians(self.rotation + (0 if self.axis == "horizontal" else -90))
        distance = self.travel if moved else 0
        return (
            self.anchor_x + 7 - self.width / 2 + math.cos(angle) * distance,
            self.floor - self.height / 2 + math.sin(angle) * distance,
        )

    def evaluate(self, game, delta_time):
        self.enabled = self.world.timeline in self.timelines
        self.powered = self.world.timeline == PAST and self.world.signal(self.source)
        target_x, target_y = self.target_pose()
        previous_x, previous_y = self.x, self.y
        riding = (
            game.player.grounded
            and abs(game.player.y - (self.y + self.height)) < 0.2
            and game.player.x + game.player.width > self.x
            and game.player.x < self.x + self.width
        )
        self.x += max(
            -self.speed * delta_time, min(self.speed * delta_time, target_x - self.x)
        )
        self.y += max(
            -self.speed * delta_time, min(self.speed * delta_time, target_y - self.y)
        )
        if riding:
            game.player.x += self.x - previous_x
            game.player.y += self.y - previous_y

    def draw(self, game, canvas):
        past = self.world.timeline == PAST
        if self.rotation % 360:
            cx, cy = self.x + self.width / 2, self.y + self.height / 2
            ax, ay = self.anchor_x + 7, self.floor
            for offset in (-0.6, 0, 0.6):
                canvas.line(ax + offset, ay, cx + offset, cy, (105, 137, 144))
            angle = math.radians(self.rotation)
            c, s = math.cos(angle), math.sin(angle)
            points = [
                (cx + dx * c - dy * s, cy + dx * s + dy * c)
                for dx, dy in ((-7, -2), (7, -2), (7, 2), (-7, 2))
            ]
            canvas.polygon(points, (161, 184, 190) if past else (127, 83, 50))
            canvas.line(
                self.x,
                self.y + self.height,
                self.x + self.width,
                self.y + self.height,
                (211, 237, 236),
            )
            return
        if self.axis == "horizontal":
            canvas.rectangle(self.anchor_x, self.floor - 2, 30, 4, (49, 68, 76))
            canvas.rectangle(
                self.x, self.y, 14, 4, (151, 178, 185) if past else (124, 85, 57)
            )
            for notch in range(1, 14, 3):
                canvas.line(
                    self.x + notch, self.y, self.x + notch, self.y + 4, (82, 108, 119)
                )
            return
        canvas.rectangle(
            self.x + 4,
            self.floor - 19,
            6,
            max(0, self.y - self.floor + 19),
            (101, 151, 164) if past else (115, 74, 45),
        )
        canvas.rectangle(
            self.x, self.y, 14, self.height, (161, 184, 190) if past else (127, 83, 50)
        )
        canvas.line(
            self.x,
            self.y + self.height,
            self.x + 14,
            self.y + self.height,
            (211, 237, 236) if past else (187, 130, 70),
        )


class SwingingPlatform(TimelineBlock):
    draw_when_disabled = True

    def __init__(self, world, x, y, trigger_x, checkpoint):
        super().__init__(world, x, y, 14, 2)
        self.anchor_x, self.rest_y = x, y
        self.trigger_x, self.checkpoint = trigger_x, checkpoint
        self.time, self.break_time = 0.0, None
        self.broken = False

    def reset_timeline(self):
        self.time, self.break_time = 0.0, None
        self.broken = False
        self.x, self.y = self.anchor_x, self.rest_y
        self.enabled = True

    def tick(self, game, delta_time):
        self.time += delta_time
        old_x, old_y = self.x, self.y
        if (
            self.world.timeline == PRESENT
            and game.player.x > self.trigger_x
            and self.break_time is None
        ):
            self.break_time = self.time
        if self.break_time is not None and self.time - self.break_time > 0.7:
            self.broken = True
            self.enabled = False
            floor = support_height(game, self.x, self.width, self.y + 0.1)
            target = self.y - 28 * delta_time
            self.y = max(floor, target) if floor is not None else target
            self.enabled = floor is not None and self.y <= floor + 0.01
        else:
            self.x = self.anchor_x + math.sin(self.time * 1.4) * 2
        player = game.player
        if (
            player.grounded
            and abs(player.y - (old_y + self.height)) < 0.25
            and old_x < player.x + player.width
            and player.x < old_x + self.width
        ):
            player.x += self.x - old_x
            player.y += self.y - old_y
        if self.world.timeline == PRESENT:
            hazard = Entity(self.x, self.y - 2, self.width, 6)
            if overlaps(player, hazard):
                self.world.scene.respawn(game, "spikes")

    def draw(self, game, canvas):
        if self.y < self.rest_y - 35:
            return
        past = self.world.timeline == PAST
        if not self.broken:
            for x in (self.x + 1, self.x + 13):
                canvas.line(
                    self.anchor_x + (x - self.x),
                    self.rest_y + 17,
                    x,
                    self.y + 2,
                    (143, 163, 171) if past else (127, 83, 47),
                )
        canvas.rectangle(
            self.x, self.y, 14, 2, (131, 166, 176) if past else (101, 77, 54)
        )
        if not past:
            for x in range(1, 14, 3):
                canvas.polygon(
                    [
                        (self.x + x - 1, self.y + 2),
                        (self.x + x, self.y + 5),
                        (self.x + x + 1, self.y + 2),
                    ],
                    (193, 162, 107),
                )
                canvas.polygon(
                    [
                        (self.x + x - 1, self.y),
                        (self.x + x, self.y - 2),
                        (self.x + x + 1, self.y),
                    ],
                    (193, 162, 107),
                )


class Decoration(Entity):
    def __init__(
        self, world, x, y, kind="plant", text="", timelines=("lab", "moss"), seed=0
    ):
        super().__init__(x, y, 25, 22, 3)
        self.world, self.kind, self.text = world, kind, text
        self.timelines, self.seed = tuple(timelines), seed
        self.enabled = world.timeline in self.timelines
        self.bend = self.bend_velocity = 0.0
        self.collected = False
        self.web_threads = []
        if kind == "web":
            rng = random.Random(seed * 193 + int(x * 17))
            for index in range(rng.randint(7, 12)):
                start = (rng.uniform(-2, 4), rng.uniform(10, 17))
                end = (rng.uniform(7, 20), rng.uniform(2, 14))
                control = (
                    (start[0] + end[0]) * 0.5 + rng.uniform(-3, 3),
                    min(start[1], end[1]) - rng.uniform(1, 6),
                )
                points = []
                for step in range(9):
                    t = step / 8
                    points.append(
                        (
                            (1 - t) ** 2 * start[0]
                            + 2 * (1 - t) * t * control[0]
                            + t * t * end[0],
                            (1 - t) ** 2 * start[1]
                            + 2 * (1 - t) * t * control[1]
                            + t * t * end[1],
                        )
                    )
                self.web_threads.append((points, rng.uniform(0.2, 0.5)))

    def update(self, game, delta_time):
        self.enabled = self.world.timeline in self.timelines and not self.collected
        if self.kind == "web" and self.enabled:
            player = game.player
            touched = (
                abs(player.x + 2 - (self.x + 4)) < 6
                and abs(player.y + 2 - (self.y + 5)) < 7
            )
            if touched and not game.controls_locked:
                self.bend_velocity += player.velocity_x * delta_time * 6
                player.velocity_x *= math.exp(-delta_time * 5)
            self.bend_velocity += -self.bend * 30 * delta_time
            self.bend_velocity *= math.exp(-delta_time * 5)
            self.bend = max(-5, min(5, self.bend + self.bend_velocity * delta_time))

    def draw(self, game, canvas):
        if not self.enabled:
            return
        x, y, t = self.x, self.y, game.elapsed_time
        past = self.world.timeline == "lab"
        if self.kind == "writing":
            lettering(
                canvas, self.text, x, y, (105, 139, 147) if past else (94, 112, 99)
            )
        elif self.kind == "blood":
            lettering(canvas, self.text, x, y, (143, 39, 40))
            for i in range(5):
                canvas.line(x + i * 4, y, x + i * 4 + 0.3, y - 1 - i % 3, (86, 25, 28))
        elif self.kind == "plant":
            for stem in range(3):
                height = 3 + (self.seed + stem * 3) % 6
                sway = math.sin(t * 1.5 + self.seed + stem) * 0.7
                canvas.line(x + stem, y, x + stem + sway, y + height, (73, 115, 69))
                for leaf in range(2, height, 2):
                    side = 1 if leaf % 4 else -1
                    canvas.polygon(
                        [
                            (x + stem, y + leaf),
                            (x + stem + side * 2 + sway, y + leaf + 1),
                            (x + stem + sway, y + leaf + 1.2),
                        ],
                        (91, 137, 73),
                    )
        elif self.kind == "roots":
            color = (102, 82, 57)
            height = 3 + self.seed % 4
            sway = math.sin(t * 0.6 + self.seed) * 0.2
            points = [
                (x, y),
                (x + 1.3, y + height * 0.35),
                (x + 0.6 + sway, y + height * 0.7),
                (x + 2 + sway, y + height),
            ]
            for a, b in zip(points, points[1:]):
                canvas.line(*a, *b, color)
            canvas.line(x + 1, y + height * 0.5, x + 3, y + height * 0.6, color)
        elif self.kind == "desk":
            canvas.rectangle(x, y + 4, 16, 1, (121, 148, 151))
            canvas.line(x + 1, y, x + 1, y + 4, (68, 96, 109))
            canvas.rectangle(x + 10, y, 5, 4, (70, 95, 105))
            for i in range(3):
                canvas.line(x + 11, y + i + 1, x + 14, y + i + 1, (119, 147, 152))
            canvas.rectangle(x + 3, y + 5, 3, 3, (55, 107, 111))
            canvas.rectangle(
                x + 4, y + 5.5, 1, 1, (118, 206, 170), 0.5 + 0.2 * math.sin(t)
            )
        elif self.kind == "monitor":
            if hasattr(canvas, "monitor"):
                return canvas.monitor(self, game)
            canvas.rectangle(x, y, 12, 9, (43, 55, 62))
            canvas.rectangle(x + 1, y + 2, 10, 6, (4, 9, 12))
            if past:
                lettering(canvas, "OK", x + 2, y + 3, (112, 187, 165))
            elif self.seed % 3:
                random_generator = random.Random(self.seed + int(t * 15))
                for py in range(3, 8):
                    for px in range(2, 11):
                        value = random_generator.choice((18, 31, 103, 169, 220))
                        canvas.pixel(x + px, y + py, (value, value, value))
                canvas.line(x + 1, y + 1, x + 9, y + 8, (37, 46, 48))
            else:
                canvas.line(x + 1, y + 7, x + 9, y + 2, (101, 119, 115))
                canvas.line(x + 5, y + 5, x + 2, y + 2, (101, 119, 115))
            canvas.pixel(x + 10, y + 1, (83, 128, 83))
        elif self.kind == "sign":
            canvas.rectangle(x, y, 32, 12, (29, 38, 44))
            canvas.line(x, y + 12, x + 32, y + 12, (131, 157, 158))
            lettering(canvas, "UNLIM8TED", x + 1, y + 6, (169, 192, 166))
            lettering(canvas, "LABORATORIES", x + 1, y + 1, (148, 169, 145), 0.4)
        elif self.kind == "broken_sign":
            canvas.polygon(
                [(x, y), (x + 31, y + 1), (x + 29, y + 6), (x + 2, y + 7)], (57, 64, 57)
            )
            lettering(canvas, "UNLIM8TED", x + 2, y + 1, (115, 128, 110))
            canvas.line(x + 17, y, x + 13, y + 7, (14, 23, 25))
        elif self.kind == "web":
            for points, opacity in self.web_threads:
                thread = [
                    (x + px + self.bend * math.sin(i * math.pi / 8), y + py)
                    for i, (px, py) in enumerate(points)
                ]
                silk_thread(canvas, thread, (134, 158, 157), opacity)
        elif self.kind == "rocks":
            for i in range(4):
                rx = x + i * 1.7
                canvas.polygon(
                    [
                        (rx, y),
                        (rx + 2, y + 0.2),
                        (rx + 2.3, y + 1.5),
                        (rx + 0.8, y + 2.6),
                    ],
                    (83 + i * 6, 94 + i * 5, 91 + i * 4),
                )
        elif self.kind == "flashlight":
            canvas.rectangle(x, y, 4, 1.5, (131, 139, 105))
            canvas.rectangle(x + 3, y - 0.3, 1.5, 2, (200, 203, 149))
            canvas.circle(x + 4, y + 0.5, 2.5, (230, 226, 165), 0.12)
        elif self.kind == "cheese":
            canvas.polygon([(x, y), (x + 4, y), (x + 3.5, y + 2.6)], (224, 186, 89))
            canvas.pixel(x + 2, y + 0.7, (145, 111, 52))
            canvas.pixel(x + 3.1, y + 1.4, (145, 111, 52))
        elif self.kind == "lever":
            if self.world.scene.rat.lever_time is not None:
                return
            canvas.rectangle(x, y, 3, 2, (83, 93, 87))
            raised = not self.world.external_signals.get("rat_lever", False)
            canvas.line(
                x + 1.5, y + 1, x + (0 if raised else 4), y + 5, (163, 177, 164)
            )
            canvas.circle(x + (0 if raised else 4), y + 5, 1, (174, 85, 70))
        else:
            canvas.rectangle(x, y, 9, 3, (57, 77, 80))
            for i in range(4):
                canvas.line(x + i * 2, y, x + i * 2 + 1, y + 3, (110, 128, 120))


class Rat(Entity):
    """The supplied rat sheets, anchored at the feet through every animation."""

    def __init__(self, world, x, y, sleeping=True):
        super().__init__(x, y, 13, 17, 6)
        self.world = world
        self.timelines = BOTH
        self.hidden_until_button = False
        self.enabled = True
        self._sleeping = sleeping
        self.wake_time = None if sleeping else 2.0
        self.lever_time = None

    @property
    def sleeping(self):
        return self._sleeping

    @sleeping.setter
    def sleeping(self, value):
        if self._sleeping and not value:
            self.wake_time = 0
        self._sleeping = value
        if value:
            self.wake_time = None

    def update(self, game, delta_time):
        self.enabled = self.world.timeline in self.timelines
        if self.wake_time is not None:
            self.wake_time += delta_time

    def animation(self, time):
        if self.sleeping:
            return "sleep", int(time * 1.6) % 2
        if self.lever_time is not None:
            return "lever", min(3, int(self.lever_time * 4))
        if self.wake_time is not None and self.wake_time < 0.91:
            return "wake", min(6, int(self.wake_time / 0.13))
        return "wake", 0 if time % 5 < 0.12 else 1

    def draw(self, game, canvas, frame=None, bounds=None):
        if frame is None:
            if self.world.timeline not in self.timelines or (self.hidden_until_button and not self.world.scene.button_eaten):
                return
            name, index = self.animation(game.elapsed_time)
            data = self.frame_metadata[name]
            height = 17
            width = height * data["aspect"]
            x = self.x + 6 - width * data["anchor_x"]
            y = self.y - height * (1 - data["anchor_y"])
        else:
            name, index = frame
            x, y, width, height = bounds
        if name == 'sleep' and index % 2 == 0:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6443871, 0.2444853), ('C', 0.8550968, -0.02769118, 0.9100645, 0.1861618, 0.7818065, 0.2153235)], (105, 77, 54), fill=False, stroke_width=0.03774719)
            art.path([('M', 0.387871, 0.6235882), ('Q', 0.2596129, 0.4972206, 0.2412903, 0.1667206), ('Q', 0.3787097, 0.02091176, 0.6535484, 0.07923529), ('Q', 0.7726452, 0.1958824, 0.6627097, 0.4194559), ('L', 0.5527742, 0.6138676), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01887359)
            art.path([('M', 0.4611613, 0.5263824), ('Q', 0.3237419, 0.4000147, 0.3787097, 0.1472794), ('Q', 0.4794839, 0.05979412, 0.6169032, 0.1472794), ('L', 0.6077419, 0.4972206), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2596129, 0.6624706), ('Q', 0.232129, 0.8374412, 0.3512258, 0.7985588), ('Q', 0.452, 0.8763235, 0.5710968, 0.7791176), ('Q', 0.7268387, 0.8277206, 0.6993548, 0.6624706), ('L', 0.7818065, 0.5555441), ('L', 0.6443871, 0.4486176), ('L', 0.4336774, 0.4875), ('L', 0.2504516, 0.5749853), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01887359)
            art.ellipse(0.3237419, 0.7888382, 0.0916129, 0.09720588, (118, 83, 58))
            art.ellipse(0.6352258, 0.7791176, 0.0916129, 0.09720588, (121, 85, 60))
            art.ellipse(0.3237419, 0.7888382, 0.06412903, 0.06804412, (175, 121, 98))
            art.ellipse(0.6352258, 0.7791176, 0.06412903, 0.06804412, (175, 121, 98))
            art.ellipse(0.4245161, 0.6333088, 0.02290323, 0.007776471, (21, 28, 22))
            art.ellipse(0.6352258, 0.6333088, 0.02290323, 0.007776471, (21, 28, 22))
            art.ellipse(0.2779355, 0.5652647, 0.03664516, 0.02916176, (153, 111, 84))
            art.path([('M', 0.3145806, 0.5263824), ('L', 0.1954839, 0.5361029), ('M', 0.3329032, 0.4972206), ('L', 0.2046452, 0.4777794)], (175, 147, 110), fill=False, stroke_width=0.009436797)
            art.path([('M', 0.3970323, 0.4097353), ('Q', 0.3145806, 0.3028088, 0.3970323, 0.2153235), ('M', 0.6077419, 0.4097353), ('Q', 0.6810323, 0.3028088, 0.5985806, 0.1958824)], (91, 65, 42), fill=False, stroke_width=0.04718398)
            art.path([('M', 0.3145806, 0.09867647), ('L', 0.2962581, 0.04035294), ('L', 0.4336774, 0.04035294), ('M', 0.5710968, 0.09867647), ('L', 0.5619355, 0.04035294), ('L', 0.6901935, 0.04035294)], (148, 117, 74), fill=False, stroke_width=0.03774719)
        elif name == 'sleep' and index % 2 == 1:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6452683, 0.2522059), ('C', 0.8719024, -0.02697059, 0.9310244, 0.1923824, 0.7930732, 0.2222941)], (105, 77, 54), fill=False, stroke_width=0.0396478)
            art.path([('M', 0.3693659, 0.6410588), ('Q', 0.2314146, 0.5114412, 0.2117073, 0.1724412), ('Q', 0.3595122, 0.02288235, 0.655122, 0.08270588), ('Q', 0.7832195, 0.2023529, 0.6649756, 0.4316765), ('L', 0.5467317, 0.6310882), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.0198239)
            art.path([('M', 0.4481951, 0.5413529), ('Q', 0.3003902, 0.4117353, 0.3595122, 0.1525), ('Q', 0.4679024, 0.06276471, 0.6157073, 0.1525), ('L', 0.6058537, 0.5114412), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2314146, 0.6809412), ('Q', 0.2018537, 0.8604118, 0.3299512, 0.8205294), ('Q', 0.4383415, 0.9002941, 0.566439, 0.8005882), ('Q', 0.7339512, 0.8504412, 0.7043902, 0.6809412), ('L', 0.7930732, 0.5712647), ('L', 0.6452683, 0.4615882), ('L', 0.4186341, 0.5014706), ('L', 0.221561, 0.5912059), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.0198239)
            art.ellipse(0.3003902, 0.8105588, 0.09853659, 0.09970588, (118, 83, 58))
            art.ellipse(0.6354146, 0.8005882, 0.09853659, 0.09970588, (121, 85, 60))
            art.ellipse(0.3003902, 0.8105588, 0.06897561, 0.06979412, (175, 121, 98))
            art.ellipse(0.6354146, 0.8005882, 0.06897561, 0.06979412, (175, 121, 98))
            art.ellipse(0.4087805, 0.6510294, 0.02463415, 0.007976471, (21, 28, 22))
            art.ellipse(0.6354146, 0.6510294, 0.02463415, 0.007976471, (21, 28, 22))
            art.ellipse(0.251122, 0.5812353, 0.03941463, 0.02991176, (153, 111, 84))
            art.path([('M', 0.2905366, 0.5413529), ('L', 0.162439, 0.5513235), ('M', 0.3102439, 0.5114412), ('L', 0.1722927, 0.4915)], (175, 147, 110), fill=False, stroke_width=0.009911951)
            art.path([('M', 0.3792195, 0.4217059), ('Q', 0.2905366, 0.3120294, 0.3792195, 0.2222941), ('M', 0.6058537, 0.4217059), ('Q', 0.6846829, 0.3120294, 0.596, 0.2023529)], (91, 65, 42), fill=False, stroke_width=0.04955975)
            art.path([('M', 0.2905366, 0.1026471), ('L', 0.2708293, 0.04282353), ('L', 0.4186341, 0.04282353), ('M', 0.566439, 0.1026471), ('L', 0.5565854, 0.04282353), ('L', 0.6945366, 0.04282353)], (148, 117, 74), fill=False, stroke_width=0.0396478)
        elif name == 'wake' and index % 7 == 0:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6621918, 0.2449456), ('C', 0.8780137, -0.02939347, 0.9343151, 0.1861586, 0.8029452, 0.2155521)], (105, 77, 54), fill=False, stroke_width=0.03835382)
            art.path([('M', 0.3994521, 0.6270607), ('Q', 0.2680822, 0.499689, 0.2493151, 0.166563), ('Q', 0.3900685, 0.01959565, 0.6715753, 0.07838258), ('Q', 0.7935616, 0.1959565, 0.6809589, 0.4213064), ('L', 0.5683562, 0.6172628), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01917691)
            art.path([('M', 0.4745205, 0.5290824), ('Q', 0.3337671, 0.4017107, 0.3900685, 0.1469673), ('Q', 0.4932877, 0.05878694, 0.6340411, 0.1469673), ('L', 0.6246575, 0.499689), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2680822, 0.6662519), ('Q', 0.2399315, 0.8426128, 0.3619178, 0.8034215), ('Q', 0.465137, 0.881804, 0.5871233, 0.7838258), ('Q', 0.7466438, 0.8328149, 0.7184932, 0.6662519), ('L', 0.8029452, 0.5584759), ('L', 0.6621918, 0.4506998), ('L', 0.4463699, 0.4898911), ('L', 0.2586986, 0.5780715), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01917691)
            art.ellipse(0.3337671, 0.7936236, 0.09383562, 0.09797823, (118, 83, 58))
            art.ellipse(0.6528082, 0.7838258, 0.09383562, 0.09797823, (121, 85, 60))
            art.ellipse(0.3337671, 0.7936236, 0.06568493, 0.06858476, (175, 121, 98))
            art.ellipse(0.6528082, 0.7838258, 0.06568493, 0.06858476, (175, 121, 98))
            art.ellipse(0.4369863, 0.6368585, 0.0234589, 0.007838258, (21, 28, 22))
            art.ellipse(0.6528082, 0.6368585, 0.0234589, 0.007838258, (21, 28, 22))
            art.ellipse(0.2868493, 0.5682737, 0.03753425, 0.02939347, (153, 111, 84))
            art.path([('M', 0.3243836, 0.5290824), ('L', 0.2023973, 0.5388802), ('M', 0.3431507, 0.499689), ('L', 0.2117808, 0.4800933)], (175, 147, 110), fill=False, stroke_width=0.009588455)
            art.path([('M', 0.4088356, 0.4115086), ('Q', 0.3243836, 0.3037325, 0.4088356, 0.2155521), ('M', 0.6246575, 0.4115086), ('Q', 0.699726, 0.3037325, 0.615274, 0.1959565)], (91, 65, 42), fill=False, stroke_width=0.04794228)
            art.path([('M', 0.3243836, 0.09797823), ('L', 0.3056164, 0.03919129), ('L', 0.4463699, 0.03919129), ('M', 0.5871233, 0.09797823), ('L', 0.5777397, 0.03919129), ('L', 0.7091096, 0.03919129)], (148, 117, 74), fill=False, stroke_width=0.03835382)
        elif name == 'wake' and index % 7 == 1:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6621918, 0.2449456), ('C', 0.8780137, -0.02939347, 0.9343151, 0.1861586, 0.8029452, 0.2155521)], (105, 77, 54), fill=False, stroke_width=0.03835382)
            art.path([('M', 0.3994521, 0.6270607), ('Q', 0.2680822, 0.499689, 0.2493151, 0.166563), ('Q', 0.3900685, 0.01959565, 0.6715753, 0.07838258), ('Q', 0.7935616, 0.1959565, 0.6809589, 0.4213064), ('L', 0.5683562, 0.6172628), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01917691)
            art.path([('M', 0.4745205, 0.5290824), ('Q', 0.3337671, 0.4017107, 0.3900685, 0.1469673), ('Q', 0.4932877, 0.05878694, 0.6340411, 0.1469673), ('L', 0.6246575, 0.499689), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2680822, 0.6662519), ('Q', 0.2399315, 0.8426128, 0.3619178, 0.8034215), ('Q', 0.465137, 0.881804, 0.5871233, 0.7838258), ('Q', 0.7466438, 0.8328149, 0.7184932, 0.6662519), ('L', 0.8029452, 0.5584759), ('L', 0.6621918, 0.4506998), ('L', 0.4463699, 0.4898911), ('L', 0.2586986, 0.5780715), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01917691)
            art.ellipse(0.3337671, 0.7936236, 0.09383562, 0.09797823, (118, 83, 58))
            art.ellipse(0.6528082, 0.7838258, 0.09383562, 0.09797823, (121, 85, 60))
            art.ellipse(0.3337671, 0.7936236, 0.06568493, 0.06858476, (175, 121, 98))
            art.ellipse(0.6528082, 0.7838258, 0.06568493, 0.06858476, (175, 121, 98))
            art.ellipse(0.4369863, 0.6368585, 0.0234589, 0.0274339, (21, 28, 22))
            art.ellipse(0.6528082, 0.6368585, 0.0234589, 0.0274339, (21, 28, 22))
            art.ellipse(0.2868493, 0.5682737, 0.03753425, 0.02939347, (153, 111, 84))
            art.path([('M', 0.3243836, 0.5290824), ('L', 0.2023973, 0.5388802), ('M', 0.3431507, 0.499689), ('L', 0.2117808, 0.4800933)], (175, 147, 110), fill=False, stroke_width=0.009588455)
            art.path([('M', 0.4088356, 0.4115086), ('Q', 0.3243836, 0.3037325, 0.4088356, 0.2155521), ('M', 0.6246575, 0.4115086), ('Q', 0.699726, 0.3037325, 0.615274, 0.1959565)], (91, 65, 42), fill=False, stroke_width=0.04794228)
            art.path([('M', 0.3243836, 0.09797823), ('L', 0.3056164, 0.03919129), ('L', 0.4463699, 0.03919129), ('M', 0.5871233, 0.09797823), ('L', 0.5777397, 0.03919129), ('L', 0.7091096, 0.03919129)], (148, 117, 74), fill=False, stroke_width=0.03835382)
        elif name == 'wake' and index % 7 == 2:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6621918, 0.2449456), ('C', 0.8780137, -0.02939347, 0.9343151, 0.1861586, 0.8029452, 0.2155521)], (105, 77, 54), fill=False, stroke_width=0.03835382)
            art.path([('M', 0.3994521, 0.6270607), ('Q', 0.2680822, 0.499689, 0.2493151, 0.166563), ('Q', 0.3900685, 0.01959565, 0.6715753, 0.07838258), ('Q', 0.7935616, 0.1959565, 0.6809589, 0.4213064), ('L', 0.5683562, 0.6172628), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01917691)
            art.path([('M', 0.4745205, 0.5290824), ('Q', 0.3337671, 0.4017107, 0.3900685, 0.1469673), ('Q', 0.4932877, 0.05878694, 0.6340411, 0.1469673), ('L', 0.6246575, 0.499689), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2680822, 0.6662519), ('Q', 0.2399315, 0.8426128, 0.3619178, 0.8034215), ('Q', 0.465137, 0.881804, 0.5871233, 0.7838258), ('Q', 0.7466438, 0.8328149, 0.7184932, 0.6662519), ('L', 0.8029452, 0.5584759), ('L', 0.6621918, 0.4506998), ('L', 0.4463699, 0.4898911), ('L', 0.2586986, 0.5780715), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01917691)
            art.ellipse(0.3337671, 0.7936236, 0.09383562, 0.09797823, (118, 83, 58))
            art.ellipse(0.6528082, 0.7838258, 0.09383562, 0.09797823, (121, 85, 60))
            art.ellipse(0.3337671, 0.7936236, 0.06568493, 0.06858476, (175, 121, 98))
            art.ellipse(0.6528082, 0.7838258, 0.06568493, 0.06858476, (175, 121, 98))
            art.ellipse(0.4369863, 0.6368585, 0.0234589, 0.007838258, (21, 28, 22))
            art.ellipse(0.6528082, 0.6368585, 0.0234589, 0.007838258, (21, 28, 22))
            art.ellipse(0.2868493, 0.5682737, 0.03753425, 0.02939347, (153, 111, 84))
            art.path([('M', 0.3243836, 0.5290824), ('L', 0.2023973, 0.5388802), ('M', 0.3431507, 0.499689), ('L', 0.2117808, 0.4800933)], (175, 147, 110), fill=False, stroke_width=0.009588455)
            art.path([('M', 0.4088356, 0.4115086), ('Q', 0.3243836, 0.3037325, 0.4088356, 0.2155521), ('M', 0.6246575, 0.4115086), ('Q', 0.699726, 0.3037325, 0.615274, 0.1959565)], (91, 65, 42), fill=False, stroke_width=0.04794228)
            art.path([('M', 0.3243836, 0.09797823), ('L', 0.3056164, 0.03919129), ('L', 0.4463699, 0.03919129), ('M', 0.5871233, 0.09797823), ('L', 0.5777397, 0.03919129), ('L', 0.7091096, 0.03919129)], (148, 117, 74), fill=False, stroke_width=0.03835382)
        elif name == 'wake' and index % 7 == 3:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6621918, 0.2445568), ('C', 0.8780137, -0.02934681, 0.9343151, 0.1858631, 0.8029452, 0.21521)], (105, 77, 54), fill=False, stroke_width=0.03832337)
            art.path([('M', 0.3994521, 0.6260653), ('Q', 0.2680822, 0.4988958, 0.2493151, 0.1662986), ('Q', 0.3900685, 0.01956454, 0.6715753, 0.07825816), ('Q', 0.7935616, 0.1956454, 0.6809589, 0.4206376), ('L', 0.5683562, 0.616283), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01916168)
            art.path([('M', 0.4745205, 0.5282426), ('Q', 0.3337671, 0.4010731, 0.3900685, 0.1467341), ('Q', 0.4932877, 0.05869362, 0.6340411, 0.1467341), ('L', 0.6246575, 0.4988958), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2680822, 0.6651944), ('Q', 0.2399315, 0.8412753, 0.3619178, 0.8021462), ('Q', 0.465137, 0.8804044, 0.5871233, 0.7825816), ('Q', 0.7466438, 0.831493, 0.7184932, 0.6651944), ('L', 0.8029452, 0.5575894), ('L', 0.6621918, 0.4499844), ('L', 0.4463699, 0.4891135), ('L', 0.2586986, 0.577154), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01916168)
            art.ellipse(0.3337671, 0.7923639, 0.09383562, 0.09782271, (118, 83, 58))
            art.ellipse(0.6528082, 0.7825816, 0.09383562, 0.09782271, (121, 85, 60))
            art.ellipse(0.3337671, 0.7923639, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.6528082, 0.7825816, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.4369863, 0.6358476, 0.0234589, 0.02739036, (21, 28, 22))
            art.ellipse(0.6528082, 0.6358476, 0.0234589, 0.02739036, (21, 28, 22))
            art.ellipse(0.2868493, 0.5673717, 0.03753425, 0.02934681, (153, 111, 84))
            art.path([('M', 0.3243836, 0.5282426), ('L', 0.2023973, 0.5380249), ('M', 0.3431507, 0.4988958), ('L', 0.2117808, 0.4793313)], (175, 147, 110), fill=False, stroke_width=0.009580842)
            art.path([('M', 0.4088356, 0.4108554), ('Q', 0.3243836, 0.3032504, 0.4088356, 0.21521), ('M', 0.6246575, 0.4108554), ('Q', 0.699726, 0.3032504, 0.615274, 0.1956454)], (91, 65, 42), fill=False, stroke_width=0.04790421)
            art.path([('M', 0.3243836, 0.09782271), ('L', 0.3056164, 0.03912908), ('L', 0.4463699, 0.03912908), ('M', 0.5871233, 0.09782271), ('L', 0.5777397, 0.03912908), ('L', 0.7091096, 0.03912908)], (148, 117, 74), fill=False, stroke_width=0.03832337)
        elif name == 'wake' and index % 7 == 4:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6621918, 0.2445568), ('C', 0.8780137, -0.02934681, 0.9343151, 0.1858631, 0.8029452, 0.21521)], (105, 77, 54), fill=False, stroke_width=0.03832337)
            art.path([('M', 0.3994521, 0.6260653), ('Q', 0.2680822, 0.4988958, 0.2493151, 0.1662986), ('Q', 0.3900685, 0.01956454, 0.6715753, 0.07825816), ('Q', 0.7935616, 0.1956454, 0.6809589, 0.4206376), ('L', 0.5683562, 0.616283), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01916168)
            art.path([('M', 0.4745205, 0.5282426), ('Q', 0.3337671, 0.4010731, 0.3900685, 0.1467341), ('Q', 0.4932877, 0.05869362, 0.6340411, 0.1467341), ('L', 0.6246575, 0.4988958), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2680822, 0.6651944), ('Q', 0.2399315, 0.8412753, 0.3619178, 0.8021462), ('Q', 0.465137, 0.8804044, 0.5871233, 0.7825816), ('Q', 0.7466438, 0.831493, 0.7184932, 0.6651944), ('L', 0.8029452, 0.5575894), ('L', 0.6621918, 0.4499844), ('L', 0.4463699, 0.4891135), ('L', 0.2586986, 0.577154), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01916168)
            art.ellipse(0.3337671, 0.7923639, 0.09383562, 0.09782271, (118, 83, 58))
            art.ellipse(0.6528082, 0.7825816, 0.09383562, 0.09782271, (121, 85, 60))
            art.ellipse(0.3337671, 0.7923639, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.6528082, 0.7825816, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.4369863, 0.6358476, 0.0234589, 0.007825816, (21, 28, 22))
            art.ellipse(0.6528082, 0.6358476, 0.0234589, 0.007825816, (21, 28, 22))
            art.ellipse(0.2868493, 0.5673717, 0.03753425, 0.02934681, (153, 111, 84))
            art.path([('M', 0.3243836, 0.5282426), ('L', 0.2023973, 0.5380249), ('M', 0.3431507, 0.4988958), ('L', 0.2117808, 0.4793313)], (175, 147, 110), fill=False, stroke_width=0.009580842)
            art.path([('M', 0.4088356, 0.4108554), ('Q', 0.3243836, 0.3032504, 0.4088356, 0.21521), ('M', 0.6246575, 0.4108554), ('Q', 0.699726, 0.3032504, 0.615274, 0.1956454)], (91, 65, 42), fill=False, stroke_width=0.04790421)
            art.path([('M', 0.3243836, 0.09782271), ('L', 0.3056164, 0.03912908), ('L', 0.4463699, 0.03912908), ('M', 0.5871233, 0.09782271), ('L', 0.5777397, 0.03912908), ('L', 0.7091096, 0.03912908)], (148, 117, 74), fill=False, stroke_width=0.03832337)
        elif name == 'wake' and index % 7 == 5:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6621918, 0.2445568), ('C', 0.8780137, -0.02934681, 0.9343151, 0.1858631, 0.8029452, 0.21521)], (105, 77, 54), fill=False, stroke_width=0.03832337)
            art.path([('M', 0.3994521, 0.6260653), ('Q', 0.2680822, 0.4988958, 0.2493151, 0.1662986), ('Q', 0.3900685, 0.01956454, 0.6715753, 0.07825816), ('Q', 0.7935616, 0.1956454, 0.6809589, 0.4206376), ('L', 0.5683562, 0.616283), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01916168)
            art.path([('M', 0.4745205, 0.5282426), ('Q', 0.3337671, 0.4010731, 0.3900685, 0.1467341), ('Q', 0.4932877, 0.05869362, 0.6340411, 0.1467341), ('L', 0.6246575, 0.4988958), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2680822, 0.6651944), ('Q', 0.2399315, 0.8412753, 0.3619178, 0.8021462), ('Q', 0.465137, 0.8804044, 0.5871233, 0.7825816), ('Q', 0.7466438, 0.831493, 0.7184932, 0.6651944), ('L', 0.8029452, 0.5575894), ('L', 0.6621918, 0.4499844), ('L', 0.4463699, 0.4891135), ('L', 0.2586986, 0.577154), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01916168)
            art.ellipse(0.3337671, 0.7923639, 0.09383562, 0.09782271, (118, 83, 58))
            art.ellipse(0.6528082, 0.7825816, 0.09383562, 0.09782271, (121, 85, 60))
            art.ellipse(0.3337671, 0.7923639, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.6528082, 0.7825816, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.4369863, 0.6358476, 0.0234589, 0.02739036, (21, 28, 22))
            art.ellipse(0.6528082, 0.6358476, 0.0234589, 0.02739036, (21, 28, 22))
            art.ellipse(0.2868493, 0.5673717, 0.03753425, 0.02934681, (153, 111, 84))
            art.path([('M', 0.3243836, 0.5282426), ('L', 0.2023973, 0.5380249), ('M', 0.3431507, 0.4988958), ('L', 0.2117808, 0.4793313)], (175, 147, 110), fill=False, stroke_width=0.009580842)
            art.path([('M', 0.4088356, 0.4108554), ('Q', 0.3243836, 0.3032504, 0.4088356, 0.21521), ('M', 0.6246575, 0.4108554), ('Q', 0.699726, 0.3032504, 0.615274, 0.1956454)], (91, 65, 42), fill=False, stroke_width=0.04790421)
            art.path([('M', 0.3243836, 0.09782271), ('L', 0.3056164, 0.03912908), ('L', 0.4463699, 0.03912908), ('M', 0.5871233, 0.09782271), ('L', 0.5777397, 0.03912908), ('L', 0.7091096, 0.03912908)], (148, 117, 74), fill=False, stroke_width=0.03832337)
        elif name == 'wake' and index % 7 == 6:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.6621918, 0.2445568), ('C', 0.8780137, -0.02934681, 0.9343151, 0.1858631, 0.8029452, 0.21521)], (105, 77, 54), fill=False, stroke_width=0.03832337)
            art.path([('M', 0.3994521, 0.6260653), ('Q', 0.2680822, 0.4988958, 0.2493151, 0.1662986), ('Q', 0.3900685, 0.01956454, 0.6715753, 0.07825816), ('Q', 0.7935616, 0.1956454, 0.6809589, 0.4206376), ('L', 0.5683562, 0.616283), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01916168)
            art.path([('M', 0.4745205, 0.5282426), ('Q', 0.3337671, 0.4010731, 0.3900685, 0.1467341), ('Q', 0.4932877, 0.05869362, 0.6340411, 0.1467341), ('L', 0.6246575, 0.4988958), ('Z',)], (179, 147, 95))
            art.path([('M', 0.2680822, 0.6651944), ('Q', 0.2399315, 0.8412753, 0.3619178, 0.8021462), ('Q', 0.465137, 0.8804044, 0.5871233, 0.7825816), ('Q', 0.7466438, 0.831493, 0.7184932, 0.6651944), ('L', 0.8029452, 0.5575894), ('L', 0.6621918, 0.4499844), ('L', 0.4463699, 0.4891135), ('L', 0.2586986, 0.577154), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01916168)
            art.ellipse(0.3337671, 0.7923639, 0.09383562, 0.09782271, (118, 83, 58))
            art.ellipse(0.6528082, 0.7825816, 0.09383562, 0.09782271, (121, 85, 60))
            art.ellipse(0.3337671, 0.7923639, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.6528082, 0.7825816, 0.06568493, 0.06847589, (175, 121, 98))
            art.ellipse(0.4369863, 0.6358476, 0.0234589, 0.007825816, (21, 28, 22))
            art.ellipse(0.6528082, 0.6358476, 0.0234589, 0.007825816, (21, 28, 22))
            art.ellipse(0.2868493, 0.5673717, 0.03753425, 0.02934681, (153, 111, 84))
            art.path([('M', 0.3243836, 0.5282426), ('L', 0.2023973, 0.5380249), ('M', 0.3431507, 0.4988958), ('L', 0.2117808, 0.4793313)], (175, 147, 110), fill=False, stroke_width=0.009580842)
            art.path([('M', 0.4088356, 0.4108554), ('Q', 0.3243836, 0.3032504, 0.4088356, 0.21521), ('M', 0.6246575, 0.4108554), ('Q', 0.699726, 0.3032504, 0.615274, 0.1956454)], (91, 65, 42), fill=False, stroke_width=0.04790421)
            art.path([('M', 0.3243836, 0.09782271), ('L', 0.3056164, 0.03912908), ('L', 0.4463699, 0.03912908), ('M', 0.5871233, 0.09782271), ('L', 0.5777397, 0.03912908), ('L', 0.7091096, 0.03912908)], (148, 117, 74), fill=False, stroke_width=0.03832337)
        elif name == 'lever' and index % 4 == 0:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.9712151, 0.5092941), ('L', 0.990405, 0.5288824), ('L', 0.990405, 0), ('L', 0.9616201, 0), ('Z',)], (143, 17, 32))
            art.path([('M', 0.9808101, 0.2056765), ('L', 0.7121508, 0.4505294)], (37, 40, 44), fill=False, stroke_width=0.04847017)
            art.ellipse(0.7121508, 0.4505294, 0.0355014, 0.03623824, (210, 44, 60))
            art.path([('M', 0.4987587, 0.2448529), ('C', 0.6841335, -0.02938235, 0.7324922, 0.1860882, 0.6196553, 0.2154706)], (105, 77, 54), fill=False, stroke_width=0.03553891)
            art.path([('M', 0.2730849, 0.6268235), ('Q', 0.160248, 0.4995, 0.1441285, 0.1665), ('Q', 0.2650251, 0.01958824, 0.5068184, 0.07835294), ('Q', 0.6115955, 0.1958824, 0.5148782, 0.4211471), ('L', 0.4181609, 0.6170294), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01776946)
            art.path([('M', 0.3375631, 0.5288824), ('Q', 0.2166665, 0.4015588, 0.2650251, 0.1469118), ('Q', 0.3536827, 0.05876471, 0.4745793, 0.1469118), ('L', 0.4665196, 0.4995), ('Z',)], (179, 147, 95))
            art.path([('M', 0.160248, 0.666), ('Q', 0.1360687, 0.8422941, 0.2408458, 0.8031176), ('Q', 0.3295034, 0.8814706, 0.4342804, 0.7835294), ('Q', 0.5712966, 0.8325, 0.5471173, 0.666), ('L', 0.6196553, 0.5582647), ('L', 0.4987587, 0.4505294), ('L', 0.3133838, 0.4897059), ('L', 0.1521883, 0.5778529), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01776946)
            art.ellipse(0.2166665, 0.7933235, 0.06447821, 0.1273235, (118, 83, 58))
            art.ellipse(0.4906989, 0.7835294, 0.06447821, 0.1273235, (121, 85, 60))
            art.ellipse(0.2166665, 0.7933235, 0.04029888, 0.08814706, (175, 121, 98))
            art.ellipse(0.4906989, 0.7835294, 0.04029888, 0.08814706, (175, 121, 98))
            art.ellipse(0.305324, 0.6366176, 0.02014944, 0.02742353, (21, 28, 22))
            art.ellipse(0.4906989, 0.6366176, 0.02014944, 0.02742353, (21, 28, 22))
            art.ellipse(0.1763676, 0.5680588, 0.03223911, 0.02938235, (153, 111, 84))
            art.path([('M', 0.2086067, 0.5288824), ('L', 0.1038296, 0.5386765), ('M', 0.2247263, 0.4995), ('L', 0.1118894, 0.4799118)], (175, 147, 110), fill=False, stroke_width=0.008884728)
            art.path([('M', 0.2811447, 0.4113529), ('Q', 0.2086067, 0.3036176, 0.2811447, 0.2154706), ('M', 0.4665196, 0.4113529), ('Q', 0.5309978, 0.3036176, 0.4584598, 0.1958824)], (91, 65, 42), fill=False, stroke_width=0.04442364)
            art.path([('M', 0.2086067, 0.09794118), ('L', 0.1924872, 0.03917647), ('L', 0.3133838, 0.03917647), ('M', 0.4342804, 0.09794118), ('L', 0.4262207, 0.03917647), ('L', 0.5390575, 0.03917647)], (148, 117, 74), fill=False, stroke_width=0.03553891)
        elif name == 'lever' and index % 4 == 1:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.97, 0.5092941), ('L', 0.99, 0.5288824), ('L', 0.99, 0), ('L', 0.96, 0), ('Z',)], (143, 17, 32))
            art.path([('M', 0.98, 0.2056765), ('L', 0.7, 0.4505294)], (37, 40, 44), fill=False, stroke_width=0.04948262)
            art.ellipse(0.7, 0.4505294, 0.037, 0.03623824, (210, 44, 60))
            art.path([('M', 0.2424, 0.2448529), ('C', 0.0492, -0.02938235, -0.0012, 0.1860882, 0.1164, 0.2154706)], (105, 77, 54), fill=False, stroke_width=0.03628125)
            art.path([('M', 0.4776, 0.6268235), ('Q', 0.5952, 0.4995, 0.612, 0.1665), ('Q', 0.486, 0.01958824, 0.234, 0.07835294), ('Q', 0.1248, 0.1958824, 0.2256, 0.4211471), ('L', 0.3264, 0.6170294), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01814063)
            art.path([('M', 0.4104, 0.5288824), ('Q', 0.5364, 0.4015588, 0.486, 0.1469118), ('Q', 0.3936, 0.05876471, 0.2676, 0.1469118), ('L', 0.276, 0.4995), ('Z',)], (179, 147, 95))
            art.path([('M', 0.5952, 0.666), ('Q', 0.6204, 0.8422941, 0.5112, 0.8031176), ('Q', 0.4188, 0.8814706, 0.3096, 0.7835294), ('Q', 0.1668, 0.8325, 0.192, 0.666), ('L', 0.1164, 0.5582647), ('L', 0.2424, 0.4505294), ('L', 0.4356, 0.4897059), ('L', 0.6036, 0.5778529), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01814063)
            art.ellipse(0.5364, 0.7933235, 0.0672, 0.1273235, (118, 83, 58))
            art.ellipse(0.2508, 0.7835294, 0.0672, 0.1273235, (121, 85, 60))
            art.ellipse(0.5364, 0.7933235, 0.042, 0.08814706, (175, 121, 98))
            art.ellipse(0.2508, 0.7835294, 0.042, 0.08814706, (175, 121, 98))
            art.ellipse(0.444, 0.6366176, 0.021, 0.02742353, (21, 28, 22))
            art.ellipse(0.2508, 0.6366176, 0.021, 0.02742353, (21, 28, 22))
            art.ellipse(0.5784, 0.5680588, 0.0336, 0.02938235, (153, 111, 84))
            art.path([('M', 0.5448, 0.5288824), ('L', 0.654, 0.5386765), ('M', 0.528, 0.4995), ('L', 0.6456, 0.4799118)], (175, 147, 110), fill=False, stroke_width=0.009070314)
            art.path([('M', 0.4692, 0.4113529), ('Q', 0.5448, 0.3036176, 0.4692, 0.2154706), ('M', 0.276, 0.4113529), ('Q', 0.2088, 0.3036176, 0.2844, 0.1958824)], (91, 65, 42), fill=False, stroke_width=0.04535157)
            art.path([('M', 0.5448, 0.09794118), ('L', 0.5616, 0.03917647), ('L', 0.4356, 0.03917647), ('M', 0.3096, 0.09794118), ('L', 0.318, 0.03917647), ('L', 0.2004, 0.03917647)], (148, 117, 74), fill=False, stroke_width=0.03628125)
        elif name == 'lever' and index % 4 == 2:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.97, 0.5092941), ('L', 0.99, 0.5288824), ('L', 0.99, 0), ('L', 0.96, 0), ('Z',)], (143, 17, 32))
            art.path([('M', 0.98, 0.2056765), ('L', 0.7, 0.4505294)], (37, 40, 44), fill=False, stroke_width=0.04948262)
            art.ellipse(0.7, 0.4505294, 0.037, 0.03623824, (210, 44, 60))
            art.path([('M', 0.2424, 0.2448529), ('C', 0.0492, -0.02938235, -0.0012, 0.1860882, 0.1164, 0.2154706)], (105, 77, 54), fill=False, stroke_width=0.03628125)
            art.path([('M', 0.4776, 0.6268235), ('Q', 0.5952, 0.4995, 0.612, 0.1665), ('Q', 0.486, 0.01958824, 0.234, 0.07835294), ('Q', 0.1248, 0.1958824, 0.2256, 0.4211471), ('L', 0.3264, 0.6170294), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01814063)
            art.path([('M', 0.4104, 0.5288824), ('Q', 0.5364, 0.4015588, 0.486, 0.1469118), ('Q', 0.3936, 0.05876471, 0.2676, 0.1469118), ('L', 0.276, 0.4995), ('Z',)], (179, 147, 95))
            art.path([('M', 0.5952, 0.666), ('Q', 0.6204, 0.8422941, 0.5112, 0.8031176), ('Q', 0.4188, 0.8814706, 0.3096, 0.7835294), ('Q', 0.1668, 0.8325, 0.192, 0.666), ('L', 0.1164, 0.5582647), ('L', 0.2424, 0.4505294), ('L', 0.4356, 0.4897059), ('L', 0.6036, 0.5778529), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01814063)
            art.ellipse(0.5364, 0.7933235, 0.0672, 0.1273235, (118, 83, 58))
            art.ellipse(0.2508, 0.7835294, 0.0672, 0.1273235, (121, 85, 60))
            art.ellipse(0.5364, 0.7933235, 0.042, 0.08814706, (175, 121, 98))
            art.ellipse(0.2508, 0.7835294, 0.042, 0.08814706, (175, 121, 98))
            art.ellipse(0.444, 0.6366176, 0.021, 0.02742353, (21, 28, 22))
            art.ellipse(0.2508, 0.6366176, 0.021, 0.02742353, (21, 28, 22))
            art.ellipse(0.5784, 0.5680588, 0.0336, 0.02938235, (153, 111, 84))
            art.path([('M', 0.5448, 0.5288824), ('L', 0.654, 0.5386765), ('M', 0.528, 0.4995), ('L', 0.6456, 0.4799118)], (175, 147, 110), fill=False, stroke_width=0.009070314)
            art.path([('M', 0.4692, 0.4113529), ('Q', 0.5448, 0.3036176, 0.4692, 0.2154706), ('M', 0.276, 0.4113529), ('Q', 0.2088, 0.3036176, 0.2844, 0.1958824)], (91, 65, 42), fill=False, stroke_width=0.04535157)
            art.path([('M', 0.5448, 0.09794118), ('L', 0.5616, 0.03917647), ('L', 0.4356, 0.03917647), ('M', 0.3096, 0.09794118), ('L', 0.318, 0.03917647), ('L', 0.2004, 0.03917647)], (148, 117, 74), fill=False, stroke_width=0.03628125)
            art.path([('M', 0.42, 0.4015588), ('Q', 0.54, 0.6757941, 0.62, 0.4995), ('L', 0.7, 0.4505294)], (135, 103, 70), fill=False, stroke_width=0.06927566)
            art.ellipse(0.7, 0.4505294, 0.042, 0.02938235, (161, 122, 84))
        elif name == 'lever' and index % 4 == 3:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.97, 0.5092941), ('L', 0.99, 0.5288824), ('L', 0.99, 0), ('L', 0.96, 0), ('Z',)], (143, 17, 32))
            art.path([('M', 0.98, 0.2056765), ('L', 0.7, 0.01958824)], (37, 40, 44), fill=False, stroke_width=0.04948262)
            art.ellipse(0.7, 0.01958824, 0.037, 0.03623824, (210, 44, 60))
            art.path([('M', 0.2424, 0.2448529), ('C', 0.0492, -0.02938235, -0.0012, 0.1860882, 0.1164, 0.2154706)], (105, 77, 54), fill=False, stroke_width=0.03628125)
            art.path([('M', 0.4776, 0.6268235), ('Q', 0.5952, 0.4995, 0.612, 0.1665), ('Q', 0.486, 0.01958824, 0.234, 0.07835294), ('Q', 0.1248, 0.1958824, 0.2256, 0.4211471), ('L', 0.3264, 0.6170294), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.01814063)
            art.path([('M', 0.4104, 0.5288824), ('Q', 0.5364, 0.4015588, 0.486, 0.1469118), ('Q', 0.3936, 0.05876471, 0.2676, 0.1469118), ('L', 0.276, 0.4995), ('Z',)], (179, 147, 95))
            art.path([('M', 0.5952, 0.666), ('Q', 0.6204, 0.8422941, 0.5112, 0.8031176), ('Q', 0.4188, 0.8814706, 0.3096, 0.7835294), ('Q', 0.1668, 0.8325, 0.192, 0.666), ('L', 0.1164, 0.5582647), ('L', 0.2424, 0.4505294), ('L', 0.4356, 0.4897059), ('L', 0.6036, 0.5778529), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.01814063)
            art.ellipse(0.5364, 0.7933235, 0.0672, 0.1273235, (118, 83, 58))
            art.ellipse(0.2508, 0.7835294, 0.0672, 0.1273235, (121, 85, 60))
            art.ellipse(0.5364, 0.7933235, 0.042, 0.08814706, (175, 121, 98))
            art.ellipse(0.2508, 0.7835294, 0.042, 0.08814706, (175, 121, 98))
            art.ellipse(0.444, 0.6366176, 0.021, 0.02742353, (21, 28, 22))
            art.ellipse(0.2508, 0.6366176, 0.021, 0.02742353, (21, 28, 22))
            art.ellipse(0.5784, 0.5680588, 0.0336, 0.02938235, (153, 111, 84))
            art.path([('M', 0.5448, 0.5288824), ('L', 0.654, 0.5386765), ('M', 0.528, 0.4995), ('L', 0.6456, 0.4799118)], (175, 147, 110), fill=False, stroke_width=0.009070314)
            art.path([('M', 0.4692, 0.4113529), ('Q', 0.5448, 0.3036176, 0.4692, 0.2154706), ('M', 0.276, 0.4113529), ('Q', 0.2088, 0.3036176, 0.2844, 0.1958824)], (91, 65, 42), fill=False, stroke_width=0.04535157)
            art.path([('M', 0.5448, 0.09794118), ('L', 0.5616, 0.03917647), ('L', 0.4356, 0.03917647), ('M', 0.3096, 0.09794118), ('L', 0.318, 0.03917647), ('L', 0.2004, 0.03917647)], (148, 117, 74), fill=False, stroke_width=0.03628125)
            art.path([('M', 0.42, 0.4015588), ('Q', 0.54, 0.1958824, 0.62, 0.06855882), ('L', 0.7, 0.01958824)], (135, 103, 70), fill=False, stroke_width=0.06927566)
            art.ellipse(0.7, 0.01958824, 0.042, 0.02938235, (161, 122, 84))
        elif name == 'avatar' and index % 1 == 0:
            art = canvas.local(x, y, width, height)
            gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
            art.path([('M', 0.664, -0.185), ('C', 0.917, -0.661, 0.983, -0.287, 0.829, -0.236)], (105, 77, 54), fill=False, stroke_width=0.05469918)
            art.path([('M', 0.356, 0.478), ('Q', 0.202, 0.257, 0.18, -0.321), ('Q', 0.345, -0.576, 0.675, -0.474), ('Q', 0.818, -0.27, 0.686, 0.121), ('L', 0.554, 0.461), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(42, 37, 30), stroke_width=0.02734959)
            art.path([('M', 0.444, 0.308), ('Q', 0.279, 0.087, 0.345, -0.355), ('Q', 0.466, -0.508, 0.631, -0.355), ('L', 0.62, 0.257), ('Z',)], (179, 147, 95))
            art.path([('M', 0.202, 0.546), ('Q', 0.169, 0.852, 0.312, 0.784), ('Q', 0.433, 0.92, 0.576, 0.75), ('Q', 0.763, 0.835, 0.73, 0.546), ('L', 0.829, 0.359), ('L', 0.664, 0.172), ('L', 0.411, 0.24), ('L', 0.191, 0.393), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(48, 36, 28), stroke_width=0.02734959)
            art.ellipse(0.279, 0.767, 0.088, 0.221, (118, 83, 58))
            art.ellipse(0.653, 0.75, 0.088, 0.221, (121, 85, 60))
            art.ellipse(0.279, 0.767, 0.055, 0.153, (175, 121, 98))
            art.ellipse(0.653, 0.75, 0.055, 0.153, (175, 121, 98))
            art.ellipse(0.4, 0.495, 0.0275, 0.0136, (21, 28, 22))
            art.ellipse(0.653, 0.495, 0.0275, 0.0136, (21, 28, 22))
            art.ellipse(0.224, 0.376, 0.044, 0.051, (153, 111, 84))
            art.path([('M', 0.268, 0.308), ('L', 0.125, 0.325), ('M', 0.29, 0.257), ('L', 0.136, 0.223)], (175, 147, 110), fill=False, stroke_width=0.01367479)
            art.path([('M', 0.367, 0.104), ('Q', 0.268, -0.083, 0.367, -0.236), ('M', 0.62, 0.104), ('Q', 0.708, -0.083, 0.609, -0.27)], (91, 65, 42), fill=False, stroke_width=0.06837397)
            art.path([('M', 0.268, -0.44), ('L', 0.246, -0.542), ('L', 0.411, -0.542), ('M', 0.576, -0.44), ('L', 0.565, -0.542), ('L', 0.719, -0.542)], (148, 117, 74), fill=False, stroke_width=0.05469918)
            art.rectangle(0.345, 0.478, 0.099, 0.051, (240, 238, 225))
            art.rectangle(0.598, 0.478, 0.099, 0.051, (240, 238, 225))
            art.rectangle(0.389, 0.478, 0.0275, 0.051, (23, 28, 22))
            art.rectangle(0.642, 0.478, 0.0275, 0.051, (23, 28, 22))
        if frame is None and self.sleeping:
            for index in range(3):
                phase = (game.elapsed_time * 0.6 + index / 3) % 1
                lettering(canvas, "Z", self.x + 7 + phase * 4, self.y + 16 + phase * 6, (117, 149, 135), 0.5)







    frame_metadata = {'sleep': {'aspect': 0.6838235294117647, 'anchor_x': 0.5, 'anchor_y': 0.98}, 'wake': {'aspect': 0.6811819595645412, 'anchor_x': 0.5, 'anchor_y': 0.98}, 'lever': {'aspect': 1.0529411764705883, 'anchor_x': 0.37, 'anchor_y': 0.9808823529411764}, 'avatar': {'aspect': 1.0, 'anchor_x': 0.5, 'anchor_y': 0.98}}
    frame_counts = {'sleep': 2, 'wake': 7, 'lever': 4, 'avatar': 1}


class Collapse(Entity):
    solid = True
    draw_when_disabled = True

    def __init__(self, world, x, y, width, height, trigger_x):
        super().__init__(x, y, width, height, 7)
        self.world, self.trigger_x = world, trigger_x
        self.time = None
        self.enabled = False

    def reset(self):
        self.time, self.enabled = None, False

    def update(self, game, delta_time):
        if self.time is None and game.player.x >= self.trigger_x:
            self.time = 0
            game.camera.shake_time = 0.65
        if self.time is not None:
            self.time += delta_time
            self.enabled = self.time >= 0.75

    def draw(self, game, canvas):
        if self.time is None:
            return
        fraction = max(0, 1 - self.time / 0.75)
        for i in range(12):
            x = self.x + (i * 7 % max(1, int(self.width)))
            y = self.y + (i * 3 % max(1, int(self.height))) + fraction * (12 + i % 4)
            canvas.polygon(
                [(x, y), (x + 2, y - 0.5), (x + 3, y + 1), (x + 0.5, y + 2)],
                (105 + i % 3 * 10, 116 + i % 3 * 8, 108),
            )


class LightFixture(Entity):
    def __init__(self, room):
        super().__init__(room.origin, room.floor, 200, 32, 7)
        self.room = room

    def draw(self, game, canvas):
        room = self.room
        canvas = RoomCanvas(canvas, room)
        past = room.scene.timeline == "lab"
        if room.number == 2:
            if past:
                for x in (75, 89):
                    canvas.line(x, 29, x, 22, (81, 100, 112))
                canvas.polygon([(72, 22), (92, 22), (90, 19), (74, 19)], (65, 83, 98))
                canvas.rectangle(75, 19, 14, 1.5, (244, 251, 220))
                canvas.polygon(
                    [(75, 19), (89, 19), (99, 0), (65, 0)], (240, 248, 189), 0.09
                )
                for x in (74, 90):
                    canvas.line(x, 19, x, 22, (144, 162, 170))
            else:
                # The fixture is visibly lying across the crushed crate's original site.
                canvas.line(83, 28, 79, 10, (59, 66, 59))
                canvas.polygon([(72, 6), (90, 2), (92, 4), (74, 8)], (89, 97, 82))
                for x in (73, 78, 89):
                    canvas.line(x, 0, x + 2, 1, (164, 179, 150))


class PlacementMark(Entity):
    """An unpowered construction outline marks the matching location in the past."""

    def __init__(self, x, y, world):
        super().__init__(x, y, 9, 2, 3)
        self.world = world

    def draw(self, game, canvas):
        if self.world.timeline == "lab":
            canvas.line(self.x, self.y, self.x + 9, self.y, (124, 160, 173))
            for x in (self.x, self.x + 9):
                canvas.line(x, self.y, x, self.y + 1, (124, 160, 173))


class Player(Entity):
    def __init__(self, game):
        super().__init__(8, 2, 4, 4, 6)
        self.game = game
        self.facing_direction = 1
        self.grounded = False
        self.coyote_time = self.jump_buffer_time = self.tilt = 0
        self.color = (194, 125, 73)
        self.wall_contact = 0
        self.landing_time = 0
        self.pose_scale_x = self.pose_scale_y = 1
        self.pose_bob = 0

    @property
    def sprinting(self):
        return self.game.keyboard.shift_held

    @property
    def swimming(self):
        return (
            self.game.stage in ("flood", "beach")
            and self.y < self.game.water_level + 0.5
        )

    def update(self, game, delta_time):
        from effects import dust_system

        if game.controls_locked:
            return
        self.landing_time = max(0, self.landing_time - delta_time)
        keyboard = game.keyboard
        axis = int(keyboard.down("d")) - int(keyboard.down("a"))
        vertical = int(keyboard.down("w") or keyboard.down("space")) - int(
            keyboard.down("s")
        )
        speed = 36 if self.sprinting else 23
        if axis:
            self.facing_direction = axis

        if self.y < -50 and game.dungeon is None:
            if 570 > self.x > 550:
                if self.y < random.randint(-80, -50):
                    self.velocity_y += random.uniform(-3, 7)
            elif self.y < -80:
                self.x, self.y, self.velocity_y = 8, 2, 0

        if self.swimming:
            self.velocity_y += random.uniform(-3, 3)
            self.velocity_x += (axis * speed - self.velocity_x) * min(1, delta_time * 4)
            target = vertical * 18 + 3
            self.velocity_y += (target - self.velocity_y) * min(1, delta_time * 4)
            self.move(self.velocity_x * delta_time, self.velocity_y * delta_time)
            if self.y <= -40:
                self.velocity_y += 2 * delta_time
            self.y = min(self.y, game.water_level + 1)
            self.grounded = False
            self.tilt += (clamp(self.velocity_y / 45, -0.5, 0.5) - self.tilt) * min(
                1, delta_time * 5
            )
            return
        self.velocity_x += (axis * speed - self.velocity_x) * min(1, delta_time * 12)
        self.coyote_time = (
            0.13 if self.grounded else max(0, self.coyote_time - delta_time)
        )
        self.jump_buffer_time = max(0, self.jump_buffer_time - delta_time)
        if game.key_pressed("space") or game.key_pressed("w"):
            self.jump_buffer_time = 0.16
        wall = game.blocked(self, self.facing_direction * 0.4)
        if self.jump_buffer_time and (self.coyote_time or wall):
            self.velocity_y = 29
            self.jump_buffer_time = self.coyote_time = 0
            self.grounded = False
            if wall:
                self.velocity_x = -self.facing_direction * 19
        self.velocity_y = max(-43, self.velocity_y - 58 * delta_time)
        if wall and axis and self.velocity_y < 0:
            self.velocity_y = max(self.velocity_y, -7)
        was_grounded = self.grounded
        motion = self.move(self.velocity_x * delta_time, self.velocity_y * delta_time)
        self.grounded = motion.grounded
        slope = 0
        if self.grounded:
            self.velocity_y = 0
            left_surface, right_surface = game.surface(self.x), game.surface(self.x + 4)
            if left_surface is not None and right_surface is not None:
                slope = math.atan2(right_surface - left_surface, 4)
            if not was_grounded:
                self.landing_time = 0.14
                game.particle_systems.append(dust_system(self.x + 2, self.y))
        self.wall_contact = axis if wall and axis and not self.grounded else 0
        if self.wall_contact:
            slope = self.wall_contact * 1.15
        aim = getattr(keyboard, "mouse_world", None)
        if aim is not None:
            dx, dy = aim[0] - self.x - 2, aim[1] - self.y - 2
            if abs(dx) > 0.5:
                self.facing_direction = 1 if dx > 0 else -1
            slope += clamp(math.atan2(dy, max(0.5, abs(dx))), -0.9, 0.9)
        self.tilt += (slope - self.tilt) * min(1, delta_time * 12)

    def move(self, delta_x, delta_y):
        if self.game.dungeon is not None:
            self.game.dungeon.puzzles.push_boxes(self, delta_x)
        return move_on_terrain(
            self.game,
            self,
            delta_x,
            delta_y,
            follow_ground=self.grounded and not self.swimming,
        )

    def transform_point(self, local_x, local_y):
        local_x *= self.facing_direction * self.pose_scale_x
        local_y = (local_y + 1) * self.pose_scale_y - 1 + self.pose_bob
        return (
            self.x
            + self.width / 2
            + local_x * math.cos(self.tilt)
            - (local_y + 1) * math.sin(self.tilt),
            self.y
            + local_x * math.sin(self.tilt)
            + (local_y + 1) * math.cos(self.tilt),
        )

    def draw(self, game, canvas, frame=None, bounds=None):
        if frame is not None:
            name, index = frame
            x, y, width, height = bounds
            if name == 'player_avatar_original':
                art = canvas.local(x, y, width, height)
                gradient_1 = {'stops': [(0.0, [145, 117, 77]), (0.55, [104, 83, 55]), (1.0, [60, 51, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
                art.path([('M', 0.35, 0.19), ('Q', 0.09, 0.03, 0.23, 0.37)], (73, 58, 44), fill=False, stroke_width=0.06)
                art.path([('M', 0.35, 0.19), ('Q', 0.09, 0.03, 0.23, 0.37)], (141, 116, 84), fill=False, stroke_width=0.035)
                art.path([('M', 0.71, 0.57), ('Q', 0.81, 0.4, 0.76, 0.14), ('L', 0.8, 0.03), ('L', 0.6, 0.03), ('L', 0.52, 0.23), ('L', 0.43, 0.03), ('L', 0.22, 0.03), ('L', 0.28, 0.16), ('Q', 0.2, 0.39, 0.34, 0.56), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(73, 58, 44), stroke_width=0.016)
                art.path([('M', 0.64, 0.44), ('Q', 0.59, 0.3, 0.63, 0.1), ('L', 0.49, 0.1), ('L', 0.41, 0.45), ('Z',)], (178, 154, 116))
                art.ellipse(0.34, 0.16, 0.17, 0.13, (104, 83, 55), gradient=gradient_1)
                art.path([('M', 0.74, 0.31), ('Q', 0.89, 0.1, 0.74, 0.03), ('L', 0.57, 0.03), ('L', 0.58, 0.39), ('M', 0.41, 0.4), ('L', 0.42, 0.04), ('L', 0.27, 0.04), ('L', 0.31, 0.32)], (104, 83, 55), gradient=gradient_1, stroke=(73, 58, 44), stroke_width=0.013)
                art.path([('M', 0.83, 0.78), ('L', 0.83, 0.97), ('L', 0.69, 0.88), ('Q', 0.58, 0.92, 0.47, 0.87), ('L', 0.34, 0.97), ('L', 0.33, 0.74), ('Q', 0.21, 0.64, 0.32, 0.51), ('L', 0.47, 0.45), ('L', 0.75, 0.48), ('L', 0.88, 0.58), ('L', 0.89, 0.7), ('Z',)], (104, 83, 55), gradient=gradient_1, stroke=(73, 58, 44), stroke_width=0.016)
                art.path([('M', 0.79, 0.91), ('L', 0.78, 0.76), ('L', 0.71, 0.84), ('Z',), ('M', 0.38, 0.9), ('L', 0.45, 0.8), ('L', 0.37, 0.76), ('Z',)], (177, 124, 101))
                art.path([('M', 0.86, 0.66), ('Q', 0.66, 0.72, 0.32, 0.66), ('L', 0.33, 0.55), ('Q', 0.57, 0.44, 0.81, 0.54), ('Z',)], (174, 146, 106))
                art.ellipse(0.73, 0.65, 0.02, 0.03, (39, 43, 35))
                art.ellipse(0.45, 0.65, 0.02, 0.03, (39, 43, 35))
                art.path([('M', 0.63, 0.58), ('L', 0.57, 0.59), ('L', 0.55, 0.56), ('L', 0.59, 0.53), ('Z',)], (149, 103, 80))
                art.path([('M', 0.68, 0.87), ('L', 0.66, 0.74), ('L', 0.61, 0.86), ('L', 0.58, 0.75), ('L', 0.54, 0.86), ('M', 0.84, 0.43), ('L', 0.74, 0.38), ('L', 0.83, 0.34), ('M', 0.44, 0.31), ('L', 0.34, 0.28), ('L', 0.41, 0.23)], (104, 80, 55))
            elif name == 'player_avatar':
                art = canvas.local(x, y, width, height)
                art.path([('M', 0.0625, 0.9375), ('L', 0.375, 0.78125), ('L', 0.625, 0.78125), ('L', 0.9375, 0.9375), ('L', 0.90625, 0.5625), ('L', 0.96875, 0.40625), ('L', 0.96875, 0.1875), ('L', 0.8125, 0.0625), ('L', 0.1875, 0.0625), ('L', 0.03125, 0.1875), ('L', 0.03125, 0.40625), ('L', 0.09375, 0.5625), ('Z',)], (64, 49, 41))
                art.path([('M', 0.125, 0.84375), ('L', 0.375, 0.6875), ('L', 0.625, 0.6875), ('L', 0.875, 0.84375), ('L', 0.84375, 0.53125), ('L', 0.90625, 0.375), ('L', 0.90625, 0.21875), ('L', 0.78125, 0.125), ('L', 0.21875, 0.125), ('L', 0.09375, 0.21875), ('L', 0.09375, 0.375), ('L', 0.15625, 0.53125), ('Z',)], (194, 125, 73))
                art.path([('M', 0.21875, 0.625), ('L', 0.375, 0.6875), ('L', 0.625, 0.6875), ('L', 0.8125, 0.59375), ('L', 0.8125, 0.3125), ('L', 0.71875, 0.1875), ('L', 0.25, 0.1875), ('L', 0.15625, 0.28125), ('L', 0.15625, 0.46875), ('Z',)], (228, 161, 98))
                art.path([('M', 0.8125, 0.59375), ('L', 0.84375, 0.46875), ('L', 0.90625, 0.375), ('L', 0.90625, 0.21875), ('L', 0.78125, 0.125), ('L', 0.59375, 0.125), ('L', 0.71875, 0.21875), ('L', 0.78125, 0.375), ('Z',)], (177, 106, 59))
                art.path([('M', 0.1875, 0.75), ('L', 0.3125, 0.65625), ('L', 0.1875, 0.59375), ('Z',), ('M', 0.8125, 0.75), ('L', 0.6875, 0.65625), ('L', 0.8125, 0.59375), ('Z',)], (216, 149, 131))
                art.path([('M', 0.34375, 0.6875), ('L', 0.4375, 0.6875), ('L', 0.4375, 0.5625), ('L', 0.40625, 0.5625), ('Z',), ('M', 0.5, 0.6875), ('L', 0.5625, 0.6875), ('L', 0.53125, 0.53125), ('L', 0.5, 0.53125), ('Z',), ('M', 0.625, 0.6875), ('L', 0.71875, 0.6875), ('L', 0.65625, 0.5625), ('L', 0.625, 0.5625), ('Z',)], (146, 85, 49))
                art.path([('M', 0.21875, 0.53125), ('L', 0.375, 0.53125), ('L', 0.375, 0.5), ('L', 0.21875, 0.5), ('Z',), ('M', 0.625, 0.59375), ('L', 0.78125, 0.59375), ('L', 0.78125, 0.5625), ('L', 0.625, 0.5625), ('Z',)], (240, 199, 139))
                art.path([('M', 0.21875, 0.46875), ('L', 0.375, 0.46875), ('L', 0.375, 0.34375), ('L', 0.21875, 0.34375), ('Z',), ('M', 0.625, 0.5), ('L', 0.78125, 0.5), ('L', 0.78125, 0.34375), ('L', 0.625, 0.34375), ('Z',)], (90, 60, 44))
                art.path([('M', 0.25, 0.46875), ('L', 0.34375, 0.46875), ('L', 0.34375, 0.375), ('L', 0.25, 0.375), ('Z',), ('M', 0.65625, 0.5), ('L', 0.75, 0.5), ('L', 0.75, 0.375), ('L', 0.65625, 0.375), ('Z',)], (229, 190, 118))
                art.path([('M', 0.28125, 0.46875), ('L', 0.3125, 0.46875), ('L', 0.3125, 0.375), ('L', 0.28125, 0.375), ('Z',), ('M', 0.6875, 0.5), ('L', 0.71875, 0.5), ('L', 0.71875, 0.375), ('L', 0.6875, 0.375), ('Z',)], (38, 53, 45))
                art.path([('M', 0.25, 0.46875), ('L', 0.28125, 0.46875), ('L', 0.28125, 0.4375), ('L', 0.25, 0.4375), ('Z',), ('M', 0.65625, 0.5), ('L', 0.6875, 0.5), ('L', 0.6875, 0.46875), ('L', 0.65625, 0.46875), ('Z',)], (255, 240, 200))
                art.path([('M', 0.25, 0.34375), ('L', 0.4375, 0.34375), ('L', 0.4375, 0.375), ('L', 0.59375, 0.375), ('L', 0.59375, 0.34375), ('L', 0.75, 0.34375), ('L', 0.75, 0.21875), ('L', 0.65625, 0.21875), ('L', 0.65625, 0.15625), ('L', 0.34375, 0.15625), ('L', 0.34375, 0.1875), ('L', 0.25, 0.1875), ('Z',)], (238, 209, 162))
                art.path([('M', 0.4375, 0.34375), ('L', 0.5625, 0.34375), ('L', 0.5625, 0.28125), ('L', 0.53125, 0.28125), ('L', 0.53125, 0.25), ('L', 0.46875, 0.25), ('L', 0.46875, 0.28125), ('L', 0.4375, 0.28125), ('Z',)], (183, 118, 98))
                art.path([('M', 0.46875, 0.25), ('L', 0.53125, 0.25), ('L', 0.53125, 0.21875), ('L', 0.59375, 0.21875), ('L', 0.59375, 0.1875), ('L', 0.53125, 0.1875), ('L', 0.53125, 0.21875), ('L', 0.46875, 0.21875), ('L', 0.46875, 0.1875), ('L', 0.40625, 0.1875), ('L', 0.40625, 0.21875), ('L', 0.46875, 0.21875), ('Z',)], (109, 72, 55))
                art.path([('M', 0, 0.375), ('L', 0.09375, 0.375), ('L', 0.09375, 0.34375), ('L', 0.21875, 0.34375), ('L', 0.21875, 0.3125), ('L', 0.09375, 0.3125), ('L', 0.09375, 0.34375), ('L', 0, 0.34375), ('Z',), ('M', 0.03125, 0.21875), ('L', 0.125, 0.21875), ('L', 0.125, 0.25), ('L', 0.21875, 0.25), ('L', 0.21875, 0.21875), ('L', 0.125, 0.21875), ('L', 0.125, 0.1875), ('L', 0.03125, 0.1875), ('Z',), ('M', 0.78125, 0.34375), ('L', 0.90625, 0.34375), ('L', 0.90625, 0.375), ('L', 1, 0.375), ('L', 1, 0.34375), ('L', 0.90625, 0.34375), ('L', 0.90625, 0.3125), ('L', 0.78125, 0.3125), ('Z',), ('M', 0.78125, 0.25), ('L', 0.90625, 0.25), ('L', 0.90625, 0.21875), ('L', 0.96875, 0.21875), ('L', 0.96875, 0.1875), ('L', 0.875, 0.1875), ('L', 0.875, 0.21875), ('L', 0.78125, 0.21875), ('Z',)], (243, 212, 163))
            return
        moving = self.grounded and abs(self.velocity_x) > 2
        cadence = 22 if self.sprinting else 16
        phase = game.elapsed_time * cadence
        self.pose_bob = (
            abs(math.sin(phase)) * (0.18 if self.sprinting else 0.1) if moving else 0
        )
        self.pose_scale_x = 1.12 if self.landing_time > 0 else 1
        self.pose_scale_y = (
            0.85
            if self.landing_time > 0
            else (
                1.08
                if not self.grounded and not self.wall_contact and self.velocity_y > 2
                else 1
            )
        )
        transform_point = self.transform_point

        def draw_polygon(points, color):
            canvas.polygon([transform_point(*point) for point in points], color)

        draw_polygon([(-2, 0), (2, 0), (2, 2), (-2, 2)], self.color)
        draw_polygon([(0, 1), (3, 1), (3, 3), (0, 3)], (213, 145, 83))
        draw_polygon([(0, 3), (0.5, 4), (1, 3), (2, 3), (2.5, 4), (3, 3)], self.color)
        canvas.pixel(*transform_point(2.3, 2.5), (250, 225, 150))
        canvas.pixel(*transform_point(3, 1.6), (65, 42, 36))
        for index, local_x in enumerate((-1.5, 1.4)):
            hip = transform_point(local_x, 0)
            if self.wall_contact:
                wall_x = (
                    self.x + self.width + 0.05
                    if self.wall_contact > 0
                    else self.x - 0.05
                )
                foot = (wall_x, self.y + 1 + index * 2)
                knee = (
                    (hip[0] + wall_x) * 0.5 - self.wall_contact * 0.5,
                    (hip[1] + foot[1]) * 0.5 + 0.4,
                )
                canvas.line(*hip, *knee, self.color)
                canvas.line(*knee, *foot, self.color)
                canvas.line(
                    foot[0], foot[1] - 0.2, foot[0], foot[1] + 0.3, (231, 178, 116)
                )
            else:
                stride = (
                    math.sin(phase + index * math.pi)
                    * (1.15 if self.sprinting else 0.95)
                    if moving or self.swimming
                    else 0
                )
                if not self.grounded and not self.swimming:
                    foot = (
                        transform_point(local_x * 0.55, -0.05)
                        if self.velocity_y > 0
                        else transform_point(local_x * 1.15, -1.25)
                    )
                else:
                    foot = transform_point(local_x + stride, -1)
                knee = ((hip[0] + foot[0]) * 0.5, (hip[1] + foot[1]) * 0.5 + 0.25)
                canvas.line(*hip, *knee, self.color)
                canvas.line(*knee, *foot, self.color)
        dungeon = game.dungeon
        chewing = dungeon is not None and (
            (dungeon.acquiring and dungeon.pickup_time < 1.3)
            or dungeon.flashlight_swallow > 0
        )
        if chewing:
            mouth_x, mouth_y = transform_point(3, 1.6)
            canvas.circle(
                mouth_x,
                mouth_y,
                0.9 + 0.3 * math.sin(game.elapsed_time * 23),
                (69, 38, 31),
            )
            throat_x, throat_y = transform_point(0.7, 0.8)
            canvas.circle(
                throat_x,
                throat_y,
                0.6 + 0.3 * math.sin(game.elapsed_time * 15),
                (223, 155, 94),
            )







    frame_metadata = {'player_avatar': {'aspect': 1.0, 'anchor_x': 0.5, 'anchor_y': 0.98}, 'player_avatar_original': {'aspect': 1.0, 'anchor_x': 0.5, 'anchor_y': 0.98}}
    frame_counts = {'player_avatar': 1, 'player_avatar_original': 1}


class Tail(Entity):

    def __init__(self, player):
        super().__init__(player.x, player.y, layer=5)
        self.player = player
        self.nodes = None
        self.previous_nodes = None

    def update(self, game, delta_time):
        player = self.player
        anchor = player.transform_point(-2, 1)
        self.x, self.y = anchor
        if self.nodes is None or math.dist(self.nodes[0], anchor) > 12:
            self.nodes = [
                [
                    anchor[0]
                    - player.facing_direction * index * 1.15 * math.cos(player.tilt)
                    - index * 0.45 * math.sin(player.tilt),
                    anchor[1]
                    - player.facing_direction * index * 1.15 * math.sin(player.tilt)
                    + index * 0.45 * math.cos(player.tilt),
                ]
                for index in range(7)
            ]
            self.previous_nodes = [node[:] for node in self.nodes]
        for index in range(1, 7):
            node = self.nodes[index]
            old_position = node[:]
            node[0] += (node[0] - self.previous_nodes[index][0]) * 0.94 + (
                -player.facing_direction * 12 * math.cos(player.tilt)
                - (16 - index * 2) * math.sin(player.tilt)
                + (18 if game.storm else 0)
            ) * delta_time * delta_time
            node[1] += (node[1] - self.previous_nodes[index][1]) * 0.94 + (
                -player.facing_direction * 12 * math.sin(player.tilt)
                + (16 - index * 2) * math.cos(player.tilt)
            ) * delta_time * delta_time
            self.previous_nodes[index] = old_position
        for _ in range(7):
            self.nodes[0] = list(anchor)
            for index in range(1, 7):
                previous_node, node = (self.nodes[index - 1], self.nodes[index])
                delta_x = node[0] - previous_node[0]
                delta_y = node[1] - previous_node[1]
                distance = max(0.001, math.hypot(delta_x, delta_y))
                error = (distance - 1.2) / distance
                if index > 1:
                    previous_node[0] += delta_x * error * 0.5
                    previous_node[1] += delta_y * error * 0.5
                node[0] -= delta_x * error * (1 if index == 1 else 0.5)
                node[1] -= delta_y * error * (1 if index == 1 else 0.5)
                floor = game.surface(node[0])
                if floor is not None:
                    node[1] = max(node[1], floor + 0.5)

    def draw(self, game, canvas):
        if self.nodes:
            for index, (start, end) in enumerate(zip(self.nodes, self.nodes[1:])):
                canvas.line(
                    *start, *end, mix(self.player.color, (106, 65, 42), index / 8)
                )


class Particle(Entity):
    """Shared lifetime, physics, fading, and optional impact callbacks."""

    def __init__(
        self,
        x,
        y,
        velocity_x=0,
        velocity_y=0,
        color=(255, 255, 255),
        lifetime=1,
        gravity=0,
        layer=5,
        opacity=1,
        fade=True,
        collides=False,
        angle=0,
        rotation_speed=0,
        shape="pixel",
        trail_duration=0.13,
        on_impact=None,
    ):
        super().__init__(x, y, layer=layer)
        if shape not in ("pixel", "streak"):
            raise ValueError("Particle shape must be 'pixel' or 'streak'.")
        self.velocity_x = velocity_x
        self.velocity_y = velocity_y
        self.color = tuple(color)
        self.lifetime = max(0, lifetime)
        self.age = 0
        self.gravity = gravity
        self.base_opacity = clamp(opacity, 0, 1)
        self.fade = fade
        self.collides = collides
        self.angle = angle
        self.rotation_speed = rotation_speed
        self.shape = shape
        self.trail_duration = trail_duration
        self.on_impact = on_impact
        self.dead = self.lifetime <= 0

    @property
    def remaining_life(self):
        return max(0, self.lifetime - self.age)

    @property
    def opacity(self):
        if self.dead or self.lifetime <= 0:
            return 0
        return self.base_opacity * (
            self.remaining_life / self.lifetime if self.fade else 1
        )

    def update(self, game, delta_time):
        if self.dead:
            return
        delta_time = max(0, delta_time)
        self.age = min(self.lifetime, self.age + delta_time)
        if self.age >= self.lifetime:
            self.dead = True
            return
        self.x += self.velocity_x * delta_time
        self.y += self.velocity_y * delta_time - 0.5 * self.gravity * delta_time**2
        self.velocity_y -= self.gravity * delta_time
        self.angle += self.rotation_speed * delta_time
        if self.collides:
            floor = game.surface(self.x)
            if game.water_level > -90:
                floor = (
                    game.water_level if floor is None else max(floor, game.water_level)
                )
            if floor is not None and self.y <= floor:
                self.y = floor
                self.impact(game, floor)

    def impact(self, game, floor):
        if self.dead:
            return
        self.dead = True
        if self.on_impact is not None:
            self.on_impact(game, self, floor)

    def draw(self, game, canvas):
        if self.dead:
            return
        if self.shape == "streak":
            canvas.line(
                self.x,
                self.y,
                self.x - self.velocity_x * self.trail_duration,
                self.y - self.velocity_y * self.trail_duration,
                self.color,
                self.opacity,
            )
        else:
            canvas.pixel(self.x, self.y, self.color, self.opacity)


class FlyingLeaf(Particle):
    def draw(self, game, canvas):
        if not self.dead:
            canvas.line(
                self.x,
                self.y,
                self.x + math.cos(self.angle) * 2,
                self.y + math.sin(self.angle) * 2,
                self.color,
                self.opacity,
            )


class FlyingBranch(Particle):
    def draw(self, game, canvas):
        if self.dead:
            return
        end_x = self.x + math.cos(self.angle) * 5
        end_y = self.y + math.sin(self.angle) * 5
        canvas.line(self.x, self.y, end_x, end_y, self.color, self.opacity)
        canvas.line(
            (self.x + end_x) / 2,
            (self.y + end_y) / 2,
            end_x - 2,
            end_y + 2,
            self.color,
            self.opacity,
        )


class Bubble(Particle):
    def __init__(self, x, y, radius=1.5, **settings):
        super().__init__(x, y, **settings)
        self.radius = radius

    def update(self, game, delta_time):
        super().update(game, delta_time)
        if game.water_level > -90 and self.y >= game.water_level:
            self.dead = True

    def draw(self, game, canvas):
        if not self.dead:
            canvas.circle(self.x, self.y, self.radius, self.color, self.opacity)


class WebStrand(Entity):
    """Uneven hanging silk with sagging ties and individually torn filaments."""

    def __init__(self, world, x, floor, seed=0):
        rng = random.Random(seed * 7919 + 13)
        bottom = floor + (0 if seed % 3 == 0 else rng.uniform(0.3, 7))
        super().__init__(x, bottom, 12, floor + 31 - bottom, 7)
        self.world, self.seed = world, seed
        self.broken = False
        self.tear_y = bottom + 3
        self.time = 0
        self.opacity = rng.uniform(0.28, 0.64)
        lean = rng.uniform(-3, 3)
        self.points = [
            (
                x + math.sin(i * 0.8) * lean + rng.uniform(-0.25, 0.25),
                bottom + self.height * i / 5,
            )
            for i in range(6)
        ]
        self.points[0] = (x, bottom)
        self.ties = []
        for _ in range(rng.randint(1, 3)):
            height = rng.uniform(0.5, 0.95) * self.height + bottom
            span = rng.uniform(2, 9) * rng.choice((-1, 1))
            sag = rng.uniform(1, 4)
            self.ties.append(
                (
                    (x, height),
                    (x + span * 0.5, height - sag),
                    (x + span, height + rng.uniform(-1, 3)),
                )
            )

    def update(self, game, delta_time):
        self.time += delta_time
        self.enabled = self.world.timeline == PRESENT
        player = game.player
        if (
            self.enabled
            and not self.broken
            and not game.controls_locked
            and player.x - 0.5 <= self.x <= player.x + player.width + 0.5
            and player.y < self.y + self.height
            and player.y + player.height > self.y
        ):
            self.broken = True
            self.tear_y = clamp(player.y + 2, self.y + 0.2, self.y + self.height - 1)
            self.time = 0
            from effects import web_break_system

            game.add(web_break_system(self.x, self.tear_y))

    def draw(self, game, canvas):
        if not getattr(self, "enabled", True):
            return
        color = (157, 178, 177)
        sway = math.sin(self.time * 0.8 + self.seed) * 0.18
        points = [(x + sway * (1 - i / 5), y) for i, (x, y) in enumerate(self.points)]
        curl = min(3, self.time * 4) if self.broken else 0
        cutoff = self.tear_y + curl
        visible = []
        for start, end in zip(points, points[1:]):
            if self.broken:
                if end[1] <= cutoff:
                    continue
                if start[1] < cutoff:
                    t = (cutoff - start[1]) / (end[1] - start[1])
                    start = (
                        start[0]
                        + (end[0] - start[0]) * t
                        + math.sin(self.time * 4) * curl * 0.35,
                        cutoff,
                    )
            if not visible:
                visible.append(start)
            visible.append(end)
        silk_thread(canvas, visible, color, self.opacity)
        for tie in self.ties:
            start, control, end = tie
            curve = [
                (
                    (1 - t) ** 2 * start[0]
                    + 2 * (1 - t) * t * control[0]
                    + t * t * end[0],
                    (1 - t) ** 2 * start[1]
                    + 2 * (1 - t) * t * control[1]
                    + t * t * end[1],
                )
                for t in (0, 0.25, 0.5, 0.75, 1)
            ]
            silk_thread(canvas, curve, color, self.opacity * 0.65)
        if self.broken and self.time < 1.4:
            fall = self.time * self.time * 5
            canvas.line(
                self.x,
                self.y - fall,
                self.x - sway * 4,
                self.tear_y - fall,
                color,
                self.opacity * (1 - self.time / 1.4),
            )


class MechanicalSpider(Entity):
    """Jointed procedural actor. Encounter mechanics own its temporal state."""

    def __init__(self, encounter):
        super().__init__(2010, -68, 120, 70, 5)
        self.encounter = encounter
        self.center_x, self.center_y = 2075, 25

    def leg_points(self, index):
        encounter = self.encounter
        side = -1 if index < 4 else 1
        order = index % 4
        past = encounter.scene.timeline == PAST
        reach = (24 if past else 38) + order * 7
        foot_x = self.center_x + side * reach
        ceiling = encounter.phase == 1
        foot_y = encounter.floor + 78 if ceiling else encounter.floor + 1
        sway = math.sin(encounter.time * 3 + index * 1.6) * 2
        if ceiling:
            foot_x += math.sin(encounter.time * 5 + index) * 3
        hip = (self.center_x + side * 9, self.center_y + 1 - order)
        knee = (
            self.center_x + side * (reach * 0.64),
            self.center_y + 10 - order * 3 + sway,
        )
        foot = (foot_x + sway, foot_y)
        return hip, knee, foot

    def weak_point(self, index):
        _, knee, foot = self.leg_points(index)
        return (knee[0] * 0.12 + foot[0] * 0.88, foot[1] + 3)

    def draw(self, game, canvas):
        encounter = self.encounter
        if encounter.state in ("waiting", "aftermath"):
            return
        self.x = self.center_x - 90
        past = encounter.scene.timeline == PAST
        mutated = encounter.phase == 3
        shell = encounter.state == "shell" or encounter.state == "curl"
        metal = (133, 160, 169) if past else (64, 78, 84)
        if mutated:
            metal = (86, 103, 65)
        for index, health in enumerate(encounter.leg_health):
            hip, knee, foot = self.leg_points(index)
            if shell:
                foot = (self.center_x + (index - 3.5) * 2, self.center_y - 7)
                knee = (
                    self.center_x + (-12 if index < 4 else 12),
                    self.center_y + 7 - (index % 4) * 3,
                )
            if health <= 0:
                canvas.line(
                    *hip, hip[0] + (knee[0] - hip[0]) * 0.3, hip[1] - 5, (120, 74, 48)
                )
                if mutated:
                    for tendril in range(3):
                        canvas.line(
                            hip[0],
                            hip[1],
                            hip[0] + math.sin(encounter.time + tendril) * 8,
                            hip[1] - 9 - tendril * 3,
                            (75, 115, 54),
                        )
                continue
            # Filled beams survive fractional camera motion in either renderer.
            for start, end in ((hip, knee), (knee, foot)):
                dx, dy = end[0] - start[0], end[1] - start[1]
                length = max(0.01, math.hypot(dx, dy))
                width = 0.65 if past else 1.1
                nx, ny = -dy / length * width, dx / length * width
                canvas.polygon(
                    [
                        (start[0] + nx, start[1] + ny),
                        (end[0] + nx, end[1] + ny),
                        (end[0] - nx, end[1] - ny),
                        (start[0] - nx, start[1] - ny),
                    ],
                    metal,
                )
                canvas.line(
                    start[0] + nx,
                    start[1] + ny,
                    end[0] + nx,
                    end[1] + ny,
                    (153, 165, 157),
                    0.7,
                )
            canvas.circle(*knee, 2.2, (37, 47, 54))
            canvas.line(*hip, *knee, (170, 176, 154), 0.6)
            wx, wy = self.weak_point(index)
            color = (
                (255, 239, 184) if encounter.leg_flash[index] > 0 else (247, 150, 66)
            )
            if past and not shell:
                canvas.circle(wx, wy, 2, color)
                canvas.line(wx - 2, wy, wx + 2, wy, (255, 212, 109))
            elif mutated:
                canvas.line(*knee, *foot, (88, 133, 60), 0.8)
        x, y = self.center_x, self.center_y
        canvas.circle(x, y, 13, (29, 38, 44))
        canvas.polygon(
            [
                (x - 15, y),
                (x - 11, y + 10),
                (x, y + 14),
                (x + 12, y + 10),
                (x + 16, y),
                (x + 8, y - 8),
                (x - 8, y - 8),
            ],
            metal,
        )
        if shell:
            canvas.circle(x, y, 14, (65, 81, 87))
            canvas.circle(x, y, 10, (91, 109, 112))
        if mutated:
            for vine in range(7):
                vx = x - 12 + vine * 4
                canvas.line(
                    vx,
                    y + 8,
                    vx + math.sin(encounter.time + vine) * 3,
                    y - 7,
                    (83, 136, 61),
                )
                canvas.circle(vx, y + 6, 1.8, (113, 145, 68))
            canvas.line(x - 10, y + 5, x - 3, y + 1, (25, 35, 32))
            canvas.line(x - 3, y + 1, x + 5, y + 8, (25, 35, 32))
        for offset in (-7, 0, 7):
            canvas.line(
                x + offset, y - 5, x + offset * 0.6, y + 10, (187, 190, 166), 0.6
            )
        canvas.circle(x, y - 3, 5, (25, 33, 37))
        if encounter.exposed > 0:
            canvas.circle(x, y - 3, 4, (254, 102, 81))
            canvas.circle(x, y - 3, 7, (255, 107, 71), 0.15)
        for offset in (-6, -2, 2, 6):
            canvas.circle(
                x + offset, y + 2, 1.1, (243, 67, 53) if not past else (95, 219, 225)
            )
        if encounter.state == "intro":
            canvas.line(x - 5, y + 14, x - 5, encounter.floor + 88, (89, 104, 105))
            canvas.line(x + 5, y + 14, x + 5, encounter.floor + 88, (89, 104, 105))
        if encounter.attack == "stab":
            color = (
                (255, 195, 83)
                if encounter.attack_time < encounter.telegraph
                else (255, 97, 58)
            )
            tx = encounter.target_x
            canvas.line(
                tx - 3, encounter.floor + 0.3, tx + 3, encounter.floor + 0.3, color
            )
            canvas.line(tx, encounter.floor, tx, encounter.floor + 3, color, 0.7)
            if encounter.attack_time >= encounter.telegraph:
                canvas.line(x, y, tx, encounter.floor, (226, 195, 143))
        elif encounter.attack == "swipe":
            if encounter.phase == 1:
                sweep = max(
                    0, min(1, (encounter.attack_time - encounter.telegraph) / 0.3)
                )
                foot_x = x - 45 + sweep * 90
                canvas.line(x - 10, y, foot_x - 5, encounter.floor + 8, metal)
                canvas.line(
                    foot_x - 5,
                    encounter.floor + 8,
                    foot_x,
                    encounter.floor + 2,
                    (184, 188, 168),
                )
            radius = 45
            height = encounter.floor + 2
            canvas.line(
                x - radius,
                height,
                x + radius,
                height,
                (246, 144, 75),
                0.25 if encounter.attack_time < encounter.telegraph else 1,
            )
        elif encounter.attack == "acid":
            if encounter.attack_time >= encounter.telegraph:
                for index in range(12):
                    canvas.line(
                        x,
                        y - 4,
                        x + (index - 6) * 6,
                        encounter.floor - 1,
                        (133, 184, 66),
                        0.65,
                    )
            else:
                canvas.circle(x, y - 4, 6, (184, 216, 91), 0.4)


class DeferredActor(Entity):
    """Resolve actors needing a story controller after all levels are built."""

    def __init__(self, world, record):
        super().__init__(record["x"], record["y"], 12, 12, 3)
        self.world, self.record = world, record

    def update(self, game, delta_time):
        if getattr(self.world.scene, "boss", None) is None:
            return
        from tools.entity_catalog import create_actor

        actor = create_actor(self.world, self.record)
        actor.editor_id = self.record["id"]
        self.world.level_objects[self.record["id"]] = actor
        self.dead = True
