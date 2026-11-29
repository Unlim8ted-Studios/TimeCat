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
        self.soil_slab = None
        self.soil_offset = (0, 0)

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

    def attach_to_soil(self, slab):
        self.soil_slab = slab
        self.soil_offset = self.x-slab.x,self.y-slab.y

    def follow_soil(self):
        if self.soil_slab is not None:
            self.x=self.soil_slab.x+self.soil_offset[0]
            self.y=self.soil_slab.y+self.soil_offset[1]

    def draw(self, game, canvas):
        if self.soil_slab is not None:
            from render import RotatedCanvas
            slab=self.soil_slab
            canvas=RotatedCanvas(canvas,slab.x+slab.width/2,slab.y,math.degrees(slab.angle))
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

        laboratory = game.dungeon is not None and (game.dungeon.timeline == "lab" or getattr(game.dungeon, "restored", False))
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
        # Converted piston SVG: corroded present and clean laboratory past.
        # Keep the base anchored while the shaft stretches and the head moves.
        from render import RotatedCanvas
        past = self.world.timeline == PAST
        center_x, center_y = self.x+self.width/2, self.y+self.height/2
        angle = self.rotation + (-90 if self.axis == "horizontal" else 0)
        radians = math.radians(angle)
        base_x = self.anchor_x+7+19*math.sin(radians)
        base_y = self.floor-19*math.cos(radians)
        distance = max(1,math.hypot(center_x-base_x,center_y-base_y))
        shaft_angle = math.degrees(math.atan2(center_y-base_y,center_x-base_x))-90
        shaft_canvas = RotatedCanvas(canvas,center_x,center_y,shaft_angle)
        art = shaft_canvas.local(center_x-self.width/2,center_y-distance,self.width,(distance+self.height/2)/.9737)
        # Cap thickness follows the existing solid platform, rather than stretching.
        head_height = self.height/(.9737-.8945)
        head_canvas = RotatedCanvas(canvas,center_x,center_y,angle)
        head = head_canvas.local(self.x, self.y-.8945*head_height, self.width, head_height)
        if not past:
            gradient_1 = {'stops': [(0.0, [154, 100, 50]), (0.45, [91, 60, 36]), (1.0, [32, 30, 27])], 'axis': (0.0, 0.0, 0.7, 1.0)}
            art.path([('M', 0.39, 0.9243797), ('L', 0.62, 0.9243797), ('L', 0.62, 0.1918734), ('L', 0.39, 0.1918734), ('L', 0.39, 0.9243797), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(65, 69, 61), stroke_width=0.01293401)
            art.rectangle(0.42, 0.3601519, 0.04, 0.5444304, (185, 186, 176))
            art.path([('M', 0.32, 0.2908608), ('L', 0.7, 0.2908608), ('L', 0.7, 0.03349367), ('L', 0.32, 0.03349367), ('L', 0.32, 0.2908608), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(64, 66, 58), stroke_width=0.01392893)
            art.rectangle(0.35, 0.05329114, 0.06, 0.2078734, (176, 175, 161))
            art.path([('M', 0.34, 0.2314684), ('L', 0.68, 0.2314684)], (116, 118, 108), fill=False, stroke_width=0.006964467)
            art.path([('M', 0.16, 0.03349367), ('L', 0.85, 0.03349367), ('L', 0.85, 0.003797468), ('L', 0.16, 0.003797468), ('L', 0.16, 0.03349367), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(66, 68, 59), stroke_width=0.009949238)
            art = head
            art.path([('M', 0.017, 0.9738734), ('L', 0.983, 0.9738734), ('C', 0.9848565, 0.9738734, 0.986637, 0.9731434, 0.9879497, 0.9718439), ('C', 0.9892625, 0.9705445, 0.99, 0.968782, 0.99, 0.9669443), ('L', 0.99, 0.9016127), ('C', 0.99, 0.8997749, 0.9892625, 0.8980125, 0.9879497, 0.896713), ('C', 0.986637, 0.8954136, 0.9848565, 0.8946835, 0.983, 0.8946835), ('L', 0.017, 0.8946835), ('C', 0.01313401, 0.8946835, 0.01, 0.8977858, 0.01, 0.9016127), ('L', 0.01, 0.9669443), ('C', 0.01, 0.9707711, 0.01313401, 0.9738734, 0.017, 0.9738734), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(52, 59, 52), stroke_width=0.01392893)
            art.path([('M', 0.05, 0.9540759), ('L', 0.95, 0.9540759)], (189, 190, 173), fill=False, stroke_width=0.007959391)
            art.path([('M', 0.08, 0.9936709), ('Q', 0.11, 0.8352911, 0.04, 0.7857975), ('M', 0.29, 0.9639747), ('Q', 0.24, 0.8946835, 0.22, 0.7165063), ('M', 0.81, 0.9837722), ('Q', 0.91, 0.8946835, 0.76, 0.7758987), ('M', 0.9, 0.9738734), ('L', 0.96, 0.9045823)], (72, 105, 52), fill=False, stroke_width=0.01989848)
            art.ellipse(0.11, 0.8946835, 0.03, 0.01781772, (87, 121, 67))
            art.ellipse(0.22, 0.8253924, 0.03, 0.01781772, (87, 121, 67))
            art.ellipse(0.28, 0.914481, 0.03, 0.01781772, (87, 121, 67))
            art.ellipse(0.81, 0.914481, 0.03, 0.01781772, (87, 121, 67))
            art.ellipse(0.78, 0.8253924, 0.03, 0.01781772, (87, 121, 67))
        else:
            x, y = self.x, self.y
            width = getattr(self,"art_width",self.width)
            height = getattr(self,"art_height",self.height)
            art = canvas.local(x, y, width, height)
            art.rectangle(0.39, -3.215126, 0.23, 3.94821, (163, 166, 158))
            art.rectangle(0.39, -5.387183, 0.23, 4.344113, (128, 134, 121))
            art.rectangle(0.42, -2.308104, 0.04, 2.934481, (185, 186, 176))
            art.polygon([(0.017, 0.9996616), (0.983, 0.9996616), (0.984372, 0.9979656), (0.9856788, 0.9930041), (0.9879497, 0.9740455), (0.9894672, 0.9456716), (0.99, 0.912202), (0.99, 0.08758333), (0.9894672, 0.05411379), (0.9879497, 0.0257399), (0.9856788, 0.00678125), (0.984372, 0.0018198), (0.983, 0.0001237374), (0.017, 0.0001237374), (0.01558926, 0.001900588), (0.01427529, 0.006996686), (0.01205025, 0.0257399), (0.0105501, 0.05353993), (0.01, 0.08758333), (0.01, 0.912202), (0.0105501, 0.9462454), (0.01205025, 0.9740455), (0.01427529, 0.9927887), (0.01558926, 0.9978848), (0.017, 0.9996616)], (163, 166, 158))
            art.rectangle(0.017, 0.9533717, 0.966, 0.09257987, (52, 59, 52))
            art.polygon([(0.9874046, 1.043309), (0.9887766, 1.041613), (0.9799674, 0.9543181), (0.9785954, 0.9560142)], (52, 59, 52))
            art.polygon([(0.9940962, 1.02934), (0.995403, 1.024379), (0.9759545, 0.9616292), (0.9746478, 0.9665906)], (52, 59, 52))
            art.polygon([(0.9978759, 1.010902), (1.000147, 0.9919429), (0.9757525, 0.956148), (0.9734816, 0.9751067)], (52, 59, 52))
            art.polygon([(1.00095, 0.9825622), (1.002467, 0.9541883), (0.9764672, 0.9371548), (0.9749498, 0.9655287)], (52, 59, 52))
            art.polygon([(1.002672, 0.9482469), (1.003205, 0.9147774), (0.9767948, 0.9096267), (0.9762619, 0.9430962)], (52, 59, 52))
            art.rectangle(0.9767743, 0.08758333, 0.02645138, 0.8246187, (52, 59, 52))
            art.polygon([(1.003205, 0.08500798), (1.002672, 0.05153844), (0.9762619, 0.05668915), (0.9767948, 0.09015869)], (52, 59, 52))
            art.polygon([(1.002467, 0.04559708), (1.00095, 0.01722318), (0.9749498, 0.03425661), (0.9764672, 0.06263051)], (52, 59, 52))
            art.polygon([(1.000147, 0.007842491), (0.9978759, -0.01111616), (0.9734816, 0.02467866), (0.9757525, 0.04363731)], (52, 59, 52))
            art.polygon([(0.995403, -0.02459369), (0.9940962, -0.02955514), (0.9746478, 0.03319474), (0.9759545, 0.03815619)], (52, 59, 52))
            art.polygon([(0.9887766, -0.04182763), (0.9874046, -0.0435237), (0.9785954, 0.04377117), (0.9799674, 0.04546723)], (52, 59, 52))
            art.rectangle(0.017, -0.04616619, 0.966, 0.09257986, (52, 59, 52))
            art.polygon([(0.01252173, -0.0434318), (0.01111099, -0.04165495), (0.02006753, 0.04545613), (0.02147827, 0.04367928)], (52, 59, 52))
            art.polygon([(0.005770575, -0.02911196), (0.004456604, -0.02401586), (0.02409397, 0.03800923), (0.02540794, 0.03291313)], (52, 59, 52))
            art.polygon([(0.002061854, -0.01076425), (-0.0001631774, 0.00797896), (0.02426368, 0.04350084), (0.02648872, 0.02475763)], (52, 59, 52))
            art.polygon([(-0.0009456805, 0.01714906), (-0.002445839, 0.04494909), (0.02354603, 0.06213077), (0.02504619, 0.03433074)], (52, 59, 52))
            art.polygon([(-0.002654499, 0.05092617), (-0.003204594, 0.08496957), (0.02320459, 0.0901971), (0.02375469, 0.05615369)], (52, 59, 52))
            art.rectangle(-0.00322569, 0.08758333, 0.02645138, 0.8246187, (52, 59, 52))
            art.polygon([(-0.003204594, 0.9148158), (-0.002654499, 0.9488592), (0.02375469, 0.9436317), (0.02320459, 0.9095883)], (52, 59, 52))
            art.polygon([(-0.002445839, 0.9548363), (-0.0009456805, 0.9826363), (0.02504619, 0.9654546), (0.02354603, 0.9376546)], (52, 59, 52))
            art.polygon([(-0.0001631774, 0.9918064), (0.002061854, 1.01055), (0.02648872, 0.9750277), (0.02426368, 0.9562845)], (52, 59, 52))
            art.polygon([(0.004456604, 1.023801), (0.005770575, 1.028897), (0.02540794, 0.9668722), (0.02409397, 0.9617761)], (52, 59, 52))
            art.polygon([(0.01111099, 1.04144), (0.01252173, 1.043217), (0.02147827, 0.9561061), (0.02006753, 0.9543292)], (52, 59, 52))
            art.rectangle(0.05, 0.7233264, 0.9, 0.0529028, (189, 190, 173))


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
            age = getattr(self, "timelapse_age", 0)
            stem_color = mix((73, 115, 69), (83, 65, 40), age)
            leaf_color = mix((91, 137, 73), (117, 84, 43), age)
            for stem in range(3):
                height = (3 + (self.seed + stem * 3) % 6) * (1 - age * .65)
                sway = math.sin(t * 1.5 + self.seed + stem) * .7 * (1 - age)
                droop = age * (stem - 1) * 1.8
                canvas.line(x + stem, y, x + stem + sway + droop, y + height, stem_color)
                for leaf in range(2, 8, 2):
                    if leaf > height + age * 2:
                        continue
                    side = 1 if leaf % 4 else -1
                    leaf_y = max(0, leaf * (1 - age) - age * (stem + leaf % 3))
                    canvas.polygon([(x + stem, y + leaf_y),
                                    (x + stem + side * 2 + sway, y + leaf_y + 1 - age * 2),
                                    (x + stem + sway, y + leaf_y + 1.2 - age)], leaf_color)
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
        self.base_color = (194, 125, 73)
        self.black_coating = 0
        self.rain_exposure = 0
        self.sludge_washing = False
        self.color = self.base_color
        self.wall_contact = 0
        self.landing_time = 0
        self.sleep_amount = self.eating_time = 0
        self.pose_scale_x = self.pose_scale_y = 1
        self.pose_bob = 0

    def fur_color(self, color):
        return mix(color, (13, 17, 20), self.black_coating)

    def set_black_coating(self, amount):
        self.black_coating = clamp(amount, 0, 1)
        self.color = self.fur_color(self.base_color)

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
        recovery = getattr(game, "recovery", None)
        if getattr(self, "curl_amount", 0) > .75:
            from timelapse import draw_curled_cat
            draw_curled_cat(canvas, self, game.elapsed_time)
            return
        if recovery is not None and recovery.softlock and not recovery.restored and self.sleep_amount > .75:
            from timelapse import draw_curled_cat
            draw_curled_cat(canvas, self, recovery.time, recovery.timelapse.behavior != "still")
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
        self.pose_scale_y *= 1-.4*getattr(self,"sleep_amount",0)
        self.pose_scale_x *= 1+.16*getattr(self,"sleep_amount",0)
        transform_point = self.transform_point

        def draw_polygon(points, color):
            canvas.polygon([transform_point(*point) for point in points], color)

        draw_polygon([(-2, 0), (2, 0), (2, 2), (-2, 2)], self.color)
        draw_polygon([(0, 1), (3, 1), (3, 3), (0, 3)], self.fur_color((213, 145, 83)))
        draw_polygon([(0, 3), (0.5, 4), (1, 3), (2, 3), (2.5, 4), (3, 3)], self.color)
        if 0 < self.black_coating < 1:
            # Narrow wet rivulets remain distinct from the fur being revealed.
            for index, local_x in enumerate((-1.4, -.1, 1.3, 2.3)):
                phase = (game.elapsed_time * 2.7 + index * .29) % 1
                top = 3.4 - phase * 3.6
                length = .5 + self.black_coating * 1.2
                canvas.line(*transform_point(local_x, top), *transform_point(local_x-.15, top-length), (5, 9, 12), self.black_coating)
        if getattr(self,"sleep_amount",0)>.35:
            canvas.line(*transform_point(1.8,2.5),*transform_point(2.7,2.5),(84,48,34))
        else:
            canvas.pixel(*transform_point(2.3, 2.5), (250, 225, 150))
        canvas.pixel(*transform_point(3, 1.6), (65, 42, 36))
        for index, local_x in enumerate((-1.5, 1.4)):
            hip = transform_point(local_x, 0)
            paw_target = getattr(self, "paw_targets", {}).get(index)
            if paw_target is not None:
                from rig import solve_limb
                knee, foot = solve_limb(hip, paw_target, bend=-1 if index else 1)
                canvas.line(*hip, *knee, self.color)
                canvas.line(*knee, *foot, self.color)
                canvas.circle(*foot, .18, self.fur_color((231, 178, 116)))
            elif self.wall_contact:
                wall_x = (
                    self.x + self.width + 0.05
                    if self.wall_contact > 0
                    else self.x - 0.05
                )
                scratch = math.sin(game.elapsed_time * 24 + index * math.pi) * .7 * getattr(self, "scratch_amount", 0)
                foot = (wall_x, self.y + 1 + index * 2 + scratch)
                knee = (
                    (hip[0] + wall_x) * 0.5 - self.wall_contact * 0.5,
                    (hip[1] + foot[1]) * 0.5 + 0.4,
                )
                canvas.line(*hip, *knee, self.color)
                canvas.line(*knee, *foot, self.color)
                canvas.line(
                    foot[0], foot[1] - 0.2, foot[0], foot[1] + 0.3, self.fur_color((231, 178, 116))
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
        chewing = chewing or getattr(self,"eating_time",0)>0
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
        recovery = getattr(game, "recovery", None)
        if getattr(self.player, "curl_amount", 0) > .75:
            return
        if recovery is not None and recovery.softlock and not recovery.restored and self.player.sleep_amount > .75:
            return
        if self.nodes:
            for index, (start, end) in enumerate(zip(self.nodes, self.nodes[1:])):
                canvas.line(
                    *start, *end, self.player.fur_color(mix(self.player.base_color, (106, 65, 42), index / 8))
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
        if encounter.state in ("waiting", "rat_arrival", "aftermath"):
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
        from editor.entity_catalog import create_actor

        actor = create_actor(self.world, self.record)
        actor.editor_id = self.record["id"]
        self.world.level_objects[self.record["id"]] = actor
        self.dead = True


class WarmHouse(Entity):
    """Cutaway cottage with a bright window, timber, rugs, and amber lamplight."""
    def __init__(self, x=-132, y=-8):
        super().__init__(x, y, 140, 65, -3)

    def draw(self, game, canvas):
        canvas=canvas.local(self.x+132,self.y+8,1,1)
        canvas.rectangle(-132, 0, 132, 56, (117, 72, 40))
        canvas.rectangle(-128, 1, 126, 51, (180, 121, 64))
        for x in range(-128, 0, 8):
            canvas.line(x, 1, x, 49, (150, 94, 49), .6)
        for y in (2, 27, 45):
            canvas.rectangle(-132, y, 131, 1.4, (89, 51, 30))
        canvas.rectangle(-132, -4, 140, 4, (92, 54, 31))
        for x in range(-132, 8, 7):
            canvas.line(x, -3.8, x, -.2, (160, 103, 55))
        # Open right doorway: the route into the woods is continuous.
        canvas.rectangle(-11, 0, 12, 19, (88, 128, 119))
        canvas.rectangle(-13, 0, 2, 20, (91, 53, 32))
        canvas.rectangle(-13, 19, 15, 2, (116, 72, 39))
        canvas.rectangle(-10, 0, 19, .6, (178, 131, 73))
        canvas.rectangle(-3, 0, 3, 14, (105, 65, 39))
        canvas.rectangle(-3, 23, 3, 32, (87, 49, 30))
        canvas.rectangle(-2, 14, 2, 9, (216, 155, 78))
        canvas.rectangle(-120, 0.1, 26, .35, (140, 63, 41))
        canvas.rectangle(-118, .2, 22, .15, (208, 140, 72))
        canvas.rectangle(-117, 7, 22, 26, (83, 53, 37))
        canvas.rectangle(-115.5, 8.5, 19, 23, (247, 204, 113))
        canvas.rectangle(-114, 10, 16, 19, (255, 227, 151))
        canvas.circle(-101, 26, 2.4, (255, 243, 192))
        for x,y in [(-112,13),(-108,11),(-102,12)]:
            canvas.polygon([(x-5,y),(x,y+9),(x+5,y)], (156, 156, 89))
        canvas.rectangle(-107.3, 8, 1, 24, (120, 77, 41))
        canvas.rectangle(-116, 19, 20, 1, (120, 77, 41))
        canvas.rectangle(-119, 6, 26, 1.3, (226, 167, 92))
        canvas.polygon([(-115,8),(-98,8),(-67,0),(-110,0)], (255, 213, 119), .16)
        canvas.polygon([(-113,9),(-108,9),(-88,0),(-105,0)], (255, 233, 165), .12)
        # A quilted cushion below the window and little framed wall pictures.
        canvas.ellipse(-110, .6, 5, .7, (170, 88, 48))
        for x,y in [(-76,26),(-46,30),(-20,24)]:
            canvas.rectangle(x, y, 9, 7, (90, 52, 30))
            canvas.rectangle(x+1, y+1, 7, 5, (204, 166, 100))
            canvas.polygon([(x+1,y+1),(x+4,y+5),(x+8,y+1)], (100, 112, 68))
        canvas.rectangle(-132, 47, 132, 3, (78, 46, 30))
        for x in (-128,-88,-48,-8):
            canvas.rectangle(x, 29, 2, 19, (98, 57, 31))
        canvas.polygon([(0,30),(7,27),(7,26),(0,28)], (73, 48, 31))


class HouseFurniture(Entity):
    solid = True

    def __init__(self, x, y, width=12, shelf=False, floor=0):
        super().__init__(x, y, width, .8, 2)
        self.shelf = shelf
        self.floor = floor

    def draw(self, game, canvas):
        canvas.rectangle(self.x, self.y, self.width, .8, (119, 68, 36))
        canvas.rectangle(self.x, self.y+.55, self.width, .35, (206, 145, 79))
        if self.shelf:
            for x in (self.x+1,self.x+self.width-2):
                canvas.polygon([(x,self.y),(x+2,self.y),(x,self.y-2.5)], (89, 53, 33))
        else:
            for x in (self.x+1,self.x+self.width-2):
                canvas.rectangle(x, self.floor, 1, self.y-self.floor, (105, 59, 33))
                canvas.line(x+.3,self.floor+.5,x+.3,self.y, (158, 98, 50))
            canvas.rectangle(self.x+1,self.y-2,self.width-2,1.4,(146,83,41))
            canvas.pixel(self.x+self.width/2,self.y-1.3,(229,178,95))


class HouseProp(Entity):
    """Small physical objects: shove them off shelves, smash pottery, or eat food."""
    def __init__(self, x, y, kind="pot", seed=0):
        super().__init__(x,y,2.4,2.8,5)
        self.kind, self.seed = kind, seed
        self.edible = kind in ("apple", "bread", "fish")
        self.breakable = kind in ("pot", "cup", "bottle")
        self.angle = 0
        self.touched = False

    def eat(self, game):
        if self.dead or not self.edible:return False
        self.dead = True
        game.player.eating_time = .65
        from particles import ParticleSystem
        game.add(ParticleSystem(name="crumbs", position=(game.player.x+3,game.player.y+2),burst=7,particle_settings={"velocity_x":(-4,4),"velocity_y":(1,6),"gravity":20,"lifetime":(.2,.5),"color":(232,180,94)}))
        return True

    def smash(self, game):
        if self.dead:return
        self.dead = True
        from particles import ParticleSystem
        game.add(ParticleSystem(name="pottery_shards",position=(self.x+1,self.y+1),burst=12,particle_settings={"velocity_x":(-12,12),"velocity_y":(2,12),"gravity":35,"lifetime":(.4,1.1),"color":(185,124,83),"shape":"streak"}))

    def update(self, game, delta_time):
        player=game.player
        contact=player.x+player.width > self.x-.2 and player.x < self.x+self.width+.2 and player.y+4 > self.y and player.y < self.y+self.height
        if contact and not game.controls_locked:
            self.touched=True
            self.velocity_x += (player.velocity_x*1.15-self.velocity_x)*min(1,delta_time*18)
            if abs(player.velocity_x)>16:self.velocity_y=max(self.velocity_y,3)
        if abs(self.x-player.x)>150 and not self.touched:return
        impact=self.velocity_y
        horizontal_impact=self.velocity_x
        self.velocity_y=max(-48,self.velocity_y-44*delta_time)
        motion=move_on_terrain(game,self,self.velocity_x*delta_time,self.velocity_y*delta_time)
        self.velocity_x *= math.exp(-delta_time*(5 if motion.grounded else .5))
        if motion.grounded:
            self.velocity_y=0
            if self.breakable and self.touched and impact < -12:
                self.smash(game)
        if motion.wall_hit and self.breakable and abs(horizontal_impact)>15:self.smash(game)
        self.angle += self.velocity_x*delta_time*.08
        if self.y < -90:self.dead=True

    def draw(self, game, canvas):
        from render import RotatedCanvas
        if self.touched:canvas=RotatedCanvas(canvas,self.x+1.2,self.y+1.2,math.degrees(self.angle))
        x,y=self.x,self.y
        if self.kind == "apple":
            canvas.ellipse(x+1.1,y+1,1.1,1,(189,66,39))
            canvas.line(x+1.1,y+1.8,x+1.4,y+2.8,(91,64,34))
            canvas.ellipse(x+1.9,y+2.5,.6,.25,(104,133,54))
        elif self.kind == "bread":
            canvas.ellipse(x+1.2,y+.8,1.5,.8,(215,156,76))
            for i in range(3):canvas.line(x+.2+i*.6,y+.6,x+.5+i*.6,y+1.2,(245,205,130))
        elif self.kind == "fish":
            canvas.ellipse(x+1,y+.7,1.2,.55,(125,151,140))
            canvas.polygon([(x+2,y+.7),(x+3,y+1.3),(x+3,y+.1)],(110,131,122))
            canvas.pixel(x+.3,y+.9,(34,45,38))
        elif self.kind == "book":
            canvas.rectangle(x,y,1.8,3,(104+self.seed%4*20,70,47))
            canvas.rectangle(x+.3,y+.5,1.2,2.1,(221,190,131))
            canvas.line(x+.3,y+.8,x+1.4,y+.8,(174,143,89))
        elif self.kind == "bottle":
            canvas.rectangle(x+.5,y,1.6,2,(92,135,103))
            canvas.rectangle(x+.9,y+2,.8,1,(114,158,113))
            canvas.rectangle(x+.9,y+3,.8,.3,(170,122,65))
            canvas.line(x+.8,y+.3,x+.8,y+1.8,(187,194,131))
        else:
            canvas.polygon([(x+.3,y),(x+2,y),(x+2.5,y+1.8),(x+1.8,y+2.7),(x+.6,y+2.7),(x,y+1.8)],(179,112,66))
            canvas.rectangle(x+.4,y+2.5,1.6,.4,(225,169,106))
            canvas.line(x+.3,y+1,x+2.1,y+1,(210,160,100))
            if self.kind=="cup":canvas.ellipse(x+2.5,y+1.7,.7,.8,(169,102,63),fill=False,stroke_width=.3)


class FallingSoil(Entity):
    """A filled soil column loosens into independently falling grains."""
    def __init__(self,left,right,surface,bottom=-100,seed=330):
        super().__init__(left,bottom,right-left,180,5)
        self.age=0
        self.grains=[]
        rng=random.Random(seed)
        spacing=1.5
        for column in range(math.ceil((right-left)/spacing)):
            x=left+column*spacing
            width=min(spacing,right-x)
            top=surface(x+width/2)
            for row in range(math.ceil((top-bottom)/spacing)):
                y=top-row*spacing
                height=min(spacing,y-bottom)
                delay=rng.uniform(0,.16)+abs(x-(left+right)/2)*.007+row*.002
                color=(91,119,61) if row==0 else (99,78,51) if row<2 else rng.choice(((70,53,40),(70,53,40),(82,63,44)))
                self.grains.append((x,y,width,height,delay,rng.uniform(-1.5,1.5),rng.uniform(27,43),color))

    def grain_position(self,grain):
        x,y,_,_,delay,drift,gravity,_=grain
        time=max(0,self.age-delay)
        return x+drift*time,y-gravity*time*time

    def draw(self,game,canvas):
        for grain in self.grains:
            x,y=self.grain_position(grain)
            width,height=grain[2:4]
            if x+width<canvas.x or x>canvas.x+canvas.world_width or y<canvas.y or y-height>canvas.y+canvas.world_height:continue
            canvas.rectangle(x,y-height,width,height,grain[-1])


class FallingEarth(Entity):
    """A turning slab of soil used by the collapse and the dungeon roof impact."""
    def __init__(self,x,y,width=5,seed=0,grass=True):
        super().__init__(x,y,width,width*.7,7)
        rng=random.Random(seed)
        self.velocity_x=rng.uniform(-5,5)
        self.velocity_y=rng.uniform(-4,1)
        self.spin=rng.uniform(-1.7,1.7)
        self.angle=0
        self.age=0
        self.grass=grass
        self.initial_y=y

    def update(self,game,delta_time):
        self.age+=delta_time
        self.x+=self.velocity_x*delta_time
        self.y+=self.velocity_y*delta_time-20*delta_time*delta_time
        self.velocity_y-=40*delta_time
        self.angle+=self.spin*delta_time
        if self.age>4:self.dead=True

    def draw(self,game,canvas):
        if getattr(self,"crumbled",False):return
        from render import RotatedCanvas
        canvas=RotatedCanvas(canvas,self.x+self.width/2,self.y,math.degrees(self.angle))
        canvas.polygon([(self.x,self.y),(self.x+self.width,self.y),(self.x+self.width*.8,self.y-self.height),(self.x+self.width*.2,self.y-self.height*.8)],(70,53,40))
        canvas.rectangle(self.x,self.y-1.3,self.width,1.3,(99,78,51))
        if self.grass:canvas.rectangle(self.x,self.y-.3,self.width,.5,(68,88,48))
        canvas.line(self.x+1,self.y-2,self.x+self.width*.5,self.y-2.5,(104,80,52))


class SludgeDrop(Particle):
    """A bead clings briefly to the wet coat, then falls almost straight down."""
    def __init__(self, x, y, player=None, **settings):
        super().__init__(x, y, **settings)
        self.radius = random.uniform(.22, .42)
        self.player = player
        self.previous_position = (player.x,player.y) if player else None

    def update(self,game,delta_time):
        if self.player is not None and self.age < .14:
            self.x += self.player.x-self.previous_position[0]
            self.y += self.player.y-self.previous_position[1]
        if self.player is not None:self.previous_position=(self.player.x,self.player.y)
        super().update(game,delta_time)

    def impact(self,game,floor):
        if self.dead:return
        existing=next((entity for entity in game.entities if isinstance(entity,SludgeStain) and not entity.dead and abs(entity.x-self.x)<1.8 and abs(entity.y-floor)<1.2),None)
        if existing is None:
            game.add(SludgeStain(self.x,floor))
        else:
            existing.width=min(4,existing.width+.18)
        super().impact(game,floor)

    def draw(self, game, canvas):
        if self.dead:return
        canvas.line(self.x,self.y,self.x,self.y+min(1.4,abs(self.velocity_y)*.06),(5,9,12),self.opacity)
        canvas.ellipse(self.x,self.y,self.radius,self.radius*1.65,(5,9,12),self.opacity)
        canvas.pixel(self.x-self.radius*.35,self.y+self.radius*.4,(51,64,63),self.opacity*.65)


class SludgeStain(Entity):
    """Black sludge soaks into the soil instead of sitting only on its surface."""
    def __init__(self,x,y,width=3.2):
        super().__init__(x,y,width,4.5,3)

    def draw(self,game,canvas):
        top,bottom=[],[]
        for index in range(9):
            fraction=index/8
            x=self.x+self.width*(fraction-.5)
            ground=game.surface(x)
            y=self.y if ground is None else ground
            wet_edge=max(.2,canvas.world_units_per_pixel*.65)
            depth=.55+3.9*math.sin(math.pi*fraction)**.65
            depth*=1 if index%2 else .87
            top.append((x,y+wet_edge))
            bottom.append((x,y-depth))
        canvas.polygon(top+list(reversed(bottom)),(5,8,10))
        canvas.line(*top[3],*top[5],(27,34,32),.5)


class WoodFloor(Entity):
    solid = True
    def __init__(self,x,y,width=140,height=4):
        super().__init__(x,y,width,height,2)

    def draw(self,game,canvas):
        canvas.rectangle(self.x,self.y,self.width,self.height,(104,62,35))
        for row in range(max(1,math.ceil(self.height/1.8))):
            y=self.y+row*1.8
            canvas.rectangle(self.x,y,self.width,min(1.7,self.y+self.height-y),(139+row%2*11,87+row%2*9,45))
            for x in range(math.floor(self.x/9)*9,math.ceil(self.x+self.width)+9,9):
                seam=x+(4.5 if row%2 else 0)
                if self.x<seam<self.x+self.width:
                    canvas.line(seam,y,seam,min(y+1.7,self.y+self.height),(75,45,29))
            canvas.line(self.x+.5,y+.65,self.x+self.width-.5,y+.65,(171,112,59),.45)
        canvas.line(self.x,self.y+self.height,self.x+self.width,self.y+self.height,(215,158,87))


class HangingLamp(Entity):
    """A swinging pendant; contact adds momentum to its pendulum."""
    def __init__(self,x,y,length=24,seed=0):
        super().__init__(x,y,16,length+5,3)
        self.length,self.seed=length,seed
        self.swing=self.angular_velocity=0

    def position(self,game):
        angle=self.swing+.065*math.sin(game.elapsed_time*.85+self.seed)
        ax,ay=self.x+8,self.y+self.length+5
        return ax,ay,ax+math.sin(angle)*self.length,ay-math.cos(angle)*self.length,angle

    def update(self,game,delta_time):
        _,_,x,y,_=self.position(game)
        self.angular_velocity+=(-2.8*self.swing-.7*self.angular_velocity)*delta_time
        if math.dist((game.player.x+2,game.player.y+3),(x,y))<5:
            self.angular_velocity+=game.player.velocity_x*.05*delta_time
        self.swing=clamp(self.swing+self.angular_velocity*delta_time,-.35,.35)

    def draw(self,game,canvas):
        from render import RotatedCanvas
        ax,ay,x,y,angle=self.position(game)
        floor=getattr(game,"origin_y",0)
        canvas.line(ax,ay,x,y+2,(63,42,29))
        canvas.rectangle(ax-.8,ay-.5,1.6,.8,(92,57,35))
        shade=RotatedCanvas(canvas,x,y,math.degrees(angle))
        shade.polygon([(x-4,y),(x+4,y),(x+2,y+4),(x-2,y+4)],(207,137,60))
        shade.line(x-4,y,x+4,y,(243,190,103))
        canvas.circle(x,y-.5,.8,(255,229,154))
        canvas.polygon([(x-3,y),(x+3,y),(x+13,floor),(x-13,floor)],(255,192,90),.055)


class CollisionObject(TimelineBlock):
    """An authored solid volume with no game artwork."""
    def draw(self,game,canvas):
        pass


class ColorBlock(Entity):
    """An independently colored visual block that contributes no collision."""
    def __init__(self,world,x,y,width=12,height=8,color=(161,126,87),opacity=1,layer=1,timelines=BOTH):
        super().__init__(x,y,width,height,layer)
        self.world,self.color,self.opacity,self.timelines=world,tuple(color),opacity,tuple(timelines)

    def draw(self,game,canvas):
        if self.world.timeline in self.timelines:
            canvas.rectangle(self.x,self.y,self.width,self.height,self.color,self.opacity)


class draw_edited_34388c9444ea(Decoration):
    _editor_art = True
    def draw(self, game, canvas):
        x, y = self.x, self.y
        width = getattr(self,"art_width",self.width)
        height = getattr(self,"art_height",self.height)
        art = canvas.local(x, y, width, height)
        art.polygon([(0, 0.1242851), (0.859722, 0.1235848), (0.86342, 0.9998551), (0, 0.9858235)], (117, 72, 40))
        art.polygon([(0.02857143, 0.1384615), (0.8633489, 0.1364237), (0.8623876, 0.9204879), (0.02857143, 0.9230769)], (180, 121, 64))
        art.line(0.02857143, 0.1384615, 0.02857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.08571429, 0.1384615, 0.08571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.1428571, 0.1384615, 0.1428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2, 0.1384615, 0.2, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2571429, 0.1384615, 0.2571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3142857, 0.1384615, 0.3142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3714286, 0.1384615, 0.3714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4285714, 0.1384615, 0.4285714, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4857143, 0.1384615, 0.4857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.5428571, 0.1384615, 0.5428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6, 0.1384615, 0.6, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6571429, 0.1384615, 0.6571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7142857, 0.1384615, 0.7142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7714286, 0.1384615, 0.7714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.8285714, 0.1384615, 0.8285714, 0.8769231, (150, 94, 49), 0.6)
        art.polygon([(0, 0.1538462), (0.8627997, 0.1528584), (0.8627997, 0.1734437), (0, 0.1753846)], (89, 51, 30))
        art.rectangle(0, 0.5384615, 0.9357143, 0.02153846, (89, 51, 30))
        art.rectangle(0, 0.8153846, 0.9357143, 0.02153846, (89, 51, 30))
        art.polygon([(0, 0.06153846), (1, 0.06153846), (0.9998559, 0.1240073), (-8.558686e-05, 0.1242675)], (92, 54, 31))
        art.line(0, 0.06461538, 0, 0.12, (160, 103, 55))
        art.line(0.05, 0.06461538, 0.05, 0.12, (160, 103, 55))
        art.line(0.1, 0.06461538, 0.1, 0.12, (160, 103, 55))
        art.line(0.15, 0.06461538, 0.15, 0.12, (160, 103, 55))
        art.line(0.2, 0.06461538, 0.2, 0.12, (160, 103, 55))
        art.line(0.25, 0.06461538, 0.25, 0.12, (160, 103, 55))
        art.line(0.3, 0.06461538, 0.3, 0.12, (160, 103, 55))
        art.line(0.35, 0.06461538, 0.35, 0.12, (160, 103, 55))
        art.line(0.4, 0.06461538, 0.4, 0.12, (160, 103, 55))
        art.line(0.45, 0.06461538, 0.45, 0.12, (160, 103, 55))
        art.line(0.5, 0.06461538, 0.5, 0.12, (160, 103, 55))
        art.line(0.55, 0.06461538, 0.55, 0.12, (160, 103, 55))
        art.line(0.6, 0.06461538, 0.6, 0.12, (160, 103, 55))
        art.line(0.65, 0.06461538, 0.65, 0.12, (160, 103, 55))
        art.line(0.7, 0.06461538, 0.7, 0.12, (160, 103, 55))
        art.line(0.75, 0.06461538, 0.75, 0.12, (160, 103, 55))
        art.line(0.8, 0.06461538, 0.8, 0.12, (160, 103, 55))
        art.line(0.85, 0.06461538, 0.85, 0.12, (160, 103, 55))
        art.line(0.9, 0.06461538, 0.9, 0.12, (160, 103, 55))
        art.line(0.95, 0.06461538, 0.95, 0.12, (160, 103, 55))
        art.rectangle(0.85, 0.1230769, 0.01428571, 0.3076923, (91, 53, 32))
        art.polygon([(0.8641816, 0.1237577), (1.007143, 0.1230769), (1.007143, 0.1323077), (0.8641188, 0.1337745)], (178, 131, 73))
        art.polygon([(0.8612985, 0.916552), (0.9223089, 0.9172207), (0.9228667, 1.004074), (0.8628377, 1.011367)], (117, 72, 40))
        art.rectangle(0.9214286, 0.4769231, 0.02142857, 0.4923077, (87, 49, 30))
        art.polygon([(0.8629023, 0.4452361), (0.9216522, 0.4434458), (0.9225757, 0.918847), (0.8606888, 0.9202398)], (180, 121, 64))
        art.rectangle(0.08571429, 0.1246154, 0.1857143, 0.00538462, (140, 63, 41))
        art.polygon([(0.85, 0.4153846), (0.9424034, 0.4146603), (0.9423107, 0.4452151), (0.85, 0.4461538)], (116, 72, 39))
        art.rectangle(0.1, 0.1261539, 0.1571429, 0.00230769, (208, 140, 72))
        art.rectangle(0.1071429, 0.2307692, 0.1571429, 0.4, (83, 53, 37))
        art.polygon([(0.9228216, 0.1230996), (0.9428571, 0.1230769), (0.942079, 0.478155), (0.921391, 0.4790484)], (105, 65, 39))
        art.rectangle(0.1178571, 0.2538461, 0.1357143, 0.3538462, (247, 204, 113))
        art.rectangle(0.1285714, 0.2769231, 0.1142857, 0.2923077, (255, 227, 151))
        art.ellipse(0.2214286, 0.5230769, 0.01714286, 0.03692308, (255, 243, 192))
        art.polygon([(0.1071429, 0.3230769), (0.1428571, 0.4615385), (0.1785714, 0.3230769)], (156, 156, 89))
        art.polygon([(0.1357143, 0.2923077), (0.1714286, 0.4307692), (0.2071429, 0.2923077)], (156, 156, 89))
        art.polygon([(0.1785714, 0.3076923), (0.2142857, 0.4461538), (0.25, 0.3076923)], (156, 156, 89))
        art.rectangle(0.1764286, 0.2461539, 0.00714286, 0.3692308, (120, 77, 41))
        art.rectangle(0.1142857, 0.4153846, 0.1428571, 0.01538461, (120, 77, 41))
        art.rectangle(0.09285714, 0.2153846, 0.1857143, 0.02, (226, 167, 92))
        art.polygon([(0.1214286, 0.2461538), (0.2428571, 0.2461538), (0.4642857, 0.1230769), (0.1571429, 0.1230769)], (255, 213, 119), 0.16)
        art.polygon([(0.1357143, 0.2615385), (0.1714286, 0.2615385), (0.3142857, 0.1230769), (0.1928571, 0.1230769)], (255, 233, 165), 0.12)
        art.ellipse(0.1571429, 0.1323077, 0.03571429, 0.01076923, (170, 88, 48))
        art.rectangle(0.4, 0.5230769, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.4071429, 0.5384615, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.4071429, 0.5384615), (0.4285714, 0.6), (0.4571429, 0.5384615)], (100, 112, 68))
        art.rectangle(0.6142857, 0.5846154, 0.06428572, 0.1076923, (90, 52, 30))
        art.rectangle(0.6214286, 0.6, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.6214286, 0.6), (0.6428571, 0.6615385), (0.6714286, 0.6)], (100, 112, 68))
        art.rectangle(0.8, 0.4923077, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.8071429, 0.5076923, 0.05, 0.07692307, (204, 166, 100))
        art.polygon([(0.8071429, 0.5076923), (0.8285714, 0.5692308), (0.8571429, 0.5076923)], (100, 112, 68))
        art.rectangle(0, 0.8461538, 0.9428571, 0.04615384, (78, 46, 30))
        art.rectangle(0.02857143, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.rectangle(0.3142857, 0.5692308, 0.01428572, 0.2923077, (98, 57, 31))
        art.rectangle(0.6, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.rectangle(0.8857143, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.polygon([(0.9428571, 0.5846154), (0.9928571, 0.5384615), (0.9928571, 0.5230769), (0.9428571, 0.5538462)], (73, 48, 31))


class draw_edited_3e075284ced9(Decoration):
    _editor_art = True
    def draw(self, game, canvas):
        x, y = self.x, self.y
        width = getattr(self,"art_width",self.width)
        height = getattr(self,"art_height",self.height)
        art = canvas.local(x, y, width, height)
        art.polygon([(0, 0.1242851), (0.859722, 0.1235848), (0.86342, 0.9998551), (0, 0.9858235)], (117, 72, 40))
        art.polygon([(0.02857143, 0.1384615), (0.8633489, 0.1364237), (0.8623876, 0.9204879), (0.02857143, 0.9230769)], (180, 121, 64))
        art.line(0.02857143, 0.1384615, 0.02857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.08571429, 0.1384615, 0.08571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.1428571, 0.1384615, 0.1428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2, 0.1384615, 0.2, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2571429, 0.1384615, 0.2571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3142857, 0.1384615, 0.3142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3714286, 0.1384615, 0.3714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4285714, 0.1384615, 0.4285714, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4857143, 0.1384615, 0.4857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.5428571, 0.1384615, 0.5428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6, 0.1384615, 0.6, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6571429, 0.1384615, 0.6571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7142857, 0.1384615, 0.7142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7714286, 0.1384615, 0.7714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.8285714, 0.1384615, 0.8285714, 0.8769231, (150, 94, 49), 0.6)
        art.polygon([(0, 0.1538462), (0.8627997, 0.1528584), (0.8627997, 0.1734437), (0, 0.1753846)], (89, 51, 30))
        art.rectangle(0, 0.5384615, 0.9357143, 0.02153846, (89, 51, 30))
        art.rectangle(0, 0.8153846, 0.9357143, 0.02153846, (89, 51, 30))
        art.polygon([(0, 0.06153846), (1, 0.06153846), (0.9998559, 0.1240073), (-8.558686e-05, 0.1242675)], (92, 54, 31))
        art.line(0, 0.06461538, 0, 0.12, (160, 103, 55))
        art.line(0.05, 0.06461538, 0.05, 0.12, (160, 103, 55))
        art.line(0.1, 0.06461538, 0.1, 0.12, (160, 103, 55))
        art.line(0.15, 0.06461538, 0.15, 0.12, (160, 103, 55))
        art.line(0.2, 0.06461538, 0.2, 0.12, (160, 103, 55))
        art.line(0.25, 0.06461538, 0.25, 0.12, (160, 103, 55))
        art.line(0.3, 0.06461538, 0.3, 0.12, (160, 103, 55))
        art.line(0.35, 0.06461538, 0.35, 0.12, (160, 103, 55))
        art.line(0.4, 0.06461538, 0.4, 0.12, (160, 103, 55))
        art.line(0.45, 0.06461538, 0.45, 0.12, (160, 103, 55))
        art.line(0.5, 0.06461538, 0.5, 0.12, (160, 103, 55))
        art.line(0.55, 0.06461538, 0.55, 0.12, (160, 103, 55))
        art.line(0.6, 0.06461538, 0.6, 0.12, (160, 103, 55))
        art.line(0.65, 0.06461538, 0.65, 0.12, (160, 103, 55))
        art.line(0.7, 0.06461538, 0.7, 0.12, (160, 103, 55))
        art.line(0.75, 0.06461538, 0.75, 0.12, (160, 103, 55))
        art.line(0.8, 0.06461538, 0.8, 0.12, (160, 103, 55))
        art.line(0.85, 0.06461538, 0.85, 0.12, (160, 103, 55))
        art.line(0.9, 0.06461538, 0.9, 0.12, (160, 103, 55))
        art.line(0.95, 0.06461538, 0.95, 0.12, (160, 103, 55))
        art.rectangle(0.85, 0.1230769, 0.01428571, 0.3076923, (91, 53, 32))
        art.polygon([(0.8641816, 0.1237577), (1.007143, 0.1230769), (1.007143, 0.1323077), (0.8641188, 0.1337745)], (178, 131, 73))
        art.polygon([(0.8612985, 0.916552), (0.9223089, 0.9172207), (0.9228667, 1.004074), (0.8628377, 1.011367)], (117, 72, 40))
        art.rectangle(0.9214286, 0.4769231, 0.02142857, 0.4923077, (87, 49, 30))
        art.polygon([(0.8629023, 0.4452361), (0.9216522, 0.4434458), (0.9225757, 0.918847), (0.8606888, 0.9202398)], (180, 121, 64))
        art.rectangle(0.08571429, 0.1246154, 0.1857143, 0.00538462, (140, 63, 41))
        art.polygon([(0.85, 0.4153846), (0.9424034, 0.4146603), (0.9423107, 0.4452151), (0.85, 0.4461538)], (116, 72, 39))
        art.rectangle(0.1, 0.1261539, 0.1571429, 0.00230769, (208, 140, 72))
        art.rectangle(0.1071429, 0.2307692, 0.1571429, 0.4, (83, 53, 37))
        art.polygon([(0.9228216, 0.1230996), (0.9428571, 0.1230769), (0.942079, 0.478155), (0.921391, 0.4790484)], (105, 65, 39))
        art.rectangle(0.1178571, 0.2538461, 0.1357143, 0.3538462, (247, 204, 113))
        art.rectangle(0.1285714, 0.2769231, 0.1142857, 0.2923077, (255, 227, 151))
        art.ellipse(0.2214286, 0.5230769, 0.01714286, 0.03692308, (255, 243, 192))
        art.polygon([(0.1071429, 0.3230769), (0.1428571, 0.4615385), (0.1785714, 0.3230769)], (156, 156, 89))
        art.polygon([(0.1357143, 0.2923077), (0.1714286, 0.4307692), (0.2071429, 0.2923077)], (156, 156, 89))
        art.polygon([(0.1785714, 0.3076923), (0.2142857, 0.4461538), (0.25, 0.3076923)], (156, 156, 89))
        art.rectangle(0.1764286, 0.2461539, 0.00714286, 0.3692308, (120, 77, 41))
        art.rectangle(0.1142857, 0.4153846, 0.1428571, 0.01538461, (120, 77, 41))
        art.rectangle(0.09285714, 0.2153846, 0.1857143, 0.02, (226, 167, 92))
        art.polygon([(0.1214286, 0.2461538), (0.2428571, 0.2461538), (0.4642857, 0.1230769), (0.1571429, 0.1230769)], (255, 213, 119), 0.16)
        art.polygon([(0.1357143, 0.2615385), (0.1714286, 0.2615385), (0.3142857, 0.1230769), (0.1928571, 0.1230769)], (255, 233, 165), 0.12)
        art.ellipse(0.1571429, 0.1323077, 0.03571429, 0.01076923, (170, 88, 48))
        art.rectangle(0.4, 0.5230769, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.4071429, 0.5384615, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.4071429, 0.5384615), (0.4285714, 0.6), (0.4571429, 0.5384615)], (100, 112, 68))
        art.rectangle(0.6142857, 0.5846154, 0.06428572, 0.1076923, (90, 52, 30))
        art.rectangle(0.6214286, 0.6, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.6214286, 0.6), (0.6428571, 0.6615385), (0.6714286, 0.6)], (100, 112, 68))
        art.rectangle(0.8, 0.4923077, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.8071429, 0.5076923, 0.05, 0.07692307, (204, 166, 100))
        art.polygon([(0.8071429, 0.5076923), (0.8285714, 0.5692308), (0.8571429, 0.5076923)], (100, 112, 68))
        art.rectangle(0, 0.8461538, 0.9428571, 0.04615384, (78, 46, 30))
        art.rectangle(0.02857143, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.rectangle(0.3142857, 0.5692308, 0.01428572, 0.2923077, (98, 57, 31))
        art.rectangle(0.6, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.rectangle(0.8857143, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.polygon([(0.9428571, 0.5846154), (0.9928571, 0.5384615), (0.9928571, 0.5230769), (0.9428571, 0.5538462)], (73, 48, 31))
        art.polygon([(0.1071742, 0.3678097), (0.117828, 0.3704237), (0.117828, 0.2917335), (0.1071444, 0.2966549)], (83, 53, 37))


class draw_edited_fca36d9909d3(Decoration):
    _editor_art = True
    def draw(self, game, canvas):
        x, y = self.x, self.y
        width = getattr(self,"art_width",self.width)
        height = getattr(self,"art_height",self.height)
        art = canvas.local(x, y, width, height)
        art.polygon([(0, 0.1242851), (0.859722, 0.1235848), (0.86342, 0.9998551), (0, 0.9858235)], (117, 72, 40))
        art.polygon([(-0.01309401, 0.2081193), (0.8190628, 0.2060815), (0.8181045, 0.9901457), (-0.01309401, 0.9927347)], (180, 121, 64))
        art.line(0.02857143, 0.1384615, 0.02857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.08571429, 0.1384615, 0.08571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.1428571, 0.1384615, 0.1428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2, 0.1384615, 0.2, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2571429, 0.1384615, 0.2571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3142857, 0.1384615, 0.3142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3714286, 0.1384615, 0.3714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4285714, 0.1384615, 0.4285714, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4857143, 0.1384615, 0.4857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.5428571, 0.1384615, 0.5428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6, 0.1384615, 0.6, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6571429, 0.1384615, 0.6571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7142857, 0.1384615, 0.7142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7714286, 0.1384615, 0.7714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.8285714, 0.1384615, 0.8285714, 0.8769231, (150, 94, 49), 0.6)
        art.polygon([(0, 0.1538462), (0.8627997, 0.1528584), (0.8627997, 0.1734437), (0, 0.1753846)], (89, 51, 30))
        art.rectangle(0.00061573, 0.5384615, 0.9357143, 0.02153846, (89, 51, 30))
        art.polygon([(0, 0.06153846), (1, 0.06153846), (0.9998559, 0.1240073), (-8.558686e-05, 0.1242675)], (92, 54, 31))
        art.line(0, 0.06461538, 0, 0.12, (160, 103, 55))
        art.line(0.05, 0.06461538, 0.05, 0.12, (160, 103, 55))
        art.line(0.1, 0.06461538, 0.1, 0.12, (160, 103, 55))
        art.line(0.15, 0.06461538, 0.15, 0.12, (160, 103, 55))
        art.line(0.2, 0.06461538, 0.2, 0.12, (160, 103, 55))
        art.line(0.25, 0.06461538, 0.25, 0.12, (160, 103, 55))
        art.line(0.3, 0.06461538, 0.3, 0.12, (160, 103, 55))
        art.line(0.35, 0.06461538, 0.35, 0.12, (160, 103, 55))
        art.line(0.4, 0.06461538, 0.4, 0.12, (160, 103, 55))
        art.line(0.45, 0.06461538, 0.45, 0.12, (160, 103, 55))
        art.line(0.5, 0.06461538, 0.5, 0.12, (160, 103, 55))
        art.line(0.55, 0.06461538, 0.55, 0.12, (160, 103, 55))
        art.line(0.6, 0.06461538, 0.6, 0.12, (160, 103, 55))
        art.line(0.65, 0.06461538, 0.65, 0.12, (160, 103, 55))
        art.line(0.7, 0.06461538, 0.7, 0.12, (160, 103, 55))
        art.line(0.75, 0.06461538, 0.75, 0.12, (160, 103, 55))
        art.line(0.8, 0.06461538, 0.8, 0.12, (160, 103, 55))
        art.line(0.85, 0.06461538, 0.85, 0.12, (160, 103, 55))
        art.line(0.9, 0.06461538, 0.9, 0.12, (160, 103, 55))
        art.line(0.95, 0.06461538, 0.95, 0.12, (160, 103, 55))
        art.rectangle(0.85, 0.1230769, 0.01428571, 0.3076923, (91, 53, 32))
        art.polygon([(0.8641816, 0.1237577), (1.007143, 0.1230769), (1.007143, 0.1323077), (0.8641188, 0.1337745)], (178, 131, 73))
        art.polygon([(0.8612985, 0.916552), (0.9223089, 0.9172207), (0.9228667, 1.004074), (0.8628377, 1.011367)], (117, 72, 40))
        art.rectangle(0, 0.8153846, 0.9357143, 0.02153846, (89, 51, 30))
        art.rectangle(0.9214286, 0.4769231, 0.02142857, 0.4923077, (87, 49, 30))
        art.polygon([(0.8596949, 0.4452361), (0.9216026, 0.4434458), (0.9225757, 0.918847), (0.8573624, 0.9202398)], (180, 121, 64))
        art.rectangle(0.08571429, 0.1246154, 0.1857143, 0.00538462, (140, 63, 41))
        art.polygon([(0.85, 0.4153846), (0.9424034, 0.4146603), (0.9423107, 0.4452151), (0.85, 0.4461538)], (116, 72, 39))
        art.rectangle(0.1, 0.1261539, 0.1571429, 0.00230769, (208, 140, 72))
        art.rectangle(0.1071429, 0.2307692, 0.1571429, 0.4, (83, 53, 37))
        art.polygon([(0.9228216, 0.1230996), (0.9428571, 0.1230769), (0.942079, 0.478155), (0.921391, 0.4790484)], (105, 65, 39))
        art.rectangle(0.1178571, 0.2538461, 0.1357143, 0.3538462, (247, 204, 113))
        art.rectangle(0.1285714, 0.2769231, 0.1142857, 0.2923077, (255, 227, 151))
        art.rectangle(0.1177659, 0.2535496, 0.1357695, 0.07966477, (178, 139, 90))
        art.ellipse(0.2214286, 0.5230769, 0.01714286, 0.03692308, (255, 243, 192))
        art.polygon([(0.1071429, 0.3230769), (0.1428571, 0.4615385), (0.1785714, 0.3230769)], (156, 156, 89))
        art.polygon([(0.1357143, 0.2923077), (0.1714286, 0.4307692), (0.2071429, 0.2923077)], (156, 156, 89))
        art.polygon([(0.1785714, 0.3076923), (0.2142857, 0.4461538), (0.25, 0.3076923)], (156, 156, 89))
        art.rectangle(0.1764286, 0.2461539, 0.00714286, 0.3692308, (120, 77, 41))
        art.rectangle(0.1142857, 0.4153846, 0.1428571, 0.01538461, (120, 77, 41))
        art.rectangle(0.09285714, 0.2153846, 0.1857143, 0.02, (226, 167, 92))
        art.polygon([(0.1214286, 0.2461538), (0.2428571, 0.2461538), (0.4642857, 0.1230769), (0.1571429, 0.1230769)], (255, 213, 119), 0.16)
        art.polygon([(0.1357143, 0.2615385), (0.1714286, 0.2615385), (0.3142857, 0.1230769), (0.1928571, 0.1230769)], (255, 233, 165), 0.12)
        art.ellipse(0.1571429, 0.1323077, 0.03571429, 0.01076923, (170, 88, 48))
        art.rectangle(0.4, 0.5230769, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.4071429, 0.5384615, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.4071429, 0.5384615), (0.4285714, 0.6), (0.4571429, 0.5384615)], (100, 112, 68))
        art.rectangle(0.6142857, 0.5846154, 0.06428572, 0.1076923, (90, 52, 30))
        art.rectangle(0.6214286, 0.6, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.6214286, 0.6), (0.6428571, 0.6615385), (0.6714286, 0.6)], (100, 112, 68))
        art.rectangle(0.8, 0.4923077, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.8071429, 0.5076923, 0.05, 0.07692307, (204, 166, 100))
        art.polygon([(0.8071429, 0.5076923), (0.8285714, 0.5692308), (0.8571429, 0.5076923)], (100, 112, 68))
        art.rectangle(0, 0.8461538, 0.9428571, 0.04615384, (78, 46, 30))
        art.rectangle(0.02857143, 0.5590133, 0.01428571, 0.3025252, (98, 57, 31))
        art.rectangle(0.3142857, 0.5599827, 0.01428572, 0.3015558, (98, 57, 31))
        art.rectangle(0.6, 0.5565114, 0.01428571, 0.3050271, (98, 57, 31))
        art.rectangle(0.8857143, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.polygon([(0.9428571, 0.5846154), (0.9928571, 0.5384615), (0.9928571, 0.5230769), (0.9428571, 0.5538462)], (73, 48, 31))
        art.polygon([(0.1071742, 0.3678097), (0.117828, 0.3704237), (0.117828, 0.2917335), (0.1071444, 0.2966549)], (83, 53, 37))


class draw_edited_5d311896a7b5(Decoration):
    _editor_art = True
    def draw(self, game, canvas):
        x, y = self.x, self.y
        width = getattr(self,"art_width",self.width)
        height = getattr(self,"art_height",self.height)
        art = canvas.local(x, y, width, height)
        art.polygon([(0, 0.1242851), (0.859722, 0.1235848), (0.86342, 0.9998551), (0, 0.9858235)], (117, 72, 40))
        art.polygon([(-0.01205865, 0.2081193), (0.8200982, 0.2060815), (0.8191399, 0.9901457), (-0.01205865, 0.9927347)], (180, 121, 64))
        art.line(0.02857143, 0.1384615, 0.02857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.08571429, 0.1384615, 0.08571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.1428571, 0.1384615, 0.1428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2, 0.1384615, 0.2, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.2571429, 0.1384615, 0.2571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3142857, 0.1384615, 0.3142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.3714286, 0.1384615, 0.3714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4285714, 0.1384615, 0.4285714, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.4857143, 0.1384615, 0.4857143, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.5428571, 0.1384615, 0.5428571, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6, 0.1384615, 0.6, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.6571429, 0.1384615, 0.6571429, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7142857, 0.1384615, 0.7142857, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.7714286, 0.1384615, 0.7714286, 0.8769231, (150, 94, 49), 0.6)
        art.line(0.8285714, 0.1384615, 0.8285714, 0.8769231, (150, 94, 49), 0.6)
        art.polygon([(0, 0.1538462), (0.8627997, 0.1528584), (0.8627997, 0.1734437), (0, 0.1753846)], (89, 51, 30))
        art.rectangle(0.00061573, 0.5384615, 0.9357143, 0.02153846, (89, 51, 30))
        art.polygon([(0, 0.06153846), (1, 0.06153846), (0.9998559, 0.1240073), (-8.558686e-05, 0.1242675)], (92, 54, 31))
        art.line(0, 0.06461538, 0, 0.12, (160, 103, 55))
        art.line(0.05, 0.06461538, 0.05, 0.12, (160, 103, 55))
        art.line(0.1, 0.06461538, 0.1, 0.12, (160, 103, 55))
        art.line(0.15, 0.06461538, 0.15, 0.12, (160, 103, 55))
        art.line(0.2, 0.06461538, 0.2, 0.12, (160, 103, 55))
        art.line(0.25, 0.06461538, 0.25, 0.12, (160, 103, 55))
        art.line(0.3, 0.06461538, 0.3, 0.12, (160, 103, 55))
        art.line(0.35, 0.06461538, 0.35, 0.12, (160, 103, 55))
        art.line(0.4, 0.06461538, 0.4, 0.12, (160, 103, 55))
        art.line(0.45, 0.06461538, 0.45, 0.12, (160, 103, 55))
        art.line(0.5, 0.06461538, 0.5, 0.12, (160, 103, 55))
        art.line(0.55, 0.06461538, 0.55, 0.12, (160, 103, 55))
        art.line(0.6, 0.06461538, 0.6, 0.12, (160, 103, 55))
        art.line(0.65, 0.06461538, 0.65, 0.12, (160, 103, 55))
        art.line(0.7, 0.06461538, 0.7, 0.12, (160, 103, 55))
        art.line(0.75, 0.06461538, 0.75, 0.12, (160, 103, 55))
        art.line(0.8, 0.06461538, 0.8, 0.12, (160, 103, 55))
        art.line(0.85, 0.06461538, 0.85, 0.12, (160, 103, 55))
        art.line(0.9, 0.06461538, 0.9, 0.12, (160, 103, 55))
        art.line(0.95, 0.06461538, 0.95, 0.12, (160, 103, 55))
        art.rectangle(0.85, 0.1230769, 0.01428571, 0.3076923, (91, 53, 32))
        art.polygon([(0.8641816, 0.1237577), (1.007143, 0.1230769), (1.007143, 0.1323077), (0.8641188, 0.1337745)], (178, 131, 73))
        art.polygon([(0.8612985, 0.916552), (0.9223089, 0.9172207), (0.9228667, 1.004074), (0.8628377, 1.011367)], (117, 72, 40))
        art.rectangle(0, 0.8153846, 0.9357143, 0.02153846, (89, 51, 30))
        art.rectangle(0.9214286, 0.4769231, 0.02142857, 0.4923077, (87, 49, 30))
        art.polygon([(0.8596949, 0.4452361), (0.9216026, 0.4434458), (0.9225757, 0.918847), (0.8573624, 0.9202398)], (180, 121, 64))
        art.rectangle(0.08571429, 0.1246154, 0.1857143, 0.00538462, (140, 63, 41))
        art.polygon([(0.85, 0.4153846), (0.9424034, 0.4146603), (0.9423107, 0.4452151), (0.85, 0.4461538)], (116, 72, 39))
        art.rectangle(0.1, 0.1261539, 0.1571429, 0.00230769, (208, 140, 72))
        art.rectangle(0.1071429, 0.2307692, 0.1571429, 0.4, (83, 53, 37))
        art.polygon([(0.9228216, 0.1230996), (0.9428571, 0.1230769), (0.942079, 0.478155), (0.921391, 0.4790484)], (105, 65, 39))
        art.rectangle(0.1178571, 0.2538461, 0.1357143, 0.3538462, (247, 204, 113))
        art.rectangle(0.1285714, 0.2769231, 0.1142857, 0.2923077, (255, 227, 151))
        art.rectangle(0.1177659, 0.2535496, 0.1357695, 0.07966477, (178, 139, 90))
        art.ellipse(0.2214286, 0.5230769, 0.01714286, 0.03692308, (255, 243, 192))
        art.polygon([(0.1071429, 0.3230769), (0.1428571, 0.4615385), (0.1785714, 0.3230769)], (156, 156, 89))
        art.polygon([(0.1357143, 0.2923077), (0.1714286, 0.4307692), (0.2071429, 0.2923077)], (156, 156, 89))
        art.polygon([(0.1785714, 0.3076923), (0.2142857, 0.4461538), (0.25, 0.3076923)], (156, 156, 89))
        art.rectangle(0.1764286, 0.2461539, 0.00714286, 0.3692308, (120, 77, 41))
        art.rectangle(0.1142857, 0.4153846, 0.1428571, 0.01538461, (120, 77, 41))
        art.rectangle(0.09285714, 0.2153846, 0.1857143, 0.02, (226, 167, 92))
        art.polygon([(0.1214286, 0.2461538), (0.2428571, 0.2461538), (0.4642857, 0.1230769), (0.1571429, 0.1230769)], (255, 213, 119), 0.16)
        art.polygon([(0.1357143, 0.2615385), (0.1714286, 0.2615385), (0.3142857, 0.1230769), (0.1928571, 0.1230769)], (255, 233, 165), 0.12)
        art.ellipse(0.1571429, 0.1323077, 0.03571429, 0.01076923, (170, 88, 48))
        art.rectangle(0.3803282, 0.4084685, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.3874711, 0.4238531, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.3874711, 0.4238531), (0.4088996, 0.4853916), (0.4374711, 0.4238531)], (100, 112, 68))
        art.rectangle(0.7393916, 0.4127233, 0.06428572, 0.1076923, (90, 52, 30))
        art.rectangle(0.7465345, 0.4281079, 0.05, 0.07692308, (204, 166, 100))
        art.polygon([(0.7465345, 0.4281079), (0.767963, 0.4896464), (0.7965345, 0.4281079)], (100, 112, 68))
        art.rectangle(0.01592198, 0.4072499, 0.06428571, 0.1076923, (90, 52, 30))
        art.rectangle(0.02306488, 0.4226345, 0.05, 0.07692307, (204, 166, 100))
        art.polygon([(0.02306488, 0.4226345), (0.04449338, 0.484173), (0.07306488, 0.4226345)], (100, 112, 68))
        art.rectangle(0, 0.8461538, 0.9428571, 0.04615384, (78, 46, 30))
        art.rectangle(0.02857143, 0.5590133, 0.01428571, 0.3025252, (98, 57, 31))
        art.rectangle(0.3142857, 0.5599827, 0.01428572, 0.3015558, (98, 57, 31))
        art.rectangle(0.6, 0.5565114, 0.01428571, 0.3050271, (98, 57, 31))
        art.rectangle(0.8857143, 0.5692308, 0.01428571, 0.2923077, (98, 57, 31))
        art.polygon([(0.9428571, 0.5846154), (0.9928571, 0.5384615), (0.9928571, 0.5230769), (0.9428571, 0.5538462)], (73, 48, 31))
        art.polygon([(0.1071742, 0.3678097), (0.117828, 0.3704237), (0.117828, 0.2917335), (0.1071444, 0.2966549)], (83, 53, 37))


class Calendar(Entity):
    """One wall calendar, with aligned artwork for the past and present."""
    def __init__(self, world, x, y, width=8, height=10, layer=1):
        super().__init__(x, y, width, height, layer)
        self.world = world

    def draw(self, game, canvas):
            if self.world.timeline == PAST:
                # Normalize the paper edges, rather than the different SVG margins.
                width, height = self.width/.7363367, self.height/.77673639
                art = canvas.local(self.x-.1343069*width, self.y-.07389121*height, width, height)
                gradient_1 = {'stops': [(0.0, [247, 217, 155]), (1.0, [199, 157, 96])], 'axis': (0.0, 0.0, 0.0, 1.0)}
                gradient_2 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
                art.path([('M', 0.1442574, 0.8506276), ('L', 0.8606931, 0.8506276), ('C', 0.8661886, 0.8506276, 0.8706436, 0.8461692, 0.8706436, 0.8406695), ('L', 0.8706436, 0.08384937), ('C', 0.8706436, 0.07834963, 0.8661886, 0.07389121, 0.8606931, 0.07389121), ('L', 0.1442574, 0.07389121), ('C', 0.1387619, 0.07389121, 0.1343069, 0.07834963, 0.1343069, 0.08384937), ('L', 0.1343069, 0.8406695), ('C', 0.1343069, 0.8461692, 0.1387619, 0.8506276, 0.1442574, 0.8506276), ('Z',)], (199, 157, 96), gradient=gradient_1, stroke=(91, 75, 55), stroke_width=0.01990865)
                art.rectangle(0.1343069, 0.6514644, 0.7363366, 0.1991632, (161, 48, 36))
                art.path([('M', 0.4825743, 0.9601674), ('L', 0.5223762, 0.9601674), ('C', 0.5333673, 0.9601674, 0.5422772, 0.9512505, 0.5422772, 0.940251), ('L', 0.5422772, 0.8008368), ('C', 0.5422772, 0.7898373, 0.5333673, 0.7809205, 0.5223762, 0.7809205), ('L', 0.4825743, 0.7809205), ('C', 0.4715832, 0.7809205, 0.4626733, 0.7898373, 0.4626733, 0.8008368), ('L', 0.4626733, 0.940251), ('C', 0.4626733, 0.9512505, 0.4715832, 0.9601674, 0.4825743, 0.9601674), ('Z',)], (138, 89, 44), gradient=gradient_2)
            else:
                width, height = self.width/.74, self.height/.78
                art = canvas.local(self.x-.13*width, self.y-.07*height, width, height)
                gradient_1 = {'stops': [(0.0, [247, 217, 155]), (1.0, [199, 157, 96])], 'axis': (0.0, 0.0, 0.0, 1.0)}
                gradient_2 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
                art.path([('M', 0.14, 0.85), ('L', 0.86, 0.85), ('C', 0.8655228, 0.85, 0.87, 0.8455228, 0.87, 0.84), ('L', 0.87, 0.08), ('C', 0.87, 0.07447715, 0.8655228, 0.07, 0.86, 0.07), ('L', 0.14, 0.07), ('C', 0.1344772, 0.07, 0.13, 0.07447715, 0.13, 0.08), ('L', 0.13, 0.84), ('C', 0.13, 0.8455228, 0.1344772, 0.85, 0.14, 0.85), ('Z',)], (199, 157, 96), gradient=gradient_1, stroke=(91, 75, 55), stroke_width=0.02)
                art.rectangle(0.13, 0.65, 0.74, 0.2, (161, 48, 36))
                art.path([('M', 0.48, 0.96), ('L', 0.52, 0.96), ('C', 0.5310457, 0.96, 0.54, 0.9510457, 0.54, 0.94), ('L', 0.54, 0.8), ('C', 0.54, 0.7889543, 0.5310457, 0.78, 0.52, 0.78), ('L', 0.48, 0.78), ('C', 0.4689543, 0.78, 0.46, 0.7889543, 0.46, 0.8), ('L', 0.46, 0.94), ('C', 0.46, 0.9510457, 0.4689543, 0.96, 0.48, 0.96), ('Z',)], (138, 89, 44), gradient=gradient_2)
    
            unit = canvas.world_units_per_pixel
            day = "11" if self.world.timeline == PAST else "12"
    
            # Snap the calendar's base screen origin once with floor() so sub-pixel drift doesn't jitter.
            base_sx, base_sy = canvas.screen_position(self.x, self.y)
            base_x, base_y = canvas.world_position(math.floor(base_sx), math.floor(base_sy))
    
            # Day number ("11" / "12")
            day_px = int(min(self.width / (7 * unit), (self.height * 0.55) / (5 * unit)))
            day_scale = day_px * unit if day_px >= 1 else min(self.width / 7, (self.height * 0.55) / 5)
            day_x = base_x + math.floor(((self.width - 7 * day_scale) / 2) / unit) * unit
            day_y = base_y + math.floor((max(0, (self.height * 0.58 - 5 * day_scale) / 2)) / unit) * unit
    
            # Month header ("NOV") — always drawn, falling back to proportional scale at tiny sizes.
            nov_px = int(min(self.width / (11 * unit), (self.height * 0.22) / (5 * unit)))
            nov_scale = nov_px * unit if nov_px >= 1 else min((self.width * 0.85) / 11, (self.height * 0.20) / 5)
            nov_x = base_x + math.floor(((self.width - 11 * nov_scale) / 2) / unit) * unit
            nov_y = base_y + math.floor((self.height * 0.875 - 2.5 * nov_scale) / unit) * unit
    
            labels = [
                (day, day_x+1, day_y+1, day_scale, (25, 27, 23)),
                ("NOV", nov_x, nov_y, nov_scale, (255, 249, 224)),
            ]
            from render import FONT
            for text, x, y, scale, color in labels:
                for index, character in enumerate(text):
                    for bit, value in enumerate(FONT[character]):
                        if value == "1":
                            canvas.rectangle(
                                x + (index * 4 + bit % 3) * scale,
                                y + (4 - bit // 3) * scale,
                                scale,
                                scale,
                                color,
                            )

class draw_edited_4247d2a67bc5(Decoration):
    _editor_art = True
    def draw(self, game, canvas):
        x, y = self.x, self.y
        width = getattr(self,"art_width",self.width)
        height = getattr(self,"art_height",self.height)
        art = canvas.local(x, y, width, height)
        art.rectangle(0.39, -3.215126, 0.23, 3.94821, (163, 166, 158))
        art.rectangle(0.39, -5.387183, 0.23, 4.344113, (135, 140, 130))
        art.rectangle(0.42, -2.308104, 0.04, 2.934481, (185, 186, 176))
        art.polygon([(0.017, 0.9996616), (0.983, 0.9996616), (0.984372, 0.9979656), (0.9856788, 0.9930041), (0.9879497, 0.9740455), (0.9894672, 0.9456716), (0.99, 0.912202), (0.99, 0.08758333), (0.9894672, 0.05411379), (0.9879497, 0.0257399), (0.9856788, 0.00678125), (0.984372, 0.0018198), (0.983, 0.0001237374), (0.017, 0.0001237374), (0.01558926, 0.001900588), (0.01427529, 0.006996686), (0.01205025, 0.0257399), (0.0105501, 0.05353993), (0.01, 0.08758333), (0.01, 0.912202), (0.0105501, 0.9462454), (0.01205025, 0.9740455), (0.01427529, 0.9927887), (0.01558926, 0.9978848), (0.017, 0.9996616)], (163, 166, 158))
        art.rectangle(0.017, 0.9533717, 0.966, 0.09257987, (52, 59, 52))
        art.polygon([(0.9874046, 1.043309), (0.9887766, 1.041613), (0.9799674, 0.9543181), (0.9785954, 0.9560142)], (52, 59, 52))
        art.polygon([(0.9940962, 1.02934), (0.995403, 1.024379), (0.9759545, 0.9616292), (0.9746478, 0.9665906)], (52, 59, 52))
        art.polygon([(0.9978759, 1.010902), (1.000147, 0.9919429), (0.9757525, 0.956148), (0.9734816, 0.9751067)], (52, 59, 52))
        art.polygon([(1.00095, 0.9825622), (1.002467, 0.9541883), (0.9764672, 0.9371548), (0.9749498, 0.9655287)], (52, 59, 52))
        art.polygon([(1.002672, 0.9482469), (1.003205, 0.9147774), (0.9767948, 0.9096267), (0.9762619, 0.9430962)], (52, 59, 52))
        art.rectangle(0.9767743, 0.08758333, 0.02645138, 0.8246187, (52, 59, 52))
        art.polygon([(1.003205, 0.08500798), (1.002672, 0.05153844), (0.9762619, 0.05668915), (0.9767948, 0.09015869)], (52, 59, 52))
        art.polygon([(1.002467, 0.04559708), (1.00095, 0.01722318), (0.9749498, 0.03425661), (0.9764672, 0.06263051)], (52, 59, 52))
        art.polygon([(1.000147, 0.007842491), (0.9978759, -0.01111616), (0.9734816, 0.02467866), (0.9757525, 0.04363731)], (52, 59, 52))
        art.polygon([(0.995403, -0.02459369), (0.9940962, -0.02955514), (0.9746478, 0.03319474), (0.9759545, 0.03815619)], (52, 59, 52))
        art.polygon([(0.9887766, -0.04182763), (0.9874046, -0.0435237), (0.9785954, 0.04377117), (0.9799674, 0.04546723)], (52, 59, 52))
        art.rectangle(0.017, -0.04616619, 0.966, 0.09257986, (52, 59, 52))
        art.polygon([(0.01252173, -0.0434318), (0.01111099, -0.04165495), (0.02006753, 0.04545613), (0.02147827, 0.04367928)], (52, 59, 52))
        art.polygon([(0.005770575, -0.02911196), (0.004456604, -0.02401586), (0.02409397, 0.03800923), (0.02540794, 0.03291313)], (52, 59, 52))
        art.polygon([(0.002061854, -0.01076425), (-0.0001631774, 0.00797896), (0.02426368, 0.04350084), (0.02648872, 0.02475763)], (52, 59, 52))
        art.polygon([(-0.0009456805, 0.01714906), (-0.002445839, 0.04494909), (0.02354603, 0.06213077), (0.02504619, 0.03433074)], (52, 59, 52))
        art.polygon([(-0.002654499, 0.05092617), (-0.003204594, 0.08496957), (0.02320459, 0.0901971), (0.02375469, 0.05615369)], (52, 59, 52))
        art.rectangle(-0.00322569, 0.08758333, 0.02645138, 0.8246187, (52, 59, 52))
        art.polygon([(-0.003204594, 0.9148158), (-0.002654499, 0.9488592), (0.02375469, 0.9436317), (0.02320459, 0.9095883)], (52, 59, 52))
        art.polygon([(-0.002445839, 0.9548363), (-0.0009456805, 0.9826363), (0.02504619, 0.9654546), (0.02354603, 0.9376546)], (52, 59, 52))
        art.polygon([(-0.0001631774, 0.9918064), (0.002061854, 1.01055), (0.02648872, 0.9750277), (0.02426368, 0.9562845)], (52, 59, 52))
        art.polygon([(0.004456604, 1.023801), (0.005770575, 1.028897), (0.02540794, 0.9668722), (0.02409397, 0.9617761)], (52, 59, 52))
        art.polygon([(0.01111099, 1.04144), (0.01252173, 1.043217), (0.02147827, 0.9561061), (0.02006753, 0.9543292)], (52, 59, 52))
        art.rectangle(0.05, 0.7233264, 0.9, 0.0529028, (189, 190, 173))



# potentially uneeded:
class ArtEntitiesFixedRampSilver(ArtworkEntity):
    _asset_entry = {'label': 'entities\\fixed ramp silver', 'source': 'entities/fixed ramp silver.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 133, 139]), (0.32, [58, 74, 85]), (0.7, [36, 49, 60]), (1.0, [16, 27, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        art.path([('M', 0.002929688, 0.1603125), ('L', 0.6446777, 0.7900391), ('L', 0.9902344, 0.7900391), ('L', 0.9902344, 0.7129297), ('L', 0.7335352, 0.6936523), ('L', 0.7236621, 0.1603125), ('L', 0.6446777, 0.1603125), ('L', 0.6446777, 0.6229687), ('L', 0.1115332, 0.1474609), ('Z',)], (36, 49, 60), gradient=gradient_1, stroke=(41, 49, 46), stroke_width=0.01274408)
        art.path([('M', 0.04242187, 0.1924414), ('L', 0.6742969, 0.7579102), ('L', 0.9507422, 0.7579102), ('M', 0.6841699, 0.6422461), ('L', 0.6841699, 0.1988672)], (167, 170, 160), fill=False, stroke_width=0.01115107)
        art.path([('M', 0.1115332, 0.1860156), ('L', 0.6446777, 0.674375), ('L', 0.6446777, 0.6229687), ('L', 0.1707715, 0.1731641), ('Z',)], (74, 79, 72))


class ArtEntitiesFlashlight(ArtworkEntity):
    _asset_entry = {'label': 'entities\\flashlight', 'source': 'entities/flashlight.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 133, 139]), (0.32, [58, 74, 85]), (0.7, [36, 49, 60]), (1.0, [16, 27, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        art.path([('M', 0.4107929, 0.5822932), ('L', 0.4916472, 0.6396711), ('C', 0.5044057, 0.6487251, 0.5222629, 0.6459626, 0.5315325, 0.6335008), ('L', 0.7455288, 0.34581), ('C', 0.7547983, 0.3333482, 0.75197, 0.3159063, 0.7392116, 0.3068523), ('L', 0.6583573, 0.2494743), ('C', 0.6455988, 0.2404203, 0.6277416, 0.2431829, 0.618472, 0.2556446), ('L', 0.4044757, 0.5433355), ('C', 0.3952062, 0.5557972, 0.3980345, 0.5732392, 0.4107929, 0.5822932), ('Z',)], (36, 49, 60), gradient=gradient_1, stroke=(22, 32, 42), stroke_width=0.01411035)
        art.path([('M', 0.2218799, 0.6464613), ('Q', 0.3085559, 0.8027761, 0.487544, 0.8349889), ('L', 0.5420457, 0.6668175), ('L', 0.3687865, 0.5438648), ('Z',)], (36, 49, 60), gradient=gradient_1, stroke=(24, 37, 48), stroke_width=0.01411035)
        art.ellipse(0.3547119, 0.7407251, 0, 0, (248, 232, 164), axis_x=(0.1155061, 0.08196849), axis_y=(0.03356805, -0.04512798))
        art.path([('M', 0.4459403, 0.5469046), ('L', 0.6179765, 0.3156237)], (111, 125, 133), fill=False, stroke_width=0.01411035)


class ArtEntitiesPistonAssetPart01(ArtworkEntity):
    _asset_entry = {'label': 'entities\\piston asset / 1', 'source': 'entities/piston asset.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.46582278481012657}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [154, 100, 50]), (0.45, [91, 60, 36]), (1.0, [32, 30, 27])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.39, 0.9243797), ('L', 0.62, 0.9243797), ('L', 0.62, 0.1918734), ('L', 0.39, 0.1918734), ('L', 0.39, 0.9243797), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(65, 69, 61), stroke_width=0.01293401)
        art.rectangle(0.42, 0.3601519, 0.04, 0.5444304, (185, 186, 176))
        art.path([('M', 0.32, 0.2908608), ('L', 0.7, 0.2908608), ('L', 0.7, 0.03349367), ('L', 0.32, 0.03349367), ('L', 0.32, 0.2908608), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(64, 66, 58), stroke_width=0.01392893)
        art.rectangle(0.35, 0.05329114, 0.06, 0.2078734, (176, 175, 161))
        art.path([('M', 0.34, 0.2314684), ('L', 0.68, 0.2314684)], (116, 118, 108), fill=False, stroke_width=0.006964467)
        art.path([('M', 0.16, 0.03349367), ('L', 0.85, 0.03349367), ('L', 0.85, 0.003797468), ('L', 0.16, 0.003797468), ('L', 0.16, 0.03349367), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(66, 68, 59), stroke_width=0.009949238)
        art.path([('M', 0.017, 0.9738734), ('L', 0.983, 0.9738734), ('C', 0.9848565, 0.9738734, 0.986637, 0.9731434, 0.9879497, 0.9718439), ('C', 0.9892625, 0.9705445, 0.99, 0.968782, 0.99, 0.9669443), ('L', 0.99, 0.9016127), ('C', 0.99, 0.8997749, 0.9892625, 0.8980125, 0.9879497, 0.896713), ('C', 0.986637, 0.8954136, 0.9848565, 0.8946835, 0.983, 0.8946835), ('L', 0.017, 0.8946835), ('C', 0.01313401, 0.8946835, 0.01, 0.8977858, 0.01, 0.9016127), ('L', 0.01, 0.9669443), ('C', 0.01, 0.9707711, 0.01313401, 0.9738734, 0.017, 0.9738734), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(52, 59, 52), stroke_width=0.01392893)
        art.path([('M', 0.05, 0.9540759), ('L', 0.95, 0.9540759)], (189, 190, 173), fill=False, stroke_width=0.007959391)
        art.path([('M', 0.08, 0.9936709), ('Q', 0.11, 0.8352911, 0.04, 0.7857975), ('M', 0.29, 0.9639747), ('Q', 0.24, 0.8946835, 0.22, 0.7165063), ('M', 0.81, 0.9837722), ('Q', 0.91, 0.8946835, 0.76, 0.7758987), ('M', 0.9, 0.9738734), ('L', 0.96, 0.9045823)], (72, 105, 52), fill=False, stroke_width=0.01989848)
        art.ellipse(0.11, 0.8946835, 0.03, 0.01781772, (87, 121, 67))
        art.ellipse(0.22, 0.8253924, 0.03, 0.01781772, (87, 121, 67))
        art.ellipse(0.28, 0.914481, 0.03, 0.01781772, (87, 121, 67))
        art.ellipse(0.81, 0.914481, 0.03, 0.01781772, (87, 121, 67))
        art.ellipse(0.78, 0.8253924, 0.03, 0.01781772, (87, 121, 67))


class ArtEntitiesPistonAssetPart02(ArtworkEntity):
    _asset_entry = {'label': 'entities\\piston asset / 2', 'source': 'entities/piston asset.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.5111111111111111}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0.39, 0.1919346, 0.23, 0.7322614, (163, 166, 158))
        art.path([('M', 0.39, 0.9241961), ('L', 0.62, 0.9241961), ('L', 0.62, 0.1919346), ('L', 0.39, 0.1919346), ('L', 0.39, 0.9241961)], (65, 69, 61), fill=False)
        art.rectangle(0.42, 0.3601569, 0.04, 0.5442484, (185, 186, 176))
        art.rectangle(0.32, 0.03360784, 0.38, 0.257281, (163, 166, 158))
        art.path([('M', 0.32, 0.2908889), ('L', 0.7, 0.2908889), ('L', 0.7, 0.03360784), ('L', 0.32, 0.03360784), ('L', 0.32, 0.2908889)], (64, 66, 58), fill=False)
        art.rectangle(0.35, 0.05339869, 0.06, 0.2078039, (176, 175, 161))
        art.path([('M', 0.34, 0.2315163), ('L', 0.68, 0.2315163)], (116, 118, 108), fill=False, stroke_width=0.006963302)
        art.rectangle(0.16, 0.00392157, 0.69, 0.02968627, (163, 166, 158))
        art.path([('M', 0.16, 0.03360784), ('L', 0.85, 0.03360784), ('L', 0.85, 0.003921569), ('L', 0.16, 0.003921569), ('L', 0.16, 0.03360784)], (66, 68, 59), fill=False)
        art.path([('M', 0.017, 0.9736732), ('L', 0.983, 0.9736732), ('C', 0.9848565, 0.9736732, 0.986637, 0.9729434, 0.9879497, 0.9716444), ('C', 0.9892625, 0.9703454, 0.99, 0.9685835, 0.99, 0.9667464), ('L', 0.99, 0.9014366), ('C', 0.99, 0.8995995, 0.9892625, 0.8978376, 0.9879497, 0.8965386), ('C', 0.986637, 0.8952396, 0.9848565, 0.8945098, 0.983, 0.8945098), ('L', 0.017, 0.8945098), ('C', 0.01313401, 0.8945098, 0.01, 0.897611, 0.01, 0.9014366), ('L', 0.01, 0.9667464), ('C', 0.01, 0.970572, 0.01313401, 0.9736732, 0.017, 0.9736732), ('Z',)], (163, 166, 158), stroke=(52, 59, 52), stroke_width=0.0139266)
        art.path([('M', 0.05, 0.9538824), ('L', 0.95, 0.9538824)], (189, 190, 173), fill=False, stroke_width=0.00795806)


class ArtEntitiesPistonNoTopAsset(ArtworkEntity):
    _asset_entry = {'label': 'entities\\piston no top asset', 'source': 'entities/piston no top asset.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.6609947643979057}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0.4423564, 0.3423298, 0.09154455, 0.6576702, (163, 166, 158))
        art.path([('M', 0.4423564, 1), ('L', 0.533901, 1), ('L', 0.533901, 0.3423298), ('L', 0.4423564, 0.3423298), ('L', 0.4423564, 1)], (65, 69, 61), fill=False)
        art.rectangle(0.454297, 0.4312042, 0.01592079, 0.4888089, (185, 186, 176))
        art.rectangle(0.414495, 0.1379189, 0.1512475, 0.2310733, (163, 166, 158))
        art.path([('M', 0.414495, 0.3689921), ('L', 0.5657426, 0.3689921), ('L', 0.5657426, 0.1379188), ('L', 0.414495, 0.1379188), ('L', 0.414495, 0.3689921)], (64, 66, 58), fill=False)
        art.rectangle(0.4264356, 0.1556937, 0.02388119, 0.1866361, (176, 175, 161))
        art.path([('M', 0.4224554, 0.3156675), ('L', 0.5577822, 0.3156675)], (116, 118, 108), fill=False, stroke_width=0.004163308)
        art.rectangle(0.3508119, 0.1112565, 0.2746337, 0.02666231, (163, 166, 158))
        art.path([('M', 0.3508119, 0.1379188), ('L', 0.6254455, 0.1379188), ('L', 0.6254455, 0.1112565), ('L', 0.3508119, 0.1112565), ('L', 0.3508119, 0.1379188)], (66, 68, 59), fill=False)


class ArtEntitiesRampFixed(ArtworkEntity):
    _asset_entry = {'label': 'entities\\ramp_fixed', 'source': 'entities/ramp_fixed.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [154, 100, 50]), (0.45, [91, 60, 36]), (1.0, [32, 30, 27])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.00390625, 0.1899219), ('L', 0.6405762, 0.7871094), ('L', 0.9833984, 0.7871094), ('L', 0.9833984, 0.7139844), ('L', 0.7287305, 0.6957031), ('L', 0.7189355, 0.1899219), ('L', 0.6405762, 0.1899219), ('L', 0.6405762, 0.6286719), ('L', 0.1116504, 0.1777344), ('Z',)], (91, 60, 36), gradient=gradient_1, stroke=(41, 49, 46), stroke_width=0.01236126)
        art.path([('M', 0.04308594, 0.2203906), ('L', 0.6699609, 0.7566406), ('L', 0.9442187, 0.7566406), ('M', 0.6797559, 0.6469531), ('L', 0.6797559, 0.2264844)], (174, 117, 74), fill=False, stroke_width=0.0108161)
        art.path([('M', 0.1116504, 0.2142969), ('L', 0.6405762, 0.6774219), ('L', 0.6405762, 0.6286719), ('L', 0.1704199, 0.2021094), ('Z',)], (74, 79, 72))


class ArtEntitiesSettingsAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 1', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.5220588235294118}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.4280282, 0.5438971), ('L', 0.4939437, 0.5584191), ('L', 0.5928169, 0.5497059), ('L', 0.6807042, 0.5642279), ('L', 0.7740845, 0.5497059), ('L', 0.8784507, 0.5613235), ('L', 0.966338, 0.5438971), ('L', 0.9553521, 0.3057353), ('L', 0.444507, 0.2999265), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(43, 42, 32), stroke_width=0.007988444)
        art.path([('M', 0.45, 0.5003309), ('L', 0.4829577, 0.5090441), ('L', 0.5104225, 0.4945221), ('L', 0.4829577, 0.48), ('L', 0.45, 0.4858088), ('Z',)], (63, 50, 40))
        art.path([('M', 0.6202817, 0.4509559), ('L', 0.6532394, 0.4596691), ('L', 0.6807042, 0.4451471), ('L', 0.6532394, 0.430625), ('L', 0.6202817, 0.4364338), ('Z',)], (113, 82, 58))
        art.path([('M', 0.7905634, 0.4015809), ('L', 0.8235211, 0.4102941), ('L', 0.8509859, 0.3957721), ('L', 0.8235211, 0.38125), ('L', 0.7905634, 0.3870588), ('Z',)], (63, 50, 40))
        art.path([('M', 0.4774648, 0.3522059), ('L', 0.5104225, 0.3609191), ('L', 0.5378873, 0.3463971), ('L', 0.5104225, 0.331875), ('L', 0.4774648, 0.3376838), ('Z',)], (113, 82, 58))
        art.path([('M', 0.6477465, 0.4683824), ('L', 0.6807042, 0.4770956), ('L', 0.708169, 0.4625735), ('L', 0.6807042, 0.4480515), ('L', 0.6477465, 0.4538603), ('Z',)], (63, 50, 40))
        art.path([('M', 0.8180282, 0.4190074), ('L', 0.8509859, 0.4277206), ('L', 0.8784507, 0.4131985), ('L', 0.8509859, 0.3986765), ('L', 0.8180282, 0.4044853), ('Z',)], (113, 82, 58))
        art.path([('M', 0.5049296, 0.3696324), ('L', 0.5378873, 0.3783456), ('L', 0.5653521, 0.3638235), ('L', 0.5378873, 0.3493015), ('L', 0.5049296, 0.3551103), ('Z',)], (63, 50, 40))
        art.path([('M', 0.6752113, 0.4858088), ('L', 0.708169, 0.4945221), ('L', 0.7356338, 0.48), ('L', 0.708169, 0.4654779), ('L', 0.6752113, 0.4712868), ('Z',)], (113, 82, 58))
        art.path([('M', 0.845493, 0.4364338), ('L', 0.8784507, 0.4451471), ('L', 0.9059155, 0.430625), ('L', 0.8784507, 0.4161029), ('L', 0.845493, 0.4219118), ('Z',)], (63, 50, 40))
        art.path([('M', 0.5323944, 0.3870588), ('L', 0.5653521, 0.3957721), ('L', 0.5928169, 0.38125), ('L', 0.5653521, 0.3667279), ('L', 0.5323944, 0.3725368), ('Z',)], (113, 82, 58))
        art.path([('M', 0.7026761, 0.3376838), ('L', 0.7356338, 0.3463971), ('L', 0.7630986, 0.331875), ('L', 0.7356338, 0.3173529), ('L', 0.7026761, 0.3231618), ('Z',)], (63, 50, 40))
        art.path([('M', 0.8729577, 0.4538603), ('L', 0.9059155, 0.4625735), ('L', 0.9333803, 0.4480515), ('L', 0.9059155, 0.4335294), ('L', 0.8729577, 0.4393382), ('Z',)], (113, 82, 58))
        art.path([('M', 0.5598592, 0.4044853), ('L', 0.5928169, 0.4131985), ('L', 0.6202817, 0.3986765), ('L', 0.5928169, 0.3841544), ('L', 0.5598592, 0.3899632), ('Z',)], (63, 50, 40))
        art.path([('M', 0.7301408, 0.3551103), ('L', 0.7630986, 0.3638235), ('L', 0.7905634, 0.3493015), ('L', 0.7630986, 0.3347794), ('L', 0.7301408, 0.3405882), ('Z',)], (113, 82, 58))
        art.path([('M', 0.9004225, 0.4712868), ('L', 0.9333803, 0.48), ('L', 0.9608451, 0.4654779), ('L', 0.9333803, 0.4509559), ('L', 0.9004225, 0.4567647), ('Z',)], (63, 50, 40))
        art.path([('M', 0.4225352, 0.5380882), ('L', 0.4335211, 0.5700368), ('L', 0.4884507, 0.5671324), ('L', 0.5323944, 0.57875), ('L', 0.6147887, 0.5671324), ('L', 0.6861972, 0.57875), ('L', 0.7521127, 0.5700368), ('L', 0.8290141, 0.57875), ('L', 0.9059155, 0.5671324), ('L', 0.966338, 0.5729412), ('L', 0.971831, 0.5322794), ('L', 0.9223944, 0.5409926), ('L', 0.9004225, 0.5090441), ('L', 0.8564789, 0.5322794), ('L', 0.8070423, 0.5206618), ('L', 0.7576056, 0.5409926), ('L', 0.713662, 0.5148529), ('L', 0.6477465, 0.5351838), ('L', 0.6038028, 0.5090441), ('L', 0.5488732, 0.5351838), ('L', 0.4939437, 0.5177574), ('L', 0.4719718, 0.5409926), ('Z',)], (82, 125, 50), gradient=gradient_2, stroke=(52, 81, 42), stroke_width=0.003994222)


class ArtEntitiesSettingsAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 2', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0521739130434782}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.02044077, 0.6576812), ('L', 0.8693664, 0.6576812), ('C', 0.8791341, 0.6576812, 0.8870523, 0.6567208, 0.8870523, 0.6555362), ('L', 0.8870523, 0.6169275), ('C', 0.8870523, 0.6157429, 0.8791341, 0.6147826, 0.8693664, 0.6147826), ('L', 0.02044077, 0.6147826), ('C', 0.01067309, 0.6147826, 0.002754821, 0.6157429, 0.002754821, 0.6169275), ('L', 0.002754821, 0.6555362), ('C', 0.002754821, 0.6567208, 0.01067309, 0.6576812, 0.02044077, 0.6576812), ('Z',)], (113, 95, 67), stroke=(57, 46, 34), stroke_width=0.003079573)


class ArtEntitiesSettingsAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 3', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.0073529411764706}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.1442054, 0.9408824), ('L', 0.8606846, 0.9408824), ('C', 0.9266347, 0.9408824, 0.9800978, 0.891107, 0.9800978, 0.8297059), ('L', 0.9800978, 0.2182353), ('C', 0.9800978, 0.1568342, 0.9266347, 0.1070588, 0.8606846, 0.1070588), ('L', 0.1442054, 0.1070588), ('C', 0.07825529, 0.1070588, 0.02479218, 0.1568342, 0.02479218, 0.2182353), ('L', 0.02479218, 0.8297059), ('C', 0.02479218, 0.891107, 0.07825529, 0.9408824, 0.1442054, 0.9408824), ('Z',)], (125, 155, 75), fill=False, stroke_width=0.03840709)
        art.path([('M', 0.09254799, 0.6322013), ('L', 0.09254799, 0.6639981), ('L', 0.1109359, 0.6639981), ('L', 0.1109359, 0.6322013), ('L', 0.1201298, 0.6322013), ('L', 0.1201298, 0.4732169), ('L', 0.1293238, 0.4732169), ('L', 0.1293238, 0.5050138), ('L', 0.1477117, 0.5050138), ('L', 0.1477117, 0.4732169), ('L', 0.1569056, 0.4732169), ('L', 0.1569056, 0.6322013), ('L', 0.1660996, 0.6322013), ('L', 0.1660996, 0.6639981), ('L', 0.1844875, 0.6639981), ('L', 0.1844875, 0.6322013), ('L', 0.1936814, 0.6322013), ('L', 0.1936814, 0.44142), ('L', 0.1844875, 0.44142), ('L', 0.1844875, 0.3460294), ('L', 0.1752935, 0.3460294), ('L', 0.1752935, 0.3142325), ('L', 0.1660996, 0.3142325), ('L', 0.1660996, 0.2824357), ('L', 0.1477117, 0.2824357), ('L', 0.1477117, 0.3142325), ('L', 0.1293238, 0.3142325), ('L', 0.1293238, 0.2824357), ('L', 0.1109359, 0.2824357), ('L', 0.1109359, 0.3142325), ('L', 0.1017419, 0.3142325), ('L', 0.1017419, 0.3778263), ('L', 0.09254799, 0.3778263), ('L', 0.09254799, 0.4732169), ('L', 0.08335404, 0.4732169), ('L', 0.08335404, 0.6322013), ('Z',)], (232, 224, 162))
        art.path([('M', 0.2120693, 0.6322013), ('L', 0.2120693, 0.6639981), ('L', 0.2304572, 0.6639981), ('L', 0.2304572, 0.6322013), ('L', 0.2396511, 0.6322013), ('L', 0.2396511, 0.44142), ('L', 0.2488451, 0.44142), ('L', 0.2488451, 0.3142325), ('L', 0.2396511, 0.3142325), ('L', 0.2396511, 0.2824357), ('L', 0.2120693, 0.2824357), ('L', 0.2120693, 0.3142325), ('L', 0.2028754, 0.3142325), ('L', 0.2028754, 0.6322013), ('Z',)], (232, 224, 162))
        art.path([('M', 0.2764269, 0.6322013), ('L', 0.2764269, 0.6639981), ('L', 0.3040088, 0.6639981), ('L', 0.3040088, 0.6322013), ('L', 0.3132027, 0.6322013), ('L', 0.3132027, 0.5686075), ('L', 0.3223967, 0.5686075), ('L', 0.3223967, 0.4732169), ('L', 0.3315906, 0.4732169), ('L', 0.3315906, 0.6322013), ('L', 0.3407846, 0.6322013), ('L', 0.3407846, 0.6639981), ('L', 0.3591725, 0.6639981), ('L', 0.3591725, 0.6322013), ('L', 0.3683664, 0.6322013), ('L', 0.3683664, 0.44142), ('L', 0.3591725, 0.44142), ('L', 0.3591725, 0.3142325), ('L', 0.3499785, 0.3142325), ('L', 0.3499785, 0.2824357), ('L', 0.3223967, 0.2824357), ('L', 0.3223967, 0.3142325), ('L', 0.3132027, 0.3142325), ('L', 0.3132027, 0.3778263), ('L', 0.3040088, 0.3778263), ('L', 0.3040088, 0.4732169), ('L', 0.2948148, 0.4732169), ('L', 0.2948148, 0.3142325), ('L', 0.2856209, 0.3142325), ('L', 0.2856209, 0.2824357), ('L', 0.267233, 0.2824357), ('L', 0.267233, 0.3142325), ('L', 0.258039, 0.3142325), ('L', 0.258039, 0.5050138), ('L', 0.267233, 0.5050138), ('L', 0.267233, 0.6322013), ('Z',)], (232, 224, 162))
        art.path([('M', 0.3867543, 0.6322013), ('L', 0.3867543, 0.6639981), ('L', 0.441918, 0.6639981), ('L', 0.441918, 0.6322013), ('L', 0.4603059, 0.6322013), ('L', 0.4603059, 0.6004044), ('L', 0.4694998, 0.6004044), ('L', 0.4694998, 0.5368106), ('L', 0.4786938, 0.5368106), ('L', 0.4786938, 0.3460294), ('L', 0.4694998, 0.3460294), ('L', 0.4694998, 0.3142325), ('L', 0.4603059, 0.3142325), ('L', 0.4603059, 0.2824357), ('L', 0.3867543, 0.2824357), ('L', 0.3867543, 0.4096232), ('L', 0.3775604, 0.4096232), ('L', 0.3775604, 0.6322013), ('Z',), ('M', 0.432724, 0.5368106), ('L', 0.4143361, 0.5368106), ('L', 0.4143361, 0.44142), ('L', 0.4235301, 0.44142), ('L', 0.4235301, 0.4096232), ('L', 0.432724, 0.4096232), ('L', 0.432724, 0.44142), ('L', 0.441918, 0.44142), ('L', 0.441918, 0.5050138), ('L', 0.432724, 0.5050138), ('Z',)], (232, 224, 162))
        art.path([('M', 0.5246635, 0.6322013), ('L', 0.5246635, 0.6639981), ('L', 0.5522454, 0.6639981), ('L', 0.5522454, 0.6322013), ('L', 0.5706332, 0.6322013), ('L', 0.5706332, 0.6004044), ('L', 0.5798272, 0.6004044), ('L', 0.5798272, 0.5368106), ('L', 0.5890211, 0.5368106), ('L', 0.5890211, 0.3778263), ('L', 0.5798272, 0.3778263), ('L', 0.5798272, 0.3142325), ('L', 0.5614393, 0.3142325), ('L', 0.5614393, 0.2824357), ('L', 0.5154696, 0.2824357), ('L', 0.5154696, 0.3142325), ('L', 0.4970817, 0.3142325), ('L', 0.4970817, 0.3778263), ('L', 0.4878877, 0.3778263), ('L', 0.4878877, 0.5368106), ('L', 0.4970817, 0.5368106), ('L', 0.4970817, 0.6004044), ('L', 0.5062756, 0.6004044), ('L', 0.5062756, 0.6322013), ('Z',), ('M', 0.5430514, 0.5686075), ('L', 0.5246635, 0.5686075), ('L', 0.5246635, 0.5368106), ('L', 0.5154696, 0.5368106), ('L', 0.5154696, 0.4732169), ('L', 0.5246635, 0.4732169), ('L', 0.5246635, 0.44142), ('L', 0.5430514, 0.44142), ('L', 0.5430514, 0.4732169), ('L', 0.5522454, 0.4732169), ('L', 0.5522454, 0.5368106), ('L', 0.5430514, 0.5368106), ('Z',)], (232, 224, 162))
        art.path([('M', 0.607409, 0.6322013), ('L', 0.607409, 0.6639981), ('L', 0.6257969, 0.6639981), ('L', 0.6257969, 0.6322013), ('L', 0.6349909, 0.6322013), ('L', 0.6349909, 0.4732169), ('L', 0.6441848, 0.4732169), ('L', 0.6441848, 0.5050138), ('L', 0.6625727, 0.5050138), ('L', 0.6625727, 0.4732169), ('L', 0.6717667, 0.4732169), ('L', 0.6717667, 0.6322013), ('L', 0.6809606, 0.6322013), ('L', 0.6809606, 0.6639981), ('L', 0.6993485, 0.6639981), ('L', 0.6993485, 0.6322013), ('L', 0.7085425, 0.6322013), ('L', 0.7085425, 0.44142), ('L', 0.6993485, 0.44142), ('L', 0.6993485, 0.3460294), ('L', 0.6901546, 0.3460294), ('L', 0.6901546, 0.3142325), ('L', 0.6809606, 0.3142325), ('L', 0.6809606, 0.2824357), ('L', 0.6625727, 0.2824357), ('L', 0.6625727, 0.3142325), ('L', 0.6441848, 0.3142325), ('L', 0.6441848, 0.2824357), ('L', 0.6257969, 0.2824357), ('L', 0.6257969, 0.3142325), ('L', 0.616603, 0.3142325), ('L', 0.616603, 0.3778263), ('L', 0.607409, 0.3778263), ('L', 0.607409, 0.4732169), ('L', 0.5982151, 0.4732169), ('L', 0.5982151, 0.6322013), ('Z',)], (232, 224, 162))
        art.path([('M', 0.7453182, 0.6322013), ('L', 0.7453182, 0.6639981), ('L', 0.8004819, 0.6639981), ('L', 0.8004819, 0.6322013), ('L', 0.8096759, 0.6322013), ('L', 0.8096759, 0.5686075), ('L', 0.8004819, 0.5686075), ('L', 0.8004819, 0.5368106), ('L', 0.7637061, 0.5368106), ('L', 0.7637061, 0.5050138), ('L', 0.791288, 0.5050138), ('L', 0.791288, 0.44142), ('L', 0.782094, 0.44142), ('L', 0.782094, 0.4096232), ('L', 0.7545122, 0.4096232), ('L', 0.7545122, 0.3778263), ('L', 0.8004819, 0.3778263), ('L', 0.8004819, 0.3142325), ('L', 0.791288, 0.3142325), ('L', 0.791288, 0.2824357), ('L', 0.7269303, 0.2824357), ('L', 0.7269303, 0.3142325), ('L', 0.7177364, 0.3142325), ('L', 0.7177364, 0.4732169), ('L', 0.7269303, 0.4732169), ('L', 0.7269303, 0.5686075), ('L', 0.7361243, 0.5686075), ('L', 0.7361243, 0.6322013), ('Z',)], (232, 224, 162))
        art.path([('M', 0.8280638, 0.6322013), ('L', 0.8280638, 0.6639981), ('L', 0.8832275, 0.6639981), ('L', 0.8832275, 0.6322013), ('L', 0.9016153, 0.6322013), ('L', 0.9016153, 0.6004044), ('L', 0.9108093, 0.6004044), ('L', 0.9108093, 0.5368106), ('L', 0.9200032, 0.5368106), ('L', 0.9200032, 0.3460294), ('L', 0.9108093, 0.3460294), ('L', 0.9108093, 0.3142325), ('L', 0.9016153, 0.3142325), ('L', 0.9016153, 0.2824357), ('L', 0.8280638, 0.2824357), ('L', 0.8280638, 0.4096232), ('L', 0.8188698, 0.4096232), ('L', 0.8188698, 0.6322013), ('Z',), ('M', 0.8740335, 0.5368106), ('L', 0.8556456, 0.5368106), ('L', 0.8556456, 0.44142), ('L', 0.8648396, 0.44142), ('L', 0.8648396, 0.4096232), ('L', 0.8740335, 0.4096232), ('L', 0.8740335, 0.44142), ('L', 0.8832275, 0.44142), ('L', 0.8832275, 0.5050138), ('L', 0.8740335, 0.5050138), ('Z',)], (232, 224, 162))


class ArtEntitiesSettingsAssetsPart04(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 4', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.082706766917293}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.1438537, 0.9172932), ('L', 0.8585854, 0.9172932), ('C', 0.9243746, 0.9172932, 0.9777073, 0.866799, 0.9777073, 0.8045113), ('L', 0.9777073, 0.1842105), ('C', 0.9777073, 0.1219228, 0.9243746, 0.07142857, 0.8585854, 0.07142857), ('L', 0.1438537, 0.07142857), ('C', 0.07806442, 0.07142857, 0.02473171, 0.1219228, 0.02473171, 0.1842105), ('L', 0.02473171, 0.8045113), ('C', 0.02473171, 0.866799, 0.07806442, 0.9172932, 0.1438537, 0.9172932), ('Z',)], (125, 155, 75), fill=False, stroke_width=0.0386362)
        art.path([('M', 0.09838661, 0.5998546), ('L', 0.09838661, 0.6278106), ('L', 0.1457014, 0.6278106), ('L', 0.1457014, 0.5998546), ('L', 0.1535872, 0.5998546), ('L', 0.1535872, 0.5439425), ('L', 0.1457014, 0.5439425), ('L', 0.1457014, 0.5159864), ('L', 0.122044, 0.5159864), ('L', 0.122044, 0.4880304), ('L', 0.1457014, 0.4880304), ('L', 0.1457014, 0.4321183), ('L', 0.1378156, 0.4321183), ('L', 0.1378156, 0.4041622), ('L', 0.1141582, 0.4041622), ('L', 0.1141582, 0.3202941), ('L', 0.1062724, 0.3202941), ('L', 0.1062724, 0.292338), ('L', 0.09050081, 0.292338), ('L', 0.09050081, 0.3202941), ('L', 0.08261502, 0.3202941), ('L', 0.08261502, 0.5159864), ('L', 0.09050081, 0.5159864), ('L', 0.09050081, 0.5998546), ('Z',)], (232, 224, 162))
        art.path([('M', 0.1693588, 0.5718985), ('L', 0.1693588, 0.6278106), ('L', 0.1930162, 0.6278106), ('L', 0.1930162, 0.5998546), ('L', 0.200902, 0.5998546), ('L', 0.200902, 0.5159864), ('L', 0.1930162, 0.5159864), ('L', 0.1930162, 0.4321183), ('L', 0.200902, 0.4321183), ('L', 0.200902, 0.4041622), ('L', 0.2087878, 0.4041622), ('L', 0.2087878, 0.4321183), ('L', 0.2166736, 0.4321183), ('L', 0.2166736, 0.4880304), ('L', 0.2087878, 0.4880304), ('L', 0.2087878, 0.5718985), ('L', 0.2166736, 0.5718985), ('L', 0.2166736, 0.5998546), ('L', 0.2324452, 0.5998546), ('L', 0.2324452, 0.5718985), ('L', 0.240331, 0.5718985), ('L', 0.240331, 0.5159864), ('L', 0.2482168, 0.5159864), ('L', 0.2482168, 0.3762062), ('L', 0.240331, 0.3762062), ('L', 0.240331, 0.3202941), ('L', 0.2324452, 0.3202941), ('L', 0.2324452, 0.292338), ('L', 0.1772446, 0.292338), ('L', 0.1772446, 0.3202941), ('L', 0.1693588, 0.3202941), ('L', 0.1693588, 0.3762062), ('L', 0.161473, 0.3762062), ('L', 0.161473, 0.5718985), ('Z',)], (232, 224, 162))
        art.path([('M', 0.2797599, 0.5998546), ('L', 0.2797599, 0.6278106), ('L', 0.2955315, 0.6278106), ('L', 0.2955315, 0.5998546), ('L', 0.3034173, 0.5998546), ('L', 0.3034173, 0.5159864), ('L', 0.2955315, 0.5159864), ('L', 0.2955315, 0.4600743), ('L', 0.2876457, 0.4600743), ('L', 0.2876457, 0.4041622), ('L', 0.3034173, 0.4041622), ('L', 0.3034173, 0.3762062), ('L', 0.3113031, 0.3762062), ('L', 0.3113031, 0.3202941), ('L', 0.3034173, 0.3202941), ('L', 0.3034173, 0.292338), ('L', 0.2639883, 0.292338), ('L', 0.2639883, 0.3202941), ('L', 0.2561025, 0.3202941), ('L', 0.2561025, 0.4600743), ('L', 0.2639883, 0.4600743), ('L', 0.2639883, 0.5439425), ('L', 0.2718741, 0.5439425), ('L', 0.2718741, 0.5998546), ('Z',)], (232, 224, 162))
        art.path([('M', 0.3428463, 0.5998546), ('L', 0.3428463, 0.6278106), ('L', 0.3586179, 0.6278106), ('L', 0.3586179, 0.5998546), ('L', 0.3665037, 0.5998546), ('L', 0.3665037, 0.5159864), ('L', 0.3586179, 0.5159864), ('L', 0.3586179, 0.4600743), ('L', 0.3507321, 0.4600743), ('L', 0.3507321, 0.4041622), ('L', 0.3665037, 0.4041622), ('L', 0.3665037, 0.3762062), ('L', 0.3743895, 0.3762062), ('L', 0.3743895, 0.3202941), ('L', 0.3665037, 0.3202941), ('L', 0.3665037, 0.292338), ('L', 0.3270747, 0.292338), ('L', 0.3270747, 0.3202941), ('L', 0.3191889, 0.3202941), ('L', 0.3191889, 0.4600743), ('L', 0.3270747, 0.4600743), ('L', 0.3270747, 0.5439425), ('L', 0.3349605, 0.5439425), ('L', 0.3349605, 0.5998546), ('Z',)], (232, 224, 162))
        art.path([('M', 0.4059327, 0.5998546), ('L', 0.4059327, 0.6278106), ('L', 0.4453617, 0.6278106), ('L', 0.4453617, 0.5998546), ('L', 0.4532475, 0.5998546), ('L', 0.4532475, 0.5439425), ('L', 0.4453617, 0.5439425), ('L', 0.4453617, 0.5159864), ('L', 0.4295901, 0.5159864), ('L', 0.4295901, 0.5439425), ('L', 0.4217043, 0.5439425), ('L', 0.4217043, 0.5159864), ('L', 0.4295901, 0.5159864), ('L', 0.4295901, 0.4880304), ('L', 0.4453617, 0.4880304), ('L', 0.4453617, 0.4600743), ('L', 0.4532475, 0.4600743), ('L', 0.4532475, 0.4321183), ('L', 0.4611333, 0.4321183), ('L', 0.4611333, 0.3482501), ('L', 0.4532475, 0.3482501), ('L', 0.4532475, 0.3202941), ('L', 0.4374759, 0.3202941), ('L', 0.4374759, 0.292338), ('L', 0.3901611, 0.292338), ('L', 0.3901611, 0.3202941), ('L', 0.3822753, 0.3202941), ('L', 0.3822753, 0.4041622), ('L', 0.3901611, 0.4041622), ('L', 0.3901611, 0.4321183), ('L', 0.4059327, 0.4321183), ('L', 0.4059327, 0.4041622), ('L', 0.4217043, 0.4041622), ('L', 0.4217043, 0.4321183), ('L', 0.4059327, 0.4321183), ('L', 0.4059327, 0.4600743), ('L', 0.3980469, 0.4600743), ('L', 0.3980469, 0.4880304), ('L', 0.3901611, 0.4880304), ('L', 0.3901611, 0.5718985), ('L', 0.3980469, 0.5718985), ('L', 0.3980469, 0.5998546), ('Z',)], (232, 224, 162))
        art.path([('M', 0.5005623, 0.5998546), ('L', 0.5005623, 0.6278106), ('L', 0.5321054, 0.6278106), ('L', 0.5321054, 0.5998546), ('L', 0.5399912, 0.5998546), ('L', 0.5399912, 0.5439425), ('L', 0.5321054, 0.5439425), ('L', 0.5321054, 0.5159864), ('L', 0.5084481, 0.5159864), ('L', 0.5084481, 0.4880304), ('L', 0.5005623, 0.4880304), ('L', 0.5005623, 0.4321183), ('L', 0.5084481, 0.4321183), ('L', 0.5084481, 0.4041622), ('L', 0.5242196, 0.4041622), ('L', 0.5242196, 0.4321183), ('L', 0.5399912, 0.4321183), ('L', 0.5399912, 0.4041622), ('L', 0.547877, 0.4041622), ('L', 0.547877, 0.3202941), ('L', 0.5321054, 0.3202941), ('L', 0.5321054, 0.292338), ('L', 0.5005623, 0.292338), ('L', 0.5005623, 0.3202941), ('L', 0.4847907, 0.3202941), ('L', 0.4847907, 0.3482501), ('L', 0.4769049, 0.3482501), ('L', 0.4769049, 0.4041622), ('L', 0.4690191, 0.4041622), ('L', 0.4690191, 0.5159864), ('L', 0.4769049, 0.5159864), ('L', 0.4769049, 0.5718985), ('L', 0.4847907, 0.5718985), ('L', 0.4847907, 0.5998546), ('Z',)], (232, 224, 162))
        art.path([('M', 0.5794202, 0.5998546), ('L', 0.5794202, 0.6278106), ('L', 0.626735, 0.6278106), ('L', 0.626735, 0.5998546), ('L', 0.6346208, 0.5998546), ('L', 0.6346208, 0.5718985), ('L', 0.6425066, 0.5718985), ('L', 0.6425066, 0.4600743), ('L', 0.6346208, 0.4600743), ('L', 0.6346208, 0.4321183), ('L', 0.626735, 0.4321183), ('L', 0.626735, 0.4041622), ('L', 0.6346208, 0.4041622), ('L', 0.6346208, 0.3762062), ('L', 0.6425066, 0.3762062), ('L', 0.6425066, 0.3202941), ('L', 0.6346208, 0.3202941), ('L', 0.6346208, 0.292338), ('L', 0.6109634, 0.292338), ('L', 0.6109634, 0.3202941), ('L', 0.6030776, 0.3202941), ('L', 0.6030776, 0.3482501), ('L', 0.5951918, 0.3482501), ('L', 0.5951918, 0.3762062), ('L', 0.587306, 0.3762062), ('L', 0.587306, 0.3202941), ('L', 0.5794202, 0.3202941), ('L', 0.5794202, 0.292338), ('L', 0.5636486, 0.292338), ('L', 0.5636486, 0.3202941), ('L', 0.5557628, 0.3202941), ('L', 0.5557628, 0.4600743), ('L', 0.5636486, 0.4600743), ('L', 0.5636486, 0.5439425), ('L', 0.5715344, 0.5439425), ('L', 0.5715344, 0.5998546), ('Z',), ('M', 0.6109634, 0.5439425), ('L', 0.5951918, 0.5439425), ('L', 0.5951918, 0.5159864), ('L', 0.587306, 0.5159864), ('L', 0.587306, 0.4600743), ('L', 0.6030776, 0.4600743), ('L', 0.6030776, 0.4880304), ('L', 0.6109634, 0.4880304), ('Z',)], (232, 224, 162))
        art.path([('M', 0.6740498, 0.5998546), ('L', 0.6740498, 0.6278106), ('L', 0.7213646, 0.6278106), ('L', 0.7213646, 0.5998546), ('L', 0.7292504, 0.5998546), ('L', 0.7292504, 0.5439425), ('L', 0.7213646, 0.5439425), ('L', 0.7213646, 0.5159864), ('L', 0.6898214, 0.5159864), ('L', 0.6898214, 0.4880304), ('L', 0.7134788, 0.4880304), ('L', 0.7134788, 0.4321183), ('L', 0.705593, 0.4321183), ('L', 0.705593, 0.4041622), ('L', 0.6819356, 0.4041622), ('L', 0.6819356, 0.3762062), ('L', 0.7213646, 0.3762062), ('L', 0.7213646, 0.3202941), ('L', 0.7134788, 0.3202941), ('L', 0.7134788, 0.292338), ('L', 0.6582782, 0.292338), ('L', 0.6582782, 0.3202941), ('L', 0.6503924, 0.3202941), ('L', 0.6503924, 0.4600743), ('L', 0.6582782, 0.4600743), ('L', 0.6582782, 0.5439425), ('L', 0.666164, 0.5439425), ('L', 0.666164, 0.5998546), ('Z',)], (232, 224, 162))
        art.path([('M', 0.7607936, 0.5998546), ('L', 0.7607936, 0.6278106), ('L', 0.8081083, 0.6278106), ('L', 0.8081083, 0.5998546), ('L', 0.8159941, 0.5998546), ('L', 0.8159941, 0.5439425), ('L', 0.8081083, 0.5439425), ('L', 0.8081083, 0.5159864), ('L', 0.7765651, 0.5159864), ('L', 0.7765651, 0.4880304), ('L', 0.8002225, 0.4880304), ('L', 0.8002225, 0.4321183), ('L', 0.7923367, 0.4321183), ('L', 0.7923367, 0.4041622), ('L', 0.7686794, 0.4041622), ('L', 0.7686794, 0.3762062), ('L', 0.8081083, 0.3762062), ('L', 0.8081083, 0.3202941), ('L', 0.8002225, 0.3202941), ('L', 0.8002225, 0.292338), ('L', 0.745022, 0.292338), ('L', 0.745022, 0.3202941), ('L', 0.7371362, 0.3202941), ('L', 0.7371362, 0.4600743), ('L', 0.745022, 0.4600743), ('L', 0.745022, 0.5439425), ('L', 0.7529078, 0.5439425), ('L', 0.7529078, 0.5998546), ('Z',)], (232, 224, 162))
        art.path([('M', 0.8396515, 0.5998546), ('L', 0.8396515, 0.6278106), ('L', 0.8633089, 0.6278106), ('L', 0.8633089, 0.5998546), ('L', 0.8711947, 0.5998546), ('L', 0.8711947, 0.5439425), ('L', 0.8790805, 0.5439425), ('L', 0.8790805, 0.4600743), ('L', 0.8869663, 0.4600743), ('L', 0.8869663, 0.5998546), ('L', 0.8948521, 0.5998546), ('L', 0.8948521, 0.6278106), ('L', 0.9106237, 0.6278106), ('L', 0.9106237, 0.5998546), ('L', 0.9185095, 0.5998546), ('L', 0.9185095, 0.4321183), ('L', 0.9106237, 0.4321183), ('L', 0.9106237, 0.3202941), ('L', 0.9027379, 0.3202941), ('L', 0.9027379, 0.292338), ('L', 0.8790805, 0.292338), ('L', 0.8790805, 0.3202941), ('L', 0.8711947, 0.3202941), ('L', 0.8711947, 0.3762062), ('L', 0.8633089, 0.3762062), ('L', 0.8633089, 0.4600743), ('L', 0.8554231, 0.4600743), ('L', 0.8554231, 0.3202941), ('L', 0.8475373, 0.3202941), ('L', 0.8475373, 0.292338), ('L', 0.8317657, 0.292338), ('L', 0.8317657, 0.3202941), ('L', 0.8238799, 0.3202941), ('L', 0.8238799, 0.4880304), ('L', 0.8317657, 0.4880304), ('L', 0.8317657, 0.5998546), ('Z',)], (232, 224, 162))


class ArtEntitiesSettingsAssetsPart05(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 5', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.6147540983606556}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.01, 0.6660656), ('L', 0.13, 0.7033607), ('L', 0.31, 0.6809836), ('L', 0.47, 0.7182787), ('L', 0.64, 0.6809836), ('L', 0.83, 0.7108197), ('L', 0.99, 0.6660656), ('L', 0.97, 0.05442623), ('L', 0.04, 0.0395082), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(43, 42, 32), stroke_width=0.01727312)
        art.path([('M', 0.05, 0.5541803), ('L', 0.11, 0.5765574), ('L', 0.16, 0.5392623), ('L', 0.11, 0.5019672), ('L', 0.05, 0.5168852), ('Z',)], (63, 50, 40))
        art.path([('M', 0.36, 0.427377), ('L', 0.42, 0.4497541), ('L', 0.47, 0.412459), ('L', 0.42, 0.3751639), ('L', 0.36, 0.390082), ('Z',)], (113, 82, 58))
        art.path([('M', 0.67, 0.3005738), ('L', 0.73, 0.3229508), ('L', 0.78, 0.2856557), ('L', 0.73, 0.2483607), ('L', 0.67, 0.2632787), ('Z',)], (63, 50, 40))
        art.path([('M', 0.1, 0.1737705), ('L', 0.16, 0.1961475), ('L', 0.21, 0.1588525), ('L', 0.16, 0.1215574), ('L', 0.1, 0.1364754), ('Z',)], (113, 82, 58))
        art.path([('M', 0.41, 0.4721311), ('L', 0.47, 0.4945082), ('L', 0.52, 0.4572131), ('L', 0.47, 0.419918), ('L', 0.41, 0.4348361), ('Z',)], (63, 50, 40))
        art.path([('M', 0.72, 0.3453279), ('L', 0.78, 0.3677049), ('L', 0.83, 0.3304098), ('L', 0.78, 0.2931148), ('L', 0.72, 0.3080328), ('Z',)], (113, 82, 58))
        art.path([('M', 0.15, 0.2185246), ('L', 0.21, 0.2409016), ('L', 0.26, 0.2036066), ('L', 0.21, 0.1663115), ('L', 0.15, 0.1812295), ('Z',)], (63, 50, 40))
        art.path([('M', 0.46, 0.5168852), ('L', 0.52, 0.5392623), ('L', 0.57, 0.5019672), ('L', 0.52, 0.4646721), ('L', 0.46, 0.4795902), ('Z',)], (113, 82, 58))
        art.path([('M', 0.77, 0.390082), ('L', 0.83, 0.412459), ('L', 0.88, 0.3751639), ('L', 0.83, 0.3378689), ('L', 0.77, 0.3527869), ('Z',)], (63, 50, 40))
        art.path([('M', 0.2, 0.2632787), ('L', 0.26, 0.2856557), ('L', 0.31, 0.2483607), ('L', 0.26, 0.2110656), ('L', 0.2, 0.2259836), ('Z',)], (113, 82, 58))
        art.path([('M', 0.51, 0.1364754), ('L', 0.57, 0.1588525), ('L', 0.62, 0.1215574), ('L', 0.57, 0.0842623), ('L', 0.51, 0.09918033), ('Z',)], (63, 50, 40))
        art.path([('M', 0.82, 0.4348361), ('L', 0.88, 0.4572131), ('L', 0.93, 0.419918), ('L', 0.88, 0.382623), ('L', 0.82, 0.397541), ('Z',)], (113, 82, 58))
        art.path([('M', 0.25, 0.3080328), ('L', 0.31, 0.3304098), ('L', 0.36, 0.2931148), ('L', 0.31, 0.2558197), ('L', 0.25, 0.2707377), ('Z',)], (63, 50, 40))
        art.path([('M', 0.56, 0.1812295), ('L', 0.62, 0.2036066), ('L', 0.67, 0.1663115), ('L', 0.62, 0.1290164), ('L', 0.56, 0.1439344), ('Z',)], (113, 82, 58))
        art.path([('M', 0.87, 0.4795902), ('L', 0.93, 0.5019672), ('L', 0.98, 0.4646721), ('L', 0.93, 0.427377), ('L', 0.87, 0.4422951), ('Z',)], (63, 50, 40))
        art.path([('M', 0, 0.6511475), ('L', 0.02, 0.7331967), ('L', 0.12, 0.7257377), ('L', 0.2, 0.7555738), ('L', 0.35, 0.7257377), ('L', 0.48, 0.7555738), ('L', 0.6, 0.7331967), ('L', 0.74, 0.7555738), ('L', 0.88, 0.7257377), ('L', 0.99, 0.7406557), ('L', 1, 0.6362295), ('L', 0.91, 0.6586066), ('L', 0.87, 0.5765574), ('L', 0.79, 0.6362295), ('L', 0.7, 0.6063934), ('L', 0.61, 0.6586066), ('L', 0.53, 0.5914754), ('L', 0.41, 0.6436885), ('L', 0.33, 0.5765574), ('L', 0.23, 0.6436885), ('L', 0.13, 0.5989344), ('L', 0.09, 0.6586066), ('Z',)], (82, 125, 50), gradient=gradient_2, stroke=(52, 81, 42), stroke_width=0.00863656)


class ArtEntitiesSettingsAssetsPart06(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 6', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.3832967, 0.99), ('L', 0.6386813, 0.99), ('L', 0.6386813, 0.39), ('L', 0.8758242, 0.39), ('L', 0.510989, 0.01), ('L', 0.1461538, 0.39), ('L', 0.3832967, 0.39), ('Z',)], (227, 221, 165))


class ArtEntitiesSettingsAssetsPart07(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 7', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.127659574468085}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.01, 0.9076596), ('L', 0.13, 0.9406383), ('L', 0.31, 0.9208511), ('L', 0.47, 0.9538298), ('L', 0.64, 0.9208511), ('L', 0.83, 0.947234), ('L', 0.99, 0.9076596), ('L', 0.97, 0.3668085), ('L', 0.04, 0.353617), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(43, 42, 32), stroke_width=0.01624284)
        art.path([('M', 0.05, 0.8087234), ('L', 0.11, 0.8285106), ('L', 0.16, 0.7955319), ('L', 0.11, 0.7625532), ('L', 0.05, 0.7757447), ('Z',)], (63, 50, 40))
        art.path([('M', 0.36, 0.6965957), ('L', 0.42, 0.716383), ('L', 0.47, 0.6834043), ('L', 0.42, 0.6504255), ('L', 0.36, 0.663617), ('Z',)], (113, 82, 58))
        art.path([('M', 0.67, 0.5844681), ('L', 0.73, 0.6042553), ('L', 0.78, 0.5712766), ('L', 0.73, 0.5382979), ('L', 0.67, 0.5514894), ('Z',)], (63, 50, 40))
        art.path([('M', 0.1, 0.4723404), ('L', 0.16, 0.4921277), ('L', 0.21, 0.4591489), ('L', 0.16, 0.4261702), ('L', 0.1, 0.4393617), ('Z',)], (113, 82, 58))
        art.path([('M', 0.41, 0.7361702), ('L', 0.47, 0.7559574), ('L', 0.52, 0.7229787), ('L', 0.47, 0.69), ('L', 0.41, 0.7031915), ('Z',)], (63, 50, 40))
        art.path([('M', 0.72, 0.6240426), ('L', 0.78, 0.6438298), ('L', 0.83, 0.6108511), ('L', 0.78, 0.5778723), ('L', 0.72, 0.5910638), ('Z',)], (113, 82, 58))
        art.path([('M', 0.15, 0.5119149), ('L', 0.21, 0.5317021), ('L', 0.26, 0.4987234), ('L', 0.21, 0.4657447), ('L', 0.15, 0.4789362), ('Z',)], (63, 50, 40))
        art.path([('M', 0.46, 0.7757447), ('L', 0.52, 0.7955319), ('L', 0.57, 0.7625532), ('L', 0.52, 0.7295745), ('L', 0.46, 0.742766), ('Z',)], (113, 82, 58))
        art.path([('M', 0.77, 0.663617), ('L', 0.83, 0.6834043), ('L', 0.88, 0.6504255), ('L', 0.83, 0.6174468), ('L', 0.77, 0.6306383), ('Z',)], (63, 50, 40))
        art.path([('M', 0.2, 0.5514894), ('L', 0.26, 0.5712766), ('L', 0.31, 0.5382979), ('L', 0.26, 0.5053191), ('L', 0.2, 0.5185106), ('Z',)], (113, 82, 58))
        art.path([('M', 0.51, 0.4393617), ('L', 0.57, 0.4591489), ('L', 0.62, 0.4261702), ('L', 0.57, 0.3931915), ('L', 0.51, 0.406383), ('Z',)], (63, 50, 40))
        art.path([('M', 0.82, 0.7031915), ('L', 0.88, 0.7229787), ('L', 0.93, 0.69), ('L', 0.88, 0.6570213), ('L', 0.82, 0.6702128), ('Z',)], (113, 82, 58))
        art.path([('M', 0.25, 0.5910638), ('L', 0.31, 0.6108511), ('L', 0.36, 0.5778723), ('L', 0.31, 0.5448936), ('L', 0.25, 0.5580851), ('Z',)], (63, 50, 40))
        art.path([('M', 0.56, 0.4789362), ('L', 0.62, 0.4987234), ('L', 0.67, 0.4657447), ('L', 0.62, 0.432766), ('L', 0.56, 0.4459574), ('Z',)], (113, 82, 58))
        art.path([('M', 0.87, 0.742766), ('L', 0.93, 0.7625532), ('L', 0.98, 0.7295745), ('L', 0.93, 0.6965957), ('L', 0.87, 0.7097872), ('Z',)], (63, 50, 40))
        art.path([('M', 0, 0.8944681), ('L', 0.02, 0.9670213), ('L', 0.12, 0.9604255), ('L', 0.2, 0.9868085), ('L', 0.35, 0.9604255), ('L', 0.48, 0.9868085), ('L', 0.6, 0.9670213), ('L', 0.74, 0.9868085), ('L', 0.88, 0.9604255), ('L', 0.99, 0.973617), ('L', 1, 0.8812766), ('L', 0.91, 0.9010638), ('L', 0.87, 0.8285106), ('L', 0.79, 0.8812766), ('L', 0.7, 0.8548936), ('L', 0.61, 0.9010638), ('L', 0.53, 0.8417021), ('L', 0.41, 0.8878723), ('L', 0.33, 0.8285106), ('L', 0.23, 0.8878723), ('L', 0.13, 0.8482979), ('L', 0.09, 0.9010638), ('Z',)], (82, 125, 50), gradient=gradient_2, stroke=(52, 81, 42), stroke_width=0.008121419)


class ArtEntitiesSettingsAssetsPart08(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 8', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.8130841121495327}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.14, 0.9334579), ('L', 0.86, 0.9334579), ('C', 0.9262742, 0.9334579, 0.98, 0.8817406, 0.98, 0.8179439), ('L', 0.98, 0.1826168), ('C', 0.98, 0.1188202, 0.9262742, 0.0671028, 0.86, 0.0671028), ('L', 0.14, 0.0671028), ('C', 0.07372583, 0.0671028, 0.02, 0.1188202, 0.02, 0.1826168), ('L', 0.02, 0.8179439), ('C', 0.02, 0.8817406, 0.07372583, 0.9334579, 0.14, 0.9334579), ('Z',)], (125, 155, 75), fill=False, stroke_width=0.03924522)
        art.path([('M', 0.09419781, 0.6145307), ('L', 0.09419781, 0.6493652), ('L', 0.1418614, 0.6493652), ('L', 0.1418614, 0.6145307), ('L', 0.1498053, 0.6145307), ('L', 0.1498053, 0.5448618), ('L', 0.1418614, 0.5448618), ('L', 0.1418614, 0.5100273), ('L', 0.1180296, 0.5100273), ('L', 0.1180296, 0.4751928), ('L', 0.1418614, 0.4751928), ('L', 0.1418614, 0.4055238), ('L', 0.1339174, 0.4055238), ('L', 0.1339174, 0.3706894), ('L', 0.1100857, 0.3706894), ('L', 0.1100857, 0.2661859), ('L', 0.1021417, 0.2661859), ('L', 0.1021417, 0.2313514), ('L', 0.08625389, 0.2313514), ('L', 0.08625389, 0.2661859), ('L', 0.07830997, 0.2661859), ('L', 0.07830997, 0.5100273), ('L', 0.08625389, 0.5100273), ('L', 0.08625389, 0.6145307), ('Z',)], (232, 224, 162))
        art.path([('M', 0.1656931, 0.5796962), ('L', 0.1656931, 0.6493652), ('L', 0.1895249, 0.6493652), ('L', 0.1895249, 0.6145307), ('L', 0.1974688, 0.6145307), ('L', 0.1974688, 0.5100273), ('L', 0.1895249, 0.5100273), ('L', 0.1895249, 0.4055238), ('L', 0.1974688, 0.4055238), ('L', 0.1974688, 0.3706894), ('L', 0.2054127, 0.3706894), ('L', 0.2054127, 0.4055238), ('L', 0.2133567, 0.4055238), ('L', 0.2133567, 0.4751928), ('L', 0.2054127, 0.4751928), ('L', 0.2054127, 0.5796962), ('L', 0.2133567, 0.5796962), ('L', 0.2133567, 0.6145307), ('L', 0.2292445, 0.6145307), ('L', 0.2292445, 0.5796962), ('L', 0.2371884, 0.5796962), ('L', 0.2371884, 0.5100273), ('L', 0.2451324, 0.5100273), ('L', 0.2451324, 0.3358549), ('L', 0.2371884, 0.3358549), ('L', 0.2371884, 0.2661859), ('L', 0.2292445, 0.2661859), ('L', 0.2292445, 0.2313514), ('L', 0.173637, 0.2313514), ('L', 0.173637, 0.2661859), ('L', 0.1656931, 0.2661859), ('L', 0.1656931, 0.3358549), ('L', 0.1577492, 0.3358549), ('L', 0.1577492, 0.5796962), ('Z',)], (232, 224, 162))
        art.path([('M', 0.276908, 0.6145307), ('L', 0.276908, 0.6493652), ('L', 0.2927959, 0.6493652), ('L', 0.2927959, 0.6145307), ('L', 0.3007398, 0.6145307), ('L', 0.3007398, 0.5100273), ('L', 0.2927959, 0.5100273), ('L', 0.2927959, 0.4403583), ('L', 0.284852, 0.4403583), ('L', 0.284852, 0.3706894), ('L', 0.3007398, 0.3706894), ('L', 0.3007398, 0.3358549), ('L', 0.3086837, 0.3358549), ('L', 0.3086837, 0.2661859), ('L', 0.3007398, 0.2661859), ('L', 0.3007398, 0.2313514), ('L', 0.2610202, 0.2313514), ('L', 0.2610202, 0.2661859), ('L', 0.2530763, 0.2661859), ('L', 0.2530763, 0.4403583), ('L', 0.2610202, 0.4403583), ('L', 0.2610202, 0.5448618), ('L', 0.2689641, 0.5448618), ('L', 0.2689641, 0.6145307), ('Z',)], (232, 224, 162))
        art.path([('M', 0.3404594, 0.6145307), ('L', 0.3404594, 0.6493652), ('L', 0.3563473, 0.6493652), ('L', 0.3563473, 0.6145307), ('L', 0.3642912, 0.6145307), ('L', 0.3642912, 0.5100273), ('L', 0.3563473, 0.5100273), ('L', 0.3563473, 0.4403583), ('L', 0.3484034, 0.4403583), ('L', 0.3484034, 0.3706894), ('L', 0.3642912, 0.3706894), ('L', 0.3642912, 0.3358549), ('L', 0.3722351, 0.3358549), ('L', 0.3722351, 0.2661859), ('L', 0.3642912, 0.2661859), ('L', 0.3642912, 0.2313514), ('L', 0.3245716, 0.2313514), ('L', 0.3245716, 0.2661859), ('L', 0.3166277, 0.2661859), ('L', 0.3166277, 0.4403583), ('L', 0.3245716, 0.4403583), ('L', 0.3245716, 0.5448618), ('L', 0.3325155, 0.5448618), ('L', 0.3325155, 0.6145307), ('Z',)], (232, 224, 162))
        art.path([('M', 0.4040108, 0.6145307), ('L', 0.4040108, 0.6493652), ('L', 0.4437304, 0.6493652), ('L', 0.4437304, 0.6145307), ('L', 0.4516744, 0.6145307), ('L', 0.4516744, 0.5448618), ('L', 0.4437304, 0.5448618), ('L', 0.4437304, 0.5100273), ('L', 0.4278426, 0.5100273), ('L', 0.4278426, 0.5448618), ('L', 0.4198987, 0.5448618), ('L', 0.4198987, 0.5100273), ('L', 0.4278426, 0.5100273), ('L', 0.4278426, 0.4751928), ('L', 0.4437304, 0.4751928), ('L', 0.4437304, 0.4403583), ('L', 0.4516744, 0.4403583), ('L', 0.4516744, 0.4055238), ('L', 0.4596183, 0.4055238), ('L', 0.4596183, 0.3010204), ('L', 0.4516744, 0.3010204), ('L', 0.4516744, 0.2661859), ('L', 0.4357865, 0.2661859), ('L', 0.4357865, 0.2313514), ('L', 0.388123, 0.2313514), ('L', 0.388123, 0.2661859), ('L', 0.380179, 0.2661859), ('L', 0.380179, 0.3706894), ('L', 0.388123, 0.3706894), ('L', 0.388123, 0.4055238), ('L', 0.4040108, 0.4055238), ('L', 0.4040108, 0.3706894), ('L', 0.4198987, 0.3706894), ('L', 0.4198987, 0.4055238), ('L', 0.4040108, 0.4055238), ('L', 0.4040108, 0.4403583), ('L', 0.3960669, 0.4403583), ('L', 0.3960669, 0.4751928), ('L', 0.388123, 0.4751928), ('L', 0.388123, 0.5796962), ('L', 0.3960669, 0.5796962), ('L', 0.3960669, 0.6145307), ('Z',)], (232, 224, 162))
        art.path([('M', 0.4993379, 0.6145307), ('L', 0.4993379, 0.6493652), ('L', 0.5311136, 0.6493652), ('L', 0.5311136, 0.6145307), ('L', 0.5390575, 0.6145307), ('L', 0.5390575, 0.5448618), ('L', 0.5311136, 0.5448618), ('L', 0.5311136, 0.5100273), ('L', 0.5072818, 0.5100273), ('L', 0.5072818, 0.4751928), ('L', 0.4993379, 0.4751928), ('L', 0.4993379, 0.4055238), ('L', 0.5072818, 0.4055238), ('L', 0.5072818, 0.3706894), ('L', 0.5231697, 0.3706894), ('L', 0.5231697, 0.4055238), ('L', 0.5390575, 0.4055238), ('L', 0.5390575, 0.3706894), ('L', 0.5470014, 0.3706894), ('L', 0.5470014, 0.2661859), ('L', 0.5311136, 0.2661859), ('L', 0.5311136, 0.2313514), ('L', 0.4993379, 0.2313514), ('L', 0.4993379, 0.2661859), ('L', 0.4834501, 0.2661859), ('L', 0.4834501, 0.3010204), ('L', 0.4755061, 0.3010204), ('L', 0.4755061, 0.3706894), ('L', 0.4675622, 0.3706894), ('L', 0.4675622, 0.5100273), ('L', 0.4755061, 0.5100273), ('L', 0.4755061, 0.5796962), ('L', 0.4834501, 0.5796962), ('L', 0.4834501, 0.6145307), ('Z',)], (232, 224, 162))
        art.path([('M', 0.5787771, 0.6145307), ('L', 0.5787771, 0.6493652), ('L', 0.6264407, 0.6493652), ('L', 0.6264407, 0.6145307), ('L', 0.6343846, 0.6145307), ('L', 0.6343846, 0.5796962), ('L', 0.6423285, 0.5796962), ('L', 0.6423285, 0.4403583), ('L', 0.6343846, 0.4403583), ('L', 0.6343846, 0.4055238), ('L', 0.6264407, 0.4055238), ('L', 0.6264407, 0.3706894), ('L', 0.6343846, 0.3706894), ('L', 0.6343846, 0.3358549), ('L', 0.6423285, 0.3358549), ('L', 0.6423285, 0.2661859), ('L', 0.6343846, 0.2661859), ('L', 0.6343846, 0.2313514), ('L', 0.6105528, 0.2313514), ('L', 0.6105528, 0.2661859), ('L', 0.6026089, 0.2661859), ('L', 0.6026089, 0.3010204), ('L', 0.594665, 0.3010204), ('L', 0.594665, 0.3358549), ('L', 0.5867211, 0.3358549), ('L', 0.5867211, 0.2661859), ('L', 0.5787771, 0.2661859), ('L', 0.5787771, 0.2313514), ('L', 0.5628893, 0.2313514), ('L', 0.5628893, 0.2661859), ('L', 0.5549454, 0.2661859), ('L', 0.5549454, 0.4403583), ('L', 0.5628893, 0.4403583), ('L', 0.5628893, 0.5448618), ('L', 0.5708332, 0.5448618), ('L', 0.5708332, 0.6145307), ('Z',), ('M', 0.6105528, 0.5448618), ('L', 0.594665, 0.5448618), ('L', 0.594665, 0.5100273), ('L', 0.5867211, 0.5100273), ('L', 0.5867211, 0.4403583), ('L', 0.6026089, 0.4403583), ('L', 0.6026089, 0.4751928), ('L', 0.6105528, 0.4751928), ('Z',)], (232, 224, 162))
        art.path([('M', 0.6741042, 0.6145307), ('L', 0.6741042, 0.6493652), ('L', 0.7217677, 0.6493652), ('L', 0.7217677, 0.6145307), ('L', 0.7297117, 0.6145307), ('L', 0.7297117, 0.5448618), ('L', 0.7217677, 0.5448618), ('L', 0.7217677, 0.5100273), ('L', 0.6899921, 0.5100273), ('L', 0.6899921, 0.4751928), ('L', 0.7138238, 0.4751928), ('L', 0.7138238, 0.4055238), ('L', 0.7058799, 0.4055238), ('L', 0.7058799, 0.3706894), ('L', 0.6820481, 0.3706894), ('L', 0.6820481, 0.3358549), ('L', 0.7217677, 0.3358549), ('L', 0.7217677, 0.2661859), ('L', 0.7138238, 0.2661859), ('L', 0.7138238, 0.2313514), ('L', 0.6582164, 0.2313514), ('L', 0.6582164, 0.2661859), ('L', 0.6502724, 0.2661859), ('L', 0.6502724, 0.4403583), ('L', 0.6582164, 0.4403583), ('L', 0.6582164, 0.5448618), ('L', 0.6661603, 0.5448618), ('L', 0.6661603, 0.6145307), ('Z',)], (232, 224, 162))
        art.path([('M', 0.7614874, 0.6145307), ('L', 0.7614874, 0.6493652), ('L', 0.8091509, 0.6493652), ('L', 0.8091509, 0.6145307), ('L', 0.8170948, 0.6145307), ('L', 0.8170948, 0.5448618), ('L', 0.8091509, 0.5448618), ('L', 0.8091509, 0.5100273), ('L', 0.7773752, 0.5100273), ('L', 0.7773752, 0.4751928), ('L', 0.801207, 0.4751928), ('L', 0.801207, 0.4055238), ('L', 0.7932631, 0.4055238), ('L', 0.7932631, 0.3706894), ('L', 0.7694313, 0.3706894), ('L', 0.7694313, 0.3358549), ('L', 0.8091509, 0.3358549), ('L', 0.8091509, 0.2661859), ('L', 0.801207, 0.2661859), ('L', 0.801207, 0.2313514), ('L', 0.7455995, 0.2313514), ('L', 0.7455995, 0.2661859), ('L', 0.7376556, 0.2661859), ('L', 0.7376556, 0.4403583), ('L', 0.7455995, 0.4403583), ('L', 0.7455995, 0.5448618), ('L', 0.7535434, 0.5448618), ('L', 0.7535434, 0.6145307), ('Z',)], (232, 224, 162))
        art.path([('M', 0.8409266, 0.6145307), ('L', 0.8409266, 0.6493652), ('L', 0.8647584, 0.6493652), ('L', 0.8647584, 0.6145307), ('L', 0.8727023, 0.6145307), ('L', 0.8727023, 0.5448618), ('L', 0.8806462, 0.5448618), ('L', 0.8806462, 0.4403583), ('L', 0.8885901, 0.4403583), ('L', 0.8885901, 0.6145307), ('L', 0.8965341, 0.6145307), ('L', 0.8965341, 0.6493652), ('L', 0.9124219, 0.6493652), ('L', 0.9124219, 0.6145307), ('L', 0.9203658, 0.6145307), ('L', 0.9203658, 0.4055238), ('L', 0.9124219, 0.4055238), ('L', 0.9124219, 0.2661859), ('L', 0.904478, 0.2661859), ('L', 0.904478, 0.2313514), ('L', 0.8806462, 0.2313514), ('L', 0.8806462, 0.2661859), ('L', 0.8727023, 0.2661859), ('L', 0.8727023, 0.3358549), ('L', 0.8647584, 0.3358549), ('L', 0.8647584, 0.4403583), ('L', 0.8568144, 0.4403583), ('L', 0.8568144, 0.2661859), ('L', 0.8488705, 0.2661859), ('L', 0.8488705, 0.2313514), ('L', 0.8329827, 0.2313514), ('L', 0.8329827, 0.2661859), ('L', 0.8250387, 0.2661859), ('L', 0.8250387, 0.4751928), ('L', 0.8329827, 0.4751928), ('L', 0.8329827, 0.6145307), ('Z',)], (232, 224, 162))


class ArtEntitiesSettingsAssetsPart09(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings assets / 9', 'source': 'entities/settings assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.0708661417322833}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.1444103, 0.9461417), ('L', 0.8607179, 0.9461417), ('C', 0.9266523, 0.9461417, 0.9801026, 0.8949541, 0.9801026, 0.831811), ('L', 0.9801026, 0.2029921), ('C', 0.9801026, 0.139849, 0.9266523, 0.08866142, 0.8607179, 0.08866142), ('L', 0.1444103, 0.08866142), ('C', 0.07847595, 0.08866142, 0.02502564, 0.139849, 0.02502564, 0.2029921), ('L', 0.02502564, 0.831811), ('C', 0.02502564, 0.8949541, 0.07847595, 0.9461417, 0.1444103, 0.9461417), ('Z',)], (125, 155, 75), fill=False, stroke_width=0.03894345)
        art.path([('M', 0.09276523, 0.6284646), ('L', 0.09276523, 0.6609252), ('L', 0.1111487, 0.6609252), ('L', 0.1111487, 0.6284646), ('L', 0.1203405, 0.6284646), ('L', 0.1203405, 0.4661614), ('L', 0.1295322, 0.4661614), ('L', 0.1295322, 0.498622), ('L', 0.1479157, 0.498622), ('L', 0.1479157, 0.4661614), ('L', 0.1571075, 0.4661614), ('L', 0.1571075, 0.6284646), ('L', 0.1662992, 0.6284646), ('L', 0.1662992, 0.6609252), ('L', 0.1846827, 0.6609252), ('L', 0.1846827, 0.6284646), ('L', 0.1938744, 0.6284646), ('L', 0.1938744, 0.4337008), ('L', 0.1846827, 0.4337008), ('L', 0.1846827, 0.3363189), ('L', 0.1754909, 0.3363189), ('L', 0.1754909, 0.3038583), ('L', 0.1662992, 0.3038583), ('L', 0.1662992, 0.2713976), ('L', 0.1479157, 0.2713976), ('L', 0.1479157, 0.3038583), ('L', 0.1295322, 0.3038583), ('L', 0.1295322, 0.2713976), ('L', 0.1111487, 0.2713976), ('L', 0.1111487, 0.3038583), ('L', 0.101957, 0.3038583), ('L', 0.101957, 0.3687795), ('L', 0.09276523, 0.3687795), ('L', 0.09276523, 0.4661614), ('L', 0.08357348, 0.4661614), ('L', 0.08357348, 0.6284646), ('Z',)], (232, 224, 162))
        art.path([('M', 0.2122579, 0.6284646), ('L', 0.2122579, 0.6609252), ('L', 0.2306414, 0.6609252), ('L', 0.2306414, 0.6284646), ('L', 0.2398332, 0.6284646), ('L', 0.2398332, 0.4337008), ('L', 0.2490249, 0.4337008), ('L', 0.2490249, 0.3038583), ('L', 0.2398332, 0.3038583), ('L', 0.2398332, 0.2713976), ('L', 0.2122579, 0.2713976), ('L', 0.2122579, 0.3038583), ('L', 0.2030662, 0.3038583), ('L', 0.2030662, 0.6284646), ('Z',)], (232, 224, 162))
        art.path([('M', 0.2766002, 0.6284646), ('L', 0.2766002, 0.6609252), ('L', 0.3041754, 0.6609252), ('L', 0.3041754, 0.6284646), ('L', 0.3133671, 0.6284646), ('L', 0.3133671, 0.5635433), ('L', 0.3225589, 0.5635433), ('L', 0.3225589, 0.4661614), ('L', 0.3317506, 0.4661614), ('L', 0.3317506, 0.6284646), ('L', 0.3409424, 0.6284646), ('L', 0.3409424, 0.6609252), ('L', 0.3593259, 0.6609252), ('L', 0.3593259, 0.6284646), ('L', 0.3685176, 0.6284646), ('L', 0.3685176, 0.4337008), ('L', 0.3593259, 0.4337008), ('L', 0.3593259, 0.3038583), ('L', 0.3501341, 0.3038583), ('L', 0.3501341, 0.2713976), ('L', 0.3225589, 0.2713976), ('L', 0.3225589, 0.3038583), ('L', 0.3133671, 0.3038583), ('L', 0.3133671, 0.3687795), ('L', 0.3041754, 0.3687795), ('L', 0.3041754, 0.4661614), ('L', 0.2949836, 0.4661614), ('L', 0.2949836, 0.3038583), ('L', 0.2857919, 0.3038583), ('L', 0.2857919, 0.2713976), ('L', 0.2674084, 0.2713976), ('L', 0.2674084, 0.3038583), ('L', 0.2582167, 0.3038583), ('L', 0.2582167, 0.498622), ('L', 0.2674084, 0.498622), ('L', 0.2674084, 0.6284646), ('Z',)], (232, 224, 162))
        art.path([('M', 0.3869011, 0.6284646), ('L', 0.3869011, 0.6609252), ('L', 0.4420516, 0.6609252), ('L', 0.4420516, 0.6284646), ('L', 0.4604351, 0.6284646), ('L', 0.4604351, 0.5960039), ('L', 0.4696268, 0.5960039), ('L', 0.4696268, 0.5310827), ('L', 0.4788186, 0.5310827), ('L', 0.4788186, 0.3363189), ('L', 0.4696268, 0.3363189), ('L', 0.4696268, 0.3038583), ('L', 0.4604351, 0.3038583), ('L', 0.4604351, 0.2713976), ('L', 0.3869011, 0.2713976), ('L', 0.3869011, 0.4012402), ('L', 0.3777094, 0.4012402), ('L', 0.3777094, 0.6284646), ('Z',), ('M', 0.4328598, 0.5310827), ('L', 0.4144763, 0.5310827), ('L', 0.4144763, 0.4337008), ('L', 0.4236681, 0.4337008), ('L', 0.4236681, 0.4012402), ('L', 0.4328598, 0.4012402), ('L', 0.4328598, 0.4337008), ('L', 0.4420516, 0.4337008), ('L', 0.4420516, 0.498622), ('L', 0.4328598, 0.498622), ('Z',)], (232, 224, 162))
        art.path([('M', 0.5247773, 0.6284646), ('L', 0.5247773, 0.6609252), ('L', 0.5523525, 0.6609252), ('L', 0.5523525, 0.6284646), ('L', 0.570736, 0.6284646), ('L', 0.570736, 0.5960039), ('L', 0.5799278, 0.5960039), ('L', 0.5799278, 0.5310827), ('L', 0.5891195, 0.5310827), ('L', 0.5891195, 0.3687795), ('L', 0.5799278, 0.3687795), ('L', 0.5799278, 0.3038583), ('L', 0.5615443, 0.3038583), ('L', 0.5615443, 0.2713976), ('L', 0.5155856, 0.2713976), ('L', 0.5155856, 0.3038583), ('L', 0.4972021, 0.3038583), ('L', 0.4972021, 0.3687795), ('L', 0.4880103, 0.3687795), ('L', 0.4880103, 0.5310827), ('L', 0.4972021, 0.5310827), ('L', 0.4972021, 0.5960039), ('L', 0.5063938, 0.5960039), ('L', 0.5063938, 0.6284646), ('Z',), ('M', 0.5431608, 0.5635433), ('L', 0.5247773, 0.5635433), ('L', 0.5247773, 0.5310827), ('L', 0.5155856, 0.5310827), ('L', 0.5155856, 0.4661614), ('L', 0.5247773, 0.4661614), ('L', 0.5247773, 0.4337008), ('L', 0.5431608, 0.4337008), ('L', 0.5431608, 0.4661614), ('L', 0.5523525, 0.4661614), ('L', 0.5523525, 0.5310827), ('L', 0.5431608, 0.5310827), ('Z',)], (232, 224, 162))
        art.path([('M', 0.607503, 0.6284646), ('L', 0.607503, 0.6609252), ('L', 0.6258865, 0.6609252), ('L', 0.6258865, 0.6284646), ('L', 0.6350783, 0.6284646), ('L', 0.6350783, 0.4661614), ('L', 0.64427, 0.4661614), ('L', 0.64427, 0.498622), ('L', 0.6626535, 0.498622), ('L', 0.6626535, 0.4661614), ('L', 0.6718452, 0.4661614), ('L', 0.6718452, 0.6284646), ('L', 0.681037, 0.6284646), ('L', 0.681037, 0.6609252), ('L', 0.6994205, 0.6609252), ('L', 0.6994205, 0.6284646), ('L', 0.7086122, 0.6284646), ('L', 0.7086122, 0.4337008), ('L', 0.6994205, 0.4337008), ('L', 0.6994205, 0.3363189), ('L', 0.6902287, 0.3363189), ('L', 0.6902287, 0.3038583), ('L', 0.681037, 0.3038583), ('L', 0.681037, 0.2713976), ('L', 0.6626535, 0.2713976), ('L', 0.6626535, 0.3038583), ('L', 0.64427, 0.3038583), ('L', 0.64427, 0.2713976), ('L', 0.6258865, 0.2713976), ('L', 0.6258865, 0.3038583), ('L', 0.6166948, 0.3038583), ('L', 0.6166948, 0.3687795), ('L', 0.607503, 0.3687795), ('L', 0.607503, 0.4661614), ('L', 0.5983113, 0.4661614), ('L', 0.5983113, 0.6284646), ('Z',)], (232, 224, 162))
        art.path([('M', 0.7453792, 0.6284646), ('L', 0.7453792, 0.6609252), ('L', 0.8005297, 0.6609252), ('L', 0.8005297, 0.6284646), ('L', 0.8097214, 0.6284646), ('L', 0.8097214, 0.5635433), ('L', 0.8005297, 0.5635433), ('L', 0.8005297, 0.5310827), ('L', 0.7637627, 0.5310827), ('L', 0.7637627, 0.498622), ('L', 0.7913379, 0.498622), ('L', 0.7913379, 0.4337008), ('L', 0.7821462, 0.4337008), ('L', 0.7821462, 0.4012402), ('L', 0.754571, 0.4012402), ('L', 0.754571, 0.3687795), ('L', 0.8005297, 0.3687795), ('L', 0.8005297, 0.3038583), ('L', 0.7913379, 0.3038583), ('L', 0.7913379, 0.2713976), ('L', 0.7269957, 0.2713976), ('L', 0.7269957, 0.3038583), ('L', 0.717804, 0.3038583), ('L', 0.717804, 0.4661614), ('L', 0.7269957, 0.4661614), ('L', 0.7269957, 0.5635433), ('L', 0.7361875, 0.5635433), ('L', 0.7361875, 0.6284646), ('Z',)], (232, 224, 162))
        art.path([('M', 0.8281049, 0.6284646), ('L', 0.8281049, 0.6609252), ('L', 0.8832554, 0.6609252), ('L', 0.8832554, 0.6284646), ('L', 0.9016389, 0.6284646), ('L', 0.9016389, 0.5960039), ('L', 0.9108306, 0.5960039), ('L', 0.9108306, 0.5310827), ('L', 0.9200224, 0.5310827), ('L', 0.9200224, 0.3363189), ('L', 0.9108306, 0.3363189), ('L', 0.9108306, 0.3038583), ('L', 0.9016389, 0.3038583), ('L', 0.9016389, 0.2713976), ('L', 0.8281049, 0.2713976), ('L', 0.8281049, 0.4012402), ('L', 0.8189132, 0.4012402), ('L', 0.8189132, 0.6284646), ('Z',), ('M', 0.8740637, 0.5310827), ('L', 0.8556802, 0.5310827), ('L', 0.8556802, 0.4337008), ('L', 0.8648719, 0.4337008), ('L', 0.8648719, 0.4012402), ('L', 0.8740637, 0.4012402), ('L', 0.8740637, 0.4337008), ('L', 0.8832554, 0.4337008), ('L', 0.8832554, 0.498622), ('L', 0.8740637, 0.498622), ('Z',)], (232, 224, 162))


class ArtEntitiesSettingsScrollbar(ArtworkEntity):
    _asset_entry = {'label': 'entities\\settings scrollbar', 'source': 'entities/settings scrollbar.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.1125}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.02, 1), ('L', 0.98, 1), ('C', 0.9910457, 1, 1, 0.9910457, 1, 0.98), ('L', 1, 0.02), ('C', 1, 0.008954305, 0.9910457, 0, 0.98, 0), ('L', 0.02, 0), ('C', 0.008954305, 0, 1.352708e-18, 0.008954305, 0, 0.02), ('L', 0, 0.98), ('C', -1.352708e-18, 0.9910457, 0.008954305, 1, 0.02, 1), ('Z',)], (119, 83, 53), stroke=(156, 112, 69), stroke_width=0.02)
        art.rectangle(0.04, 0.03, 0.08, 0.94, (166, 129, 80))


class ArtEntitiesTimeButton(ArtworkEntity):
    _asset_entry = {'label': 'entities\\time_button', 'source': 'entities/time_button.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0.25, 0.09375, 0.53125, 0.151875, (38, 40, 39))
        art.path([('M', 0.25, 0.245625), ('L', 0.78125, 0.245625), ('L', 0.78125, 0.09375), ('L', 0.25, 0.09375), ('L', 0.25, 0.245625)], (23, 27, 25), fill=False)
        art.path([('M', 0.31375, 0.375), ('L', 0.7175, 0.375), ('C', 0.720434, 0.375, 0.7228125, 0.3737408, 0.7228125, 0.3721875), ('L', 0.7228125, 0.245625), ('C', 0.7228125, 0.2440717, 0.720434, 0.2428125, 0.7175, 0.2428125), ('L', 0.31375, 0.2428125), ('C', 0.310816, 0.2428125, 0.3084375, 0.2440717, 0.3084375, 0.245625), ('L', 0.3084375, 0.3721875), ('C', 0.3084375, 0.3737408, 0.310816, 0.375, 0.31375, 0.375), ('Z',)], (226, 44, 50))
        art.rectangle(0.3190625, 0.34125, 0.393125, 0.0253125, (240, 58, 61))
        art.rectangle(0.3084375, 0.2428125, 0.414375, 0.0253125, (185, 27, 37))


class ArtEntitiesUiEditKeybindButton2(ArtworkEntity):
    _asset_entry = {'label': 'entities\\ui edit keybind button2', 'source': 'entities/ui edit keybind button2.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 133, 139]), (0.32, [58, 74, 85]), (0.7, [36, 49, 60]), (1.0, [16, 27, 39])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        art.path([('M', 0.3095588, 0.7591503), ('L', 0.8065359, 0.7591503), ('C', 0.8172297, 0.7591503, 0.8258987, 0.7508105, 0.8258987, 0.7405229), ('L', 0.8258987, 0.2624183), ('C', 0.8258987, 0.2521306, 0.8172297, 0.2437908, 0.8065359, 0.2437908), ('L', 0.3095588, 0.2437908), ('C', 0.2988651, 0.2437908, 0.2901961, 0.2521306, 0.2901961, 0.2624183), ('L', 0.2901961, 0.7405229), ('C', 0.2901961, 0.7508105, 0.2988651, 0.7591503, 0.3095588, 0.7591503), ('Z',)], (36, 36, 43), stroke=(169, 172, 170), stroke_width=0.01899154)
        art.path([('M', 0.4063725, 0.3431373), ('L', 0.6580882, 0.703268), ('L', 0.7419935, 0.6411765), ('L', 0.4773693, 0.2810458), ('L', 0.3870098, 0.25), ('Z',)], (36, 49, 60), gradient=gradient_1, stroke=(19, 29, 32), stroke_width=0.01266103)
        art.path([('M', 0.445098, 0.374183), ('L', 0.6709967, 0.6660131)], (214, 215, 205), fill=False, stroke_width=0.01266103)


class ArtEnvironmentBackgroundsLabBackgroundsNoobjectsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-noobjects / 1', 'source': 'Environment/Backgrounds/lab_backgrounds-noobjects.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.77734375}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.05145729, 0, 0.1029146, 1, (24, 49, 74))
        art.rectangle(0.05145729, 0, 0.02572864, 1, (51, 83, 99))
        art.rectangle(0.6946734, 0, 0.1029146, 1, (24, 49, 74))
        art.rectangle(0.6946734, 0, 0.02572864, 1, (51, 83, 99))
        art.path([('M', 1.003417, 1.88), ('L', 2.547136, 1.88)], (72, 99, 107), fill=False, stroke_width=0.01666941)
        art.path([('M', 1.003417, 1.73), ('L', 2.547136, 1.73)], (72, 99, 107), fill=False, stroke_width=0.01666941)
        art.path([('M', 1.003417, 1.58), ('L', 2.547136, 1.58)], (72, 99, 107), fill=False, stroke_width=0.01666941)
        art.path([('M', 1.003417, 1.43), ('L', 2.547136, 1.43)], (72, 99, 107), fill=False, stroke_width=0.01666941)
        art.path([('M', 0.2572864, 1.1), ('L', 0.3859296, 0.89), ('L', 0.5145729, 0.89), ('L', 0.5145729, 1.1), ('Z',)], (36, 63, 69))
        art.path([('M', 1.209246, 1.1), ('L', 1.337889, 0.89), ('L', 1.466533, 0.89), ('L', 1.466533, 1.1), ('Z',)], (36, 63, 69))
        art.path([('M', 2.161206, 1.1), ('L', 2.289849, 0.89), ('L', 2.418492, 0.89), ('L', 2.418492, 1.1), ('Z',)], (36, 63, 69))
        art.rectangle(0, 0.05, 1, 0.09, (64, 39, 43))
        art.rectangle(0, 0.158, 1, 0.042, (122, 63, 41))
        art.rectangle(0.02572864, 0.17, 0.02830151, 0.45, (122, 63, 41))
        art.rectangle(0.360201, 0.17, 0.0283015, 0.45, (122, 63, 41))
        art.rectangle(0.6946734, 0.17, 0.0283015, 0.45, (122, 63, 41))
        art.rectangle(0, 0.62, 1, 0.03, (122, 63, 41))
        art.path([('M', 0.2572864, 0.08), ('L', 0.3859296, -0.13), ('L', 0.5145729, -0.13), ('L', 0.5145729, 0.08), ('Z',)], (64, 39, 43))
        art.path([('M', 1.209246, 0.08), ('L', 1.337889, -0.13), ('L', 1.466533, -0.13), ('L', 1.466533, 0.08), ('Z',)], (64, 39, 43))
        art.path([('M', 2.161206, 0.08), ('L', 2.289849, -0.13), ('L', 2.418492, -0.13), ('L', 2.418492, 0.08), ('Z',)], (64, 39, 43))
        art.path([('M', 0.2572864, -0.88), ('L', 0.3859296, -1.09), ('L', 0.5145729, -1.09), ('L', 0.5145729, -0.88), ('Z',)], (64, 39, 43))
        art.path([('M', 1.209246, -0.88), ('L', 1.337889, -1.09), ('L', 1.466533, -1.09), ('L', 1.466533, -0.88), ('Z',)], (64, 39, 43))
        art.path([('M', 2.161206, -0.88), ('L', 2.289849, -1.09), ('L', 2.418492, -1.09), ('L', 2.418492, -0.88), ('Z',)], (64, 39, 43))
        art.rectangle(0.6174874, 0.2, 0.05145728, 0.78, (60, 41, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNoobjectsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-noobjects / 2', 'source': 'Environment/Backgrounds/lab_backgrounds-noobjects.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.22265625}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.8691374, 0, 0.06543131, 1, (24, 49, 74))
        art.rectangle(0.8691374, 0, 0.01635783, 1, (51, 83, 99))
        art.path([('M', 0.002172524, 1.88), ('L', 0.9836422, 1.88)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', 0.002172524, 1.73), ('L', 0.9836422, 1.73)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', 0.002172524, 1.58), ('L', 0.9836422, 1.58)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', 0.002172524, 1.43), ('L', 0.9836422, 1.43)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', -0.4722045, 1.1), ('L', -0.3904153, 0.89), ('L', -0.3086262, 0.89), ('L', -0.3086262, 1.1), ('Z',)], (36, 63, 69))
        art.path([('M', 0.1330351, 1.1), ('L', 0.2148243, 0.89), ('L', 0.2966134, 0.89), ('L', 0.2966134, 1.1), ('Z',)], (36, 63, 69))
        art.path([('M', 0.7382748, 1.1), ('L', 0.8200639, 0.89), ('L', 0.901853, 0.89), ('L', 0.901853, 1.1), ('Z',)], (36, 63, 69))
        art.rectangle(0, 0.05, 1, 0.09, (64, 39, 43))
        art.rectangle(0, 0.158, 1, 0.042, (122, 63, 41))
        art.rectangle(0.01853035, 0.17, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.2311821, 0.17, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.4438339, 0.17, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.6564856, 0.17, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.8691374, 0.17, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0, 0.62, 1, 0.03, (122, 63, 41))
        art.path([('M', -0.4722045, 0.08), ('L', -0.3904153, -0.13), ('L', -0.3086262, -0.13), ('L', -0.3086262, 0.08), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1330351, 0.08), ('L', 0.2148243, -0.13), ('L', 0.2966134, -0.13), ('L', 0.2966134, 0.08), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7382748, 0.08), ('L', 0.8200639, -0.13), ('L', 0.901853, -0.13), ('L', 0.901853, 0.08), ('Z',)], (64, 39, 43))
        art.path([('M', -0.4722045, -0.88), ('L', -0.3904153, -1.09), ('L', -0.3086262, -1.09), ('L', -0.3086262, -0.88), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1330351, -0.88), ('L', 0.2148243, -1.09), ('L', 0.2966134, -1.09), ('L', 0.2966134, -0.88), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7382748, -0.88), ('L', 0.8200639, -1.09), ('L', 0.901853, -1.09), ('L', 0.901853, -0.88), ('Z',)], (64, 39, 43))
        art.rectangle(0.4765495, 0.2, 0.03271566, 0.78, (60, 41, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNoobjectsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-noobjects / 3', 'source': 'Environment/Backgrounds/lab_backgrounds-noobjects.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.22265625}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.8691374, 0, 0.06543131, 1, (24, 49, 74))
        art.rectangle(0.8691374, 0, 0.01635783, 1, (51, 83, 99))
        art.path([('M', 0.002172524, 2.88), ('L', 0.9836422, 2.88)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', 0.002172524, 2.73), ('L', 0.9836422, 2.73)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', 0.002172524, 2.58), ('L', 0.9836422, 2.58)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', 0.002172524, 2.43), ('L', 0.9836422, 2.43)], (72, 99, 107), fill=False, stroke_width=0.01329152)
        art.path([('M', -0.4722045, 2.1), ('L', -0.3904153, 1.89), ('L', -0.3086262, 1.89), ('L', -0.3086262, 2.1), ('Z',)], (36, 63, 69))
        art.path([('M', 0.1330351, 2.1), ('L', 0.2148243, 1.89), ('L', 0.2966134, 1.89), ('L', 0.2966134, 2.1), ('Z',)], (36, 63, 69))
        art.path([('M', 0.7382748, 2.1), ('L', 0.8200639, 1.89), ('L', 0.901853, 1.89), ('L', 0.901853, 2.1), ('Z',)], (36, 63, 69))
        art.path([('M', -0.4722045, 1.08), ('L', -0.3904153, 0.87), ('L', -0.3086262, 0.87), ('L', -0.3086262, 1.08), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1330351, 1.08), ('L', 0.2148243, 0.87), ('L', 0.2966134, 0.87), ('L', 0.2966134, 1.08), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7382748, 1.08), ('L', 0.8200639, 0.87), ('L', 0.901853, 0.87), ('L', 0.901853, 1.08), ('Z',)], (64, 39, 43))
        art.rectangle(0, 0.09, 1, 0.09, (64, 39, 43))
        art.rectangle(0, 0.198, 1, 0.042, (122, 63, 41))
        art.rectangle(0.01853035, 0.21, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.2311821, 0.21, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.4438339, 0.21, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.6564856, 0.21, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0.8691374, 0.21, 0.01799361, 0.45, (122, 63, 41))
        art.rectangle(0, 0.66, 1, 0.03, (122, 63, 41))
        art.path([('M', -0.4722045, 0.12), ('L', -0.3904153, -0.09), ('L', -0.3086262, -0.09), ('L', -0.3086262, 0.12), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1330351, 0.12), ('L', 0.2148243, -0.09), ('L', 0.2966134, -0.09), ('L', 0.2966134, 0.12), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7382748, 0.12), ('L', 0.8200639, -0.09), ('L', 0.901853, -0.09), ('L', 0.901853, 0.12), ('Z',)], (64, 39, 43))
        art.rectangle(0, 0, 1, 0.03, (161, 108, 66))


class ArtEnvironmentBackgroundsLabBackgroundsNoobjectsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-noobjects / 4', 'source': 'Environment/Backgrounds/lab_backgrounds-noobjects.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.185483870967742}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.0518481, 0, 0.1036962, 1, (24, 49, 74))
        art.rectangle(0.0518481, 0, 0.02592405, 1, (51, 83, 99))
        art.rectangle(0.6999494, 0, 0.1036962, 1, (24, 49, 74))
        art.rectangle(0.6999494, 0, 0.02592405, 1, (51, 83, 99))
        art.path([('M', 1.011038, 7.762581), ('L', 2.566481, 7.762581)], (72, 99, 107), fill=False, stroke_width=0.03400067)
        art.path([('M', 1.011038, 7.143226), ('L', 2.566481, 7.143226)], (72, 99, 107), fill=False, stroke_width=0.03400067)
        art.path([('M', 1.011038, 6.523871), ('L', 2.566481, 6.523871)], (72, 99, 107), fill=False, stroke_width=0.03400067)
        art.path([('M', 1.011038, 5.904516), ('L', 2.566481, 5.904516)], (72, 99, 107), fill=False, stroke_width=0.03400067)
        art.path([('M', 0.2592405, 4.541935), ('L', 0.3888608, 3.674839), ('L', 0.518481, 3.674839), ('L', 0.518481, 4.541935), ('Z',)], (36, 63, 69))
        art.path([('M', 1.21843, 4.541935), ('L', 1.348051, 3.674839), ('L', 1.477671, 3.674839), ('L', 1.477671, 4.541935), ('Z',)], (36, 63, 69))
        art.path([('M', 2.17762, 4.541935), ('L', 2.307241, 3.674839), ('L', 2.436861, 3.674839), ('L', 2.436861, 4.541935), ('Z',)], (36, 63, 69))
        art.rectangle(0, 0.2064516, 1, 0.3716129, (64, 39, 43))
        art.rectangle(0, 0.6523871, 1, 0.1734193, (122, 63, 41))
        art.rectangle(0.02592405, 0.7019355, 0.02851646, 0.2980645, (122, 63, 41))
        art.rectangle(0.3629367, 0.7019355, 0.02851645, 0.2980645, (122, 63, 41))
        art.rectangle(0.6999494, 0.7019355, 0.02851645, 0.2980645, (122, 63, 41))
        art.path([('M', 0.2592405, 0.3303226), ('L', 0.3888608, -0.5367742), ('L', 0.518481, -0.5367742), ('L', 0.518481, 0.3303226), ('Z',)], (64, 39, 43))
        art.path([('M', 1.21843, 0.3303226), ('L', 1.348051, -0.5367742), ('L', 1.477671, -0.5367742), ('L', 1.477671, 0.3303226), ('Z',)], (64, 39, 43))
        art.path([('M', 2.17762, 0.3303226), ('L', 2.307241, -0.5367742), ('L', 2.436861, -0.5367742), ('L', 2.436861, 0.3303226), ('Z',)], (64, 39, 43))
        art.path([('M', 0.2592405, -3.633548), ('L', 0.3888608, -4.500645), ('L', 0.518481, -4.500645), ('L', 0.518481, -3.633548), ('Z',)], (64, 39, 43))
        art.path([('M', 1.21843, -3.633548), ('L', 1.348051, -4.500645), ('L', 1.477671, -4.500645), ('L', 1.477671, -3.633548), ('Z',)], (64, 39, 43))
        art.path([('M', 2.17762, -3.633548), ('L', 2.307241, -4.500645), ('L', 2.436861, -4.500645), ('L', 2.436861, -3.633548), ('Z',)], (64, 39, 43))
        art.rectangle(0.6221772, 0.8258064, 0.0518481, 0.1741936, (60, 41, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNoobjectsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-noobjects / 5', 'source': 'Environment/Backgrounds/lab_backgrounds-noobjects.png.svg', 'frames': 1, 'animated': False, 'aspect': 5.1570247933884295}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.8687179, 0, 0.06564102, 1, (24, 49, 74))
        art.rectangle(0.8687179, 0, 0.01641026, 1, (51, 83, 99))
        art.path([('M', -0.001025641, 12.18645), ('L', 0.9835897, 12.18645)], (72, 99, 107), fill=False, stroke_width=0.02738494)
        art.path([('M', -0.001025641, 11.55174), ('L', 0.9835897, 11.55174)], (72, 99, 107), fill=False, stroke_width=0.02738494)
        art.path([('M', -0.001025641, 10.91702), ('L', 0.9835897, 10.91702)], (72, 99, 107), fill=False, stroke_width=0.02738494)
        art.path([('M', -0.001025641, 10.28231), ('L', 0.9835897, 10.28231)], (72, 99, 107), fill=False, stroke_width=0.02738494)
        art.path([('M', -0.4769231, 8.88595), ('L', -0.3948718, 7.997355), ('L', -0.3128205, 7.997355), ('L', -0.3128205, 8.88595), ('Z',)], (36, 63, 69))
        art.path([('M', 0.1302564, 8.88595), ('L', 0.2123077, 7.997355), ('L', 0.294359, 7.997355), ('L', 0.294359, 8.88595), ('Z',)], (36, 63, 69))
        art.path([('M', 0.7374359, 8.88595), ('L', 0.8194872, 7.997355), ('L', 0.9015385, 7.997355), ('L', 0.9015385, 8.88595), ('Z',)], (36, 63, 69))
        art.path([('M', -0.4769231, 4.569917), ('L', -0.3948718, 3.681322), ('L', -0.3128205, 3.681322), ('L', -0.3128205, 4.569917), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1302564, 4.569917), ('L', 0.2123077, 3.681322), ('L', 0.294359, 3.681322), ('L', 0.294359, 4.569917), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7374359, 4.569917), ('L', 0.8194872, 3.681322), ('L', 0.9015385, 3.681322), ('L', 0.9015385, 4.569917), ('Z',)], (64, 39, 43))
        art.rectangle(0, 0.3808265, 1, 0.3808264, (64, 39, 43))
        art.rectangle(0, 0.8378182, 1, 0.1621818, (122, 63, 41))
        art.rectangle(0.01538462, 0.888595, 0.01805128, 0.111405, (122, 63, 41))
        art.rectangle(0.228718, 0.888595, 0.01805128, 0.111405, (122, 63, 41))
        art.rectangle(0.4420513, 0.888595, 0.01805128, 0.111405, (122, 63, 41))
        art.rectangle(0.6553846, 0.888595, 0.01805128, 0.111405, (122, 63, 41))
        art.rectangle(0.8687179, 0.888595, 0.01805128, 0.111405, (122, 63, 41))
        art.path([('M', -0.4769231, 0.5077686), ('L', -0.3948718, -0.3808264), ('L', -0.3128205, -0.3808264), ('L', -0.3128205, 0.5077686), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1302564, 0.5077686), ('L', 0.2123077, -0.3808264), ('L', 0.294359, -0.3808264), ('L', 0.294359, 0.5077686), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7374359, 0.5077686), ('L', 0.8194872, -0.3808264), ('L', 0.9015385, -0.3808264), ('L', 0.9015385, 0.5077686), ('Z',)], (64, 39, 43))
        art.rectangle(0, 0, 1, 0.1269421, (161, 108, 66))


class ArtEnvironmentBackgroundsLabBackgroundsNoobjectsPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-noobjects / 6', 'source': 'Environment/Backgrounds/lab_backgrounds-noobjects.png.svg', 'frames': 1, 'animated': False, 'aspect': 9.186046511627907}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.0518481, 0, 0.1036962, 1, (24, 49, 74))
        art.rectangle(0.0518481, 0, 0.02592405, 1, (51, 83, 99))
        art.rectangle(0.6999494, 0, 0.1036962, 1, (24, 49, 74))
        art.rectangle(0.6999494, 0, 0.02592405, 1, (51, 83, 99))
        art.path([('M', 1.011038, 22.36186), ('L', 2.566481, 22.36186)], (72, 99, 107), fill=False, stroke_width=0.05773831)
        art.path([('M', 1.011038, 20.57581), ('L', 2.566481, 20.57581)], (72, 99, 107), fill=False, stroke_width=0.05773831)
        art.path([('M', 1.011038, 18.78977), ('L', 2.566481, 18.78977)], (72, 99, 107), fill=False, stroke_width=0.05773831)
        art.path([('M', 1.011038, 17.00372), ('L', 2.566481, 17.00372)], (72, 99, 107), fill=False, stroke_width=0.05773831)
        art.path([('M', 0.2592405, 13.07442), ('L', 0.3888608, 10.57395), ('L', 0.518481, 10.57395), ('L', 0.518481, 13.07442), ('Z',)], (36, 63, 69))
        art.path([('M', 1.21843, 13.07442), ('L', 1.348051, 10.57395), ('L', 1.477671, 10.57395), ('L', 1.477671, 13.07442), ('Z',)], (36, 63, 69))
        art.path([('M', 2.17762, 13.07442), ('L', 2.307241, 10.57395), ('L', 2.436861, 10.57395), ('L', 2.436861, 13.07442), ('Z',)], (36, 63, 69))
        art.rectangle(0, 0.572093, 1, 0.427907, (64, 39, 43))
        art.path([('M', 0.2592405, 0.9293023), ('L', 0.3888608, -1.571163), ('L', 0.518481, -1.571163), ('L', 0.518481, 0.9293023), ('Z',)], (64, 39, 43))
        art.path([('M', 1.21843, 0.9293023), ('L', 1.348051, -1.571163), ('L', 1.477671, -1.571163), ('L', 1.477671, 0.9293023), ('Z',)], (64, 39, 43))
        art.path([('M', 2.17762, 0.9293023), ('L', 2.307241, -1.571163), ('L', 2.436861, -1.571163), ('L', 2.436861, 0.9293023), ('Z',)], (64, 39, 43))
        art.path([('M', 0.2592405, -10.5014), ('L', 0.3888608, -13.00186), ('L', 0.518481, -13.00186), ('L', 0.518481, -10.5014), ('Z',)], (64, 39, 43))
        art.path([('M', 1.21843, -10.5014), ('L', 1.348051, -13.00186), ('L', 1.477671, -13.00186), ('L', 1.477671, -10.5014), ('Z',)], (64, 39, 43))
        art.path([('M', 2.17762, -10.5014), ('L', 2.307241, -13.00186), ('L', 2.436861, -13.00186), ('L', 2.436861, -10.5014), ('Z',)], (64, 39, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNootablessPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-nootabless / 1', 'source': 'Environment/Backgrounds/lab_backgrounds-nootabless.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0670241286863271}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.05145729, 0, 0.1029146, 1, (24, 49, 74))
        art.rectangle(0.05145729, 0, 0.02572864, 1, (51, 83, 99))
        art.rectangle(0.6946734, 0, 0.1029146, 1, (24, 49, 74))
        art.rectangle(0.6946734, 0, 0.02572864, 1, (51, 83, 99))
        art.rectangle(0.9776884, 0.7117426, 0.02231156, 0.1235389, (36, 68, 81))
        art.path([('M', 1.003417, 0.8352815), ('L', 2.547136, 0.8352815)], (72, 99, 107), fill=False, stroke_width=0.01952994)
        art.rectangle(0.9776884, 0.5058445, 0.02231156, 0.1235389, (36, 68, 81))
        art.path([('M', 1.003417, 0.6293834), ('L', 2.547136, 0.6293834)], (72, 99, 107), fill=False, stroke_width=0.01952994)
        art.rectangle(0.9776884, 0.2999464, 0.02231156, 0.1235389, (36, 68, 81))
        art.path([('M', 1.003417, 0.4234853), ('L', 2.547136, 0.4234853)], (72, 99, 107), fill=False, stroke_width=0.01952994)
        art.rectangle(0.9776884, 0.09404826, 0.02231156, 0.1235389, (36, 68, 81))
        art.path([('M', 1.003417, 0.2175871), ('L', 2.547136, 0.2175871)], (72, 99, 107), fill=False, stroke_width=0.01952994)
        art.rectangle(0.02572864, 0, 0.02830151, 0.5058445, (117, 142, 121))
        art.rectangle(0.360201, 0, 0.0283015, 0.5058445, (117, 142, 121))
        art.rectangle(0.6946734, 0, 0.0283015, 0.5058445, (117, 142, 121))
        art.rectangle(0, 0.5058445, 1, 0.04117963, (117, 142, 121))
        art.path([('M', 0.2572864, -0.2353887), ('L', 0.3859296, -0.5236461), ('L', 0.5145729, -0.5236461), ('L', 0.5145729, -0.2353887), ('Z',)], (36, 63, 69))
        art.path([('M', 1.209246, -0.2353887), ('L', 1.337889, -0.5236461), ('L', 1.466533, -0.5236461), ('L', 1.466533, -0.2353887), ('Z',)], (36, 63, 69))
        art.path([('M', 2.161206, -0.2353887), ('L', 2.289849, -0.5236461), ('L', 2.418492, -0.5236461), ('L', 2.418492, -0.2353887), ('Z',)], (36, 63, 69))
        art.path([('M', 0.2572864, -1.635496), ('L', 0.3859296, -1.923753), ('L', 0.5145729, -1.923753), ('L', 0.5145729, -1.635496), ('Z',)], (64, 39, 43))
        art.path([('M', 1.209246, -1.635496), ('L', 1.337889, -1.923753), ('L', 1.466533, -1.923753), ('L', 1.466533, -1.635496), ('Z',)], (64, 39, 43))
        art.path([('M', 2.161206, -1.635496), ('L', 2.289849, -1.923753), ('L', 2.418492, -1.923753), ('L', 2.418492, -1.635496), ('Z',)], (64, 39, 43))
        art.path([('M', 0.2572864, -2.953244), ('L', 0.3859296, -3.241501), ('L', 0.5145729, -3.241501), ('L', 0.5145729, -2.953244), ('Z',)], (64, 39, 43))
        art.path([('M', 1.209246, -2.953244), ('L', 1.337889, -3.241501), ('L', 1.466533, -3.241501), ('L', 1.466533, -2.953244), ('Z',)], (64, 39, 43))
        art.path([('M', 2.161206, -2.953244), ('L', 2.289849, -3.241501), ('L', 2.418492, -3.241501), ('L', 2.418492, -2.953244), ('Z',)], (64, 39, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNootablessPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-nootabless / 2', 'source': 'Environment/Backgrounds/lab_backgrounds-nootabless.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6088082901554404}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.8680837, 0, 0.06595813, 1, (24, 49, 74))
        art.rectangle(0.8680837, 0, 0.01648953, 1, (51, 83, 99))
        art.path([('M', -0.005861514, 2.167254), ('L', 0.9835105, 2.167254)], (72, 99, 107), fill=False, stroke_width=0.01536942)
        art.path([('M', -0.005861514, 1.96829), ('L', 0.9835105, 1.96829)], (72, 99, 107), fill=False, stroke_width=0.01536942)
        art.path([('M', -0.005861514, 1.769326), ('L', 0.9835105, 1.769326)], (72, 99, 107), fill=False, stroke_width=0.01536942)
        art.path([('M', -0.005861514, 1.570363), ('L', 0.9835105, 1.570363)], (72, 99, 107), fill=False, stroke_width=0.01536942)
        art.path([('M', -0.484058, 1.132642), ('L', -0.4016103, 0.8540933), ('L', -0.3191626, 0.8540933), ('L', -0.3191626, 1.132642), ('Z',)], (36, 63, 69))
        art.path([('M', 0.1260548, 1.132642), ('L', 0.2085024, 0.8540933), ('L', 0.2909501, 0.8540933), ('L', 0.2909501, 1.132642), ('Z',)], (36, 63, 69))
        art.path([('M', 0.7361675, 1.132642), ('L', 0.8186151, 0.8540933), ('L', 0.9010628, 0.8540933), ('L', 0.9010628, 1.132642), ('Z',)], (36, 63, 69))
        art.rectangle(0.01062802, 0, 0.01813849, 0.4959585, (122, 63, 41))
        art.rectangle(0.2249919, 0, 0.01813848, 0.4959585, (122, 63, 41))
        art.rectangle(0.4393559, 0, 0.01813848, 0.4959585, (122, 63, 41))
        art.rectangle(0.6537198, 0, 0.01813848, 0.4959585, (122, 63, 41))
        art.rectangle(0.8680837, 0, 0.01813848, 0.4959585, (122, 63, 41))
        art.rectangle(0, 0.4959585, 1, 0.03979275, (122, 63, 41))
        art.path([('M', -0.484058, -0.2203109), ('L', -0.4016103, -0.4988601), ('L', -0.3191626, -0.4988601), ('L', -0.3191626, -0.2203109), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1260548, -0.2203109), ('L', 0.2085024, -0.4988601), ('L', 0.2909501, -0.4988601), ('L', 0.2909501, -0.2203109), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7361675, -0.2203109), ('L', 0.8186151, -0.4988601), ('L', 0.9010628, -0.4988601), ('L', 0.9010628, -0.2203109), ('Z',)], (64, 39, 43))
        art.path([('M', -0.484058, -1.493679), ('L', -0.4016103, -1.772228), ('L', -0.3191626, -1.772228), ('L', -0.3191626, -1.493679), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1260548, -1.493679), ('L', 0.2085024, -1.772228), ('L', 0.2909501, -1.772228), ('L', 0.2909501, -1.493679), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7361675, -1.493679), ('L', 0.8186151, -1.772228), ('L', 0.9010628, -1.772228), ('L', 0.9010628, -1.493679), ('Z',)], (64, 39, 43))
        art.rectangle(0.4723349, 0, 0.03297907, 0.9734715, (60, 41, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNootablessPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-nootabless / 3', 'source': 'Environment/Backgrounds/lab_backgrounds-nootabless.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0310880829015545}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.05145729, 0, 0.1029146, 1, (24, 49, 74))
        art.rectangle(0.05145729, 0, 0.02572864, 1, (51, 83, 99))
        art.rectangle(0.6946734, 0, 0.1029146, 1, (24, 49, 74))
        art.rectangle(0.6946734, 0, 0.02572864, 1, (51, 83, 99))
        art.path([('M', 1.003417, 3.493679), ('L', 2.547136, 3.493679)], (72, 99, 107), fill=False, stroke_width=0.01919825)
        art.path([('M', 1.003417, 3.294715), ('L', 2.547136, 3.294715)], (72, 99, 107), fill=False, stroke_width=0.01919825)
        art.path([('M', 1.003417, 3.095751), ('L', 2.547136, 3.095751)], (72, 99, 107), fill=False, stroke_width=0.01919825)
        art.path([('M', 1.003417, 2.896788), ('L', 2.547136, 2.896788)], (72, 99, 107), fill=False, stroke_width=0.01919825)
        art.path([('M', 0.2572864, 2.459067), ('L', 0.3859296, 2.180518), ('L', 0.5145729, 2.180518), ('L', 0.5145729, 2.459067), ('Z',)], (36, 63, 69))
        art.path([('M', 1.209246, 2.459067), ('L', 1.337889, 2.180518), ('L', 1.466533, 2.180518), ('L', 1.466533, 2.459067), ('Z',)], (36, 63, 69))
        art.path([('M', 2.161206, 2.459067), ('L', 2.289849, 2.180518), ('L', 2.418492, 2.180518), ('L', 2.418492, 2.459067), ('Z',)], (36, 63, 69))
        art.path([('M', 0.2572864, 1.106114), ('L', 0.3859296, 0.8275648), ('L', 0.5145729, 0.8275648), ('L', 0.5145729, 1.106114), ('Z',)], (64, 39, 43))
        art.path([('M', 1.209246, 1.106114), ('L', 1.337889, 0.8275648), ('L', 1.466533, 0.8275648), ('L', 1.466533, 1.106114), ('Z',)], (64, 39, 43))
        art.path([('M', 2.161206, 1.106114), ('L', 2.289849, 0.8275648), ('L', 2.418492, 0.8275648), ('L', 2.418492, 1.106114), ('Z',)], (64, 39, 43))
        art.rectangle(0.02572864, 0, 0.02830151, 0.5490155, (122, 63, 41))
        art.rectangle(0.360201, 0, 0.0283015, 0.5490155, (122, 63, 41))
        art.rectangle(0.6946734, 0, 0.0283015, 0.5490155, (122, 63, 41))
        art.rectangle(0, 0.5490155, 1, 0.03979275, (122, 63, 41))
        art.path([('M', 0.2572864, -0.1672539), ('L', 0.3859296, -0.4458031), ('L', 0.5145729, -0.4458031), ('L', 0.5145729, -0.1672539), ('Z',)], (64, 39, 43))
        art.path([('M', 1.209246, -0.1672539), ('L', 1.337889, -0.4458031), ('L', 1.466533, -0.4458031), ('L', 1.466533, -0.1672539), ('Z',)], (64, 39, 43))
        art.path([('M', 2.161206, -0.1672539), ('L', 2.289849, -0.4458031), ('L', 2.418492, -0.4458031), ('L', 2.418492, -0.1672539), ('Z',)], (64, 39, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNootablessPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-nootabless / 4', 'source': 'Environment/Backgrounds/lab_backgrounds-nootabless.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.16877637130801687}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.path([('M', -11.291, 3.512911), ('L', 4.069, 3.512911)], (72, 99, 107), fill=False, stroke_width=0.07728455)
        art.path([('M', -11.291, 3.188861), ('L', 4.069, 3.188861)], (72, 99, 107), fill=False, stroke_width=0.07728455)
        art.path([('M', -11.291, 2.86481), ('L', 4.069, 2.86481)], (72, 99, 107), fill=False, stroke_width=0.07728455)
        art.path([('M', -11.291, 2.540759), ('L', 4.069, 2.540759)], (72, 99, 107), fill=False, stroke_width=0.07728455)
        art.path([('M', -18.715, 1.827848), ('L', -17.435, 1.374177), ('L', -16.155, 1.374177), ('L', -16.155, 1.827848), ('Z',)], (36, 63, 69))
        art.path([('M', -9.243, 1.827848), ('L', -7.963, 1.374177), ('L', -6.683, 1.374177), ('L', -6.683, 1.827848), ('Z',)], (36, 63, 69))
        art.path([('M', 0.229, 1.827848), ('L', 1.509, 1.374177), ('L', 2.789, 1.374177), ('L', 2.789, 1.827848), ('Z',)], (36, 63, 69))
        art.rectangle(0, 0.7908861, 1, 0.06481012, (122, 63, 41))
        art.path([('M', -18.715, -0.3756962), ('L', -17.435, -0.8293671), ('L', -16.155, -0.8293671), ('L', -16.155, -0.3756962), ('Z',)], (64, 39, 43))
        art.path([('M', -9.243, -0.3756962), ('L', -7.963, -0.8293671), ('L', -6.683, -0.8293671), ('L', -6.683, -0.3756962), ('Z',)], (64, 39, 43))
        art.path([('M', 0.229, -0.3756962), ('L', 1.509, -0.8293671), ('L', 2.789, -0.8293671), ('L', 2.789, -0.3756962), ('Z',)], (64, 39, 43))
        art.path([('M', -18.715, -2.44962), ('L', -17.435, -2.903291), ('L', -16.155, -2.903291), ('L', -16.155, -2.44962), ('Z',)], (64, 39, 43))
        art.path([('M', -9.243, -2.44962), ('L', -7.963, -2.903291), ('L', -6.683, -2.903291), ('L', -6.683, -2.44962), ('Z',)], (64, 39, 43))
        art.path([('M', 0.229, -2.44962), ('L', 1.509, -2.903291), ('L', 2.789, -2.903291), ('L', 2.789, -2.44962), ('Z',)], (64, 39, 43))


class ArtEnvironmentBackgroundsLabBackgroundsNootablessPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\lab_backgrounds-nootabless / 5', 'source': 'Environment/Backgrounds/lab_backgrounds-nootabless.png.svg', 'frames': 1, 'animated': False, 'aspect': 8.391891891891891}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (7, 19, 33))
        art.rectangle(0.8680837, 0, 0.06595813, 1, (24, 49, 74))
        art.rectangle(0.8680837, 0, 0.01648953, 1, (51, 83, 99))
        art.path([('M', -0.005861514, 8.048108), ('L', 0.9835105, 8.048108)], (72, 99, 107), fill=False, stroke_width=0.03510227)
        art.path([('M', -0.005861514, 7.01027), ('L', 0.9835105, 7.01027)], (72, 99, 107), fill=False, stroke_width=0.03510227)
        art.path([('M', -0.005861514, 5.972432), ('L', 0.9835105, 5.972432)], (72, 99, 107), fill=False, stroke_width=0.03510227)
        art.path([('M', -0.005861514, 4.934595), ('L', 0.9835105, 4.934595)], (72, 99, 107), fill=False, stroke_width=0.03510227)
        art.path([('M', -0.484058, 2.651351), ('L', -0.4016103, 1.198378), ('L', -0.3191626, 1.198378), ('L', -0.3191626, 2.651351), ('Z',)], (36, 63, 69))
        art.path([('M', 0.1260548, 2.651351), ('L', 0.2085024, 1.198378), ('L', 0.2909501, 1.198378), ('L', 0.2909501, 2.651351), ('Z',)], (36, 63, 69))
        art.path([('M', 0.7361675, 2.651351), ('L', 0.8186151, 1.198378), ('L', 0.9010628, 1.198378), ('L', 0.9010628, 2.651351), ('Z',)], (36, 63, 69))
        art.path([('M', -0.484058, -4.405946), ('L', -0.4016103, -5.858919), ('L', -0.3191626, -5.858919), ('L', -0.3191626, -4.405946), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1260548, -4.405946), ('L', 0.2085024, -5.858919), ('L', 0.2909501, -5.858919), ('L', 0.2909501, -4.405946), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7361675, -4.405946), ('L', 0.8186151, -5.858919), ('L', 0.9010628, -5.858919), ('L', 0.9010628, -4.405946), ('Z',)], (64, 39, 43))
        art.path([('M', -0.484058, -11.04811), ('L', -0.4016103, -12.50108), ('L', -0.3191626, -12.50108), ('L', -0.3191626, -11.04811), ('Z',)], (64, 39, 43))
        art.path([('M', 0.1260548, -11.04811), ('L', 0.2085024, -12.50108), ('L', 0.2909501, -12.50108), ('L', 0.2909501, -11.04811), ('Z',)], (64, 39, 43))
        art.path([('M', 0.7361675, -11.04811), ('L', 0.8186151, -12.50108), ('L', 0.9010628, -12.50108), ('L', 0.9010628, -11.04811), ('Z',)], (64, 39, 43))
        art.rectangle(0.4723349, 0, 0.03297907, 1, (60, 41, 43))


class ArtEnvironmentBackgroundsPixelMountani(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\pixelMountani', 'source': 'Environment/Backgrounds/pixelMountani.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [161, 162, 139]), (0.45, [98, 105, 88]), (1.0, [48, 60, 53])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        art.path([('M', 0.01, 0.08418), ('L', 0.16, 0.27232), ('L', 0.27, 0.46046), ('L', 0.39, 0.66496), ('L', 0.47, 0.83674), ('L', 0.53, 0.894), ('L', 0.61, 0.69768), ('L', 0.68, 0.49318), ('L', 0.84, 0.25596), ('L', 0.99, 0.08418), ('Z',)], (98, 105, 88), gradient=gradient_1, stroke=(53, 68, 57), stroke_width=0.007235468)
        art.path([('M', 0.17, 0.26414), ('L', 0.3, 0.50136), ('L', 0.4, 0.66496), ('L', 0.48, 0.83674), ('L', 0.53, 0.88582), ('L', 0.59, 0.71404), ('L', 0.56, 0.59952), ('L', 0.51, 0.74676), ('L', 0.46, 0.55862), ('L', 0.4, 0.61588), ('L', 0.31, 0.38684), ('Z',)], (216, 214, 188))
        art.path([('M', 0.53, 0.8531), ('L', 0.5, 0.53408), ('L', 0.57, 0.6486), ('L', 0.61, 0.4441), ('L', 0.7, 0.41956), ('L', 0.87, 0.14962), ('L', 0.69, 0.2396), ('L', 0.64, 0.12508), ('L', 0.51, 0.20688), ('L', 0.42, 0.08418), ('L', 0.27, 0.08418), ('L', 0.41, 0.34594), ('L', 0.34, 0.31322), ('L', 0.47, 0.5668), ('Z',)], (87, 97, 81))
        art.path([('M', 0.48, 0.70586), ('L', 0.4, 0.42774), ('L', 0.26, 0.21506), ('M', 0.57, 0.55862), ('L', 0.52, 0.32958), ('L', 0.43, 0.14962), ('M', 0.65, 0.38684), ('L', 0.62, 0.2396), ('L', 0.7, 0.14962)], (166, 156, 118), fill=False, stroke_width=0.0108532)


class ArtEnvironmentBackgroundsTitleSceneBackground(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Backgrounds\\title_scene_background', 'source': 'Environment/Backgrounds/title_scene_background.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [161, 162, 139]), (0.45, [98, 105, 88]), (1.0, [48, 60, 53])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        gradient_2 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_3 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        gradient_4 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.rectangle(0, 0, 1, 0.9394531, (24, 55, 45))
        art.path([('M', 0.01, 0.01878906), ('L', 0.19, 0.300625), ('L', 0.33, 0.5260938), ('L', 0.46, 0.8455078), ('L', 0.53, 0.9112695), ('L', 0.64, 0.6200391), ('L', 0.79, 0.3194141), ('L', 0.99, 0.01878906), ('Z',)], (98, 105, 88), gradient=gradient_1, stroke=(37, 62, 49), stroke_width=0.009692539)
        art.path([('M', 0.19, 0.1221289), ('L', 0.36, 0.4791211), ('L', 0.48, 0.8267187), ('L', 0.53, 0.901875), ('L', 0.58, 0.6764063), ('L', 0.49, 0.7515625), ('L', 0.44, 0.5918555), ('L', 0.38, 0.6482227), ('L', 0.3, 0.3851758), ('Z',)], (216, 217, 190))
        art.path([('M', 0.48, 0.8173242), ('L', 0.39, 0.3194141), ('L', 0.61, 0.5354883), ('L', 0.53, 0.08455078), ('L', 0.76, 0.1503125), ('L', 0.99, 0.009394531), ('L', 0.22, 0.009394531), ('Z',)], (75, 99, 60))
        art.path([('M', 0.01, 0.08887227), ('L', 0.13, 0.09403926), ('L', 0.31, 0.09093906), ('L', 0.47, 0.09610605), ('L', 0.64, 0.09093906), ('L', 0.83, 0.09507266), ('L', 0.99, 0.08887227), ('L', 0.97, 0.004133594), ('L', 0.04, 0.002066797), ('Z',)], (73, 50, 40), gradient=gradient_2, stroke=(43, 42, 32), stroke_width=0.006429303)
        art.path([('M', 0.05, 0.07337129), ('L', 0.11, 0.07647148), ('L', 0.16, 0.07130449), ('L', 0.11, 0.0661375), ('L', 0.05, 0.0682043), ('Z',)], (63, 50, 40))
        art.path([('M', 0.36, 0.05580352), ('L', 0.42, 0.05890371), ('L', 0.47, 0.05373672), ('L', 0.42, 0.04856973), ('L', 0.36, 0.05063652), ('Z',)], (113, 82, 58))
        art.path([('M', 0.67, 0.03823574), ('L', 0.73, 0.04133594), ('L', 0.78, 0.03616895), ('L', 0.73, 0.03100195), ('L', 0.67, 0.03306875), ('Z',)], (63, 50, 40))
        art.path([('M', 0.1, 0.02066797), ('L', 0.16, 0.02376816), ('L', 0.21, 0.01860117), ('L', 0.16, 0.01343418), ('L', 0.1, 0.01550098), ('Z',)], (113, 82, 58))
        art.path([('M', 0.41, 0.06200391), ('L', 0.47, 0.0651041), ('L', 0.52, 0.05993711), ('L', 0.47, 0.05477012), ('L', 0.41, 0.05683691), ('Z',)], (63, 50, 40))
        art.path([('M', 0.72, 0.04443613), ('L', 0.78, 0.04753633), ('L', 0.83, 0.04236934), ('L', 0.78, 0.03720234), ('L', 0.72, 0.03926914), ('Z',)], (113, 82, 58))
        art.path([('M', 0.15, 0.02686836), ('L', 0.21, 0.02996855), ('L', 0.26, 0.02480156), ('L', 0.21, 0.01963457), ('L', 0.15, 0.02170137), ('Z',)], (63, 50, 40))
        art.path([('M', 0.46, 0.0682043), ('L', 0.52, 0.07130449), ('L', 0.57, 0.0661375), ('L', 0.52, 0.06097051), ('L', 0.46, 0.0630373), ('Z',)], (113, 82, 58))
        art.path([('M', 0.77, 0.05063652), ('L', 0.83, 0.05373672), ('L', 0.88, 0.04856973), ('L', 0.83, 0.04340273), ('L', 0.77, 0.04546953), ('Z',)], (63, 50, 40))
        art.path([('M', 0.2, 0.03306875), ('L', 0.26, 0.03616895), ('L', 0.31, 0.03100195), ('L', 0.26, 0.02583496), ('L', 0.2, 0.02790176), ('Z',)], (113, 82, 58))
        art.path([('M', 0.51, 0.01550098), ('L', 0.57, 0.01860117), ('L', 0.62, 0.01343418), ('L', 0.57, 0.008267187), ('L', 0.51, 0.01033398), ('Z',)], (63, 50, 40))
        art.path([('M', 0.82, 0.05683691), ('L', 0.88, 0.05993711), ('L', 0.93, 0.05477012), ('L', 0.88, 0.04960313), ('L', 0.82, 0.05166992), ('Z',)], (113, 82, 58))
        art.path([('M', 0.25, 0.03926914), ('L', 0.31, 0.04236934), ('L', 0.36, 0.03720234), ('L', 0.31, 0.03203535), ('L', 0.25, 0.03410215), ('Z',)], (63, 50, 40))
        art.path([('M', 0.56, 0.02170137), ('L', 0.62, 0.02480156), ('L', 0.67, 0.01963457), ('L', 0.62, 0.01446758), ('L', 0.56, 0.01653437), ('Z',)], (113, 82, 58))
        art.path([('M', 0.87, 0.0630373), ('L', 0.93, 0.0661375), ('L', 0.98, 0.06097051), ('L', 0.93, 0.05580352), ('L', 0.87, 0.05787031), ('Z',)], (63, 50, 40))
        art.path([('M', 0, 0.08680547), ('L', 0.02, 0.09817285), ('L', 0.12, 0.09713945), ('L', 0.2, 0.101273), ('L', 0.35, 0.09713945), ('L', 0.48, 0.101273), ('L', 0.6, 0.09817285), ('L', 0.74, 0.101273), ('L', 0.88, 0.09713945), ('L', 0.99, 0.09920625), ('L', 1, 0.08473867), ('L', 0.91, 0.08783887), ('L', 0.87, 0.07647148), ('L', 0.79, 0.08473867), ('L', 0.7, 0.08060508), ('L', 0.61, 0.08783887), ('L', 0.53, 0.07853828), ('L', 0.41, 0.08577207), ('L', 0.33, 0.07647148), ('L', 0.23, 0.08577207), ('L', 0.13, 0.07957168), ('L', 0.09, 0.08783887), ('Z',)], (82, 125, 50), gradient=gradient_3, stroke=(52, 81, 42), stroke_width=0.003214652)
        art.path([('M', 0.1115, 0.2096859), ('L', 0.3985, 0.2096859), ('C', 0.402366, 0.2096859, 0.4055, 0.2077511, 0.4055, 0.2053645), ('L', 0.4055, 0.1815963), ('C', 0.4055, 0.1792096, 0.402366, 0.1772748, 0.3985, 0.1772748), ('L', 0.1115, 0.1772748), ('C', 0.107634, 0.1772748, 0.1045, 0.1792096, 0.1045, 0.1815963), ('L', 0.1045, 0.2053645), ('C', 0.1045, 0.2077511, 0.107634, 0.2096859, 0.1115, 0.2096859), ('Z',)], (138, 89, 44), gradient=gradient_4, stroke=(60, 46, 32), stroke_width=0.005500036)
        art.path([('M', 0.1185, 0.1643104), ('L', 0.3915, 0.1643104), ('C', 0.393433, 0.1643104, 0.395, 0.163343, 0.395, 0.1621496), ('L', 0.395, 0.1427029), ('C', 0.395, 0.1415096, 0.393433, 0.1405422, 0.3915, 0.1405422), ('L', 0.1185, 0.1405422), ('C', 0.116567, 0.1405422, 0.115, 0.1415096, 0.115, 0.1427029), ('L', 0.115, 0.1621496), ('C', 0.115, 0.163343, 0.116567, 0.1643104, 0.1185, 0.1643104), ('Z',)], (138, 89, 44), gradient=gradient_4, stroke=(60, 46, 32), stroke_width=0.005500036)
        art.path([('M', 0.129, 0.125417), ('L', 0.3915, 0.125417), ('C', 0.393433, 0.125417, 0.395, 0.1244496, 0.395, 0.1232562), ('L', 0.395, 0.1016488), ('C', 0.395, 0.1004555, 0.393433, 0.09948809, 0.3915, 0.09948809), ('L', 0.129, 0.09948809), ('C', 0.127067, 0.09948809, 0.1255, 0.1004555, 0.1255, 0.1016488), ('L', 0.1255, 0.1232562), ('C', 0.1255, 0.1244496, 0.127067, 0.125417, 0.129, 0.125417), ('Z',)], (138, 89, 44), gradient=gradient_4, stroke=(60, 46, 32), stroke_width=0.005500036)
        art.path([('M', 0.1395, 0.1815963), ('L', 0.1395, 0.0389873), ('M', 0.367, 0.183757), ('L', 0.367, 0.0389873), ('M', 0.15, 0.07788066), ('L', 0.3635, 0.07788066)], (64, 48, 30), fill=False, stroke_width=0.01375009)


class ArtEnvironmentCaveCaveExtened(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\cave extened', 'source': 'Environment/cave/cave extened.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.1754557, 0.293138), ('L', 0.21875, 0.4247005), ('L', 0.3424479, 0.4411458), ('L', 0.3486328, 0.7261979), ('L', 0.4166667, 0.8084245), ('L', 0.6145833, 0.8029427), ('L', 0.7011719, 0.7097526), ('L', 0.7259115, 0.4740365), ('L', 0.7815755, 0.3698828), ('L', 0.7815755, 0.2766927), ('Z',)], (96, 83, 54), gradient=gradient_1)
        art.path([('M', 0.3524674, 0.5946354), ('L', 0.3735579, 0.6760397), ('Q', 0.3831445, 0.7155085, 0.4157389, 0.7253757), ('L', 0.4483333, 0.7747116), ('L', 0.4905143, 0.7623776), ('L', 0.5173568, 0.6933073), ('L', 0.5384473, 0.6193034), ('L', 0.5288607, 0.5601003), ('L', 0.4598372, 0.5452995), ('L', 0.3773926, 0.5551667), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003262158)
        art.path([('M', 0.3735579, 0.6760397), ('L', 0.4157389, 0.7253757), ('L', 0.4483333, 0.7747116), ('L', 0.4617546, 0.7081081), ('L', 0.4291602, 0.6489049), ('L', 0.3850618, 0.6217702), ('Z',)], (155, 137, 96))
        art.path([('M', 0.4617546, 0.7081081), ('L', 0.4905143, 0.7623776), ('L', 0.5173568, 0.6933073), ('L', 0.494349, 0.6291706), ('L', 0.4444987, 0.599569), ('L', 0.4291602, 0.6489049), ('Z',)], (116, 106, 73))
        art.path([('M', 0.494349, 0.6291706), ('L', 0.5384473, 0.6193034), ('L', 0.5288607, 0.5601003), ('L', 0.4598372, 0.5452995), ('L', 0.4444987, 0.599569), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4157389, 0.7253757), ('L', 0.4291602, 0.6489049), ('L', 0.4444987, 0.599569), ('M', 0.4617546, 0.7081081), ('L', 0.494349, 0.6291706)], (75, 69, 46), fill=False, stroke_width=0.002827204)
        art.path([('M', 0.5133984, 0.5858646), ('L', 0.5351693, 0.6708868), ('Q', 0.5450651, 0.7121098, 0.5787109, 0.7224155), ('L', 0.6123568, 0.7739441), ('L', 0.6558984, 0.761062), ('L', 0.6836068, 0.6889219), ('L', 0.7053776, 0.6116289), ('L', 0.6954818, 0.5497945), ('L', 0.6242318, 0.5343359), ('L', 0.5391276, 0.5446417), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003387208)
        art.path([('M', 0.5351693, 0.6708868), ('L', 0.5787109, 0.7224155), ('L', 0.6123568, 0.7739441), ('L', 0.6262109, 0.7043805), ('L', 0.5925651, 0.6425461), ('L', 0.5470443, 0.6142053), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6262109, 0.7043805), ('L', 0.6558984, 0.761062), ('L', 0.6836068, 0.6889219), ('L', 0.6598568, 0.6219346), ('L', 0.6083984, 0.5910174), ('L', 0.5925651, 0.6425461), ('Z',)], (116, 106, 73))
        art.path([('M', 0.6598568, 0.6219346), ('L', 0.7053776, 0.6116289), ('L', 0.6954818, 0.5497945), ('L', 0.6242318, 0.5343359), ('L', 0.6083984, 0.5910174), ('Z',)], (75, 73, 49))
        art.path([('M', 0.5787109, 0.7224155), ('L', 0.5925651, 0.6425461), ('L', 0.6083984, 0.5910174), ('M', 0.6262109, 0.7043805), ('L', 0.6598568, 0.6219346)], (75, 69, 46), fill=False, stroke_width=0.00293558)
        art.path([('M', 0.2173893, 0.3380885), ('L', 0.2439225, 0.4213018), ('Q', 0.2559831, 0.4616477, 0.2969889, 0.4717341), ('L', 0.3379948, 0.5221664), ('L', 0.3910612, 0.5095583), ('L', 0.4248307, 0.4389531), ('L', 0.4513639, 0.3633047), ('L', 0.4393034, 0.3027859), ('L', 0.3524674, 0.2876563), ('L', 0.2487467, 0.2977427), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003699381)
        art.path([('M', 0.2439225, 0.4213018), ('L', 0.2969889, 0.4717341), ('L', 0.3379948, 0.5221664), ('L', 0.3548796, 0.4540828), ('L', 0.3138737, 0.3935641), ('L', 0.2583952, 0.3658263), ('Z',)], (155, 137, 96))
        art.path([('M', 0.3548796, 0.4540828), ('L', 0.3910612, 0.5095583), ('L', 0.4248307, 0.4389531), ('L', 0.3958854, 0.3733911), ('L', 0.3331706, 0.3431318), ('L', 0.3138737, 0.3935641), ('Z',)], (116, 106, 73))
        art.path([('M', 0.3958854, 0.3733911), ('L', 0.4513639, 0.3633047), ('L', 0.4393034, 0.3027859), ('L', 0.3524674, 0.2876563), ('L', 0.3331706, 0.3431318), ('Z',)], (75, 73, 49))
        art.path([('M', 0.2969889, 0.4717341), ('L', 0.3138737, 0.3935641), ('L', 0.3331706, 0.3431318), ('M', 0.3548796, 0.4540828), ('L', 0.3958854, 0.3733911)], (75, 69, 46), fill=False, stroke_width=0.003206131)
        art.path([('M', 0.3841341, 0.3391849), ('L', 0.4093066, 0.4332521), ('Q', 0.4207487, 0.4788604, 0.4596517, 0.4902625), ('L', 0.4985547, 0.5472729), ('L', 0.5488997, 0.5330203), ('L', 0.5809375, 0.4532057), ('L', 0.60611, 0.3676901), ('L', 0.594668, 0.2992776), ('L', 0.5122852, 0.2821745), ('L', 0.4138835, 0.2935766), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003831073)
        art.path([('M', 0.4093066, 0.4332521), ('L', 0.4596517, 0.4902625), ('L', 0.4985547, 0.5472729), ('L', 0.5145736, 0.4703089), ('L', 0.4756706, 0.4018964), ('L', 0.4230371, 0.3705406), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5145736, 0.4703089), ('L', 0.5488997, 0.5330203), ('L', 0.5809375, 0.4532057), ('L', 0.5534766, 0.3790922), ('L', 0.4939779, 0.3448859), ('L', 0.4756706, 0.4018964), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5534766, 0.3790922), ('L', 0.60611, 0.3676901), ('L', 0.594668, 0.2992776), ('L', 0.5122852, 0.2821745), ('L', 0.4939779, 0.3448859), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4596517, 0.4902625), ('L', 0.4756706, 0.4018964), ('L', 0.4939779, 0.3448859), ('M', 0.5145736, 0.4703089), ('L', 0.5534766, 0.3790922)], (75, 69, 46), fill=False, stroke_width=0.003320263)
        art.path([('M', 0.5991211, 0.3556302), ('L', 0.6161296, 0.4406525), ('Q', 0.6238607, 0.4818754, 0.6501465, 0.4921811), ('L', 0.6764323, 0.5437098), ('L', 0.7104492, 0.5308276), ('L', 0.7320964, 0.4586875), ('L', 0.7491048, 0.3813945), ('L', 0.7413737, 0.3195602), ('L', 0.6857096, 0.3041016), ('L', 0.619222, 0.3144073), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002993897)
        art.path([('M', 0.6161296, 0.4406525), ('L', 0.6501465, 0.4921811), ('L', 0.6764323, 0.5437098), ('L', 0.6872559, 0.4741461), ('L', 0.6609701, 0.4123117), ('L', 0.6254069, 0.383971), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6872559, 0.4741461), ('L', 0.7104492, 0.5308276), ('L', 0.7320964, 0.4586875), ('L', 0.7135417, 0.3917003), ('L', 0.6733398, 0.3607831), ('L', 0.6609701, 0.4123117), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7135417, 0.3917003), ('L', 0.7491048, 0.3813945), ('L', 0.7413737, 0.3195602), ('L', 0.6857096, 0.3041016), ('L', 0.6733398, 0.3607831), ('Z',)], (75, 73, 49))
        art.path([('M', 0.6501465, 0.4921811), ('L', 0.6609701, 0.4123117), ('L', 0.6733398, 0.3607831), ('M', 0.6872559, 0.4741461), ('L', 0.7135417, 0.3917003)], (75, 69, 46), fill=False, stroke_width=0.002594711)
        art.path([('M', 0.3424479, 0.6933073), ('L', 0.3610026, 0.7755339), ('L', 0.4290365, 0.819388), ('L', 0.6022135, 0.8139063), ('L', 0.6764323, 0.7590885), ('L', 0.7135417, 0.6823438), ('L', 0.633138, 0.6878255), ('L', 0.5960286, 0.7316797), ('L', 0.515625, 0.7152344), ('L', 0.4599609, 0.7536068), ('L', 0.398112, 0.6823438), ('Z',), ('M', 0.2063802, 0.4411458), ('L', 0.2929688, 0.5452995), ('L', 0.4042969, 0.5617448), ('L', 0.5218099, 0.5398177), ('L', 0.5898438, 0.4685547), ('L', 0.5094401, 0.4466276), ('L', 0.4352214, 0.4904818), ('L', 0.3486328, 0.4685547), ('L', 0.280599, 0.4904818), ('Z',)], (104, 116, 58))
        art.path([('M', 0.6455078, 0.7261979), ('L', 0.6826172, 0.6549349), ('L', 0.6578776, 0.5124089), ('L', 0.6207682, 0.605599), ('L', 0.6083984, 0.4795182), ('L', 0.5836589, 0.6494531), ('Z',), ('M', 0.5032552, 0.485), ('L', 0.5465495, 0.4466276), ('L', 0.5341797, 0.342474), ('L', 0.4970703, 0.4082552), ('L', 0.4723307, 0.3095833), ('L', 0.4599609, 0.4521094), ('Z',)], (98, 113, 58))


class ArtEnvironmentCaveCaveLayersPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\cave layers / 1', 'source': 'Environment/cave/cave layers.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.3764705882352941}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        gradient_2 = {'stops': [(0.0, [33, 28, 20]), (1.0, [71, 56, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.01, 0.01995294), ('L', 0.04, 0.3292235), ('L', 0.12, 0.6085647), ('L', 0.24, 0.8280471), ('L', 0.43, 0.9577412), ('L', 0.66, 0.9776941), ('L', 0.85, 0.848), ('L', 0.96, 0.5686588), ('L', 1, 0.2394353), ('L', 0.99, 0), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(58, 52, 37), stroke_width=0.009988228)
        art.path([('M', 0.19, 0.009976471), ('L', 0.2, 0.2992941), ('Q', 0.21, 0.5786353, 0.39, 0.6784), ('Q', 0.56, 0.7881412, 0.73, 0.6684235), ('Q', 0.86, 0.5088, 0.85, 0.2394353), ('L', 0.88, 0), ('Z',)], (71, 56, 35), gradient=gradient_2)
        art.path([('M', 0.1072342, 0.1292796), ('L', 0.1136404, 0.2259521), ('Q', 0.1162492, 0.2727714, 0.140397, 0.2869399), ('L', 0.1596946, 0.3471457), ('L', 0.1940295, 0.3362004), ('L', 0.2234022, 0.2578251), ('L', 0.2489058, 0.173226), ('L', 0.248722, 0.103388), ('L', 0.1968367, 0.08049279), ('L', 0.1314775, 0.08527587), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003124815)
        art.path([('M', 0.1136404, 0.2259521), ('L', 0.140397, 0.2869399), ('L', 0.1596946, 0.3471457), ('L', 0.1783217, 0.2705528), ('L', 0.1602366, 0.1988378), ('L', 0.12926, 0.1635894), ('Z',)], (155, 137, 96))
        art.path([('M', 0.1783217, 0.2705528), ('L', 0.1940295, 0.3362004), ('L', 0.2234022, 0.2578251), ('L', 0.2133822, 0.1811375), ('L', 0.1782335, 0.1425426), ('L', 0.1602366, 0.1988378), ('Z',)], (116, 106, 73))
        art.path([('M', 0.2133822, 0.1811375), ('L', 0.2489058, 0.173226), ('L', 0.248722, 0.103388), ('L', 0.1968367, 0.08049279), ('L', 0.1782335, 0.1425426), ('Z',)], (75, 73, 49))
        art.path([('M', 0.140397, 0.2869399), ('L', 0.1602366, 0.1988378), ('L', 0.1782335, 0.1425426), ('M', 0.1783217, 0.2705528), ('L', 0.2133822, 0.1811375)], (75, 69, 46), fill=False, stroke_width=0.002708173)
        art.path([('M', 0.1351037, 0.4041657), ('L', 0.1373183, 0.48878), ('Q', 0.1378051, 0.5296807, 0.1656573, 0.5457862), ('L', 0.1851931, 0.6009257), ('L', 0.2265266, 0.5969415), ('L', 0.2657297, 0.5338593), ('L', 0.3006904, 0.4647779), ('L', 0.3043618, 0.4043603), ('L', 0.2440965, 0.3762816), ('L', 0.1663088, 0.3699856), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003178235)
        art.path([('M', 0.1373183, 0.48878), ('L', 0.1656573, 0.5457862), ('L', 0.1851931, 0.6009257), ('L', 0.2115518, 0.5376696), ('L', 0.1940952, 0.4727717), ('L', 0.1593174, 0.4373486), ('Z',)], (155, 137, 96))
        art.path([('M', 0.2115518, 0.5376696), ('L', 0.2265266, 0.5969415), ('L', 0.2657297, 0.5338593), ('L', 0.258116, 0.465949), ('L', 0.2185761, 0.4269663), ('L', 0.1940952, 0.4727717), ('Z',)], (116, 106, 73))
        art.path([('M', 0.258116, 0.465949), ('L', 0.3006904, 0.4647779), ('L', 0.3043618, 0.4043603), ('L', 0.2440965, 0.3762816), ('L', 0.2185761, 0.4269663), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1656573, 0.5457862), ('L', 0.1940952, 0.4727717), ('L', 0.2185761, 0.4269663), ('M', 0.2115518, 0.5376696), ('L', 0.258116, 0.465949)], (75, 69, 46), fill=False, stroke_width=0.00275447)
        art.path([('M', 0.2666905, 0.607033), ('L', 0.2614044, 0.6856945), ('Q', 0.258215, 0.723606, 0.2870179, 0.7438322), ('L', 0.3032346, 0.7985577), ('L', 0.3485143, 0.8027901), ('L', 0.3968518, 0.7519703), ('L', 0.4411244, 0.6947908), ('L', 0.450607, 0.6396297), ('L', 0.387669, 0.6021249), ('L', 0.3037088, 0.5814052), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003213354)
        art.path([('M', 0.2614044, 0.6856945), ('L', 0.2870179, 0.7438322), ('L', 0.3032346, 0.7985577), ('L', 0.3376297, 0.7451171), ('L', 0.3245597, 0.6817668), ('L', 0.2899869, 0.6423526), ('Z',)], (155, 137, 96))
        art.path([('M', 0.3376297, 0.7451171), ('L', 0.3485143, 0.8027901), ('L', 0.3968518, 0.7519703), ('L', 0.3947519, 0.6877197), ('L', 0.3553277, 0.644102), ('L', 0.3245597, 0.6817668), ('Z',)], (116, 106, 73))
        art.path([('M', 0.3947519, 0.6877197), ('L', 0.4411244, 0.6947908), ('L', 0.450607, 0.6396297), ('L', 0.387669, 0.6021249), ('L', 0.3553277, 0.644102), ('Z',)], (75, 73, 49))
        art.path([('M', 0.2870179, 0.7438322), ('L', 0.3245597, 0.6817668), ('L', 0.3553277, 0.644102), ('M', 0.3376297, 0.7451171), ('L', 0.3947519, 0.6877197)], (75, 69, 46), fill=False, stroke_width=0.002784907)
        art.path([('M', 0.3804631, 0.7774798), ('L', 0.3990706, 0.842328), ('Q', 0.4073299, 0.8736896, 0.4454213, 0.8853076), ('L', 0.480335, 0.9270879), ('L', 0.5316509, 0.9229389), ('L', 0.5692354, 0.8735127), ('L', 0.6003549, 0.8195967), ('L', 0.5936844, 0.773154), ('L', 0.5125296, 0.7532085), ('L', 0.413377, 0.7504355), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003131991)
        art.path([('M', 0.3990706, 0.842328), ('L', 0.4454213, 0.8853076), ('L', 0.480335, 0.9270879), ('L', 0.5017092, 0.877868), ('L', 0.4675899, 0.828547), ('L', 0.4171643, 0.8022939), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5017092, 0.877868), ('L', 0.5316509, 0.9229389), ('L', 0.5692354, 0.8735127), ('L', 0.5469503, 0.8216207), ('L', 0.4898611, 0.7927629), ('L', 0.4675899, 0.828547), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5469503, 0.8216207), ('L', 0.6003549, 0.8195967), ('L', 0.5936844, 0.773154), ('L', 0.5125296, 0.7532085), ('L', 0.4898611, 0.7927629), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4454213, 0.8853076), ('L', 0.4675899, 0.828547), ('L', 0.4898611, 0.7927629), ('M', 0.5017092, 0.877868), ('L', 0.5469503, 0.8216207)], (75, 69, 46), fill=False, stroke_width=0.002714392)
        art.path([('M', 0.5620895, 0.7890837), ('L', 0.5952394, 0.8509275), ('Q', 0.6105859, 0.8810143, 0.6487353, 0.8837249), ('L', 0.6913382, 0.9180496), ('L', 0.7378755, 0.9014501), ('L', 0.7605821, 0.8418491), ('L', 0.7761962, 0.7792128), ('L', 0.7586229, 0.7333191), ('L', 0.6785236, 0.7324604), ('L', 0.5859576, 0.7534987), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003142723)
        art.path([('M', 0.5952394, 0.8509275), ('L', 0.6487353, 0.8837249), ('L', 0.6913382, 0.9180496), ('L', 0.699073, 0.8625628), ('L', 0.6553567, 0.8203346), ('L', 0.6021873, 0.8056255), ('Z',)], (155, 137, 96))
        art.path([('M', 0.699073, 0.8625628), ('L', 0.7378755, 0.9014501), ('L', 0.7605821, 0.8418491), ('L', 0.727202, 0.7941419), ('L', 0.6672185, 0.7783734), ('L', 0.6553567, 0.8203346), ('Z',)], (116, 106, 73))
        art.path([('M', 0.727202, 0.7941419), ('L', 0.7761962, 0.7792128), ('L', 0.7586229, 0.7333191), ('L', 0.6785236, 0.7324604), ('L', 0.6672185, 0.7783734), ('Z',)], (75, 73, 49))
        art.path([('M', 0.6487353, 0.8837249), ('L', 0.6553567, 0.8203346), ('L', 0.6672185, 0.7783734), ('M', 0.699073, 0.8625628), ('L', 0.727202, 0.7941419)], (75, 69, 46), fill=False, stroke_width=0.002723693)
        art.path([('M', 0.7200079, 0.6288434), ('L', 0.7521767, 0.7034171), ('Q', 0.7672157, 0.7396722, 0.7973437, 0.7440974), ('L', 0.8341397, 0.7862504), ('L', 0.8688877, 0.7679813), ('L', 0.880657, 0.6978349), ('L', 0.8865703, 0.623856), ('L', 0.8681973, 0.568737), ('L', 0.8054265, 0.5651914), ('L', 0.7351041, 0.5872872), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003026285)
        art.path([('M', 0.7521767, 0.7034171), ('L', 0.7973437, 0.7440974), ('L', 0.8341397, 0.7862504), ('L', 0.8346065, 0.7205234), ('L', 0.7961434, 0.6689386), ('L', 0.7530532, 0.6497745), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8346065, 0.7205234), ('L', 0.8688877, 0.7679813), ('L', 0.880657, 0.6978349), ('L', 0.8497313, 0.6400615), ('L', 0.8012017, 0.619423), ('L', 0.7961434, 0.6689386), ('Z',)], (116, 106, 73))
        art.path([('M', 0.8497313, 0.6400615), ('L', 0.8865703, 0.623856), ('L', 0.8681973, 0.568737), ('L', 0.8054265, 0.5651914), ('L', 0.8012017, 0.619423), ('Z',)], (75, 73, 49))
        art.path([('M', 0.7973437, 0.7440974), ('L', 0.7961434, 0.6689386), ('L', 0.8012017, 0.619423), ('M', 0.8346065, 0.7205234), ('L', 0.8497313, 0.6400615)], (75, 69, 46), fill=False, stroke_width=0.00262278)
        art.path([('M', 0.8628102, 0.3782174), ('L', 0.868715, 0.4745723), ('Q', 0.8711463, 0.5212522, 0.8921512, 0.5347025), ('L', 0.909112, 0.5942674), ('L', 0.9388669, 0.5823434), ('L', 0.9640747, 0.5032252), ('L', 0.9859029, 0.4180036), ('L', 0.9854936, 0.3482664), ('L', 0.9403882, 0.3269041), ('L', 0.88369, 0.3335722), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002909045)
        art.path([('M', 0.868715, 0.4745723), ('L', 0.8921512, 0.5347025), ('L', 0.909112, 0.5942674), ('L', 0.9250017, 0.5172401), ('L', 0.9090518, 0.4461465), ('L', 0.8820459, 0.4118429), ('Z',)], (155, 137, 96))
        art.path([('M', 0.9250017, 0.5172401), ('L', 0.9388669, 0.5823434), ('L', 0.9640747, 0.5032252), ('L', 0.9551056, 0.4269324), ('L', 0.9244673, 0.3894075), ('L', 0.9090518, 0.4461465), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9551056, 0.4269324), ('L', 0.9859029, 0.4180036), ('L', 0.9854936, 0.3482664), ('L', 0.9403882, 0.3269041), ('L', 0.9244673, 0.3894075), ('Z',)], (75, 73, 49))
        art.path([('M', 0.8921512, 0.5347025), ('L', 0.9090518, 0.4461465), ('L', 0.9244673, 0.3894075), ('M', 0.9250017, 0.5172401), ('L', 0.9551056, 0.4269324)], (75, 69, 46), fill=False, stroke_width=0.002521172)
        art.path([('M', 0.8604545, 0.09795086), ('L', 0.8797434, 0.1925482), ('Q', 0.8886629, 0.2384362, 0.9113397, 0.2488391), ('L', 0.9364449, 0.3054695), ('L', 0.9642469, 0.2895301), ('L', 0.9781722, 0.2076819), ('L', 0.9878994, 0.1202589), ('L', 0.9777657, 0.05125725), ('L', 0.9301192, 0.03636554), ('L', 0.8749029, 0.05084108), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002909045)
        art.path([('M', 0.8797434, 0.1925482), ('L', 0.9113397, 0.2488391), ('L', 0.9364449, 0.3054695), ('L', 0.9414346, 0.2269856), ('L', 0.9157223, 0.1587984), ('L', 0.8841937, 0.1285783), ('Z',)], (155, 137, 96))
        art.path([('M', 0.9414346, 0.2269856), ('L', 0.9642469, 0.2895301), ('L', 0.9781722, 0.2076819), ('L', 0.9586475, 0.1333769), ('L', 0.9230725, 0.1004712), ('L', 0.9157223, 0.1587984), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9586475, 0.1333769), ('L', 0.9878994, 0.1202589), ('L', 0.9777657, 0.05125725), ('L', 0.9301192, 0.03636554), ('L', 0.9230725, 0.1004712), ('Z',)], (75, 73, 49))
        art.path([('M', 0.9113397, 0.2488391), ('L', 0.9157223, 0.1587984), ('L', 0.9230725, 0.1004712), ('M', 0.9414346, 0.2269856), ('L', 0.9586475, 0.1333769)], (75, 69, 46), fill=False, stroke_width=0.002521172)
        art.path([('M', 0, 0.03990588), ('Q', 0.15, 0.1097412, 0.27, 0.05985882), ('Q', 0.39, 0.009976471, 0.52, 0.05985882), ('Q', 0.65, 0.1097412, 0.76, 0.05985882), ('Q', 0.87, 0.009976471, 1, 0.02992941), ('L', 1, 0), ('L', 0, 0), ('Z',)], (104, 84, 55))


class ArtEnvironmentCaveCaveLayersPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\cave layers / 2', 'source': 'Environment/cave/cave layers.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9813953488372092}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0, 0.8280698), ('L', 0.19, 0.9876977), ('L', 0.66, 0.9577674), ('L', 0.76, 0.778186), ('L', 0.58, 0.7283023), ('L', 0.57, 0.4389767), ('L', 0.65, 0.2095116), ('L', 0.89, 0.1197209), ('L', 1, 0), ('L', 0.47, 0.009976744), ('L', 0.36, 0.1296977), ('L', 0.38, 0.4190233), ('L', 0.33, 0.6784186), ('L', 0.13, 0.7682093), ('Z',)], (96, 83, 54), gradient=gradient_1)
        art.path([('M', 0.336, 0.2394419), ('L', 0.369, 0.453443), ('Q', 0.384, 0.5572012, 0.435, 0.5831407), ('L', 0.486, 0.7128384), ('L', 0.552, 0.680414), ('L', 0.594, 0.4988372), ('L', 0.627, 0.3042907), ('L', 0.612, 0.1486535), ('L', 0.504, 0.1097442), ('L', 0.375, 0.1356837), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.006616114)
        art.path([('M', 0.369, 0.453443), ('L', 0.435, 0.5831407), ('L', 0.486, 0.7128384), ('L', 0.507, 0.5377465), ('L', 0.456, 0.3821093), ('L', 0.387, 0.3107756), ('Z',)], (155, 137, 96))
        art.path([('M', 0.507, 0.5377465), ('L', 0.552, 0.680414), ('L', 0.594, 0.4988372), ('L', 0.558, 0.3302302), ('L', 0.48, 0.2524116), ('L', 0.456, 0.3821093), ('Z',)], (116, 106, 73))
        art.path([('M', 0.558, 0.3302302), ('L', 0.627, 0.3042907), ('L', 0.612, 0.1486535), ('L', 0.504, 0.1097442), ('L', 0.48, 0.2524116), ('Z',)], (75, 73, 49))
        art.path([('M', 0.435, 0.5831407), ('L', 0.456, 0.3821093), ('L', 0.48, 0.2524116), ('M', 0.507, 0.5377465), ('L', 0.558, 0.3302302)], (75, 69, 46), fill=False, stroke_width=0.005733966)
        art.path([('M', 0.47, 0.05387442), ('L', 0.525, 0.1427672), ('Q', 0.55, 0.1858667, 0.635, 0.1966416), ('L', 0.72, 0.250516), ('L', 0.83, 0.2370474), ('L', 0.9, 0.1616233), ('L', 0.955, 0.08081163), ('L', 0.93, 0.01616233), ('L', 0.75, -2.220446e-16), ('L', 0.535, 0.01077488), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.00550494)
        art.path([('M', 0.525, 0.1427672), ('L', 0.635, 0.1966416), ('L', 0.72, 0.250516), ('L', 0.755, 0.1777856), ('L', 0.67, 0.1131363), ('L', 0.555, 0.08350535), ('Z',)], (155, 137, 96))
        art.path([('M', 0.755, 0.1777856), ('L', 0.83, 0.2370474), ('L', 0.9, 0.1616233), ('L', 0.84, 0.09158651), ('L', 0.71, 0.05926186), ('L', 0.67, 0.1131363), ('Z',)], (116, 106, 73))
        art.path([('M', 0.84, 0.09158651), ('L', 0.955, 0.08081163), ('L', 0.93, 0.01616233), ('L', 0.75, -2.220446e-16), ('L', 0.71, 0.05926186), ('Z',)], (75, 73, 49))
        art.path([('M', 0.635, 0.1966416), ('L', 0.67, 0.1131363), ('L', 0.71, 0.05926186), ('M', 0.755, 0.1777856), ('L', 0.84, 0.09158651)], (75, 69, 46), fill=False, stroke_width=0.004770948)
        art.path([('M', 0, 0.8280698), ('L', 0.19, 0.9976744), ('L', 0.65, 0.9677442), ('L', 0.76, 0.8081163), ('L', 0.65, 0.7283023), ('L', 0.52, 0.818093), ('L', 0.37, 0.7582326), ('L', 0.22, 0.8480233), ('Z',), ('M', 0.43, 0.1496512), ('L', 0.55, 0.2095116), ('L', 0.74, 0.1396744), ('L', 0.92, 0.04988372), ('L', 0.76, 0.009976744), ('L', 0.61, 0.07981395), ('L', 0.51, 0.009976744), ('Z',)], (93, 113, 53))
        art.path([('M', 0.58, 0.8480233), ('L', 0.64, 0.7083488), ('L', 0.59, 0.508814), ('L', 0.56, 0.6584651), ('L', 0.49, 0.4389767), ('L', 0.5, 0.7482558), ('Z',)], (119, 130, 59))


class ArtEnvironmentCaveMoreCaveAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 1', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.9164733178654292}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        gradient_2 = {'stops': [(0.0, [33, 28, 20]), (1.0, [71, 56, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.01719128, 0.01990719), ('L', 0.04697337, 0.3284687), ('L', 0.1263923, 0.6071694), ('L', 0.2455206, 0.8261485), ('L', 0.4341404, 0.9555452), ('L', 0.6624697, 0.9754524), ('L', 0.8510896, 0.8460557), ('L', 0.9602906, 0.567355), ('L', 1, 0.2388863), ('L', 0.9900726, 0), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(58, 52, 37), stroke_width=0.00994047)
        art.path([('M', 0.1958838, 0.009953596), ('L', 0.2058111, 0.2986079), ('Q', 0.2157385, 0.5773086, 0.394431, 0.6768445), ('Q', 0.5631961, 0.7863341, 0.7319613, 0.666891), ('Q', 0.8610169, 0.5076334, 0.8510896, 0.2388863), ('L', 0.8808717, 0), ('Z',)], (71, 56, 35), gradient=gradient_2)
        art.path([('M', 0.1137192, 0.1289832), ('L', 0.1200789, 0.225434), ('Q', 0.1226687, 0.272146, 0.1466411, 0.286282), ('L', 0.1657985, 0.3463497), ('L', 0.199884, 0.3354295), ('L', 0.2290433, 0.257234), ('L', 0.2543617, 0.1728288), ('L', 0.2541793, 0.103151), ('L', 0.2026708, 0.08030823), ('L', 0.1377863, 0.08508035), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003109874)
        art.path([('M', 0.1200789, 0.225434), ('L', 0.1466411, 0.286282), ('L', 0.1657985, 0.3463497), ('L', 0.1842903, 0.2699325), ('L', 0.1663365, 0.1983819), ('L', 0.135585, 0.1632143), ('Z',)], (155, 137, 96))
        art.path([('M', 0.1842903, 0.2699325), ('L', 0.199884, 0.3354295), ('L', 0.2290433, 0.257234), ('L', 0.2190962, 0.1807222), ('L', 0.1842027, 0.1422158), ('L', 0.1663365, 0.1983819), ('Z',)], (116, 106, 73))
        art.path([('M', 0.2190962, 0.1807222), ('L', 0.2543617, 0.1728288), ('L', 0.2541793, 0.103151), ('L', 0.2026708, 0.08030823), ('L', 0.1842027, 0.1422158), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1466411, 0.286282), ('L', 0.1663365, 0.1983819), ('L', 0.1842027, 0.1422158), ('M', 0.1842903, 0.2699325), ('L', 0.2190962, 0.1807222)], (75, 69, 46), fill=False, stroke_width=0.002695224)
        art.path([('M', 0.1413862, 0.4032391), ('L', 0.1435847, 0.4876593), ('Q', 0.1440681, 0.5284662, 0.1717179, 0.5445348), ('L', 0.1911118, 0.5995479), ('L', 0.2321451, 0.5955728), ('L', 0.2710634, 0.5326353), ('L', 0.3057702, 0.4637122), ('L', 0.3094149, 0.4034332), ('L', 0.2495874, 0.3754189), ('L', 0.1723647, 0.3691373), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003163038)
        art.path([('M', 0.1435847, 0.4876593), ('L', 0.1717179, 0.5445348), ('L', 0.1911118, 0.5995479), ('L', 0.217279, 0.5364368), ('L', 0.1999492, 0.4716877), ('L', 0.1654241, 0.4363459), ('Z',)], (155, 137, 96))
        art.path([('M', 0.217279, 0.5364368), ('L', 0.2321451, 0.5955728), ('L', 0.2710634, 0.5326353), ('L', 0.263505, 0.4648807), ('L', 0.2242523, 0.4259873), ('L', 0.1999492, 0.4716877), ('Z',)], (116, 106, 73))
        art.path([('M', 0.263505, 0.4648807), ('L', 0.3057702, 0.4637122), ('L', 0.3094149, 0.4034332), ('L', 0.2495874, 0.3754189), ('L', 0.2242523, 0.4259873), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1717179, 0.5445348), ('L', 0.1999492, 0.4716877), ('L', 0.2242523, 0.4259873), ('M', 0.217279, 0.5364368), ('L', 0.263505, 0.4648807)], (75, 69, 46), fill=False, stroke_width=0.0027413)
        art.path([('M', 0.2720172, 0.6056411), ('L', 0.2667695, 0.6841224), ('Q', 0.2636032, 0.7219469, 0.292197, 0.7421267), ('L', 0.3082958, 0.7967267), ('L', 0.3532466, 0.8009494), ('L', 0.401233, 0.7502462), ('L', 0.445184, 0.6931978), ('L', 0.4545977, 0.6381631), ('L', 0.3921169, 0.6007444), ('L', 0.3087666, 0.5800722), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.00319799)
        art.path([('M', 0.2667695, 0.6841224), ('L', 0.292197, 0.7421267), ('L', 0.3082958, 0.7967267), ('L', 0.3424411, 0.7434086), ('L', 0.329466, 0.6802036), ('L', 0.2951444, 0.6408798), ('Z',)], (155, 137, 96))
        art.path([('M', 0.3424411, 0.7434086), ('L', 0.3532466, 0.8009494), ('L', 0.401233, 0.7502462), ('L', 0.3991484, 0.6861429), ('L', 0.3600105, 0.6426252), ('L', 0.329466, 0.6802036), ('Z',)], (116, 106, 73))
        art.path([('M', 0.3991484, 0.6861429), ('L', 0.445184, 0.6931978), ('L', 0.4545977, 0.6381631), ('L', 0.3921169, 0.6007444), ('L', 0.3600105, 0.6426252), ('Z',)], (75, 73, 49))
        art.path([('M', 0.292197, 0.7421267), ('L', 0.329466, 0.6802036), ('L', 0.3600105, 0.6426252), ('M', 0.3424411, 0.7434086), ('L', 0.3991484, 0.6861429)], (75, 69, 46), fill=False, stroke_width=0.002771591)
        art.path([('M', 0.3849634, 0.7756972), ('L', 0.4034357, 0.8403967), ('Q', 0.411635, 0.8716863, 0.4494497, 0.8832777), ('L', 0.4841099, 0.9249623), ('L', 0.5350529, 0.9208228), ('L', 0.5723644, 0.8715099), ('L', 0.6032579, 0.8177175), ('L', 0.5966359, 0.7713813), ('L', 0.5160706, 0.7514815), ('L', 0.4176382, 0.7487149), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003117015)
        art.path([('M', 0.4034357, 0.8403967), ('L', 0.4494497, 0.8832777), ('L', 0.4841099, 0.9249623), ('L', 0.5053287, 0.8758552), ('L', 0.4714572, 0.8266473), ('L', 0.421398, 0.8004544), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5053287, 0.8758552), ('L', 0.5350529, 0.9208228), ('L', 0.5723644, 0.8715099), ('L', 0.5502412, 0.8197369), ('L', 0.4935667, 0.7909452), ('L', 0.4714572, 0.8266473), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5502412, 0.8197369), ('L', 0.6032579, 0.8177175), ('L', 0.5966359, 0.7713813), ('L', 0.5160706, 0.7514815), ('L', 0.4935667, 0.7909452), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4494497, 0.8832777), ('L', 0.4714572, 0.8266473), ('L', 0.4935667, 0.7909452), ('M', 0.5053287, 0.8758552), ('L', 0.5502412, 0.8197369)], (75, 69, 46), fill=False, stroke_width=0.002701413)
        art.path([('M', 0.5652704, 0.7872745), ('L', 0.5981795, 0.8489765), ('Q', 0.6134146, 0.8789942, 0.6512869, 0.8816987), ('L', 0.6935803, 0.9159447), ('L', 0.7397795, 0.8993833), ('L', 0.7623212, 0.8399189), ('L', 0.7778218, 0.7774262), ('L', 0.7603762, 0.7316377), ('L', 0.6808588, 0.730781), ('L', 0.5889652, 0.7517711), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003127696)
        art.path([('M', 0.5981795, 0.8489765), ('L', 0.6512869, 0.8816987), ('L', 0.6935803, 0.9159447), ('L', 0.7012589, 0.8605851), ('L', 0.6578602, 0.8184537), ('L', 0.605077, 0.8037784), ('Z',)], (155, 137, 96))
        art.path([('M', 0.7012589, 0.8605851), ('L', 0.7397795, 0.8993833), ('L', 0.7623212, 0.8399189), ('L', 0.7291836, 0.7923211), ('L', 0.6696358, 0.7765887), ('L', 0.6578602, 0.8184537), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7291836, 0.7923211), ('L', 0.7778218, 0.7774262), ('L', 0.7603762, 0.7316377), ('L', 0.6808588, 0.730781), ('L', 0.6696358, 0.7765887), ('Z',)], (75, 73, 49))
        art.path([('M', 0.6512869, 0.8816987), ('L', 0.6578602, 0.8184537), ('L', 0.6696358, 0.7765887), ('M', 0.7012589, 0.8605851), ('L', 0.7291836, 0.7923211)], (75, 69, 46), fill=False, stroke_width=0.00271067)
        art.path([('M', 0.7220417, 0.6274016), ('L', 0.7539769, 0.7018042), ('Q', 0.7689066, 0.7379762, 0.7988157, 0.7423914), ('L', 0.8353445, 0.7844476), ('L', 0.8698401, 0.7662205), ('L', 0.8815239, 0.6962348), ('L', 0.8873942, 0.6224256), ('L', 0.8691547, 0.567433), ('L', 0.8068398, 0.5638955), ('L', 0.7370282, 0.5859406), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003011815)
        art.path([('M', 0.7539769, 0.7018042), ('L', 0.7988157, 0.7423914), ('L', 0.8353445, 0.7844476), ('L', 0.8358079, 0.7188714), ('L', 0.7976242, 0.6674048), ('L', 0.754847, 0.6482847), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8358079, 0.7188714), ('L', 0.8698401, 0.7662205), ('L', 0.8815239, 0.6962348), ('L', 0.8508228, 0.638594), ('L', 0.8026458, 0.6180028), ('L', 0.7976242, 0.6674048), ('Z',)], (116, 106, 73))
        art.path([('M', 0.8508228, 0.638594), ('L', 0.8873942, 0.6224256), ('L', 0.8691547, 0.567433), ('L', 0.8068398, 0.5638955), ('L', 0.8026458, 0.6180028), ('Z',)], (75, 73, 49))
        art.path([('M', 0.7988157, 0.7423914), ('L', 0.7976242, 0.6674048), ('L', 0.8026458, 0.6180028), ('M', 0.8358079, 0.7188714), ('L', 0.8508228, 0.638594)], (75, 69, 46), fill=False, stroke_width=0.002610239)
        art.path([('M', 0.8638068, 0.3773502), ('L', 0.8696687, 0.4734842), ('Q', 0.8720822, 0.520057, 0.8929346, 0.5334765), ('L', 0.9097722, 0.5929049), ('L', 0.939311, 0.5810081), ('L', 0.9643357, 0.5020714), ('L', 0.9860053, 0.4170452), ('L', 0.985599, 0.3474679), ('L', 0.9408213, 0.3261545), ('L', 0.8845348, 0.3328074), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002895135)
        art.path([('M', 0.8696687, 0.4734842), ('L', 0.8929346, 0.5334765), ('L', 0.9097722, 0.5929049), ('L', 0.9255465, 0.5160542), ('L', 0.9097125, 0.4451236), ('L', 0.8829027, 0.4108986), ('Z',)], (155, 137, 96))
        art.path([('M', 0.9255465, 0.5160542), ('L', 0.939311, 0.5810081), ('L', 0.9643357, 0.5020714), ('L', 0.9554318, 0.4259535), ('L', 0.9250159, 0.3885146), ('L', 0.9097125, 0.4451236), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9554318, 0.4259535), ('L', 0.9860053, 0.4170452), ('L', 0.985599, 0.3474679), ('L', 0.9408213, 0.3261545), ('L', 0.9250159, 0.3885146), ('Z',)], (75, 73, 49))
        art.path([('M', 0.8929346, 0.5334765), ('L', 0.9097125, 0.4451236), ('L', 0.9250159, 0.3885146), ('M', 0.9255465, 0.5160542), ('L', 0.9554318, 0.4259535)], (75, 69, 46), fill=False, stroke_width=0.002509117)
        art.path([('M', 0.8614681, 0.09772627), ('L', 0.880617, 0.1921067), ('Q', 0.8894717, 0.2378895, 0.9119838, 0.2482686), ('L', 0.9369066, 0.3047691), ('L', 0.9645066, 0.2888663), ('L', 0.9783308, 0.2072057), ('L', 0.9879873, 0.1199832), ('L', 0.9779273, 0.05113972), ('L', 0.9306268, 0.03628216), ('L', 0.8758116, 0.05072451), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002895135)
        art.path([('M', 0.880617, 0.1921067), ('L', 0.9119838, 0.2482686), ('L', 0.9369066, 0.3047691), ('L', 0.94186, 0.2264652), ('L', 0.9163345, 0.1584343), ('L', 0.8850349, 0.1282835), ('Z',)], (155, 137, 96))
        art.path([('M', 0.94186, 0.2264652), ('L', 0.9645066, 0.2888663), ('L', 0.9783308, 0.2072057), ('L', 0.9589479, 0.1330711), ('L', 0.9236313, 0.1002408), ('L', 0.9163345, 0.1584343), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9589479, 0.1330711), ('L', 0.9879873, 0.1199832), ('L', 0.9779273, 0.05113972), ('L', 0.9306268, 0.03628216), ('L', 0.9236313, 0.1002408), ('Z',)], (75, 73, 49))
        art.path([('M', 0.9119838, 0.2482686), ('L', 0.9163345, 0.1584343), ('L', 0.9236313, 0.1002408), ('M', 0.94186, 0.2264652), ('L', 0.9589479, 0.1330711)], (75, 69, 46), fill=False, stroke_width=0.002509117)
        art.path([('M', 0.007263923, 0.03981439), ('Q', 0.1561743, 0.1094896, 0.2753027, 0.05972158), ('Q', 0.394431, 0.009953596, 0.5234867, 0.05972158), ('Q', 0.6525424, 0.1094896, 0.7617433, 0.05972158), ('Q', 0.8709443, 0.009953596, 1, 0.02986079), ('L', 1, 0), ('L', 0.007263923, 0), ('Z',)], (104, 84, 55))
        art.path([('M', 0.04697337, 0.5474478), ('Q', 0.1065375, 0.7962877, 0.3150121, 0.8958237), ('Q', 0.5433414, 1.015267, 0.7716707, 0.9057773), ('L', 0.9007264, 0.7863341), ('L', 0.8411622, 0.7067053), ('L', 0.6922518, 0.7863341), ('L', 0.5532688, 0.7664269), ('L', 0.4142857, 0.8161949), ('L', 0.2753027, 0.7266125), ('L', 0.1760291, 0.6569374), ('Z',)], (88, 99, 50))
        art.path([('M', 0.7319613, 0.8062413), ('Q', 0.8113801, 0.6967517, 0.7716707, 0.517587), ('L', 0.7319613, 0.6768445), ('L', 0.7220339, 0.4578654), ('L', 0.6922518, 0.6867981), ('L', 0.6227603, 0.7166589), ('Z',)], (97, 115, 58))


class ArtEnvironmentCaveMoreCaveAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 2', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.23529411764705882}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.2844444, 0.9803922), ('L', 0.6694444, 0.9419608), ('L', 0.8161111, 0.7498039), ('L', 0.6052778, 0.5192157), ('L', 0.6602778, 0.3558824), ('L', 0.4494444, 0.01960784), ('L', 0.3302778, 0.3078431), ('L', 0.1286111, 0.5672549), ('Z',)], (96, 83, 54), gradient=gradient_1)
        art.path([('M', 0.2844444, 0.9803922), ('L', 0.4402778, 0.7690196), ('L', 0.3302778, 0.3078431), ('L', 0.4494444, 0.01960784), ('L', 0.2661111, 0.4135294), ('L', 0.1286111, 0.5672549), ('Z',)], (152, 128, 90))


class ArtEnvironmentCaveMoreCaveAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 3', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.3246753246753247}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.424, 0.974026), ('L', 0.76, 0.9350649), ('L', 0.888, 0.7402597), ('L', 0.704, 0.5064935), ('L', 0.752, 0.3409091), ('L', 0.568, 0), ('L', 0.464, 0.2922078), ('L', 0.288, 0.5551948), ('Z',)], (96, 83, 54), gradient=gradient_1)
        art.path([('M', 0.424, 0.974026), ('L', 0.56, 0.7597403), ('L', 0.464, 0.2922078), ('L', 0.568, 0), ('L', 0.408, 0.3993506), ('L', 0.288, 0.5551948), ('Z',)], (152, 128, 90))


class ArtEnvironmentCaveMoreCaveAssetsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 4', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.05249343832021}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        gradient_2 = {'stops': [(0.0, [33, 28, 20]), (1.0, [71, 56, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.01126598, 0.01979003), ('L', 0.04122762, 0.3265354), ('L', 0.1211253, 0.6035958), ('L', 0.2409719, 0.8212861), ('L', 0.4307289, 0.9499213), ('L', 0.6604348, 0.9697113), ('L', 0.8501918, 0.8410761), ('L', 0.9600512, 0.5640157), ('L', 1, 0.2374803), ('L', 0.9900128, 0), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(58, 52, 37), stroke_width=0.009941006)
        art.path([('M', 0.1910358, 0.009895013), ('L', 0.201023, 0.2968504), ('Q', 0.2110102, 0.5739108, 0.3907801, 0.6728609), ('Q', 0.5605627, 0.781706, 0.7303453, 0.6629659), ('Q', 0.860179, 0.5046457, 0.8501918, 0.2374803), ('L', 0.8801535, 0), ('Z',)], (71, 56, 35), gradient=gradient_2)
        art.path([('M', 0.1083758, 0.128224), ('L', 0.1147739, 0.2241072), ('Q', 0.1173793, 0.2705443, 0.1414962, 0.2845971), ('L', 0.1607692, 0.3443113), ('L', 0.1950602, 0.3334553), ('L', 0.2243953, 0.25572), ('L', 0.2498663, 0.1718116), ('L', 0.2496828, 0.1025438), ('L', 0.1978637, 0.07983556), ('L', 0.1325881, 0.0845796), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003110042)
        art.path([('M', 0.1147739, 0.2241072), ('L', 0.1414962, 0.2845971), ('L', 0.1607692, 0.3443113), ('L', 0.1793724, 0.2683438), ('L', 0.1613104, 0.1972143), ('L', 0.1303735, 0.1622537), ('Z',)], (155, 137, 96))
        art.path([('M', 0.1793724, 0.2683438), ('L', 0.1950602, 0.3334553), ('L', 0.2243953, 0.25572), ('L', 0.2143881, 0.1796586), ('L', 0.1792843, 0.1413787), ('L', 0.1613104, 0.1972143), ('Z',)], (116, 106, 73))
        art.path([('M', 0.2143881, 0.1796586), ('L', 0.2498663, 0.1718116), ('L', 0.2496828, 0.1025438), ('L', 0.1978637, 0.07983556), ('L', 0.1792843, 0.1413787), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1414962, 0.2845971), ('L', 0.1613104, 0.1972143), ('L', 0.1792843, 0.1413787), ('M', 0.1793724, 0.2683438), ('L', 0.2143881, 0.1796586)], (75, 69, 46), fill=False, stroke_width=0.002695369)
        art.path([('M', 0.1362097, 0.4008657), ('L', 0.1384215, 0.4847891), ('Q', 0.1389077, 0.5253558, 0.1667243, 0.5413299), ('L', 0.186235, 0.5960191), ('L', 0.2275157, 0.5920675), ('L', 0.2666687, 0.5295004), ('L', 0.3015847, 0.460983), ('L', 0.3052514, 0.4010587), ('L', 0.2450632, 0.3732093), ('L', 0.1673749, 0.3669647), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003163209)
        art.path([('M', 0.1384215, 0.4847891), ('L', 0.1667243, 0.5413299), ('L', 0.186235, 0.5960191), ('L', 0.21256, 0.5332795), ('L', 0.1951257, 0.4689115), ('L', 0.1603925, 0.4337777), ('Z',)], (155, 137, 96))
        art.path([('M', 0.21256, 0.5332795), ('L', 0.2275157, 0.5920675), ('L', 0.2666687, 0.5295004), ('L', 0.2590647, 0.4621446), ('L', 0.2195753, 0.4234801), ('L', 0.1951257, 0.4689115), ('Z',)], (116, 106, 73))
        art.path([('M', 0.2590647, 0.4621446), ('L', 0.3015847, 0.460983), ('L', 0.3052514, 0.4010587), ('L', 0.2450632, 0.3732093), ('L', 0.2195753, 0.4234801), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1667243, 0.5413299), ('L', 0.1951257, 0.4689115), ('L', 0.2195753, 0.4234801), ('M', 0.21256, 0.5332795), ('L', 0.2590647, 0.4621446)], (75, 69, 46), fill=False, stroke_width=0.002741448)
        art.path([('M', 0.2676282, 0.6020766), ('L', 0.2623489, 0.6800959), ('Q', 0.2591635, 0.7176978, 0.2879297, 0.7377588), ('L', 0.3041256, 0.7920375), ('L', 0.3493474, 0.7962353), ('L', 0.397623, 0.7458305), ('L', 0.4418391, 0.6891179), ('L', 0.4513095, 0.6344071), ('L', 0.388452, 0.5972086), ('L', 0.3045992, 0.5766581), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003198162)
        art.path([('M', 0.2623489, 0.6800959), ('L', 0.2879297, 0.7377588), ('L', 0.3041256, 0.7920375), ('L', 0.3384767, 0.7390332), ('L', 0.3254234, 0.6762002), ('L', 0.2908949, 0.6371078), ('Z',)], (155, 137, 96))
        art.path([('M', 0.3384767, 0.7390332), ('L', 0.3493474, 0.7962353), ('L', 0.397623, 0.7458305), ('L', 0.3955259, 0.6821045), ('L', 0.3561521, 0.638843), ('L', 0.3254234, 0.6762002), ('Z',)], (116, 106, 73))
        art.path([('M', 0.3955259, 0.6821045), ('L', 0.4418391, 0.6891179), ('L', 0.4513095, 0.6344071), ('L', 0.388452, 0.5972086), ('L', 0.3561521, 0.638843), ('Z',)], (75, 73, 49))
        art.path([('M', 0.2879297, 0.7377588), ('L', 0.3254234, 0.6762002), ('L', 0.3561521, 0.638843), ('M', 0.3384767, 0.7390332), ('L', 0.3955259, 0.6821045)], (75, 69, 46), fill=False, stroke_width=0.002771741)
        art.path([('M', 0.3812554, 0.7711317), ('L', 0.399839, 0.8354504), ('Q', 0.4080878, 0.8665559, 0.4461305, 0.8780791), ('L', 0.4809996, 0.9195183), ('L', 0.5322498, 0.9154031), ('L', 0.5697862, 0.8663805), ('L', 0.600866, 0.8129047), ('L', 0.594204, 0.7668412), ('L', 0.513153, 0.7470586), ('L', 0.4141272, 0.7443083), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003117183)
        art.path([('M', 0.399839, 0.8354504), ('L', 0.4461305, 0.8780791), ('L', 0.4809996, 0.9195183), ('L', 0.5023464, 0.8707002), ('L', 0.4682707, 0.821782), ('L', 0.4179096, 0.7957432), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5023464, 0.8707002), ('L', 0.5322498, 0.9154031), ('L', 0.5697862, 0.8663805), ('L', 0.5475296, 0.8149122), ('L', 0.4905135, 0.78629), ('L', 0.4682707, 0.821782), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5475296, 0.8149122), ('L', 0.600866, 0.8129047), ('L', 0.594204, 0.7668412), ('L', 0.513153, 0.7470586), ('L', 0.4905135, 0.78629), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4461305, 0.8780791), ('L', 0.4682707, 0.821782), ('L', 0.4905135, 0.78629), ('M', 0.5023464, 0.8707002), ('L', 0.5475296, 0.8149122)], (75, 69, 46), fill=False, stroke_width=0.002701559)
        art.path([('M', 0.5626495, 0.7826409), ('L', 0.595757, 0.8439798), ('Q', 0.6110839, 0.8738208, 0.6491845, 0.8765094), ('L', 0.691733, 0.9105538), ('L', 0.7382107, 0.8940898), ('L', 0.7608882, 0.8349755), ('L', 0.7764823, 0.7728506), ('L', 0.7589316, 0.7273316), ('L', 0.6789347, 0.7264799), ('L', 0.5864871, 0.7473464), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003127864)
        art.path([('M', 0.595757, 0.8439798), ('L', 0.6491845, 0.8765094), ('L', 0.691733, 0.9105538), ('L', 0.6994578, 0.85552), ('L', 0.6557974, 0.8136366), ('L', 0.602696, 0.7990476), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6994578, 0.85552), ('L', 0.7382107, 0.8940898), ('L', 0.7608882, 0.8349755), ('L', 0.7275508, 0.7876578), ('L', 0.667644, 0.772018), ('L', 0.6557974, 0.8136366), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7275508, 0.7876578), ('L', 0.7764823, 0.7728506), ('L', 0.7589316, 0.7273316), ('L', 0.6789347, 0.7264799), ('L', 0.667644, 0.772018), ('Z',)], (75, 73, 49))
        art.path([('M', 0.6491845, 0.8765094), ('L', 0.6557974, 0.8136366), ('L', 0.667644, 0.772018), ('M', 0.6994578, 0.85552), ('L', 0.7275508, 0.7876578)], (75, 69, 46), fill=False, stroke_width=0.002710816)
        art.path([('M', 0.7203659, 0.6237089), ('L', 0.7524936, 0.6976737), ('Q', 0.7675134, 0.7336328, 0.7976028, 0.7380219), ('L', 0.8343518, 0.7798307), ('L', 0.8690554, 0.7617108), ('L', 0.8808096, 0.6921371), ('L', 0.8867153, 0.6187622), ('L', 0.8683658, 0.5640933), ('L', 0.8056753, 0.5605767), ('L', 0.7354428, 0.582492), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003011977)
        art.path([('M', 0.7524936, 0.6976737), ('L', 0.7976028, 0.7380219), ('L', 0.8343518, 0.7798307), ('L', 0.834818, 0.7146404), ('L', 0.7964041, 0.6634767), ('L', 0.7533689, 0.6444691), ('Z',)], (155, 137, 96))
        art.path([('M', 0.834818, 0.7146404), ('L', 0.8690554, 0.7617108), ('L', 0.8808096, 0.6921371), ('L', 0.8499234, 0.6348355), ('L', 0.8014559, 0.6143654), ('L', 0.7964041, 0.6634767), ('Z',)], (116, 106, 73))
        art.path([('M', 0.8499234, 0.6348355), ('L', 0.8867153, 0.6187622), ('L', 0.8683658, 0.5640933), ('L', 0.8056753, 0.5605767), ('L', 0.8014559, 0.6143654), ('Z',)], (75, 73, 49))
        art.path([('M', 0.7976028, 0.7380219), ('L', 0.7964041, 0.6634767), ('L', 0.8014559, 0.6143654), ('M', 0.834818, 0.7146404), ('L', 0.8499234, 0.6348355)], (75, 69, 46), fill=False, stroke_width=0.00261038)
        art.path([('M', 0.8629857, 0.3751293), ('L', 0.8688829, 0.4706975), ('Q', 0.871311, 0.5169962, 0.8922891, 0.5303366), ('L', 0.9092282, 0.5894152), ('L', 0.9389451, 0.5775885), ('L', 0.9641207, 0.4991164), ('L', 0.9859209, 0.4145906), ('L', 0.9855122, 0.3454228), ('L', 0.9404645, 0.3242349), ('L', 0.8838387, 0.3308486), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002895291)
        art.path([('M', 0.8688829, 0.4706975), ('L', 0.8922891, 0.5303366), ('L', 0.9092282, 0.5894152), ('L', 0.9250976, 0.5130169), ('L', 0.9091681, 0.4425038), ('L', 0.8821967, 0.4084802), ('Z',)], (155, 137, 96))
        art.path([('M', 0.9250976, 0.5130169), ('L', 0.9389451, 0.5775885), ('L', 0.9641207, 0.4991164), ('L', 0.9551631, 0.4234465), ('L', 0.9245639, 0.386228), ('L', 0.9091681, 0.4425038), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9551631, 0.4234465), ('L', 0.9859209, 0.4145906), ('L', 0.9855122, 0.3454228), ('L', 0.9404645, 0.3242349), ('L', 0.9245639, 0.386228), ('Z',)], (75, 73, 49))
        art.path([('M', 0.8922891, 0.5303366), ('L', 0.9091681, 0.4425038), ('L', 0.9245639, 0.386228), ('M', 0.9250976, 0.5130169), ('L', 0.9551631, 0.4234465)], (75, 69, 46), fill=False, stroke_width=0.002509252)
        art.path([('M', 0.8606329, 0.09715109), ('L', 0.8798972, 0.190976), ('Q', 0.8888053, 0.2364894, 0.9114531, 0.2468074), ('L', 0.9365262, 0.3029753), ('L', 0.9642926, 0.2871661), ('L', 0.9782002, 0.2059862), ('L', 0.9879149, 0.119277), ('L', 0.9777942, 0.05083873), ('L', 0.9302086, 0.03606861), ('L', 0.8750629, 0.05042596), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002895291)
        art.path([('M', 0.8798972, 0.190976), ('L', 0.9114531, 0.2468074), ('L', 0.9365262, 0.3029753), ('L', 0.9415095, 0.2251323), ('L', 0.91583, 0.1575019), ('L', 0.8843418, 0.1275284), ('Z',)], (155, 137, 96))
        art.path([('M', 0.9415095, 0.2251323), ('L', 0.9642926, 0.2871661), ('L', 0.9782002, 0.2059862), ('L', 0.9587004, 0.1322879), ('L', 0.9231709, 0.09965086), ('L', 0.91583, 0.1575019), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9587004, 0.1322879), ('L', 0.9879149, 0.119277), ('L', 0.9777942, 0.05083873), ('L', 0.9302086, 0.03606861), ('L', 0.9231709, 0.09965086), ('Z',)], (75, 73, 49))
        art.path([('M', 0.9114531, 0.2468074), ('L', 0.91583, 0.1575019), ('L', 0.9231709, 0.09965086), ('M', 0.9415095, 0.2251323), ('L', 0.9587004, 0.1322879)], (75, 69, 46), fill=False, stroke_width=0.002509252)
        art.path([('M', 0.001278772, 0.03958005), ('Q', 0.151087, 0.1088451, 0.2709335, 0.05937008), ('Q', 0.3907801, 0.009895013, 0.5206138, 0.05937008), ('Q', 0.6504476, 0.1088451, 0.7603069, 0.05937008), ('Q', 0.8701662, 0.009895013, 1, 0.02968504), ('L', 1, 0), ('L', 0.001278772, 0), ('Z',)], (104, 84, 55))
        art.path([('M', 0.04122762, 0.5442257), ('Q', 0.1011509, 0.791601, 0.3108824, 0.8905512), ('Q', 0.5405882, 1.009291, 0.7702941, 0.9004462), ('L', 0.9001279, 0.781706), ('L', 0.8402046, 0.7025459), ('L', 0.6903964, 0.781706), ('L', 0.5505754, 0.761916), ('L', 0.4107545, 0.8113911), ('L', 0.2709335, 0.722336), ('L', 0.1710614, 0.6530709), ('Z',)], (88, 99, 50))
        art.path([('M', 0.7303453, 0.8014961), ('Q', 0.810243, 0.6926509, 0.7702941, 0.5145407), ('L', 0.7303453, 0.6728609), ('L', 0.7203581, 0.4551706), ('L', 0.6903964, 0.6827559), ('L', 0.6204859, 0.7124409), ('Z',)], (97, 115, 58))


class ArtEnvironmentCaveMoreCaveAssetsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 5', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.29545454545454547}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.3076923, 0.9886364), ('L', 0.7115385, 0.95), ('L', 0.8653846, 0.7568182), ('L', 0.6442308, 0.525), ('L', 0.7019231, 0.3607955), ('L', 0.4807692, 0.02272727), ('L', 0.3557692, 0.3125), ('L', 0.1442308, 0.5732955), ('Z',)], (96, 83, 54), gradient=gradient_1)
        art.path([('M', 0.3076923, 0.9886364), ('L', 0.4711538, 0.7761364), ('L', 0.3557692, 0.3125), ('L', 0.4807692, 0.02272727), ('L', 0.2884615, 0.41875), ('L', 0.1442308, 0.5732955), ('Z',)], (152, 128, 90))


class ArtEnvironmentCaveMoreCaveAssetsPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 6', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.5384615384615385}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.0296, 0.2584615), ('L', 0.1374, 0.558), ('Q', 0.1864, 0.7032308, 0.353, 0.7395385), ('L', 0.5196, 0.9210769), ('L', 0.7352, 0.8756923), ('L', 0.8724, 0.6215385), ('L', 0.9802, 0.3492308), ('L', 0.9312, 0.1313846), ('L', 0.5784, 0.07692308), ('L', 0.157, 0.1132308), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.0141473)
        art.path([('M', 0.1374, 0.558), ('L', 0.353, 0.7395385), ('L', 0.5196, 0.9210769), ('L', 0.5882, 0.676), ('L', 0.4216, 0.4581538), ('L', 0.1962, 0.3583077), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5882, 0.676), ('L', 0.7352, 0.8756923), ('L', 0.8724, 0.6215385), ('L', 0.7548, 0.3855385), ('L', 0.5, 0.2766154), ('L', 0.4216, 0.4581538), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7548, 0.3855385), ('L', 0.9802, 0.3492308), ('L', 0.9312, 0.1313846), ('L', 0.5784, 0.07692308), ('L', 0.5, 0.2766154), ('Z',)], (75, 73, 49))
        art.path([('M', 0.353, 0.7395385), ('L', 0.4216, 0.4581538), ('L', 0.5, 0.2766154), ('M', 0.5882, 0.676), ('L', 0.7548, 0.3855385)], (75, 69, 46), fill=False, stroke_width=0.012261)


class ArtEnvironmentCaveMoreCaveAssetsPart07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 7', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.1428571428571428}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.385, 0.2571429), ('L', 0.44, 0.4457143), ('Q', 0.465, 0.5371429, 0.55, 0.56), ('L', 0.635, 0.6742857), ('L', 0.745, 0.6457143), ('L', 0.815, 0.4857143), ('L', 0.87, 0.3142857), ('L', 0.845, 0.1771429), ('L', 0.665, 0.1428571), ('L', 0.45, 0.1657143), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.008017837)
        art.path([('M', 0.44, 0.4457143), ('L', 0.55, 0.56), ('L', 0.635, 0.6742857), ('L', 0.67, 0.52), ('L', 0.585, 0.3828571), ('L', 0.47, 0.32), ('Z',)], (155, 137, 96))
        art.path([('M', 0.67, 0.52), ('L', 0.745, 0.6457143), ('L', 0.815, 0.4857143), ('L', 0.755, 0.3371429), ('L', 0.625, 0.2685714), ('L', 0.585, 0.3828571), ('Z',)], (116, 106, 73))
        art.path([('M', 0.755, 0.3371429), ('L', 0.87, 0.3142857), ('L', 0.845, 0.1771429), ('L', 0.665, 0.1428571), ('L', 0.625, 0.2685714), ('Z',)], (75, 73, 49))
        art.path([('M', 0.55, 0.56), ('L', 0.585, 0.3828571), ('L', 0.625, 0.2685714), ('M', 0.67, 0.52), ('L', 0.755, 0.3371429)], (75, 69, 46), fill=False, stroke_width=0.006948792)


class ArtEnvironmentCaveMoreCaveAssetsPart08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 8', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.25}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.2153333, 0.45), ('L', 0.2996667, 0.6425), ('Q', 0.338, 0.7358333, 0.4683333, 0.7591667), ('L', 0.5986667, 0.8758333), ('L', 0.7673333, 0.8466667), ('L', 0.8746667, 0.6833333), ('L', 0.959, 0.5083333), ('L', 0.9206667, 0.3683333), ('L', 0.6446667, 0.3333333), ('L', 0.315, 0.3566667), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.0100312)
        art.path([('M', 0.2996667, 0.6425), ('L', 0.4683333, 0.7591667), ('L', 0.5986667, 0.8758333), ('L', 0.6523333, 0.7183333), ('L', 0.522, 0.5783333), ('L', 0.3456667, 0.5141667), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6523333, 0.7183333), ('L', 0.7673333, 0.8466667), ('L', 0.8746667, 0.6833333), ('L', 0.7826667, 0.5316667), ('L', 0.5833333, 0.4616667), ('L', 0.522, 0.5783333), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7826667, 0.5316667), ('L', 0.959, 0.5083333), ('L', 0.9206667, 0.3683333), ('L', 0.6446667, 0.3333333), ('L', 0.5833333, 0.4616667), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4683333, 0.7591667), ('L', 0.522, 0.5783333), ('L', 0.5833333, 0.4616667), ('M', 0.6523333, 0.7183333), ('L', 0.7826667, 0.5316667)], (75, 69, 46), fill=False, stroke_width=0.008693708)


class ArtEnvironmentCaveMoreCaveAssetsPart09(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 9', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.1058824, 0.2176471), ('L', 0.2029412, 0.5282353), ('Q', 0.2470588, 0.6788235, 0.3970588, 0.7164706), ('L', 0.5470588, 0.9047059), ('L', 0.7411765, 0.8576471), ('L', 0.8647059, 0.5941176), ('L', 0.9617647, 0.3117647), ('L', 0.9176471, 0.08588235), ('L', 0.6, 0.02941176), ('L', 0.2205882, 0.06705882), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01366935)
        art.path([('M', 0.2029412, 0.5282353), ('L', 0.3970588, 0.7164706), ('L', 0.5470588, 0.9047059), ('L', 0.6088235, 0.6505882), ('L', 0.4588235, 0.4247059), ('L', 0.2558824, 0.3211765), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6088235, 0.6505882), ('L', 0.7411765, 0.8576471), ('L', 0.8647059, 0.5941176), ('L', 0.7588235, 0.3494118), ('L', 0.5294118, 0.2364706), ('L', 0.4588235, 0.4247059), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7588235, 0.3494118), ('L', 0.9617647, 0.3117647), ('L', 0.9176471, 0.08588235), ('L', 0.6, 0.02941176), ('L', 0.5294118, 0.2364706), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3970588, 0.7164706), ('L', 0.4588235, 0.4247059), ('L', 0.5294118, 0.2364706), ('M', 0.6088235, 0.6505882), ('L', 0.7588235, 0.3494118)], (75, 69, 46), fill=False, stroke_width=0.01184677)


class ArtEnvironmentCaveMoreCaveAssetsPart10(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 10', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.53125}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.07918367, 0.2375), ('L', 0.1779592, 0.52625), ('Q', 0.2228571, 0.66625, 0.3755102, 0.70125), ('L', 0.5281633, 0.87625), ('L', 0.7257143, 0.8325), ('L', 0.8514286, 0.5875), ('L', 0.9502041, 0.325), ('L', 0.9053061, 0.115), ('L', 0.5820408, 0.0625), ('L', 0.1959184, 0.0975), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01329608)
        art.path([('M', 0.1779592, 0.52625), ('L', 0.3755102, 0.70125), ('L', 0.5281633, 0.87625), ('L', 0.5910204, 0.64), ('L', 0.4383673, 0.43), ('L', 0.2318367, 0.33375), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5910204, 0.64), ('L', 0.7257143, 0.8325), ('L', 0.8514286, 0.5875), ('L', 0.7436735, 0.36), ('L', 0.5102041, 0.255), ('L', 0.4383673, 0.43), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7436735, 0.36), ('L', 0.9502041, 0.325), ('L', 0.9053061, 0.115), ('L', 0.5820408, 0.0625), ('L', 0.5102041, 0.255), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3755102, 0.70125), ('L', 0.4383673, 0.43), ('L', 0.5102041, 0.255), ('M', 0.5910204, 0.64), ('L', 0.7436735, 0.36)], (75, 69, 46), fill=False, stroke_width=0.01152327)


class ArtEnvironmentCaveMoreCaveAssetsPart11(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 11', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.3170731707317074}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.05592593, 0.1902439), ('L', 0.1598148, 0.5041463), ('Q', 0.207037, 0.6563415, 0.3675926, 0.6943902), ('L', 0.5281481, 0.8846341), ('L', 0.7359259, 0.8370732), ('L', 0.8681481, 0.5707317), ('L', 0.972037, 0.2853659), ('L', 0.9248148, 0.05707317), ('L', 0.5848148, 0), ('L', 0.1787037, 0.03804878), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01421739)
        art.path([('M', 0.1598148, 0.5041463), ('L', 0.3675926, 0.6943902), ('L', 0.5281481, 0.8846341), ('L', 0.5942593, 0.6278049), ('L', 0.4337037, 0.3995122), ('L', 0.2164815, 0.294878), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5942593, 0.6278049), ('L', 0.7359259, 0.8370732), ('L', 0.8681481, 0.5707317), ('L', 0.7548148, 0.3234146), ('L', 0.5092593, 0.2092683), ('L', 0.4337037, 0.3995122), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7548148, 0.3234146), ('L', 0.972037, 0.2853659), ('L', 0.9248148, 0.05707317), ('L', 0.5848148, 0), ('L', 0.5092593, 0.2092683), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3675926, 0.6943902), ('L', 0.4337037, 0.3995122), ('L', 0.5092593, 0.2092683), ('M', 0.5942593, 0.6278049), ('L', 0.7548148, 0.3234146)], (75, 69, 46), fill=False, stroke_width=0.01232174)


class ArtEnvironmentCaveMoreCaveAssetsPart12(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 12', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.03125}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.04984615, 0.2125), ('L', 0.1547692, 0.5115625), ('Q', 0.2024615, 0.6565625, 0.3646154, 0.6928125), ('L', 0.5267692, 0.8740625), ('L', 0.7366154, 0.82875), ('L', 0.8701538, 0.575), ('L', 0.9750769, 0.303125), ('L', 0.9273846, 0.085625), ('L', 0.584, 0.03125), ('L', 0.1738462, 0.0675), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01394615)
        art.path([('M', 0.1547692, 0.5115625), ('L', 0.3646154, 0.6928125), ('L', 0.5267692, 0.8740625), ('L', 0.5935385, 0.629375), ('L', 0.4313846, 0.411875), ('L', 0.212, 0.3121875), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5935385, 0.629375), ('L', 0.7366154, 0.82875), ('L', 0.8701538, 0.575), ('L', 0.7556923, 0.339375), ('L', 0.5076923, 0.230625), ('L', 0.4313846, 0.411875), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7556923, 0.339375), ('L', 0.9750769, 0.303125), ('L', 0.9273846, 0.085625), ('L', 0.584, 0.03125), ('L', 0.5076923, 0.230625), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3646154, 0.6928125), ('L', 0.4313846, 0.411875), ('L', 0.5076923, 0.230625), ('M', 0.5935385, 0.629375), ('L', 0.7556923, 0.339375)], (75, 69, 46), fill=False, stroke_width=0.01208667)


class ArtEnvironmentCaveMoreCaveAssetsPart13(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 13', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6571428571428573}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.05344828, 0.2171429), ('L', 0.1577586, 0.5282857), ('Q', 0.2051724, 0.6791429, 0.3663793, 0.7168571), ('L', 0.5275862, 0.9054286), ('L', 0.7362069, 0.8582857), ('L', 0.8689655, 0.5942857), ('L', 0.9732759, 0.3114286), ('L', 0.9258621, 0.08514286), ('L', 0.5844828, 0.02857143), ('L', 0.1767241, 0.06628571), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01418344)
        art.path([('M', 0.1577586, 0.5282857), ('L', 0.3663793, 0.7168571), ('L', 0.5275862, 0.9054286), ('L', 0.5939655, 0.6508571), ('L', 0.4327586, 0.4245714), ('L', 0.2146552, 0.3208571), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5939655, 0.6508571), ('L', 0.7362069, 0.8582857), ('L', 0.8689655, 0.5942857), ('L', 0.7551724, 0.3491429), ('L', 0.5086207, 0.236), ('L', 0.4327586, 0.4245714), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7551724, 0.3491429), ('L', 0.9732759, 0.3114286), ('L', 0.9258621, 0.08514286), ('L', 0.5844828, 0.02857143), ('L', 0.5086207, 0.236), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3663793, 0.7168571), ('L', 0.4327586, 0.4245714), ('L', 0.5086207, 0.236), ('M', 0.5939655, 0.6508571), ('L', 0.7551724, 0.3491429)], (75, 69, 46), fill=False, stroke_width=0.01229231)


class ArtEnvironmentCaveMoreCaveAssetsPart14(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 14', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.75}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.06619048, 0.1833333), ('L', 0.1683333, 0.4858333), ('Q', 0.2147619, 0.6325, 0.372619, 0.6691667), ('L', 0.5304762, 0.8525), ('L', 0.7347619, 0.8066667), ('L', 0.8647619, 0.55), ('L', 0.9669048, 0.275), ('L', 0.9204762, 0.055), ('L', 0.5861905, 0), ('L', 0.1869048, 0.03666667), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.013839)
        art.path([('M', 0.1683333, 0.4858333), ('L', 0.372619, 0.6691667), ('L', 0.5304762, 0.8525), ('L', 0.5954762, 0.605), ('L', 0.437619, 0.385), ('L', 0.2240476, 0.2841667), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5954762, 0.605), ('L', 0.7347619, 0.8066667), ('L', 0.8647619, 0.55), ('L', 0.7533333, 0.3116667), ('L', 0.5119048, 0.2016667), ('L', 0.437619, 0.385), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7533333, 0.3116667), ('L', 0.9669048, 0.275), ('L', 0.9204762, 0.055), ('L', 0.5861905, 0), ('L', 0.5119048, 0.2016667), ('Z',)], (75, 73, 49))
        art.path([('M', 0.372619, 0.6691667), ('L', 0.437619, 0.385), ('L', 0.5119048, 0.2016667), ('M', 0.5954762, 0.605), ('L', 0.7533333, 0.3116667)], (75, 69, 46), fill=False, stroke_width=0.0119938)


class ArtEnvironmentCaveMoreCaveAssetsPart15(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 15', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.347826086956522}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.0562963, 0.1826087), ('L', 0.1622222, 0.483913), ('Q', 0.2103704, 0.63, 0.3740741, 0.6665217), ('L', 0.5377778, 0.8491304), ('L', 0.7496296, 0.8034783), ('L', 0.8844444, 0.5478261), ('L', 0.9903704, 0.273913), ('L', 0.9422222, 0.05478261), ('L', 0.5955556, 0), ('L', 0.1814815, 0.03652174), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01406507)
        art.path([('M', 0.1622222, 0.483913), ('L', 0.3740741, 0.6665217), ('L', 0.5377778, 0.8491304), ('L', 0.6051852, 0.6026087), ('L', 0.4414815, 0.3834783), ('L', 0.22, 0.2830435), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6051852, 0.6026087), ('L', 0.7496296, 0.8034783), ('L', 0.8844444, 0.5478261), ('L', 0.7688889, 0.3104348), ('L', 0.5185185, 0.2008696), ('L', 0.4414815, 0.3834783), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7688889, 0.3104348), ('L', 0.9903704, 0.273913), ('L', 0.9422222, 0.05478261), ('L', 0.5955556, 0), ('L', 0.5185185, 0.2008696), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3740741, 0.6665217), ('L', 0.4414815, 0.3834783), ('L', 0.5185185, 0.2008696), ('M', 0.6051852, 0.6026087), ('L', 0.7688889, 0.3104348)], (75, 69, 46), fill=False, stroke_width=0.01218972)


class ArtEnvironmentCaveMoreCaveAssetsPart16(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 16', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.76}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.06363636, 0.184), ('L', 0.1636364, 0.4876), ('Q', 0.2090909, 0.6348, 0.3636364, 0.6716), ('L', 0.5181818, 0.8556), ('L', 0.7181818, 0.8096), ('L', 0.8454545, 0.552), ('L', 0.9454545, 0.276), ('L', 0.9, 0.0552), ('L', 0.5727273, 0), ('L', 0.1818182, 0.0368), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01371794)
        art.path([('M', 0.1636364, 0.4876), ('L', 0.3636364, 0.6716), ('L', 0.5181818, 0.8556), ('L', 0.5818182, 0.6072), ('L', 0.4272727, 0.3864), ('L', 0.2181818, 0.2852), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5818182, 0.6072), ('L', 0.7181818, 0.8096), ('L', 0.8454545, 0.552), ('L', 0.7363636, 0.3128), ('L', 0.5, 0.2024), ('L', 0.4272727, 0.3864), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7363636, 0.3128), ('L', 0.9454545, 0.276), ('L', 0.9, 0.0552), ('L', 0.5727273, 0), ('L', 0.5, 0.2024), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3636364, 0.6716), ('L', 0.4272727, 0.3864), ('L', 0.5, 0.2024), ('M', 0.5818182, 0.6072), ('L', 0.7363636, 0.3128)], (75, 69, 46), fill=False, stroke_width=0.01188888)


class ArtEnvironmentCaveMoreCaveAssetsPart17(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\more cave assets / 17', 'source': 'Environment/cave/more cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.118, 0.26), ('L', 0.217, 0.524), ('Q', 0.262, 0.652, 0.415, 0.684), ('L', 0.568, 0.844), ('L', 0.766, 0.804), ('L', 0.892, 0.58), ('L', 0.991, 0.34), ('L', 0.946, 0.148), ('L', 0.622, 0.1), ('L', 0.235, 0.132), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01272792)
        art.path([('M', 0.217, 0.524), ('L', 0.415, 0.684), ('L', 0.568, 0.844), ('L', 0.631, 0.628), ('L', 0.478, 0.436), ('L', 0.271, 0.348), ('Z',)], (155, 137, 96))
        art.path([('M', 0.631, 0.628), ('L', 0.766, 0.804), ('L', 0.892, 0.58), ('L', 0.784, 0.372), ('L', 0.55, 0.276), ('L', 0.478, 0.436), ('Z',)], (116, 106, 73))
        art.path([('M', 0.784, 0.372), ('L', 0.991, 0.34), ('L', 0.946, 0.148), ('L', 0.622, 0.1), ('L', 0.55, 0.276), ('Z',)], (75, 73, 49))
        art.path([('M', 0.415, 0.684), ('L', 0.478, 0.436), ('L', 0.55, 0.276), ('M', 0.631, 0.628), ('L', 0.784, 0.372)], (75, 69, 46), fill=False, stroke_width=0.01103087)


class ArtEnvironmentCaveSomeCaveAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\some cave assets / 1', 'source': 'Environment/cave/some cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.1455847255369929}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        gradient_2 = {'stops': [(0.0, [33, 28, 20]), (1.0, [71, 56, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.0120625, 0.01995227), ('L', 0.042, 0.3292124), ('L', 0.1218333, 0.6085442), ('L', 0.2415833, 0.8280191), ('L', 0.4311875, 0.9577088), ('L', 0.6607083, 0.9776611), ('L', 0.8503125, 0.8479714), ('L', 0.9600833, 0.5686396), ('L', 1, 0.2394272), ('L', 0.9900208, 0), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(58, 52, 37), stroke_width=0.00997765)
        art.path([('M', 0.1916875, 0.009976134), ('L', 0.2016667, 0.299284), ('Q', 0.2116458, 0.5786158, 0.3912708, 0.6783771), ('Q', 0.5609167, 0.7881146, 0.7305625, 0.668401), ('Q', 0.8602917, 0.5087828, 0.8503125, 0.2394272), ('L', 0.88025, 0), ('Z',)], (71, 56, 35), gradient=gradient_2)
        art.path([('M', 0.1090941, 0.1292752), ('L', 0.115487, 0.2259444), ('Q', 0.1180903, 0.2727622, 0.1421878, 0.2869302), ('L', 0.1614453, 0.347134), ('L', 0.1957086, 0.336189), ('L', 0.2250201, 0.2578164), ('L', 0.2504706, 0.1732201), ('L', 0.2502872, 0.1033845), ('L', 0.1985099, 0.08049007), ('L', 0.1332869, 0.08527299), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003121506)
        art.path([('M', 0.115487, 0.2259444), ('L', 0.1421878, 0.2869302), ('L', 0.1614453, 0.347134), ('L', 0.1800335, 0.2705437), ('L', 0.1619861, 0.198831), ('L', 0.1310741, 0.1635839), ('Z',)], (155, 137, 96))
        art.path([('M', 0.1800335, 0.2705437), ('L', 0.1957086, 0.336189), ('L', 0.2250201, 0.2578164), ('L', 0.215021, 0.1811314), ('L', 0.1799455, 0.1425378), ('L', 0.1619861, 0.198831), ('Z',)], (116, 106, 73))
        art.path([('M', 0.215021, 0.1811314), ('L', 0.2504706, 0.1732201), ('L', 0.2502872, 0.1033845), ('L', 0.1985099, 0.08049007), ('L', 0.1799455, 0.1425378), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1421878, 0.2869302), ('L', 0.1619861, 0.198831), ('L', 0.1799455, 0.1425378), ('M', 0.1800335, 0.2705437), ('L', 0.215021, 0.1811314)], (75, 69, 46), fill=False, stroke_width=0.002705305)
        art.path([('M', 0.1369055, 0.4041521), ('L', 0.1391155, 0.4887635), ('Q', 0.1396014, 0.5296628, 0.1673956, 0.5457678), ('L', 0.1868906, 0.6009054), ('L', 0.228138, 0.5969214), ('L', 0.2672595, 0.5338413), ('L', 0.3021473, 0.4647622), ('L', 0.3058111, 0.4043466), ('L', 0.2456713, 0.3762689), ('L', 0.1680456, 0.3699731), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003174869)
        art.path([('M', 0.1391155, 0.4887635), ('L', 0.1673956, 0.5457678), ('L', 0.1868906, 0.6009054), ('L', 0.2131944, 0.5376514), ('L', 0.1957741, 0.4727557), ('L', 0.1610688, 0.4373339), ('Z',)], (155, 137, 96))
        art.path([('M', 0.2131944, 0.5376514), ('L', 0.228138, 0.5969214), ('L', 0.2672595, 0.5338413), ('L', 0.2596616, 0.4659333), ('L', 0.220204, 0.4269519), ('L', 0.1957741, 0.4727557), ('Z',)], (116, 106, 73))
        art.path([('M', 0.2596616, 0.4659333), ('L', 0.3021473, 0.4647622), ('L', 0.3058111, 0.4043466), ('L', 0.2456713, 0.3762689), ('L', 0.220204, 0.4269519), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1673956, 0.5457678), ('L', 0.1957741, 0.4727557), ('L', 0.220204, 0.4269519), ('M', 0.2131944, 0.5376514), ('L', 0.2596616, 0.4659333)], (75, 69, 46), fill=False, stroke_width=0.002751553)
        art.path([('M', 0.2682182, 0.6070125), ('L', 0.2629431, 0.6856714), ('Q', 0.2597604, 0.7235816, 0.2885033, 0.7438071), ('L', 0.3046862, 0.7985307), ('L', 0.3498715, 0.802763), ('L', 0.3981083, 0.7519449), ('L', 0.4422887, 0.6947674), ('L', 0.4517515, 0.6396081), ('L', 0.3889447, 0.6021046), ('L', 0.3051594, 0.5813856), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003209951)
        art.path([('M', 0.2629431, 0.6856714), ('L', 0.2885033, 0.7438071), ('L', 0.3046862, 0.7985307), ('L', 0.3390096, 0.7450919), ('L', 0.3259668, 0.6817437), ('L', 0.2914661, 0.6423309), ('Z',)], (155, 137, 96))
        art.path([('M', 0.3390096, 0.7450919), ('L', 0.3498715, 0.802763), ('L', 0.3981083, 0.7519449), ('L', 0.3960129, 0.6876965), ('L', 0.3566707, 0.6440803), ('L', 0.3259668, 0.6817437), ('Z',)], (116, 106, 73))
        art.path([('M', 0.3960129, 0.6876965), ('L', 0.4422887, 0.6947674), ('L', 0.4517515, 0.6396081), ('L', 0.3889447, 0.6021046), ('L', 0.3566707, 0.6440803), ('Z',)], (75, 73, 49))
        art.path([('M', 0.2885033, 0.7438071), ('L', 0.3259668, 0.6817437), ('L', 0.3566707, 0.6440803), ('M', 0.3390096, 0.7450919), ('L', 0.3960129, 0.6876965)], (75, 69, 46), fill=False, stroke_width=0.002781958)
        art.path([('M', 0.3817538, 0.7774536), ('L', 0.4003225, 0.8422995), ('Q', 0.4085647, 0.87366, 0.4465767, 0.8852777), ('L', 0.4814177, 0.9270566), ('L', 0.5326266, 0.9229077), ('L', 0.5701328, 0.8734832), ('L', 0.6011875, 0.819569), ('L', 0.5945309, 0.7731279), ('L', 0.5135452, 0.7531831), ('L', 0.4145991, 0.7504102), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003128674)
        art.path([('M', 0.4003225, 0.8422995), ('L', 0.4465767, 0.8852777), ('L', 0.4814177, 0.9270566), ('L', 0.5027473, 0.8778383), ('L', 0.468699, 0.828519), ('L', 0.4183785, 0.8022668), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5027473, 0.8778383), ('L', 0.5326266, 0.9229077), ('L', 0.5701328, 0.8734832), ('L', 0.5478942, 0.821593), ('L', 0.4909239, 0.7927361), ('L', 0.468699, 0.828519), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5478942, 0.821593), ('L', 0.6011875, 0.819569), ('L', 0.5945309, 0.7731279), ('L', 0.5135452, 0.7531831), ('L', 0.4909239, 0.7927361), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4465767, 0.8852777), ('L', 0.468699, 0.828519), ('L', 0.4909239, 0.7927361), ('M', 0.5027473, 0.8778383), ('L', 0.5478942, 0.821593)], (75, 69, 46), fill=False, stroke_width=0.002711517)
        art.path([('M', 0.5630018, 0.7890571), ('L', 0.5960826, 0.8508988), ('Q', 0.6113972, 0.8809845, 0.6494671, 0.8836951), ('L', 0.6919813, 0.9180186), ('L', 0.7384216, 0.9014197), ('L', 0.7610808, 0.8418207), ('L', 0.7766624, 0.7791865), ('L', 0.7591258, 0.7332943), ('L', 0.6791933, 0.7324357), ('L', 0.5868202, 0.7534733), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.003139394)
        art.path([('M', 0.5960826, 0.8508988), ('L', 0.6494671, 0.8836951), ('L', 0.6919813, 0.9180186), ('L', 0.6997, 0.8625336), ('L', 0.6560747, 0.8203069), ('L', 0.6030161, 0.8055983), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6997, 0.8625336), ('L', 0.7384216, 0.9014197), ('L', 0.7610808, 0.8418207), ('L', 0.7277703, 0.7941151), ('L', 0.6679118, 0.7783471), ('L', 0.6560747, 0.8203069), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7277703, 0.7941151), ('L', 0.7766624, 0.7791865), ('L', 0.7591258, 0.7332943), ('L', 0.6791933, 0.7324357), ('L', 0.6679118, 0.7783471), ('Z',)], (75, 73, 49))
        art.path([('M', 0.6494671, 0.8836951), ('L', 0.6560747, 0.8203069), ('L', 0.6679118, 0.7783471), ('M', 0.6997, 0.8625336), ('L', 0.7277703, 0.7941151)], (75, 69, 46), fill=False, stroke_width=0.002720808)
        art.path([('M', 0.7205912, 0.6288221), ('L', 0.752693, 0.7033933), ('Q', 0.7677007, 0.7396472, 0.7977659, 0.7440723), ('L', 0.8344853, 0.7862238), ('L', 0.8691609, 0.7679554), ('L', 0.8809056, 0.6978113), ('L', 0.8868066, 0.6238349), ('L', 0.8684718, 0.5687178), ('L', 0.8058318, 0.5651723), ('L', 0.7356559, 0.5872673), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.00302308)
        art.path([('M', 0.752693, 0.7033933), ('L', 0.7977659, 0.7440723), ('L', 0.8344853, 0.7862238), ('L', 0.8349511, 0.7204991), ('L', 0.7965681, 0.668916), ('L', 0.7535676, 0.6497526), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8349511, 0.7204991), ('L', 0.8691609, 0.7679554), ('L', 0.8809056, 0.6978113), ('L', 0.8500444, 0.6400399), ('L', 0.8016159, 0.6194021), ('L', 0.7965681, 0.668916), ('Z',)], (116, 106, 73))
        art.path([('M', 0.8500444, 0.6400399), ('L', 0.8868066, 0.6238349), ('L', 0.8684718, 0.5687178), ('L', 0.8058318, 0.5651723), ('L', 0.8016159, 0.6194021), ('Z',)], (75, 73, 49))
        art.path([('M', 0.7977659, 0.7440723), ('L', 0.7965681, 0.668916), ('L', 0.8016159, 0.6194021), ('M', 0.8349511, 0.7204991), ('L', 0.8500444, 0.6400399)], (75, 69, 46), fill=False, stroke_width=0.002620002)
        art.path([('M', 0.8630961, 0.3782046), ('L', 0.8689885, 0.4745563), ('Q', 0.8714147, 0.5212346, 0.8923758, 0.5346844), ('L', 0.9093014, 0.5942473), ('L', 0.9389943, 0.5823237), ('L', 0.9641496, 0.5032082), ('L', 0.9859322, 0.4179894), ('L', 0.9855239, 0.3482546), ('L', 0.9405124, 0.326893), ('L', 0.8839323, 0.3335609), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002905964)
        art.path([('M', 0.8689885, 0.4745563), ('L', 0.8923758, 0.5346844), ('L', 0.9093014, 0.5942473), ('L', 0.9251579, 0.5172227), ('L', 0.9092413, 0.4461315), ('L', 0.8822916, 0.411829), ('Z',)], (155, 137, 96))
        art.path([('M', 0.9251579, 0.5172227), ('L', 0.9389943, 0.5823237), ('L', 0.9641496, 0.5032082), ('L', 0.9551992, 0.426918), ('L', 0.9246246, 0.3893943), ('L', 0.9092413, 0.4461315), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9551992, 0.426918), ('L', 0.9859322, 0.4179894), ('L', 0.9855239, 0.3482546), ('L', 0.9405124, 0.326893), ('L', 0.9246246, 0.3893943), ('Z',)], (75, 73, 49))
        art.path([('M', 0.8923758, 0.5346844), ('L', 0.9092413, 0.4461315), ('L', 0.9246246, 0.3893943), ('M', 0.9251579, 0.5172227), ('L', 0.9551992, 0.426918)], (75, 69, 46), fill=False, stroke_width=0.002518502)
        art.path([('M', 0.8607452, 0.09794755), ('L', 0.879994, 0.1925417), ('Q', 0.8888949, 0.2384281, 0.9115244, 0.2488307), ('L', 0.9365773, 0.3054591), ('L', 0.9643214, 0.2895203), ('L', 0.9782177, 0.2076749), ('L', 0.9879246, 0.1202549), ('L', 0.9778121, 0.05125551), ('L', 0.9302648, 0.03636431), ('L', 0.8751636, 0.05083936), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.002905964)
        art.path([('M', 0.879994, 0.1925417), ('L', 0.9115244, 0.2488307), ('L', 0.9365773, 0.3054591), ('L', 0.9415566, 0.226978), ('L', 0.9158978, 0.1587931), ('L', 0.884435, 0.1285739), ('Z',)], (155, 137, 96))
        art.path([('M', 0.9415566, 0.226978), ('L', 0.9643214, 0.2895203), ('L', 0.9782177, 0.2076749), ('L', 0.9587336, 0.1333724), ('L', 0.9232328, 0.1004678), ('L', 0.9158978, 0.1587931), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9587336, 0.1333724), ('L', 0.9879246, 0.1202549), ('L', 0.9778121, 0.05125551), ('L', 0.9302648, 0.03636431), ('L', 0.9232328, 0.1004678), ('Z',)], (75, 73, 49))
        art.path([('M', 0.9115244, 0.2488307), ('L', 0.9158978, 0.1587931), ('L', 0.9232328, 0.1004678), ('M', 0.9415566, 0.226978), ('L', 0.9587336, 0.1333724)], (75, 69, 46), fill=False, stroke_width=0.002518502)
        art.path([('M', 0.002083333, 0.03990453), ('Q', 0.1517708, 0.1097375, 0.2715208, 0.0598568), ('Q', 0.3912708, 0.009976134, 0.521, 0.0598568), ('Q', 0.6507292, 0.1097375, 0.7605, 0.0598568), ('Q', 0.8702708, 0.009976134, 1, 0.0299284), ('L', 1, 0), ('L', 0.002083333, 0), ('Z',)], (104, 84, 55))


class ArtEnvironmentCaveSomeCaveAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\some cave assets / 2', 'source': 'Environment/cave/some cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0264423076923077}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [53, 37, 22]), (0.65, [59, 43, 25]), (1.0, [87, 64, 36])], 'axis': (0.0, 0.0, 0.2, 1.0)}
        gradient_2 = {'stops': [(0.0, [113, 86, 48]), (1.0, [87, 64, 36])], 'axis': (0.0, 0.0, 1.0, 0.0), 'radial': (0.5, 0.5, 0.5)}
        gradient_3 = {'stops': [(0.0, [57, 42, 24]), (1.0, [106, 76, 41])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0, 1), ('L', 1, 1), ('L', 1, 0), ('L', 0, 0), ('Z',)], (59, 43, 25), gradient=gradient_1)
        art.path([('M', 0.04, 1), ('L', 0.24, 1), ('Q', 0.19, 0.85, 0.23, 0.76), ('L', 0.15, 0.55), ('Q', 0.12, 0.41, 0.06, 0.34), ('L', 0, 0.32), ('L', 0, 0.64), ('Q', 0.09, 0.8, 0.04, 1), ('Z',), ('M', 0.6, 1), ('L', 0.7, 1), ('L', 0.65, 0.81), ('L', 0.71, 0.69), ('L', 0.65, 0.51), ('L', 0.58, 0.32), ('L', 0.48, 0.27), ('L', 0.51, 0.43), ('L', 0.58, 0.58), ('L', 0.55, 0.76), ('Z',), ('M', 0.92, 1), ('L', 1, 1), ('L', 1, 0.28), ('L', 0.88, 0.35), ('L', 0.83, 0.46), ('L', 0.89, 0.66), ('L', 0.86, 0.79), ('Z',)], (45, 33, 21), 0.42)
        art.path([('M', 0.06, 0.91), ('Q', 0.15, 0.97, 0.24, 0.92), ('L', 0.19, 0.75), ('L', 0.09, 0.63), ('L', 0.02, 0.67), ('Z',), ('M', 0.28, 1), ('L', 0.48, 1), ('L', 0.52, 0.9), ('L', 0.4, 0.74), ('L', 0.27, 0.79), ('Z',), ('M', 0.7, 0.91), ('Q', 0.83, 0.97, 0.88, 0.87), ('L', 0.83, 0.69), ('L', 0.71, 0.63), ('L', 0.65, 0.74), ('Z',), ('M', 0.2, 0.64), ('Q', 0.32, 0.73, 0.4, 0.64), ('L', 0.37, 0.45), ('L', 0.24, 0.32), ('L', 0.12, 0.38), ('Z',), ('M', 0.45, 0.61), ('L', 0.59, 0.66), ('L', 0.62, 0.52), ('L', 0.53, 0.3), ('L', 0.4, 0.24), ('L', 0.37, 0.38), ('Z',), ('M', 0.76, 0.56), ('Q', 0.86, 0.6, 0.91, 0.44), ('L', 0.86, 0.28), ('L', 0.7, 0.28), ('L', 0.66, 0.39), ('Z',)], (87, 64, 36), gradient=gradient_2)
        art.path([('M', 0, 0.24), ('Q', 0.12, 0.29, 0.23, 0.24), ('Q', 0.34, 0.19, 0.48, 0.25), ('Q', 0.62, 0.31, 0.73, 0.24), ('Q', 0.84, 0.17, 1, 0.27), ('L', 1, 0), ('L', 0, 0), ('Z',)], (106, 76, 41), gradient=gradient_3)
        art.path([('M', 0, 0.28), ('L', 0.09, 0.33), ('L', 0.17, 0.31), ('L', 0.21, 0.26), ('L', 0.12, 0.22), ('L', 0.01, 0.22), ('Z',), ('M', 0.4, 0.27), ('L', 0.5, 0.34), ('L', 0.57, 0.33), ('L', 0.62, 0.27), ('L', 0.52, 0.23), ('Z',), ('M', 0.69, 0.27), ('L', 0.78, 0.32), ('L', 0.86, 0.29), ('L', 0.9, 0.24), ('L', 0.78, 0.21), ('Z',)], (97, 73, 41), 0.65)
        art.path([('M', 0.03, 0.16), ('Q', 0.11, 0.21, 0.2, 0.18), ('L', 0.24, 0.15), ('L', 0.15, 0.12), ('L', 0.05, 0.12), ('Z',), ('M', 0.3, 0.18), ('L', 0.43, 0.21), ('L', 0.49, 0.18), ('L', 0.43, 0.15), ('L', 0.31, 0.15), ('Z',), ('M', 0.58, 0.15), ('L', 0.68, 0.2), ('L', 0.8, 0.18), ('L', 0.83, 0.15), ('L', 0.73, 0.11), ('L', 0.6, 0.12), ('Z',), ('M', 0.05, 0.05), ('L', 0.17, 0.11), ('L', 0.28, 0.1), ('L', 0.33, 0.06), ('L', 0.25, 0.02), ('L', 0.11, 0.01), ('Z',), ('M', 0.39, 0.06), ('L', 0.51, 0.11), ('L', 0.65, 0.09), ('L', 0.68, 0.06), ('L', 0.57, 0.02), ('L', 0.41, 0.02), ('Z',), ('M', 0.78, 0.06), ('L', 0.88, 0.12), ('L', 1, 0.1), ('L', 1, 0.02), ('L', 0.86, 0), ('Z',)], (122, 91, 50), 0.48)
        art.path([('M', 0, 0.11), ('Q', 0.18, 0.09, 0.29, 0.13), ('M', 0.32, 0.04), ('L', 0.37, 0.1), ('L', 0.5, 0.13), ('M', 0.62, 0.01), ('L', 0.72, 0.08), ('L', 0.83, 0.1), ('M', 0.17, 0.21), ('L', 0.26, 0.23), ('L', 0.34, 0.21), ('M', 0.77, 0.2), ('L', 0.94, 0.23)], (52, 38, 23), 0.4, fill=False, stroke_width=0.007)


class ArtEnvironmentCaveSomeCaveAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\some cave assets / 3', 'source': 'Environment/cave/some cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.2526315789473683}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.00210084, 0.005263158), ('L', 0.03203782, 0.8287105), ('L', 0.1517857, 0.9378421), ('L', 0.3314076, 0.8981579), ('L', 0.4511555, 0.9973684), ('L', 0.6906513, 0.9477632), ('L', 0.8403361, 0.8882368), ('L', 0.970063, 0.9378421), ('L', 1, 0.005263158), ('Z',)], (96, 83, 54), gradient=gradient_1)
        art.path([('M', 0.008886555, 0.5608421), ('L', 0.04620798, 0.7409092), ('Q', 0.06317227, 0.8282145, 0.1208508, 0.8500408), ('L', 0.1785294, 0.9591724), ('L', 0.2531723, 0.9318895), ('L', 0.3006723, 0.7791053), ('L', 0.3379937, 0.6154079), ('L', 0.3210294, 0.48445), ('L', 0.1988866, 0.4517105), ('L', 0.0529937, 0.4735368), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.006454079)
        art.path([('M', 0.04620798, 0.7409092), ('L', 0.1208508, 0.8500408), ('L', 0.1785294, 0.9591724), ('L', 0.2022794, 0.8118447), ('L', 0.1446008, 0.6808868), ('L', 0.06656513, 0.6208645), ('Z',)], (155, 137, 96))
        art.path([('M', 0.2022794, 0.8118447), ('L', 0.2531723, 0.9318895), ('L', 0.3006723, 0.7791053), ('L', 0.259958, 0.6372342), ('L', 0.1717437, 0.5717553), ('L', 0.1446008, 0.6808868), ('Z',)], (116, 106, 73))
        art.path([('M', 0.259958, 0.6372342), ('L', 0.3379937, 0.6154079), ('L', 0.3210294, 0.48445), ('L', 0.1988866, 0.4517105), ('L', 0.1717437, 0.5717553), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1208508, 0.8500408), ('L', 0.1446008, 0.6808868), ('L', 0.1717437, 0.5717553), ('M', 0.2022794, 0.8118447), ('L', 0.259958, 0.6372342)], (75, 69, 46), fill=False, stroke_width=0.005593535)
        art.path([('M', 0.2585609, 0.5985421), ('L', 0.29698, 0.7753353), ('Q', 0.3144433, 0.8610532, 0.3738183, 0.8824826), ('L', 0.4331933, 0.98963), ('L', 0.5100315, 0.9628432), ('L', 0.5589286, 0.8128368), ('L', 0.5973477, 0.6521158), ('L', 0.5798845, 0.5235389), ('L', 0.4541492, 0.4913947), ('L', 0.3039653, 0.5128242), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.006488501)
        art.path([('M', 0.29698, 0.7753353), ('L', 0.3738183, 0.8824826), ('L', 0.4331933, 0.98963), ('L', 0.4576418, 0.8449811), ('L', 0.3982668, 0.7164042), ('L', 0.3179359, 0.6574732), ('Z',)], (155, 137, 96))
        art.path([('M', 0.4576418, 0.8449811), ('L', 0.5100315, 0.9628432), ('L', 0.5589286, 0.8128368), ('L', 0.5170168, 0.6735453), ('L', 0.426208, 0.6092568), ('L', 0.3982668, 0.7164042), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5170168, 0.6735453), ('L', 0.5973477, 0.6521158), ('L', 0.5798845, 0.5235389), ('L', 0.4541492, 0.4913947), ('L', 0.426208, 0.6092568), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3738183, 0.8824826), ('L', 0.3982668, 0.7164042), ('L', 0.426208, 0.6092568), ('M', 0.4576418, 0.8449811), ('L', 0.5170168, 0.6735453)], (75, 69, 46), fill=False, stroke_width=0.005623367)
        art.path([('M', 0.5888655, 0.5846526), ('L', 0.6327731, 0.7548979), ('Q', 0.6527311, 0.8374411, 0.7205882, 0.8580768), ('L', 0.7884454, 0.9612558), ('L', 0.8762605, 0.9354611), ('L', 0.9321429, 0.7910105), ('L', 0.9760504, 0.6362421), ('L', 0.9560924, 0.5124274), ('L', 0.812395, 0.4814737), ('L', 0.6407563, 0.5021095), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.006806834)
        art.path([('M', 0.6327731, 0.7548979), ('L', 0.7205882, 0.8580768), ('L', 0.7884454, 0.9612558), ('L', 0.8163866, 0.8219642), ('L', 0.7485294, 0.6981495), ('L', 0.6567227, 0.6414011), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8163866, 0.8219642), ('L', 0.8762605, 0.9354611), ('L', 0.9321429, 0.7910105), ('L', 0.8842437, 0.6568779), ('L', 0.7804622, 0.5949705), ('L', 0.7485294, 0.6981495), ('Z',)], (116, 106, 73))
        art.path([('M', 0.8842437, 0.6568779), ('L', 0.9760504, 0.6362421), ('L', 0.9560924, 0.5124274), ('L', 0.812395, 0.4814737), ('L', 0.7804622, 0.5949705), ('Z',)], (75, 73, 49))
        art.path([('M', 0.7205882, 0.8580768), ('L', 0.7485294, 0.6981495), ('L', 0.7804622, 0.5949705), ('M', 0.8163866, 0.8219642), ('L', 0.8842437, 0.6568779)], (75, 69, 46), fill=False, stroke_width=0.005899256)
        art.path([('M', 0.03962185, 0.1580474), ('L', 0.08133403, 0.3446624), ('Q', 0.1002941, 0.4351424, 0.1647584, 0.4577624), ('L', 0.2292227, 0.5708624), ('L', 0.3126471, 0.5425874), ('L', 0.3657353, 0.3842474), ('L', 0.4074475, 0.2145974), ('L', 0.3884874, 0.07887737), ('L', 0.2519748, 0.04494737), ('L', 0.08891807, 0.06756737), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.006946127)
        art.path([('M', 0.08133403, 0.3446624), ('L', 0.1647584, 0.4577624), ('L', 0.2292227, 0.5708624), ('L', 0.2557668, 0.4181774), ('L', 0.1913025, 0.2824574), ('L', 0.1040861, 0.2202524), ('Z',)], (155, 137, 96))
        art.path([('M', 0.2557668, 0.4181774), ('L', 0.3126471, 0.5425874), ('L', 0.3657353, 0.3842474), ('L', 0.3202311, 0.2372174), ('L', 0.2216387, 0.1693574), ('L', 0.1913025, 0.2824574), ('Z',)], (116, 106, 73))
        art.path([('M', 0.3202311, 0.2372174), ('L', 0.4074475, 0.2145974), ('L', 0.3884874, 0.07887737), ('L', 0.2519748, 0.04494737), ('L', 0.2216387, 0.1693574), ('Z',)], (75, 73, 49))
        art.path([('M', 0.1647584, 0.4577624), ('L', 0.1913025, 0.2824574), ('L', 0.2216387, 0.1693574), ('M', 0.2557668, 0.4181774), ('L', 0.3202311, 0.2372174)], (75, 69, 46), fill=False, stroke_width=0.006019976)
        art.path([('M', 0.338792, 0.1362211), ('L', 0.3794065, 0.3359318), ('Q', 0.3978676, 0.4327613, 0.4606355, 0.4569687), ('L', 0.5234034, 0.5780055), ('L', 0.6046324, 0.5477463), ('L', 0.6563235, 0.3782947), ('L', 0.696938, 0.1967395), ('L', 0.6784769, 0.05149526), ('L', 0.5455567, 0.01518421), ('L', 0.386791, 0.03939158), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.007090539)
        art.path([('M', 0.3794065, 0.3359318), ('L', 0.4606355, 0.4569687), ('L', 0.5234034, 0.5780055), ('L', 0.5492489, 0.4146058), ('L', 0.4864811, 0.2693616), ('L', 0.4015599, 0.2027913), ('Z',)], (155, 137, 96))
        art.path([('M', 0.5492489, 0.4146058), ('L', 0.6046324, 0.5477463), ('L', 0.6563235, 0.3782947), ('L', 0.6120168, 0.2209468), ('L', 0.5160189, 0.1483247), ('L', 0.4864811, 0.2693616), ('Z',)], (116, 106, 73))
        art.path([('M', 0.6120168, 0.2209468), ('L', 0.696938, 0.1967395), ('L', 0.6784769, 0.05149526), ('L', 0.5455567, 0.01518421), ('L', 0.5160189, 0.1483247), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4606355, 0.4569687), ('L', 0.4864811, 0.2693616), ('L', 0.5160189, 0.1483247), ('M', 0.5492489, 0.4146058), ('L', 0.6120168, 0.2209468)], (75, 69, 46), fill=False, stroke_width=0.006145134)
        art.path([('M', 0.657521, 0.1421737), ('L', 0.6948424, 0.3189668), ('Q', 0.7118067, 0.4046847, 0.7694853, 0.4261142), ('L', 0.8271639, 0.5332616), ('L', 0.9018067, 0.5064747), ('L', 0.9493067, 0.3564684), ('L', 0.9866282, 0.1957474), ('L', 0.9696639, 0.06717053), ('L', 0.847521, 0.03502632), ('L', 0.7016282, 0.05645579), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.006395136)
        art.path([('M', 0.6948424, 0.3189668), ('L', 0.7694853, 0.4261142), ('L', 0.8271639, 0.5332616), ('L', 0.8509139, 0.3886126), ('L', 0.7932353, 0.2600358), ('L', 0.7151996, 0.2011047), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8509139, 0.3886126), ('L', 0.9018067, 0.5064747), ('L', 0.9493067, 0.3564684), ('L', 0.9085924, 0.2171768), ('L', 0.8203782, 0.1528884), ('L', 0.7932353, 0.2600358), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9085924, 0.2171768), ('L', 0.9866282, 0.1957474), ('L', 0.9696639, 0.06717053), ('L', 0.847521, 0.03502632), ('L', 0.8203782, 0.1528884), ('Z',)], (75, 73, 49))
        art.path([('M', 0.7694853, 0.4261142), ('L', 0.7932353, 0.2600358), ('L', 0.8203782, 0.1528884), ('M', 0.8509139, 0.3886126), ('L', 0.9085924, 0.2171768)], (75, 69, 46), fill=False, stroke_width=0.005542451)
        art.path([('M', 0.00210084, 0.04494737), ('Q', 0.2715336, 0.1243158, 0.4711134, 0.05486842), ('Q', 0.6706933, -0.01457895, 1, 0.05486842), ('L', 1, 0.005263158), ('L', 0.00210084, 0.005263158), ('Z',)], (109, 89, 59))


class ArtEnvironmentCaveSomeCaveAssetsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\some cave assets / 4', 'source': 'Environment/cave/some cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0241545893719808}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [33, 28, 20]), (1.0, [71, 56, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0, 0.9975845), ('L', 1, 0.9975845), ('L', 1, 0), ('L', 0, 0), ('Z',)], (71, 56, 35), gradient=gradient_1)
        art.path([('M', 0.0068, 0.4688647), ('L', 0.0442, 0.6663865), ('Q', 0.0612, 0.7621546, 0.119, 0.7860966), ('L', 0.1768, 0.9058068), ('L', 0.2516, 0.8758792), ('L', 0.2992, 0.708285), ('L', 0.3366, 0.5287198), ('L', 0.3196, 0.3850676), ('L', 0.1972, 0.3491546), ('L', 0.051, 0.3730966), ('Z',)], (96, 83, 54), 0.28, gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.006766767, stroke_alpha=0.28)
        art.path([('M', 0.0442, 0.6663865), ('L', 0.119, 0.7860966), ('L', 0.1768, 0.9058068), ('L', 0.2006, 0.7441981), ('L', 0.1428, 0.6005459), ('L', 0.0646, 0.5347053), ('Z',)], (155, 137, 96), 0.28)
        art.path([('M', 0.2006, 0.7441981), ('L', 0.2516, 0.8758792), ('L', 0.2992, 0.708285), ('L', 0.2584, 0.5526618), ('L', 0.17, 0.4808357), ('L', 0.1428, 0.6005459), ('Z',)], (116, 106, 73), 0.28)
        art.path([('M', 0.2584, 0.5526618), ('L', 0.3366, 0.5287198), ('L', 0.3196, 0.3850676), ('L', 0.1972, 0.3491546), ('L', 0.17, 0.4808357), ('Z',)], (75, 73, 49), 0.28)
        art.path([('M', 0.119, 0.7860966), ('L', 0.1428, 0.6005459), ('L', 0.17, 0.4808357), ('M', 0.2006, 0.7441981), ('L', 0.2584, 0.5526618)], (75, 69, 46), 0.28, fill=False, stroke_width=0.005864531)
        art.path([('M', 0.2574, 0.5386957), ('L', 0.2981, 0.7691377), ('Q', 0.3166, 0.8808671, 0.3795, 0.9087995), ('L', 0.4424, 1.048461), ('L', 0.5238, 1.013546), ('L', 0.5756, 0.8180193), ('L', 0.6163, 0.6085266), ('L', 0.5978, 0.4409324), ('L', 0.4646, 0.3990338), ('L', 0.3055, 0.4269662), ('Z',)], (96, 83, 54), 0.28, gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.007624581, stroke_alpha=0.28)
        art.path([('M', 0.2981, 0.7691377), ('L', 0.3795, 0.9087995), ('L', 0.4424, 1.048461), ('L', 0.4683, 0.8599179), ('L', 0.4054, 0.6923237), ('L', 0.3203, 0.6155097), ('Z',)], (155, 137, 96), 0.28)
        art.path([('M', 0.4683, 0.8599179), ('L', 0.5238, 1.013546), ('L', 0.5756, 0.8180193), ('L', 0.5312, 0.6364589), ('L', 0.435, 0.5526618), ('L', 0.4054, 0.6923237), ('Z',)], (116, 106, 73), 0.28)
        art.path([('M', 0.5312, 0.6364589), ('L', 0.6163, 0.6085266), ('L', 0.5978, 0.4409324), ('L', 0.4646, 0.3990338), ('L', 0.435, 0.5526618), ('Z',)], (75, 73, 49), 0.28)
        art.path([('M', 0.3795, 0.9087995), ('L', 0.4054, 0.6923237), ('L', 0.435, 0.5526618), ('M', 0.4683, 0.8599179), ('L', 0.5312, 0.6364589)], (75, 69, 46), 0.28, fill=False, stroke_width=0.00660797)
        art.path([('M', 0.6084, 0.4708599), ('L', 0.6546, 0.6881338), ('Q', 0.6756, 0.7934787, 0.747, 0.819815), ('L', 0.8184, 0.9514961), ('L', 0.9108, 0.9185758), ('L', 0.9696, 0.7342222), ('L', 1.0158, 0.5367005), ('L', 0.9948, 0.3786831), ('L', 0.8436, 0.3391787), ('L', 0.663, 0.365515), ('Z',)], (96, 83, 54), 0.28, gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.007887924, stroke_alpha=0.28)
        art.path([('M', 0.6546, 0.6881338), ('L', 0.747, 0.819815), ('L', 0.8184, 0.9514961), ('L', 0.8478, 0.7737266), ('L', 0.7764, 0.6157092), ('L', 0.6798, 0.5432845), ('Z',)], (155, 137, 96), 0.28)
        art.path([('M', 0.8478, 0.7737266), ('L', 0.9108, 0.9185758), ('L', 0.9696, 0.7342222), ('L', 0.9192, 0.5630367), ('L', 0.81, 0.484028), ('L', 0.7764, 0.6157092), ('Z',)], (116, 106, 73), 0.28)
        art.path([('M', 0.9192, 0.5630367), ('L', 1.0158, 0.5367005), ('L', 0.9948, 0.3786831), ('L', 0.8436, 0.3391787), ('L', 0.81, 0.484028), ('Z',)], (75, 73, 49), 0.28)
        art.path([('M', 0.747, 0.819815), ('L', 0.7764, 0.6157092), ('L', 0.81, 0.484028), ('M', 0.8478, 0.7737266), ('L', 0.9192, 0.5630367)], (75, 69, 46), 0.28, fill=False, stroke_width=0.006836201)
        art.path([('M', 0, 0.3391787), ('Q', 0.29, 0.4090097, 0.53, 0.3391787), ('Q', 0.77, 0.2693478, 1, 0.3591304), ('L', 1, 0), ('L', 0, 0), ('Z',)], (101, 71, 38))
        art.path([('M', 0.0064, 0.1596135), ('L', 0.0416, 0.208994), ('Q', 0.0576, 0.232936, 0.112, 0.2389215), ('L', 0.1664, 0.268849), ('L', 0.2368, 0.2613671), ('L', 0.2816, 0.2194686), ('L', 0.3168, 0.1745773), ('L', 0.3008, 0.1386643), ('L', 0.1856, 0.129686), ('L', 0.048, 0.1356715), ('Z',)], (96, 83, 54), gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.003282364)
        art.path([('M', 0.0416, 0.208994), ('L', 0.112, 0.2389215), ('L', 0.1664, 0.268849), ('L', 0.1888, 0.2284469), ('L', 0.1344, 0.1925338), ('L', 0.0608, 0.1760737), ('Z',)], (155, 137, 96))
        art.path([('M', 0.1888, 0.2284469), ('L', 0.2368, 0.2613671), ('L', 0.2816, 0.2194686), ('L', 0.2432, 0.1805628), ('L', 0.16, 0.1626063), ('L', 0.1344, 0.1925338), ('Z',)], (116, 106, 73))
        art.path([('M', 0.2432, 0.1805628), ('L', 0.3168, 0.1745773), ('L', 0.3008, 0.1386643), ('L', 0.1856, 0.129686), ('L', 0.16, 0.1626063), ('Z',)], (75, 73, 49))
        art.path([('M', 0.112, 0.2389215), ('L', 0.1344, 0.1925338), ('L', 0.16, 0.1626063), ('M', 0.1888, 0.2284469), ('L', 0.2432, 0.1805628)], (75, 69, 46), fill=False, stroke_width=0.002844715)
        art.path([('M', 0.2966, 0.2174734), ('L', 0.3329, 0.2635618), ('Q', 0.3494, 0.2859077, 0.4055, 0.2914942), ('L', 0.4616, 0.3194266), ('L', 0.5342, 0.3124435), ('L', 0.5804, 0.2733382), ('L', 0.6167, 0.2314396), ('L', 0.6002, 0.1979208), ('L', 0.4814, 0.1895411), ('L', 0.3395, 0.1951275), ('Z',)], (96, 83, 54), gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.003220232)
        art.path([('M', 0.3329, 0.2635618), ('L', 0.4055, 0.2914942), ('L', 0.4616, 0.3194266), ('L', 0.4847, 0.2817179), ('L', 0.4286, 0.248199), ('L', 0.3527, 0.2328362), ('Z',)], (155, 137, 96))
        art.path([('M', 0.4847, 0.2817179), ('L', 0.5342, 0.3124435), ('L', 0.5804, 0.2733382), ('L', 0.5408, 0.2370261), ('L', 0.455, 0.2202667), ('L', 0.4286, 0.248199), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5408, 0.2370261), ('L', 0.6167, 0.2314396), ('L', 0.6002, 0.1979208), ('L', 0.4814, 0.1895411), ('L', 0.455, 0.2202667), ('Z',)], (75, 73, 49))
        art.path([('M', 0.4055, 0.2914942), ('L', 0.4286, 0.248199), ('L', 0.455, 0.2202667), ('M', 0.4847, 0.2817179), ('L', 0.5408, 0.2370261)], (75, 69, 46), fill=False, stroke_width=0.002790867)
        art.path([('M', 0.6568, 0.1695894), ('L', 0.6942, 0.2189698), ('Q', 0.7112, 0.2429118, 0.769, 0.2488973), ('L', 0.8268, 0.2788249), ('L', 0.9016, 0.271343), ('L', 0.9492, 0.2294444), ('L', 0.9866, 0.1845531), ('L', 0.9696, 0.1486401), ('L', 0.8472, 0.1396618), ('L', 0.701, 0.1456473), ('Z',)], (96, 83, 54), gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.003383383)
        art.path([('M', 0.6942, 0.2189698), ('L', 0.769, 0.2488973), ('L', 0.8268, 0.2788249), ('L', 0.8506, 0.2384227), ('L', 0.7928, 0.2025097), ('L', 0.7146, 0.1860495), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8506, 0.2384227), ('L', 0.9016, 0.271343), ('L', 0.9492, 0.2294444), ('L', 0.9084, 0.1905386), ('L', 0.82, 0.1725821), ('L', 0.7928, 0.2025097), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9084, 0.1905386), ('L', 0.9866, 0.1845531), ('L', 0.9696, 0.1486401), ('L', 0.8472, 0.1396618), ('L', 0.82, 0.1725821), ('Z',)], (75, 73, 49))
        art.path([('M', 0.769, 0.2488973), ('L', 0.7928, 0.2025097), ('L', 0.82, 0.1725821), ('M', 0.8506, 0.2384227), ('L', 0.9084, 0.1905386)], (75, 69, 46), fill=False, stroke_width=0.002932266)
        art.path([('M', -0.0532, -0.01995169), ('L', -0.0158, 0.04588889), ('Q', 0.0012, 0.07781159, 0.059, 0.08579227), ('L', 0.1168, 0.1256957), ('L', 0.1916, 0.1157198), ('L', 0.2392, 0.05985507), ('L', 0.2766, -2.220446e-16), ('L', 0.2596, -0.04788406), ('L', 0.1372, -0.05985507), ('L', -0.009, -0.0518744), ('Z',)], (96, 83, 54), gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.003906795)
        art.path([('M', -0.0158, 0.04588889), ('L', 0.059, 0.08579227), ('L', 0.1168, 0.1256957), ('L', 0.1406, 0.07182609), ('L', 0.0828, 0.02394203), ('L', 0.0046, 0.001995169), ('Z',)], (155, 137, 96))
        art.path([('M', 0.1406, 0.07182609), ('L', 0.1916, 0.1157198), ('L', 0.2392, 0.05985507), ('L', 0.1984, 0.007980676), ('L', 0.11, -0.01596135), ('L', 0.0828, 0.02394203), ('Z',)], (116, 106, 73))
        art.path([('M', 0.1984, 0.007980676), ('L', 0.2766, -2.220446e-16), ('L', 0.2596, -0.04788406), ('L', 0.1372, -0.05985507), ('L', 0.11, -0.01596135), ('Z',)], (75, 73, 49))
        art.path([('M', 0.059, 0.08579227), ('L', 0.0828, 0.02394203), ('L', 0.11, -0.01596135), ('M', 0.1406, 0.07182609), ('L', 0.1984, 0.007980676)], (75, 69, 46), fill=False, stroke_width=0.003385889)
        art.path([('M', 0.2578, -0.007980676), ('L', 0.3007, 0.06115193), ('Q', 0.3202, 0.09467077, 0.3865, 0.1030505), ('L', 0.4528, 0.144949), ('L', 0.5386, 0.1344744), ('L', 0.5932, 0.07581643), ('L', 0.6361, 0.0129686), ('L', 0.6166, -0.03730966), ('L', 0.4762, -0.04987923), ('L', 0.3085, -0.04149952), ('Z',)], (96, 83, 54), gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.004287539)
        art.path([('M', 0.3007, 0.06115193), ('L', 0.3865, 0.1030505), ('L', 0.4528, 0.144949), ('L', 0.4801, 0.08838599), ('L', 0.4138, 0.03810773), ('L', 0.3241, 0.01506353), ('Z',)], (155, 137, 96))
        art.path([('M', 0.4801, 0.08838599), ('L', 0.5386, 0.1344744), ('L', 0.5932, 0.07581643), ('L', 0.5464, 0.02134831), ('L', 0.445, -0.003790821), ('L', 0.4138, 0.03810773), ('Z',)], (116, 106, 73))
        art.path([('M', 0.5464, 0.02134831), ('L', 0.6361, 0.0129686), ('L', 0.6166, -0.03730966), ('L', 0.4762, -0.04987923), ('L', 0.445, -0.003790821), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3865, 0.1030505), ('L', 0.4138, 0.03810773), ('L', 0.445, -0.003790821), ('M', 0.4801, 0.08838599), ('L', 0.5464, 0.02134831)], (75, 69, 46), fill=False, stroke_width=0.003715867)
        art.path([('M', 0.6776, -0.01995169), ('L', 0.7194, 0.04588889), ('Q', 0.7384, 0.07781159, 0.803, 0.08579227), ('L', 0.8676, 0.1256957), ('L', 0.9512, 0.1157198), ('L', 1.0044, 0.05985507), ('L', 1.0462, -2.220446e-16), ('L', 1.0272, -0.04788406), ('L', 0.8904, -0.05985507), ('L', 0.727, -0.0518744), ('Z',)], (96, 83, 54), gradient=gradient_2, stroke=(57, 55, 40), stroke_width=0.004130217)
        art.path([('M', 0.7194, 0.04588889), ('L', 0.803, 0.08579227), ('L', 0.8676, 0.1256957), ('L', 0.8942, 0.07182609), ('L', 0.8296, 0.02394203), ('L', 0.7422, 0.001995169), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8942, 0.07182609), ('L', 0.9512, 0.1157198), ('L', 1.0044, 0.05985507), ('L', 0.9588, 0.007980676), ('L', 0.86, -0.01596135), ('L', 0.8296, 0.02394203), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9588, 0.007980676), ('L', 1.0462, -2.220446e-16), ('L', 1.0272, -0.04788406), ('L', 0.8904, -0.05985507), ('L', 0.86, -0.01596135), ('Z',)], (75, 73, 49))
        art.path([('M', 0.803, 0.08579227), ('L', 0.8296, 0.02394203), ('L', 0.86, -0.01596135), ('M', 0.8942, 0.07182609), ('L', 0.9588, 0.007980676)], (75, 69, 46), fill=False, stroke_width=0.003579522)


class ArtEnvironmentCaveSomeCaveAssetsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\some cave assets / 5', 'source': 'Environment/cave/some cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 5.588235294117647}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.007406316, 0.1389706), ('L', 0.03366737, 0.2966912), ('Q', 0.04560421, 0.3731618, 0.08618947, 0.3922794), ('L', 0.1267747, 0.4878676), ('L', 0.1792968, 0.4639706), ('L', 0.21272, 0.3301471), ('L', 0.2389811, 0.1867647), ('L', 0.2270442, 0.07205882), ('L', 0.1410989, 0.04338235), ('L', 0.03844211, 0.0625), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.005066852)
        art.path([('M', 0.03366737, 0.2966912), ('L', 0.08618947, 0.3922794), ('L', 0.1267747, 0.4878676), ('L', 0.1434863, 0.3588235), ('L', 0.1029011, 0.2441176), ('L', 0.04799158, 0.1915441), ('Z',)], (155, 137, 96))
        art.path([('M', 0.1434863, 0.3588235), ('L', 0.1792968, 0.4639706), ('L', 0.21272, 0.3301471), ('L', 0.1840716, 0.2058824), ('L', 0.122, 0.1485294), ('L', 0.1029011, 0.2441176), ('Z',)], (116, 106, 73))
        art.path([('M', 0.1840716, 0.2058824), ('L', 0.2389811, 0.1867647), ('L', 0.2270442, 0.07205882), ('L', 0.1410989, 0.04338235), ('L', 0.122, 0.1485294), ('Z',)], (75, 73, 49))
        art.path([('M', 0.08618947, 0.3922794), ('L', 0.1029011, 0.2441176), ('L', 0.122, 0.1485294), ('M', 0.1434863, 0.3588235), ('L', 0.1840716, 0.2058824)], (75, 69, 46), fill=False, stroke_width=0.004391272)
        art.path([('M', 0.1876526, 0.1523529), ('L', 0.2204789, 0.3794706), ('Q', 0.2354, 0.4895882, 0.2861316, 0.5171176), ('L', 0.3368632, 0.6547647), ('L', 0.4025158, 0.6203529), ('L', 0.4442947, 0.4276471), ('L', 0.4771211, 0.2211765), ('L', 0.4622, 0.056), ('L', 0.3547684, 0.01470588), ('L', 0.2264474, 0.04223529), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.006797895)
        art.path([('M', 0.2204789, 0.3794706), ('L', 0.2861316, 0.5171176), ('L', 0.3368632, 0.6547647), ('L', 0.3577526, 0.4689412), ('L', 0.3070211, 0.3037647), ('L', 0.2383842, 0.2280588), ('Z',)], (155, 137, 96))
        art.path([('M', 0.3577526, 0.4689412), ('L', 0.4025158, 0.6203529), ('L', 0.4442947, 0.4276471), ('L', 0.4084842, 0.2487059), ('L', 0.3308947, 0.1661176), ('L', 0.3070211, 0.3037647), ('Z',)], (116, 106, 73))
        art.path([('M', 0.4084842, 0.2487059), ('L', 0.4771211, 0.2211765), ('L', 0.4622, 0.056), ('L', 0.3547684, 0.01470588), ('L', 0.3308947, 0.1661176), ('Z',)], (75, 73, 49))
        art.path([('M', 0.2861316, 0.5171176), ('L', 0.3070211, 0.3037647), ('L', 0.3308947, 0.1661176), ('M', 0.3577526, 0.4689412), ('L', 0.4084842, 0.2487059)], (75, 69, 46), fill=False, stroke_width=0.005891509)
        art.path([('M', 0.4279811, 0.2116176), ('L', 0.4695611, 0.52075), ('Q', 0.4884611, 0.6706324, 0.5527211, 0.7081029), ('L', 0.6169811, 0.8954559), ('L', 0.7001411, 0.8486176), ('L', 0.7530611, 0.5863235), ('L', 0.7946411, 0.3052941), ('L', 0.7757411, 0.08047059), ('L', 0.6396611, 0.02426471), ('L', 0.4771211, 0.06173529), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.008925908)
        art.path([('M', 0.4695611, 0.52075), ('L', 0.5527211, 0.7081029), ('L', 0.6169811, 0.8954559), ('L', 0.6434411, 0.6425294), ('L', 0.5791811, 0.4177059), ('L', 0.4922411, 0.3146618), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6434411, 0.6425294), ('L', 0.7001411, 0.8486176), ('L', 0.7530611, 0.5863235), ('L', 0.7077011, 0.3427647), ('L', 0.6094211, 0.2303529), ('L', 0.5791811, 0.4177059), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7077011, 0.3427647), ('L', 0.7946411, 0.3052941), ('L', 0.7757411, 0.08047059), ('L', 0.6396611, 0.02426471), ('L', 0.6094211, 0.2303529), ('Z',)], (75, 73, 49))
        art.path([('M', 0.5527211, 0.7081029), ('L', 0.5791811, 0.4177059), ('L', 0.6094211, 0.2303529), ('M', 0.6434411, 0.6425294), ('L', 0.7077011, 0.3427647)], (75, 69, 46), fill=False, stroke_width=0.007735787)
        art.path([('M', 0.7242137, 0.1332353), ('L', 0.7537574, 0.2972647), ('Q', 0.7671863, 0.3767941, 0.8128447, 0.3966765), ('L', 0.8585032, 0.4960882), ('L', 0.9175905, 0.4712353), ('L', 0.9551916, 0.3320588), ('L', 0.9847353, 0.1829412), ('L', 0.9713063, 0.06364706), ('L', 0.8746179, 0.03382353), ('L', 0.7591289, 0.05370588), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.005480638)
        art.path([('M', 0.7537574, 0.2972647), ('L', 0.8128447, 0.3966765), ('L', 0.8585032, 0.4960882), ('L', 0.8773037, 0.3618824), ('L', 0.8316453, 0.2425882), ('L', 0.7698721, 0.1879118), ('Z',)], (155, 137, 96))
        art.path([('M', 0.8773037, 0.3618824), ('L', 0.9175905, 0.4712353), ('L', 0.9551916, 0.3320588), ('L', 0.9229621, 0.2028235), ('L', 0.8531316, 0.1431765), ('L', 0.8316453, 0.2425882), ('Z',)], (116, 106, 73))
        art.path([('M', 0.9229621, 0.2028235), ('L', 0.9847353, 0.1829412), ('L', 0.9713063, 0.06364706), ('L', 0.8746179, 0.03382353), ('L', 0.8531316, 0.1431765), ('Z',)], (75, 73, 49))
        art.path([('M', 0.8128447, 0.3966765), ('L', 0.8316453, 0.2425882), ('L', 0.8531316, 0.1431765), ('M', 0.8773037, 0.3618824), ('L', 0.9229621, 0.2028235)], (75, 69, 46), fill=False, stroke_width=0.004749886)


class ArtEnvironmentCaveSomeCaveAssetsPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cave\\some cave assets / 6', 'source': 'Environment/cave/some cave assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.3125}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [138, 121, 83]), (0.5, [96, 83, 54]), (1.0, [57, 55, 36])], 'axis': (0.0, 0.0, 0.7, 1.0)}
        art.path([('M', 0.06666667, 0.1875), ('L', 0.1714286, 0.496875), ('Q', 0.2190476, 0.646875, 0.3809524, 0.684375), ('L', 0.5428571, 0.871875), ('L', 0.752381, 0.825), ('L', 0.8857143, 0.5625), ('L', 0.9904762, 0.28125), ('L', 0.9428571, 0.05625), ('L', 0.6, 0), ('L', 0.1904762, 0.0375), ('Z',)], (96, 83, 54), gradient=gradient_1, stroke=(57, 55, 40), stroke_width=0.01417367)
        art.path([('M', 0.1714286, 0.496875), ('L', 0.3809524, 0.684375), ('L', 0.5428571, 0.871875), ('L', 0.6095238, 0.61875), ('L', 0.447619, 0.39375), ('L', 0.2285714, 0.290625), ('Z',)], (155, 137, 96))
        art.path([('M', 0.6095238, 0.61875), ('L', 0.752381, 0.825), ('L', 0.8857143, 0.5625), ('L', 0.7714286, 0.31875), ('L', 0.5238095, 0.20625), ('L', 0.447619, 0.39375), ('Z',)], (116, 106, 73))
        art.path([('M', 0.7714286, 0.31875), ('L', 0.9904762, 0.28125), ('L', 0.9428571, 0.05625), ('L', 0.6, 0), ('L', 0.5238095, 0.20625), ('Z',)], (75, 73, 49))
        art.path([('M', 0.3809524, 0.684375), ('L', 0.447619, 0.39375), ('L', 0.5238095, 0.20625), ('M', 0.6095238, 0.61875), ('L', 0.7714286, 0.31875)], (75, 69, 46), fill=False, stroke_width=0.01228385)


class ArtEnvironmentCheeseAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cheese-assets / 1', 'source': 'Environment/cheese-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.1653543307086613}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.09810811, 0.6541339), ('L', 0.7013514, 0.9604724), ('L', 0.9348649, 0.7924803), ('L', 0.9348649, 0.1402756), ('L', 0.08837838, 0.05133858), ('Z',)], (237, 181, 62), stroke=(185, 126, 37), stroke_width=0.01961103)
        art.path([('M', 0.09810811, 0.6541339), ('L', 0.7013514, 0.9604724), ('L', 0.9348649, 0.7924803), ('L', 0.3218919, 0.4762598), ('Z',)], (255, 212, 90))
        art.ellipse(0.2245946, 0.3774409, 0.04864865, 0.07905512, (210, 150, 39))
        art.ellipse(0.5554054, 0.4762598, 0.04864865, 0.07905512, (210, 150, 39))
        art.ellipse(0.7791892, 0.3181496, 0.04864865, 0.07905512, (210, 150, 39))
        art.ellipse(0.4191892, 0.1798031, 0.04864865, 0.07905512, (210, 150, 39))


class ArtEnvironmentCheeseAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cheese-assets / 2', 'source': 'Environment/cheese-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0975609756097562}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07437037, 0.6408537), ('L', 0.6507407, 0.9445528), ('L', 0.8738519, 0.7780081), ('L', 0.8738519, 0.1314228), ('L', 0.06507407, 0.04325203), ('Z',)], (237, 181, 62), stroke=(185, 126, 37), stroke_width=0.01908648)
        art.path([('M', 0.07437037, 0.6408537), ('L', 0.6507407, 0.9445528), ('L', 0.8738519, 0.7780081), ('L', 0.2881852, 0.4645122), ('Z',)], (255, 212, 90))
        art.ellipse(0.1952222, 0.3665447, 0.04648148, 0.07837398, (210, 150, 39))
        art.ellipse(0.5112963, 0.4645122, 0.04648148, 0.07837398, (210, 150, 39))
        art.ellipse(0.7251111, 0.3077642, 0.04648148, 0.07837398, (210, 150, 39))
        art.ellipse(0.3811481, 0.1706098, 0.04648148, 0.07837398, (210, 150, 39))


class ArtEnvironmentCheeseAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\cheese-assets / 3', 'source': 'Environment/cheese-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9438596491228071}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.1005204, 0.6482456), ('L', 0.7066914, 0.9473684), ('L', 0.9413383, 0.7833333), ('L', 0.9413383, 0.1464912), ('L', 0.09074349, 0.05964912), ('Z',)], (237, 181, 62), stroke=(185, 126, 37), stroke_width=0.01942565)
        art.path([('M', 0.1005204, 0.6482456), ('L', 0.7066914, 0.9473684), ('L', 0.9413383, 0.7833333), ('L', 0.3253903, 0.4745614), ('Z',)], (255, 212, 90))
        art.ellipse(0.2276208, 0.3780702, 0.04888476, 0.07719298, (210, 150, 39))
        art.ellipse(0.5600372, 0.4745614, 0.04888476, 0.07719298, (210, 150, 39))
        art.ellipse(0.7849071, 0.3201754, 0.04888476, 0.07719298, (210, 150, 39))
        art.ellipse(0.4231599, 0.1850877, 0.04888476, 0.07719298, (210, 150, 39))


class ArtEnvironmentDeadEarthAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\dead earth assets / 1', 'source': 'Environment/dead earth assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 5.8533333333333335}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.02214123, 1), ('L', 0.9755809, 1), ('L', 0.9954442, 0.09226667), ('Q', 0.8067426, -0.0064, 0.5981777, 0.03306667), ('Q', 0.3796811, -0.01626667, 0.01220957, 0.0528), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01187893)
        art.path([('M', 0.02214123, 1), ('L', 0.9755809, 1), ('L', 0.9954442, 0.09226667), ('Q', 0.8067426, -0.0064, 0.5981777, 0.03306667), ('Q', 0.3796811, -0.01626667, 0.01220957, 0.0528), ('Z',)], (143, 112, 59), fill=False, stroke_width=0.04949556)
        art.path([('M', 0.1313895, 0.5066667), ('L', 0.1711162, 0.5362667), ('L', 0.2108428, 0.5066667), ('L', 0.1909795, 0.4672), ('L', 0.1413212, 0.4672), ('Z',)], (112, 73, 43))
        art.path([('M', 0.3498861, 0.3389333), ('L', 0.3896128, 0.3685333), ('L', 0.4293394, 0.3389333), ('L', 0.4094761, 0.2994667), ('L', 0.3598178, 0.2994667), ('Z',)], (112, 73, 43))
        art.path([('M', 0.618041, 0.26), ('L', 0.6577677, 0.2896), ('L', 0.6974943, 0.26), ('L', 0.677631, 0.2205333), ('L', 0.6279727, 0.2205333), ('Z',)], (112, 73, 43))
        art.path([('M', 0.7769476, 0.1317333), ('L', 0.8166743, 0.1613333), ('L', 0.8564009, 0.1317333), ('L', 0.8365376, 0.09226667), ('L', 0.7868793, 0.09226667), ('Z',)], (112, 73, 43))
        art.path([('M', 0.2207745, 0.1909333), ('L', 0.2605011, 0.2205333), ('L', 0.3002278, 0.1909333), ('L', 0.2803645, 0.1514667), ('L', 0.2307062, 0.1514667), ('Z',)], (112, 73, 43))


class ArtEnvironmentDeadEarthAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\dead earth assets / 2', 'source': 'Environment/dead earth assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.8435374149659864}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.01723247, 0.02346939), ('L', 0.01723247, 0.9506803), ('Q', 0.1551661, 1.009864, 0.3226568, 0.9605442), ('L', 0.4802952, 0.8421769), ('Q', 0.6773432, 0.3884354, 0.9827675, 0.07278912), ('L', 0.9827675, 0.01360544), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.0118298)
        art.path([('M', 0.01723247, 0.02346939), ('L', 0.01723247, 0.9506803), ('Q', 0.1551661, 1.009864, 0.3226568, 0.9605442), ('L', 0.4802952, 0.8421769), ('Q', 0.6773432, 0.3884354, 0.9827675, 0.07278912), ('L', 0.9827675, 0.01360544), ('Z',)], (143, 112, 59), fill=False, stroke_width=0.04929085)
        art.path([('M', 0.1354613, 0.5068027), ('L', 0.1748708, 0.5363946), ('L', 0.2142804, 0.5068027), ('L', 0.1945756, 0.4673469), ('L', 0.1453137, 0.4673469), ('Z',)], (112, 73, 43))
        art.path([('M', 0.352214, 0.3391156), ('L', 0.3916236, 0.3687075), ('L', 0.4310332, 0.3391156), ('L', 0.4113284, 0.2996599), ('L', 0.3620664, 0.2996599), ('Z',)], (112, 73, 43))
        art.path([('M', 0.6182288, 0.2602041), ('L', 0.6576384, 0.2897959), ('L', 0.697048, 0.2602041), ('L', 0.6773432, 0.2207483), ('L', 0.6280812, 0.2207483), ('Z',)], (112, 73, 43))
        art.path([('M', 0.7758672, 0.1319728), ('L', 0.8152768, 0.1615646), ('L', 0.8546863, 0.1319728), ('L', 0.8349815, 0.09251701), ('L', 0.7857196, 0.09251701), ('Z',)], (112, 73, 43))
        art.path([('M', 0.2241328, 0.1911565), ('L', 0.2635424, 0.2207483), ('L', 0.302952, 0.1911565), ('L', 0.2832472, 0.1517007), ('L', 0.2339852, 0.1517007), ('Z',)], (112, 73, 43))


class ArtEnvironmentDeadEarthAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\dead earth assets / 3', 'source': 'Environment/dead earth assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.9795918367346939}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.003436426, 0.02346939), ('L', 0.003436426, 0.9309524), ('Q', 0.08261168, 1, 0.1914777, 0.9605442), ('Q', 0.577457, 0.3884354, 0.9931271, 0.04319728), ('L', 0.9931271, 0.01360544), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.0118565)
        art.path([('M', 0.003436426, 0.02346939), ('L', 0.003436426, 0.9309524), ('Q', 0.08261168, 1, 0.1914777, 0.9605442), ('Q', 0.577457, 0.3884354, 0.9931271, 0.04319728), ('L', 0.9931271, 0.01360544), ('Z',)], (143, 112, 59), fill=False, stroke_width=0.04940206)
        art.path([('M', 0.1320962, 0.5068027), ('L', 0.1716838, 0.5363946), ('L', 0.2112715, 0.5068027), ('L', 0.1914777, 0.4673469), ('L', 0.1419931, 0.4673469), ('Z',)], (112, 73, 43))
        art.path([('M', 0.3498282, 0.3391156), ('L', 0.3894158, 0.3687075), ('L', 0.4290034, 0.3391156), ('L', 0.4092096, 0.2996599), ('L', 0.3597251, 0.2996599), ('Z',)], (112, 73, 43))
        art.path([('M', 0.6170447, 0.2602041), ('L', 0.6566323, 0.2897959), ('L', 0.6962199, 0.2602041), ('L', 0.6764261, 0.2207483), ('L', 0.6269416, 0.2207483), ('Z',)], (112, 73, 43))
        art.path([('M', 0.7753952, 0.1319728), ('L', 0.8149828, 0.1615646), ('L', 0.8545704, 0.1319728), ('L', 0.8347766, 0.09251701), ('L', 0.7852921, 0.09251701), ('Z',)], (112, 73, 43))
        art.path([('M', 0.2211684, 0.1911565), ('L', 0.260756, 0.2207483), ('L', 0.3003436, 0.1911565), ('L', 0.2805498, 0.1517007), ('L', 0.2310653, 0.1517007), ('Z',)], (112, 73, 43))


class ArtEnvironmentDeadEarthAssetsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\dead earth assets / 4', 'source': 'Environment/dead earth assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.2}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.02965517, 0.2413793), ('Q', -0.03954023, 0.5213793, 0.1482759, 0.7627586), ('Q', 0.3064368, 0.9558621, 0.514023, 0.9462069), ('Q', 0.8501149, 0.9655172, 0.9588506, 0.6372414), ('Q', 1.028046, 0.28, 0.8303448, 0.08689655), ('Q', 0.4645977, -0.06758621, 0.177931, 0.03862069), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01172333)
        art.path([('M', 0.1285057, 0.4827586), ('L', 0.168046, 0.5117241), ('L', 0.2075862, 0.4827586), ('L', 0.1878161, 0.4441379), ('L', 0.1383908, 0.4441379), ('Z',)], (112, 73, 43))
        art.path([('M', 0.345977, 0.3186207), ('L', 0.3855172, 0.3475862), ('L', 0.4250575, 0.3186207), ('L', 0.4052874, 0.28), ('L', 0.3558621, 0.28), ('Z',)], (112, 73, 43))
        art.path([('M', 0.6128736, 0.2413793), ('L', 0.6524138, 0.2703448), ('L', 0.691954, 0.2413793), ('L', 0.6721839, 0.2027586), ('L', 0.6227586, 0.2027586), ('Z',)], (112, 73, 43))
        art.path([('M', 0.7710345, 0.1158621), ('L', 0.8105747, 0.1448276), ('L', 0.8501149, 0.1158621), ('L', 0.8303448, 0.07724138), ('L', 0.7809195, 0.07724138), ('Z',)], (112, 73, 43))
        art.path([('M', 0.2174713, 0.1737931), ('L', 0.2570115, 0.2027586), ('L', 0.2965517, 0.1737931), ('L', 0.2767816, 0.1351724), ('L', 0.2273563, 0.1351724), ('Z',)], (112, 73, 43))


class ArtEnvironmentDeadEarthAssetsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\dead earth assets / 5', 'source': 'Environment/dead earth assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.1496259351620948}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.02222738, 1), ('L', 0.9777726, 1), ('L', 0.9976798, 0.09147132), ('Q', 0.8085615, -0.007281796, 0.599536, 0.03221945), ('Q', 0.3805568, -0.01715711, 0.01227378, 0.05197007), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01189725)
        art.path([('M', 0.1317169, 0.5062344), ('L', 0.1715313, 0.5358603), ('L', 0.2113457, 0.5062344), ('L', 0.1914385, 0.4667332), ('L', 0.1416705, 0.4667332), ('Z',)], (112, 73, 43))
        art.path([('M', 0.3506961, 0.3383541), ('L', 0.3905104, 0.36798), ('L', 0.4303248, 0.3383541), ('L', 0.4104176, 0.2988529), ('L', 0.3606497, 0.2988529), ('Z',)], (112, 73, 43))
        art.path([('M', 0.6194432, 0.2593516), ('L', 0.6592575, 0.2889776), ('L', 0.6990719, 0.2593516), ('L', 0.6791647, 0.2198504), ('L', 0.6293968, 0.2198504), ('Z',)], (112, 73, 43))
        art.path([('M', 0.7787007, 0.1309726), ('L', 0.8185151, 0.1605985), ('L', 0.8583295, 0.1309726), ('L', 0.8384223, 0.09147132), ('L', 0.7886543, 0.09147132), ('Z',)], (112, 73, 43))
        art.path([('M', 0.2212993, 0.1902244), ('L', 0.2611137, 0.2198504), ('L', 0.3009281, 0.1902244), ('L', 0.2810209, 0.1507232), ('L', 0.2312529, 0.1507232), ('Z',)], (112, 73, 43))


class ArtEnvironmentDeadEarthAssetsPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\dead earth assets / 6', 'source': 'Environment/dead earth assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.0657894736842106}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', -0.06197425, 0.9868421), ('L', 1.083433, 0.9868421), ('L', 1.107296, 0.09105263), ('Q', 0.8806009, -0.006315789, 0.6300429, 0.03263158), ('Q', 0.3675536, -0.01605263, -0.07390558, 0.05210526), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01293406)
        art.path([('M', -0.06197425, 0.9868421), ('L', 1.083433, 0.9868421), ('L', 1.107296, 0.09105263), ('Q', 0.8806009, -0.006315789, 0.6300429, 0.03263158), ('Q', 0.3675536, -0.01605263, -0.07390558, 0.05210526), ('Z',)], (143, 112, 59), fill=False, stroke_width=0.0538919)
        art.path([('M', 0.06927039, 0.5), ('L', 0.1169957, 0.5292105), ('L', 0.164721, 0.5), ('L', 0.1408584, 0.4610526), ('L', 0.08120172, 0.4610526), ('Z',)], (112, 73, 43))
        art.path([('M', 0.3317597, 0.3344737), ('L', 0.379485, 0.3636842), ('L', 0.4272103, 0.3344737), ('L', 0.4033476, 0.2955263), ('L', 0.343691, 0.2955263), ('Z',)], (112, 73, 43))
        art.path([('M', 0.6539056, 0.2565789), ('L', 0.7016309, 0.2857895), ('L', 0.7493562, 0.2565789), ('L', 0.7254936, 0.2176316), ('L', 0.6658369, 0.2176316), ('Z',)], (112, 73, 43))
        art.path([('M', 0.8448069, 0.13), ('L', 0.8925322, 0.1592105), ('L', 0.9402575, 0.13), ('L', 0.9163948, 0.09105263), ('L', 0.8567382, 0.09105263), ('Z',)], (112, 73, 43))
        art.path([('M', 0.1766524, 0.1884211), ('L', 0.2243777, 0.2176316), ('L', 0.272103, 0.1884211), ('L', 0.2482403, 0.1494737), ('L', 0.1885837, 0.1494737), ('Z',)], (112, 73, 43))
        art.path([('M', 1.745579, 0.9868421), ('L', 3.541974, 0.9868421), ('L', 3.579399, 0.09105263), ('Q', 3.223863, -0.006315789, 2.830901, 0.03263158), ('Q', 2.419227, -0.01605263, 1.726867, 0.05210526), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01619778)
        art.path([('M', 1.745579, 0.9868421), ('L', 3.541974, 0.9868421), ('L', 3.579399, 0.09105263), ('Q', 3.223863, -0.006315789, 2.830901, 0.03263158), ('Q', 2.419227, -0.01605263, 1.726867, 0.05210526), ('Z',)], (143, 112, 59), fill=False, stroke_width=0.06749077)
        art.path([('M', 1.951416, 0.5), ('L', 2.026266, 0.5292105), ('L', 2.101116, 0.5), ('L', 2.063691, 0.4610526), ('L', 1.970129, 0.4610526), ('Z',)], (112, 73, 43))
        art.path([('M', 2.36309, 0.3344737), ('L', 2.43794, 0.3636842), ('L', 2.51279, 0.3344737), ('L', 2.475365, 0.2955263), ('L', 2.381803, 0.2955263), ('Z',)], (112, 73, 43))
        art.path([('M', 2.868326, 0.2565789), ('L', 2.943176, 0.2857895), ('L', 3.018026, 0.2565789), ('L', 2.980601, 0.2176316), ('L', 2.887039, 0.2176316), ('Z',)], (112, 73, 43))
        art.path([('M', 3.167725, 0.13), ('L', 3.242575, 0.1592105), ('L', 3.317425, 0.13), ('L', 3.28, 0.09105263), ('L', 3.186438, 0.09105263), ('Z',)], (112, 73, 43))
        art.path([('M', 2.119828, 0.1884211), ('L', 2.194678, 0.2176316), ('L', 2.269528, 0.1884211), ('L', 2.232103, 0.1494737), ('L', 2.138541, 0.1494737), ('Z',)], (112, 73, 43))
        art.path([('M', -0.07437768, -4.533553), ('L', -0.07437768, -2.740132), ('Q', 0.0860515, -2.625658, 0.2808584, -2.721053), ('L', 0.464206, -2.95), ('Q', 0.6933906, -3.827632, 1.048627, -4.438158), ('L', 1.048627, -4.552632), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01774337)
        art.path([('M', -0.07437768, -4.533553), ('L', -0.07437768, -2.740132), ('Q', 0.0860515, -2.625658, 0.2808584, -2.721053), ('L', 0.464206, -2.95), ('Q', 0.6933906, -3.827632, 1.048627, -4.438158), ('L', 1.048627, -4.552632), ('Z',)], (143, 112, 59), fill=False, stroke_width=0.07393071)
        art.path([('M', 0.06313305, -3.598684), ('L', 0.10897, -3.541447), ('L', 0.1548069, -3.598684), ('L', 0.1318884, -3.675), ('L', 0.07459227, -3.675), ('Z',)], (112, 73, 43))
        art.path([('M', 0.3152361, -3.923026), ('L', 0.361073, -3.865789), ('L', 0.4069099, -3.923026), ('L', 0.3839914, -3.999342), ('L', 0.3266953, -3.999342), ('Z',)], (112, 73, 43))
        art.path([('M', 0.6246352, -4.075658), ('L', 0.6704721, -4.018421), ('L', 0.716309, -4.075658), ('L', 0.6933906, -4.151974), ('L', 0.6360944, -4.151974), ('Z',)], (112, 73, 43))
        art.path([('M', 0.8079828, -4.323684), ('L', 0.8538197, -4.266447), ('L', 0.8996567, -4.323684), ('L', 0.8767382, -4.4), ('L', 0.8194421, -4.4), ('Z',)], (112, 73, 43))
        art.path([('M', 0.1662661, -4.209211), ('L', 0.212103, -4.151974), ('L', 0.2579399, -4.209211), ('L', 0.2350215, -4.285526), ('L', 0.1777253, -4.285526), ('Z',)], (112, 73, 43))
        art.path([('M', 1.227468, -4.533553), ('L', 1.227468, -2.778289), ('Q', 1.326352, -2.644737, 1.462318, -2.721053), ('Q', 1.944378, -3.827632, 2.463519, -4.495395), ('L', 2.463519, -4.552632), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01842794)
        art.path([('M', 1.227468, -4.533553), ('L', 1.227468, -2.778289), ('Q', 1.326352, -2.644737, 1.462318, -2.721053), ('Q', 1.944378, -3.827632, 2.463519, -4.495395), ('L', 2.463519, -4.552632), ('Z',)], (143, 112, 59), fill=False, stroke_width=0.07678307)
        art.path([('M', 1.388155, -3.598684), ('L', 1.437597, -3.541447), ('L', 1.487039, -3.598684), ('L', 1.462318, -3.675), ('L', 1.400515, -3.675), ('Z',)], (112, 73, 43))
        art.path([('M', 1.660086, -3.923026), ('L', 1.709528, -3.865789), ('L', 1.75897, -3.923026), ('L', 1.734249, -3.999342), ('L', 1.672446, -3.999342), ('Z',)], (112, 73, 43))
        art.path([('M', 1.99382, -4.075658), ('L', 2.043262, -4.018421), ('L', 2.092704, -4.075658), ('L', 2.067983, -4.151974), ('L', 2.00618, -4.151974), ('Z',)], (112, 73, 43))
        art.path([('M', 2.191588, -4.323684), ('L', 2.24103, -4.266447), ('L', 2.290472, -4.323684), ('L', 2.265751, -4.4), ('L', 2.203948, -4.4), ('Z',)], (112, 73, 43))
        art.path([('M', 1.499399, -4.209211), ('L', 1.548841, -4.151974), ('L', 1.598283, -4.209211), ('L', 1.573562, -4.285526), ('L', 1.51176, -4.285526), ('Z',)], (112, 73, 43))
        art.path([('M', 2.854764, -4.394737), ('Q', 2.80309, -3.860526, 2.943348, -3.4), ('Q', 3.061459, -3.031579, 3.216481, -3.05), ('Q', 3.467468, -3.013158, 3.54867, -3.639474), ('Q', 3.600343, -4.321053, 3.452704, -4.689474), ('Q', 3.179571, -4.984211, 2.965494, -4.781579), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.01399345)
        art.path([('M', 2.928584, -3.934211), ('L', 2.958112, -3.878947), ('L', 2.987639, -3.934211), ('L', 2.972876, -4.007895), ('L', 2.935966, -4.007895), ('Z',)], (112, 73, 43))
        art.path([('M', 3.090987, -4.247368), ('L', 3.120515, -4.192105), ('L', 3.150043, -4.247368), ('L', 3.135279, -4.321053), ('L', 3.098369, -4.321053), ('Z',)], (112, 73, 43))
        art.path([('M', 3.2903, -4.394737), ('L', 3.319828, -4.339474), ('L', 3.349356, -4.394737), ('L', 3.334592, -4.468421), ('L', 3.297682, -4.468421), ('Z',)], (112, 73, 43))
        art.path([('M', 3.408412, -4.634211), ('L', 3.43794, -4.578947), ('L', 3.467468, -4.634211), ('L', 3.452704, -4.707895), ('L', 3.415794, -4.707895), ('Z',)], (112, 73, 43))
        art.path([('M', 2.995021, -4.523684), ('L', 3.024549, -4.468421), ('L', 3.054077, -4.523684), ('L', 3.039313, -4.597368), ('L', 3.002403, -4.597368), ('Z',)], (112, 73, 43))
        art.path([('M', -0.02935622, -5.618421), ('L', 3.505751, -5.618421), ('L', 3.579399, -10.41211), ('Q', 2.879742, -10.93316, 2.106438, -10.72474), ('Q', 1.296309, -10.98526, -0.06618026, -10.62053), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(81, 57, 35), stroke_width=0.05256392)
        art.path([('M', 0.3757082, -8.223684), ('L', 0.5230043, -8.067368), ('L', 0.6703004, -8.223684), ('L', 0.5966524, -8.432105), ('L', 0.4125322, -8.432105), ('Z',)], (112, 73, 43))
        art.path([('M', 1.185837, -9.109474), ('L', 1.333133, -8.953158), ('L', 1.480429, -9.109474), ('L', 1.406781, -9.317895), ('L', 1.222661, -9.317895), ('Z',)], (112, 73, 43))
        art.path([('M', 2.180086, -9.526316), ('L', 2.327382, -9.37), ('L', 2.474678, -9.526316), ('L', 2.40103, -9.734737), ('L', 2.21691, -9.734737), ('Z',)], (112, 73, 43))
        art.path([('M', 2.76927, -10.20368), ('L', 2.916567, -10.04737), ('L', 3.063863, -10.20368), ('L', 2.990215, -10.41211), ('L', 2.806094, -10.41211), ('Z',)], (112, 73, 43))
        art.path([('M', 0.7071245, -9.891053), ('L', 0.8544206, -9.734737), ('L', 1.001717, -9.891053), ('L', 0.9280687, -10.09947), ('L', 0.7439485, -10.09947), ('Z',)], (112, 73, 43))


class ArtEnvironmentDirt(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\dirt', 'source': 'Environment/dirt.png.svg', 'frames': 1, 'animated': False, 'aspect': 14.357142857142858}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.01, 0.86), ('L', 0.13, 0.91), ('L', 0.31, 0.88), ('L', 0.47, 0.93), ('L', 0.64, 0.88), ('L', 0.83, 0.92), ('L', 0.99, 0.86), ('L', 0.97, 0.04), ('L', 0.04, 0.02), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(43, 42, 32), stroke_width=0.02)
        art.path([('M', 0.05, 0.71), ('L', 0.11, 0.74), ('L', 0.16, 0.69), ('L', 0.11, 0.64), ('L', 0.05, 0.66), ('Z',)], (63, 50, 40))
        art.path([('M', 0.36, 0.54), ('L', 0.42, 0.57), ('L', 0.47, 0.52), ('L', 0.42, 0.47), ('L', 0.36, 0.49), ('Z',)], (113, 82, 58))
        art.path([('M', 0.67, 0.37), ('L', 0.73, 0.4), ('L', 0.78, 0.35), ('L', 0.73, 0.3), ('L', 0.67, 0.32), ('Z',)], (63, 50, 40))
        art.path([('M', 0.1, 0.2), ('L', 0.16, 0.23), ('L', 0.21, 0.18), ('L', 0.16, 0.13), ('L', 0.1, 0.15), ('Z',)], (113, 82, 58))
        art.path([('M', 0.41, 0.6), ('L', 0.47, 0.63), ('L', 0.52, 0.58), ('L', 0.47, 0.53), ('L', 0.41, 0.55), ('Z',)], (63, 50, 40))
        art.path([('M', 0.72, 0.43), ('L', 0.78, 0.46), ('L', 0.83, 0.41), ('L', 0.78, 0.36), ('L', 0.72, 0.38), ('Z',)], (113, 82, 58))
        art.path([('M', 0.15, 0.26), ('L', 0.21, 0.29), ('L', 0.26, 0.24), ('L', 0.21, 0.19), ('L', 0.15, 0.21), ('Z',)], (63, 50, 40))
        art.path([('M', 0.46, 0.66), ('L', 0.52, 0.69), ('L', 0.57, 0.64), ('L', 0.52, 0.59), ('L', 0.46, 0.61), ('Z',)], (113, 82, 58))
        art.path([('M', 0.77, 0.49), ('L', 0.83, 0.52), ('L', 0.88, 0.47), ('L', 0.83, 0.42), ('L', 0.77, 0.44), ('Z',)], (63, 50, 40))
        art.path([('M', 0.2, 0.32), ('L', 0.26, 0.35), ('L', 0.31, 0.3), ('L', 0.26, 0.25), ('L', 0.2, 0.27), ('Z',)], (113, 82, 58))
        art.path([('M', 0.51, 0.15), ('L', 0.57, 0.18), ('L', 0.62, 0.13), ('L', 0.57, 0.08), ('L', 0.51, 0.1), ('Z',)], (63, 50, 40))
        art.path([('M', 0.82, 0.55), ('L', 0.88, 0.58), ('L', 0.93, 0.53), ('L', 0.88, 0.48), ('L', 0.82, 0.5), ('Z',)], (113, 82, 58))
        art.path([('M', 0.25, 0.38), ('L', 0.31, 0.41), ('L', 0.36, 0.36), ('L', 0.31, 0.31), ('L', 0.25, 0.33), ('Z',)], (63, 50, 40))
        art.path([('M', 0.56, 0.21), ('L', 0.62, 0.24), ('L', 0.67, 0.19), ('L', 0.62, 0.14), ('L', 0.56, 0.16), ('Z',)], (113, 82, 58))
        art.path([('M', 0.87, 0.61), ('L', 0.93, 0.64), ('L', 0.98, 0.59), ('L', 0.93, 0.54), ('L', 0.87, 0.56), ('Z',)], (63, 50, 40))


class ArtEnvironmentForegroundSiloettLabParalaxFrontlayer(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Foreground Siloett\\lab paralax frontlayer', 'source': 'Environment/Foreground Siloett/lab paralax frontlayer.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 0.2438965, (7, 17, 16))
        art.rectangle(0, 0.1951172, 0.03, 0.7316894, (7, 17, 16))
        art.rectangle(0.13, 0.0487793, 0.03, 0.7316894, (7, 17, 16))
        art.rectangle(0.26, 0, 0.03, 0.6341309, (7, 17, 16))
        art.rectangle(0.39, 0.1951172, 0.03, 0.7316894, (7, 17, 16))
        art.rectangle(0.52, 0.0487793, 0.03, 0.7316894, (7, 17, 16))
        art.rectangle(0.65, 0, 0.03, 0.6341309, (7, 17, 16))
        art.rectangle(0.78, 0.1951172, 0.03, 0.7316894, (7, 17, 16))
        art.rectangle(0.91, 0.0487793, 0.03, 0.7316894, (7, 17, 16))
        art.path([('M', 0, 0.6829102), ('L', 1, 0.6829102), ('M', 0, 0.4975488), ('L', 1, 0.4975488)], (7, 17, 16), fill=False, stroke_width=0.0395087)



class ArtEnvironmentGround(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\ground', 'source': 'Environment/ground.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.9029126213592233}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.03216418, 0.8266019), ('L', 0.1494776, 0.8746602), ('L', 0.3254478, 0.8458252), ('L', 0.4818657, 0.8938835), ('L', 0.6480597, 0.8458252), ('L', 0.833806, 0.8842718), ('L', 0.9902239, 0.8266019), ('L', 0.9706716, 0.0384466), ('L', 0.06149254, 0.0192233), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(43, 42, 32), stroke_width=0.01938707)
        art.path([('M', 0.07126866, 0.6824272), ('L', 0.1299254, 0.7112621), ('L', 0.178806, 0.6632039), ('L', 0.1299254, 0.6151456), ('L', 0.07126866, 0.6343689), ('Z',)], (63, 50, 40))
        art.path([('M', 0.3743284, 0.5190291), ('L', 0.4329851, 0.5478641), ('L', 0.4818657, 0.4998058), ('L', 0.4329851, 0.4517476), ('L', 0.3743284, 0.4709709), ('Z',)], (113, 82, 58))
        art.path([('M', 0.6773881, 0.3556311), ('L', 0.7360448, 0.384466), ('L', 0.7849254, 0.3364078), ('L', 0.7360448, 0.2883495), ('L', 0.6773881, 0.3075728), ('Z',)], (63, 50, 40))
        art.path([('M', 0.1201493, 0.192233), ('L', 0.178806, 0.221068), ('L', 0.2276866, 0.1730097), ('L', 0.178806, 0.1249515), ('L', 0.1201493, 0.1441748), ('Z',)], (113, 82, 58))
        art.path([('M', 0.423209, 0.576699), ('L', 0.4818657, 0.605534), ('L', 0.5307463, 0.5574757), ('L', 0.4818657, 0.5094175), ('L', 0.423209, 0.5286408), ('Z',)], (63, 50, 40))
        art.path([('M', 0.7262687, 0.413301), ('L', 0.7849254, 0.4421359), ('L', 0.833806, 0.3940777), ('L', 0.7849254, 0.3460194), ('L', 0.7262687, 0.3652427), ('Z',)], (113, 82, 58))
        art.path([('M', 0.1690299, 0.2499029), ('L', 0.2276866, 0.2787379), ('L', 0.2765672, 0.2306796), ('L', 0.2276866, 0.1826214), ('L', 0.1690299, 0.2018447), ('Z',)], (63, 50, 40))
        art.path([('M', 0.4720896, 0.6343689), ('L', 0.5307463, 0.6632039), ('L', 0.5796269, 0.6151456), ('L', 0.5307463, 0.5670874), ('L', 0.4720896, 0.5863107), ('Z',)], (113, 82, 58))
        art.path([('M', 0.7751493, 0.4709709), ('L', 0.833806, 0.4998058), ('L', 0.8826866, 0.4517476), ('L', 0.833806, 0.4036893), ('L', 0.7751493, 0.4229126), ('Z',)], (63, 50, 40))
        art.path([('M', 0.2179104, 0.3075728), ('L', 0.2765672, 0.3364078), ('L', 0.3254478, 0.2883495), ('L', 0.2765672, 0.2402913), ('L', 0.2179104, 0.2595146), ('Z',)], (113, 82, 58))
        art.path([('M', 0.5209701, 0.1441748), ('L', 0.5796269, 0.1730097), ('L', 0.6285075, 0.1249515), ('L', 0.5796269, 0.0768932), ('L', 0.5209701, 0.0961165), ('Z',)], (63, 50, 40))
        art.path([('M', 0.8240299, 0.5286408), ('L', 0.8826866, 0.5574757), ('L', 0.9315672, 0.5094175), ('L', 0.8826866, 0.4613592), ('L', 0.8240299, 0.4805825), ('Z',)], (113, 82, 58))
        art.path([('M', 0.266791, 0.3652427), ('L', 0.3254478, 0.3940777), ('L', 0.3743284, 0.3460194), ('L', 0.3254478, 0.2979612), ('L', 0.266791, 0.3171845), ('Z',)], (63, 50, 40))
        art.path([('M', 0.5698507, 0.2018447), ('L', 0.6285075, 0.2306796), ('L', 0.6773881, 0.1826214), ('L', 0.6285075, 0.1345631), ('L', 0.5698507, 0.1537864), ('Z',)], (113, 82, 58))
        art.path([('M', 0.8729104, 0.5863107), ('L', 0.9315672, 0.6151456), ('L', 0.9804478, 0.5670874), ('L', 0.9315672, 0.5190291), ('L', 0.8729104, 0.5382524), ('Z',)], (63, 50, 40))
        art.path([('M', 0.02238806, 0.8073786), ('L', 0.0419403, 0.9131068), ('L', 0.1397015, 0.9034951), ('L', 0.2179104, 0.9419417), ('L', 0.3645522, 0.9034951), ('L', 0.4916418, 0.9419417), ('L', 0.6089552, 0.9131068), ('L', 0.7458209, 0.9419417), ('L', 0.8826866, 0.9034951), ('L', 0.9902239, 0.9227184), ('L', 1, 0.7881553), ('L', 0.9120149, 0.8169903), ('L', 0.8729104, 0.7112621), ('L', 0.7947015, 0.7881553), ('L', 0.7067164, 0.7497087), ('L', 0.6187313, 0.8169903), ('L', 0.5405224, 0.7304854), ('L', 0.423209, 0.797767), ('L', 0.345, 0.7112621), ('L', 0.2472388, 0.797767), ('L', 0.1494776, 0.7400971), ('L', 0.1103731, 0.8169903), ('Z',)], (82, 125, 50), gradient=gradient_2, stroke=(52, 81, 42), stroke_width=0.009693536)


class ArtEnvironmentHouseHouseRamp(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house ramp', 'source': 'Environment/house/house ramp.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.5}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.1248828, 0.4808984), ('L', 0.6590625, 0.4808984), ('L', 0.8086328, 0.3043359), ('L', 0.7872656, 0.2955078), ('L', 0.6519401, 0.4455859), ('L', 0.1248828, 0.4455859), ('Z',)], (152, 96, 54), stroke=(74, 50, 35), stroke_width=0.01121404)
        art.path([('M', 0.1320052, 0.4808984), ('L', 0.1320052, 0.6883594), ('Q', 0.1604948, 0.7148438, 0.1889844, 0.6883594), ('L', 0.1889844, 0.4808984), ('M', 0.217474, 0.5691797), ('L', 0.6163281, 0.5691797), ('M', 0.2245964, 0.5691797), ('L', 0.2245964, 0.4853125), ('M', 0.3243099, 0.5691797), ('L', 0.3243099, 0.4853125), ('M', 0.4311458, 0.5691797), ('L', 0.4311458, 0.4853125), ('M', 0.5451042, 0.5691797), ('L', 0.5451042, 0.4853125), ('M', 0.1676172, 0.4455859), ('L', 0.1676172, 0.2910938), ('M', 0.5807161, 0.4455859), ('L', 0.5807161, 0.2910938), ('M', 0.6733073, 0.4146875), ('L', 0.7374089, 0.4146875), ('M', 0.7017969, 0.3749609), ('L', 0.7730208, 0.3749609), ('M', 0.7374089, 0.3308203), ('L', 0.8086328, 0.3308203)], (188, 137, 80), fill=False, stroke_width=0.01009264)


class ArtEnvironmentHouseHousePart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 1', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.117283950617284}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01982507, 0.9938272), ('L', 0.9714286, 0.9938272), ('C', 0.9823777, 0.9938272, 0.9912536, 0.9850939, 0.9912536, 0.974321), ('L', 0.9912536, 0.03802469), ('C', 0.9912536, 0.02725173, 0.9823777, 0.01851852, 0.9714286, 0.01851852), ('L', 0.01982507, 0.01851852), ('C', 0.008875987, 0.01851852, 0, 0.02725173, 0, 0.03802469), ('L', 0, 0.974321), ('C', 0, 0.9850939, 0.008875987, 0.9938272, 0.01982507, 0.9938272), ('Z',)], (186, 169, 138))
        art.path([('M', 0.02973761, 0.9840741), ('L', 0.961516, 0.9840741), ('C', 0.9724651, 0.9840741, 0.9813411, 0.9753409, 0.9813411, 0.9645679), ('L', 0.9813411, 0.8475309), ('C', 0.9813411, 0.8367579, 0.9724651, 0.8280247, 0.961516, 0.8280247), ('L', 0.02973761, 0.8280247), ('C', 0.01878852, 0.8280247, 0.009912536, 0.8367579, 0.009912536, 0.8475309), ('L', 0.009912536, 0.9645679), ('C', 0.009912536, 0.9753409, 0.01878852, 0.9840741, 0.02973761, 0.9840741), ('Z',)], (215, 199, 165), stroke=(183, 161, 129), stroke_width=0.007865991)
        art.path([('M', 0.02973761, 0.7987654), ('L', 0.961516, 0.7987654), ('C', 0.9724651, 0.7987654, 0.9813411, 0.7900322, 0.9813411, 0.7792593), ('L', 0.9813411, 0.6622222), ('C', 0.9813411, 0.6514493, 0.9724651, 0.642716, 0.961516, 0.642716), ('L', 0.02973761, 0.642716), ('C', 0.01878852, 0.642716, 0.009912536, 0.6514493, 0.009912536, 0.6622222), ('L', 0.009912536, 0.7792593), ('C', 0.009912536, 0.7900322, 0.01878852, 0.7987654, 0.02973761, 0.7987654), ('Z',)], (215, 199, 165), stroke=(183, 161, 129), stroke_width=0.007865991)
        art.path([('M', 0.02973761, 0.6134568), ('L', 0.961516, 0.6134568), ('C', 0.9724651, 0.6134568, 0.9813411, 0.6047236, 0.9813411, 0.5939506), ('L', 0.9813411, 0.4769136), ('C', 0.9813411, 0.4661406, 0.9724651, 0.4574074, 0.961516, 0.4574074), ('L', 0.02973761, 0.4574074), ('C', 0.01878852, 0.4574074, 0.009912536, 0.4661406, 0.009912536, 0.4769136), ('L', 0.009912536, 0.5939506), ('C', 0.009912536, 0.6047236, 0.01878852, 0.6134568, 0.02973761, 0.6134568), ('Z',)], (215, 199, 165), stroke=(183, 161, 129), stroke_width=0.007865991)
        art.path([('M', 0.02973761, 0.4281481), ('L', 0.961516, 0.4281481), ('C', 0.9724651, 0.4281481, 0.9813411, 0.4194149, 0.9813411, 0.408642), ('L', 0.9813411, 0.2916049), ('C', 0.9813411, 0.280832, 0.9724651, 0.2720988, 0.961516, 0.2720988), ('L', 0.02973761, 0.2720988), ('C', 0.01878852, 0.2720988, 0.009912536, 0.280832, 0.009912536, 0.2916049), ('L', 0.009912536, 0.408642), ('C', 0.009912536, 0.4194149, 0.01878852, 0.4281481, 0.02973761, 0.4281481), ('Z',)], (215, 199, 165), stroke=(183, 161, 129), stroke_width=0.007865991)
        art.path([('M', 0.02973761, 0.2428395), ('L', 0.961516, 0.2428395), ('C', 0.9724651, 0.2428395, 0.9813411, 0.2341063, 0.9813411, 0.2233333), ('L', 0.9813411, 0.1062963), ('C', 0.9813411, 0.09552333, 0.9724651, 0.08679012, 0.961516, 0.08679012), ('L', 0.02973761, 0.08679012), ('C', 0.01878852, 0.08679012, 0.009912536, 0.09552333, 0.009912536, 0.1062963), ('L', 0.009912536, 0.2233333), ('C', 0.009912536, 0.2341063, 0.01878852, 0.2428395, 0.02973761, 0.2428395), ('Z',)], (215, 199, 165), stroke=(183, 161, 129), stroke_width=0.007865991)


class ArtEnvironmentHouseHousePart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 2', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0153550863723608}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.04283554, 0.8790787), ('L', 0.970397, 0.8790787), ('C', 0.9758467, 0.8790787, 0.9802647, 0.8752117, 0.9802647, 0.8704415), ('L', 0.9802647, 0.05854127), ('C', 0.9802647, 0.05377105, 0.9758467, 0.04990403, 0.970397, 0.04990403), ('L', 0.04283554, 0.04990403), ('C', 0.03738577, 0.04990403, 0.03296786, 0.05377105, 0.03296786, 0.05854127), ('L', 0.03296786, 0.8704415), ('C', 0.03296786, 0.8752117, 0.03738577, 0.8790787, 0.04283554, 0.8790787), ('Z',)], (197, 178, 142), stroke=(107, 92, 67), stroke_width=0.01846396)
        art.rectangle(0.1316446, 0.1362764, 0.7499433, 0.6650672, (173, 182, 140))
        art.path([('M', 0.1612476, 0.7754319), ('L', 0.8322495, 0.7754319), ('L', 0.1711153, 0.2140115), ('Z',)], (231, 225, 179), 0.5)
        art.rectangle(0.1119093, 0.1190019, 0.0394707, 0.7082534, (238, 224, 184))
        art.rectangle(0.4868809, 0.1190019, 0.0394707, 0.7082534, (238, 224, 184))
        art.rectangle(0.8618526, 0.1190019, 0.0394707, 0.7082534, (238, 224, 184))
        art.rectangle(0.1119093, 0.4558541, 0.789414, 0.03454894, (238, 224, 184))
        art.path([('M', 0.02310019, 0.8963532), ('L', 0.9901323, 0.8963532), ('C', 0.9955821, 0.8963532, 1, 0.8924861, 1, 0.8877159), ('L', 1, 0.853167), ('C', 1, 0.8483968, 0.9955821, 0.8445298, 0.9901323, 0.8445298), ('L', 0.02310019, 0.8445298), ('C', 0.01765042, 0.8445298, 0.01323251, 0.8483968, 0.01323251, 0.853167), ('L', 0.01323251, 0.8877159), ('C', 0.01323251, 0.8924861, 0.01765042, 0.8963532, 0.02310019, 0.8963532), ('Z',)], (238, 224, 184))
        art.path([('M', 0.02310019, 0.1017274), ('L', 0.9901323, 0.1017274), ('C', 0.9955821, 0.1017274, 1, 0.09786042, 1, 0.09309021), ('L', 1, 0.04126679), ('C', 1, 0.03649658, 0.9955821, 0.03262956, 0.9901323, 0.03262956), ('L', 0.02310019, 0.03262956), ('C', 0.01765042, 0.03262956, 0.01323251, 0.03649658, 0.01323251, 0.04126679), ('L', 0.01323251, 0.09309021), ('C', 0.01323251, 0.09786042, 0.01765042, 0.1017274, 0.02310019, 0.1017274), ('Z',)], (197, 178, 142))


class ArtEnvironmentHouseHousePart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 3', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6720647773279351}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.09661017, 0.2788664), ('L', 0.1363196, 0.009959514), ('L', 0.1958838, 0.009959514), ('L', 0.2256659, 0.2290688), ('M', 0.7716707, 0.2290688), ('L', 0.8113801, 0.009959514), ('L', 0.8709443, 0.009959514), ('L', 0.9007264, 0.2788664)], (163, 148, 118), stroke=(89, 71, 45), stroke_width=0.009943424)
        art.path([('M', 0.09661017, 0.4182996), ('L', 0.08668281, 0.7768421), ('Q', 0.08668281, 0.9063158, 0.2355932, 0.9162753), ('Q', 0.4837772, 0.9561134, 0.7815981, 0.9162753), ('Q', 0.9305085, 0.9162753, 0.9205811, 0.737004), ('L', 0.9106538, 0.3884211), ('Z',)], (203, 189, 152), stroke=(163, 148, 118), stroke_width=0.01988685)
        art.path([('M', 0.1561743, 0.7967611), ('Q', 0.2653753, 0.8764372, 0.4837772, 0.8465587), ('L', 0.4837772, 0.4282591), ('L', 0.1561743, 0.4182996), ('Z',), ('M', 0.5135593, 0.8465587), ('Q', 0.7418886, 0.8764372, 0.8610169, 0.7967611), ('L', 0.8610169, 0.4282591), ('L', 0.5135593, 0.4282591), ('Z',)], (234, 223, 193))
        art.path([('M', 0.2157385, 0.4182996), ('L', 0.8014528, 0.4182996), ('C', 0.8398319, 0.4182996, 0.8709443, 0.3870864, 0.8709443, 0.348583), ('L', 0.8709443, 0.1991903), ('C', 0.8709443, 0.1606869, 0.8398319, 0.1294737, 0.8014528, 0.1294737), ('L', 0.2157385, 0.1294737), ('C', 0.1773594, 0.1294737, 0.146247, 0.1606869, 0.146247, 0.1991903), ('L', 0.146247, 0.348583), ('C', 0.146247, 0.3870864, 0.1773594, 0.4182996, 0.2157385, 0.4182996), ('Z',)], (203, 189, 152), stroke=(163, 148, 118), stroke_width=0.01690382)
        art.path([('M', 0.1859564, 0.4083401), ('Q', 0.3447942, 0.4481781, 0.4837772, 0.4083401), ('L', 0.4837772, 0.2689069), ('Q', 0.3050847, 0.2290688, 0.1859564, 0.2689069), ('Z',), ('M', 0.5135593, 0.4083401), ('Q', 0.6723971, 0.4481781, 0.8312349, 0.4083401), ('L', 0.8312349, 0.2689069), ('Q', 0.6525424, 0.2290688, 0.5135593, 0.2689069), ('Z',)], (234, 223, 193), stroke=(163, 148, 118), stroke_width=0.009943424)
        art.path([('M', 0.05690073, 0.5776518), ('Q', 0.007263923, 0.6274494, 0.02711864, 0.4481781), ('L', 0.08668281, 0.1693117), ('Q', 0.1561743, 0.09959514, 0.2256659, 0.1693117), ('L', 0.2157385, 0.4880162), ('Q', 0.1561743, 0.5876113, 0.05690073, 0.5776518), ('Z',), ('M', 0.9503632, 0.5776518), ('Q', 1, 0.6274494, 0.9801453, 0.4481781), ('L', 0.9205811, 0.1693117), ('Q', 0.8510896, 0.09959514, 0.7815981, 0.1693117), ('L', 0.7915254, 0.4880162), ('Q', 0.8510896, 0.5876113, 0.9503632, 0.5776518), ('Z',)], (203, 189, 152), stroke=(163, 148, 118), stroke_width=0.01988685)
        art.path([('M', 0.1363196, 0.5079352), ('L', 0.1661017, 0.2290688), ('M', 0.8709443, 0.5079352), ('L', 0.8411622, 0.2290688), ('M', 0.2554479, 0.1693117), ('L', 0.7617433, 0.1693117)], (234, 223, 193), fill=False, stroke_width=0.01988685)


class ArtEnvironmentHouseHousePart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 4', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.288}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.04298137, 0.98), ('L', 0.9601242, 0.98), ('C', 0.9656299, 0.98, 0.9700932, 0.9755228, 0.9700932, 0.97), ('L', 0.9700932, 0.04), ('C', 0.9700932, 0.03447715, 0.9656299, 0.03, 0.9601242, 0.03), ('L', 0.04298137, 0.03), ('C', 0.03747567, 0.03, 0.03301242, 0.03447715, 0.03301242, 0.04), ('L', 0.03301242, 0.97), ('C', 0.03301242, 0.9755228, 0.03747567, 0.98, 0.04298137, 0.98), ('Z',)], (188, 174, 140), stroke=(130, 120, 96), stroke_width=0.01996892)
        art.rectangle(0.102795, 0.13, 0.7975155, 0.78, (130, 120, 96))
        art.path([('M', 0.1476553, 0.78), ('L', 0.1975, 0.78), ('C', 0.2002528, 0.78, 0.2024845, 0.7777614, 0.2024845, 0.775), ('L', 0.2024845, 0.605), ('C', 0.2024845, 0.6022386, 0.2002528, 0.6, 0.1975, 0.6), ('L', 0.1476553, 0.6), ('C', 0.1449024, 0.6, 0.1426708, 0.6022386, 0.1426708, 0.605), ('L', 0.1426708, 0.775), ('C', 0.1426708, 0.7777614, 0.1449024, 0.78, 0.1476553, 0.78), ('Z',)], (155, 98, 58))
        art.path([('M', 0.1526398, 0.82), ('L', 0.1526398, 0.68)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.2274068, 0.83), ('L', 0.2772516, 0.83), ('C', 0.2800044, 0.83, 0.282236, 0.8277614, 0.282236, 0.825), ('L', 0.282236, 0.605), ('C', 0.282236, 0.6022386, 0.2800044, 0.6, 0.2772516, 0.6), ('L', 0.2274068, 0.6), ('C', 0.224654, 0.6, 0.2224224, 0.6022386, 0.2224224, 0.605), ('L', 0.2224224, 0.825), ('C', 0.2224224, 0.8277614, 0.224654, 0.83, 0.2274068, 0.83), ('Z',)], (181, 161, 105))
        art.path([('M', 0.2323913, 0.82), ('L', 0.2323913, 0.68)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.3171273, 0.78), ('L', 0.366972, 0.78), ('C', 0.3697249, 0.78, 0.3719565, 0.7777614, 0.3719565, 0.775), ('L', 0.3719565, 0.605), ('C', 0.3719565, 0.6022386, 0.3697249, 0.6, 0.366972, 0.6), ('L', 0.3171273, 0.6), ('C', 0.3143745, 0.6, 0.3121429, 0.6022386, 0.3121429, 0.605), ('L', 0.3121429, 0.775), ('C', 0.3121429, 0.7777614, 0.3143745, 0.78, 0.3171273, 0.78), ('Z',)], (100, 95, 58))
        art.path([('M', 0.3221118, 0.82), ('L', 0.3221118, 0.68)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.3968789, 0.83), ('L', 0.4467236, 0.83), ('C', 0.4494765, 0.83, 0.4517081, 0.8277614, 0.4517081, 0.825), ('L', 0.4517081, 0.605), ('C', 0.4517081, 0.6022386, 0.4494765, 0.6, 0.4467236, 0.6), ('L', 0.3968789, 0.6), ('C', 0.394126, 0.6, 0.3918944, 0.6022386, 0.3918944, 0.605), ('L', 0.3918944, 0.825), ('C', 0.3918944, 0.8277614, 0.394126, 0.83, 0.3968789, 0.83), ('Z',)], (192, 171, 122))
        art.path([('M', 0.4018634, 0.82), ('L', 0.4018634, 0.68)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.5264752, 0.78), ('L', 0.5763199, 0.78), ('C', 0.5790727, 0.78, 0.5813043, 0.7777614, 0.5813043, 0.775), ('L', 0.5813043, 0.605), ('C', 0.5813043, 0.6022386, 0.5790727, 0.6, 0.5763199, 0.6), ('L', 0.5264752, 0.6), ('C', 0.5237223, 0.6, 0.5214907, 0.6022386, 0.5214907, 0.605), ('L', 0.5214907, 0.775), ('C', 0.5214907, 0.7777614, 0.5237223, 0.78, 0.5264752, 0.78), ('Z',)], (155, 98, 58))
        art.path([('M', 0.5314596, 0.82), ('L', 0.5314596, 0.68)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.6261646, 0.83), ('L', 0.6760093, 0.83), ('C', 0.6787622, 0.83, 0.6809938, 0.8277614, 0.6809938, 0.825), ('L', 0.6809938, 0.605), ('C', 0.6809938, 0.6022386, 0.6787622, 0.6, 0.6760093, 0.6), ('L', 0.6261646, 0.6), ('C', 0.6234117, 0.6, 0.6211801, 0.6022386, 0.6211801, 0.605), ('L', 0.6211801, 0.825), ('C', 0.6211801, 0.8277614, 0.6234117, 0.83, 0.6261646, 0.83), ('Z',)], (181, 161, 105))
        art.path([('M', 0.6311491, 0.82), ('L', 0.6311491, 0.68)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.735823, 0.78), ('L', 0.7856677, 0.78), ('C', 0.7884205, 0.78, 0.7906522, 0.7777614, 0.7906522, 0.775), ('L', 0.7906522, 0.605), ('C', 0.7906522, 0.6022386, 0.7884205, 0.6, 0.7856677, 0.6), ('L', 0.735823, 0.6), ('C', 0.7330701, 0.6, 0.7308385, 0.6022386, 0.7308385, 0.605), ('L', 0.7308385, 0.775), ('C', 0.7308385, 0.7777614, 0.7330701, 0.78, 0.735823, 0.78), ('Z',)], (100, 95, 58))
        art.path([('M', 0.7408075, 0.82), ('L', 0.7408075, 0.68)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.1476553, 0.47), ('L', 0.1975, 0.47), ('C', 0.2002528, 0.47, 0.2024845, 0.4677614, 0.2024845, 0.465), ('L', 0.2024845, 0.295), ('C', 0.2024845, 0.2922386, 0.2002528, 0.29, 0.1975, 0.29), ('L', 0.1476553, 0.29), ('C', 0.1449024, 0.29, 0.1426708, 0.2922386, 0.1426708, 0.295), ('L', 0.1426708, 0.465), ('C', 0.1426708, 0.4677614, 0.1449024, 0.47, 0.1476553, 0.47), ('Z',)], (155, 98, 58))
        art.path([('M', 0.1526398, 0.51), ('L', 0.1526398, 0.37)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.2274068, 0.52), ('L', 0.2772516, 0.52), ('C', 0.2800044, 0.52, 0.282236, 0.5177614, 0.282236, 0.515), ('L', 0.282236, 0.295), ('C', 0.282236, 0.2922386, 0.2800044, 0.29, 0.2772516, 0.29), ('L', 0.2274068, 0.29), ('C', 0.224654, 0.29, 0.2224224, 0.2922386, 0.2224224, 0.295), ('L', 0.2224224, 0.515), ('C', 0.2224224, 0.5177614, 0.224654, 0.52, 0.2274068, 0.52), ('Z',)], (181, 161, 105))
        art.path([('M', 0.2323913, 0.51), ('L', 0.2323913, 0.37)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.3171273, 0.47), ('L', 0.366972, 0.47), ('C', 0.3697249, 0.47, 0.3719565, 0.4677614, 0.3719565, 0.465), ('L', 0.3719565, 0.295), ('C', 0.3719565, 0.2922386, 0.3697249, 0.29, 0.366972, 0.29), ('L', 0.3171273, 0.29), ('C', 0.3143745, 0.29, 0.3121429, 0.2922386, 0.3121429, 0.295), ('L', 0.3121429, 0.465), ('C', 0.3121429, 0.4677614, 0.3143745, 0.47, 0.3171273, 0.47), ('Z',)], (100, 95, 58))
        art.path([('M', 0.3221118, 0.51), ('L', 0.3221118, 0.37)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.3968789, 0.52), ('L', 0.4467236, 0.52), ('C', 0.4494765, 0.52, 0.4517081, 0.5177614, 0.4517081, 0.515), ('L', 0.4517081, 0.295), ('C', 0.4517081, 0.2922386, 0.4494765, 0.29, 0.4467236, 0.29), ('L', 0.3968789, 0.29), ('C', 0.394126, 0.29, 0.3918944, 0.2922386, 0.3918944, 0.295), ('L', 0.3918944, 0.515), ('C', 0.3918944, 0.5177614, 0.394126, 0.52, 0.3968789, 0.52), ('Z',)], (192, 171, 122))
        art.path([('M', 0.4018634, 0.51), ('L', 0.4018634, 0.37)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.5264752, 0.47), ('L', 0.5763199, 0.47), ('C', 0.5790727, 0.47, 0.5813043, 0.4677614, 0.5813043, 0.465), ('L', 0.5813043, 0.295), ('C', 0.5813043, 0.2922386, 0.5790727, 0.29, 0.5763199, 0.29), ('L', 0.5264752, 0.29), ('C', 0.5237223, 0.29, 0.5214907, 0.2922386, 0.5214907, 0.295), ('L', 0.5214907, 0.465), ('C', 0.5214907, 0.4677614, 0.5237223, 0.47, 0.5264752, 0.47), ('Z',)], (155, 98, 58))
        art.path([('M', 0.5314596, 0.51), ('L', 0.5314596, 0.37)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.6261646, 0.52), ('L', 0.6760093, 0.52), ('C', 0.6787622, 0.52, 0.6809938, 0.5177614, 0.6809938, 0.515), ('L', 0.6809938, 0.295), ('C', 0.6809938, 0.2922386, 0.6787622, 0.29, 0.6760093, 0.29), ('L', 0.6261646, 0.29), ('C', 0.6234117, 0.29, 0.6211801, 0.2922386, 0.6211801, 0.295), ('L', 0.6211801, 0.515), ('C', 0.6211801, 0.5177614, 0.6234117, 0.52, 0.6261646, 0.52), ('Z',)], (181, 161, 105))
        art.path([('M', 0.6311491, 0.51), ('L', 0.6311491, 0.37)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.735823, 0.47), ('L', 0.7856677, 0.47), ('C', 0.7884205, 0.47, 0.7906522, 0.4677614, 0.7906522, 0.465), ('L', 0.7906522, 0.295), ('C', 0.7906522, 0.2922386, 0.7884205, 0.29, 0.7856677, 0.29), ('L', 0.735823, 0.29), ('C', 0.7330701, 0.29, 0.7308385, 0.2922386, 0.7308385, 0.295), ('L', 0.7308385, 0.465), ('C', 0.7308385, 0.4677614, 0.7330701, 0.47, 0.735823, 0.47), ('Z',)], (100, 95, 58))
        art.path([('M', 0.7408075, 0.51), ('L', 0.7408075, 0.37)], (226, 214, 179), fill=False, stroke_width=0.006989122)
        art.path([('M', 0.7806832, 0.65), ('Q', 0.6809938, 0.7, 0.7408075, 0.76), ('L', 0.7308385, 0.81), ('L', 0.820559, 0.81), ('L', 0.8105901, 0.76), ('Q', 0.8803727, 0.69, 0.7806832, 0.65), ('Z',)], (226, 214, 179))
        art.path([('M', 0.01307453, 0.98), ('L', 0.9900311, 0.98), ('C', 0.9955368, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.94), ('C', 1, 0.9344772, 0.9955368, 0.93, 0.9900311, 0.93), ('L', 0.01307453, 0.93), ('C', 0.007568838, 0.93, 0.00310559, 0.9344772, 0.00310559, 0.94), ('L', 0.00310559, 0.97), ('C', 0.00310559, 0.9755228, 0.007568838, 0.98, 0.01307453, 0.98), ('Z',)], (226, 214, 179), stroke=(188, 174, 140), stroke_width=0.005990676)
        art.path([('M', 0.01307453, 0.6), ('L', 0.9900311, 0.6), ('C', 0.9955368, 0.6, 1, 0.5955228, 1, 0.59), ('L', 1, 0.56), ('C', 1, 0.5544772, 0.9955368, 0.55, 0.9900311, 0.55), ('L', 0.01307453, 0.55), ('C', 0.007568838, 0.55, 0.00310559, 0.5544772, 0.00310559, 0.56), ('L', 0.00310559, 0.59), ('C', 0.00310559, 0.5955228, 0.007568838, 0.6, 0.01307453, 0.6), ('Z',)], (226, 214, 179), stroke=(188, 174, 140), stroke_width=0.005990676)
        art.path([('M', 0.01307453, 0.27), ('L', 0.9900311, 0.27), ('C', 0.9955368, 0.27, 1, 0.2655228, 1, 0.26), ('L', 1, 0.23), ('C', 1, 0.2244772, 0.9955368, 0.22, 0.9900311, 0.22), ('L', 0.01307453, 0.22), ('C', 0.007568838, 0.22, 0.00310559, 0.2244772, 0.00310559, 0.23), ('L', 0.00310559, 0.26), ('C', 0.00310559, 0.2655228, 0.007568838, 0.27, 0.01307453, 0.27), ('Z',)], (226, 214, 179), stroke=(188, 174, 140), stroke_width=0.005990676)
        art.path([('M', 0.01307453, 0.12), ('L', 0.9900311, 0.12), ('C', 0.9955368, 0.12, 1, 0.1155228, 1, 0.11), ('L', 1, 0.08), ('C', 1, 0.07447715, 0.9955368, 0.07, 0.9900311, 0.07), ('L', 0.01307453, 0.07), ('C', 0.007568838, 0.07, 0.00310559, 0.07447715, 0.00310559, 0.08), ('L', 0.00310559, 0.11), ('C', 0.00310559, 0.1155228, 0.007568838, 0.12, 0.01307453, 0.12), ('Z',)], (226, 214, 179), stroke=(188, 174, 140), stroke_width=0.005990676)
        art.path([('M', 0.102795, 0.2), ('L', 0.461677, 0.2), ('C', 0.4671827, 0.2, 0.471646, 0.1955228, 0.471646, 0.19), ('L', 0.471646, 0.08), ('C', 0.471646, 0.07447715, 0.4671827, 0.07, 0.461677, 0.07), ('L', 0.102795, 0.07), ('C', 0.09728934, 0.07, 0.09282609, 0.07447715, 0.09282609, 0.08), ('L', 0.09282609, 0.19), ('C', 0.09282609, 0.1955228, 0.09728934, 0.2, 0.102795, 0.2), ('Z',)], (188, 174, 140), stroke=(226, 214, 179), stroke_width=0.007987568)
        art.path([('M', 0.5214907, 0.2), ('L', 0.8903416, 0.2), ('C', 0.8958473, 0.2, 0.9003106, 0.1955228, 0.9003106, 0.19), ('L', 0.9003106, 0.08), ('C', 0.9003106, 0.07447715, 0.8958473, 0.07, 0.8903416, 0.07), ('L', 0.5214907, 0.07), ('C', 0.515985, 0.07, 0.5115217, 0.07447715, 0.5115217, 0.08), ('L', 0.5115217, 0.19), ('C', 0.5115217, 0.1955228, 0.515985, 0.2, 0.5214907, 0.2), ('Z',)], (188, 174, 140), stroke=(226, 214, 179), stroke_width=0.007987568)
        art.ellipse(0.4218012, 0.13, 0.01295963, 0.013, (226, 214, 179))
        art.ellipse(0.5613665, 0.13, 0.01295963, 0.013, (226, 214, 179))
        art.rectangle(0.08285714, 0, 0.05981367, 0.05, (130, 120, 96))
        art.rectangle(0.8604348, 0, 0.05981367, 0.05, (130, 120, 96))


class ArtEnvironmentHouseHousePart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 5', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.685}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.3251095, 0.34), ('Q', 0.5109489, 0.41, 0.6967883, 0.34), ('L', 0.6576642, 0.09), ('Q', 0.5109489, -0.04, 0.3642336, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.01483486)
        art.ellipse(0.5109489, 0.34, 0.1956204, 0.05, (225, 211, 169))
        art.path([('M', 0.5109489, 0.35), ('Q', 0.1686131, 0.77, 0.1686131, 0.72), ('Q', 0.08058394, 0.55, 0.5109489, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.006922933)
        art.path([('M', 0.5109489, 0.35), ('Q', 0.2957664, 0.98, 0.2957664, 0.93), ('Q', 0.2077372, 0.76, 0.5109489, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.006922933)
        art.path([('M', 0.5109489, 0.35), ('Q', 0.5011679, 1.03, 0.5011679, 0.98), ('Q', 0.4131387, 0.81, 0.5109489, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.006922933)
        art.path([('M', 0.5109489, 0.35), ('Q', 0.7359124, 0.88, 0.7359124, 0.83), ('Q', 0.6478832, 0.66, 0.5109489, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.006922933)
        art.path([('M', 0.5109489, 0.35), ('Q', 0.8728467, 0.69, 0.8728467, 0.64), ('Q', 0.7848175, 0.47, 0.5109489, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.006922933)
        art.path([('M', 0.5109489, 0.35), ('Q', 0.1392701, 0.54, 0.1392701, 0.49), ('Q', 0.05124088, 0.32, 0.5109489, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.006922933)
        art.path([('M', 0.5109489, 0.35), ('Q', 0.7456934, 0.56, 0.7456934, 0.51), ('Q', 0.6576642, 0.34, 0.5109489, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.006922933)


class ArtEnvironmentHouseHousePart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 6', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9014084507042254}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.06789063, 0.9760563), ('L', 0.9711719, 0.9760563), ('C', 0.9817861, 0.9760563, 0.9903906, 0.9672281, 0.9903906, 0.956338), ('L', 0.9903906, 0.02957746), ('C', 0.9903906, 0.01868734, 0.9817861, 0.009859155, 0.9711719, 0.009859155), ('L', 0.06789063, 0.009859155), ('C', 0.0572764, 0.009859155, 0.04867188, 0.01868734, 0.04867188, 0.02957746), ('L', 0.04867188, 0.956338), ('C', 0.04867188, 0.9672281, 0.0572764, 0.9760563, 0.06789063, 0.9760563), ('Z',)], (200, 180, 141), stroke=(123, 107, 80), stroke_width=0.01946693)
        art.path([('M', 0.1447656, 0.8873239), ('L', 0.8942969, 0.8873239), ('C', 0.899604, 0.8873239, 0.9039063, 0.8829098, 0.9039063, 0.8774648), ('L', 0.9039063, 0.1084507), ('C', 0.9039063, 0.1030056, 0.899604, 0.09859155, 0.8942969, 0.09859155), ('L', 0.1447656, 0.09859155), ('C', 0.1394585, 0.09859155, 0.1351562, 0.1030056, 0.1351562, 0.1084507), ('L', 0.1351562, 0.8774648), ('C', 0.1351562, 0.8829098, 0.1394585, 0.8873239, 0.1447656, 0.8873239), ('Z',)], (230, 217, 181), stroke=(240, 229, 203), stroke_width=0.03893386)


class ArtEnvironmentHouseHousePart07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 7', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.6912280701754386}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.04949239, 0.01052632), ('L', 0.04949239, 0.6272632), ('Q', 0.04949239, 0.9698947, 0.4949239, 0.9698947), ('Q', 0.9403553, 0.9698947, 0.9403553, 0.6272632), ('L', 0.9403553, 0.01052632), ('Z',)], (206, 189, 152), stroke=(110, 88, 58), stroke_width=0.01968765)
        art.path([('M', 0.1385787, 0.01052632), ('L', 0.1385787, 0.6076842), ('Q', 0.1385787, 0.872, 0.4949239, 0.872), ('Q', 0.851269, 0.872, 0.851269, 0.6076842), ('L', 0.851269, 0.01052632), ('Z',)], (224, 205, 159), fill=False, stroke_width=0.01968765)
        art.path([('M', 0.3266497, 0.8230526), ('L', 0.3266497, 0.03010526), ('M', 0.5444162, 0.8622105), ('L', 0.5444162, 0.03010526), ('M', 0.7324873, 0.7741053), ('L', 0.7324873, 0.03010526)], (172, 152, 110), fill=False, stroke_width=0.009843825)
        art.ellipse(0.227665, 0.3629474, 0.02969543, 0.02936842, (140, 121, 83))


class ArtEnvironmentHouseHousePart08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 8', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.2183406113537116}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.09179134, 0.3385153), ('L', 0.1317126, 0.09209607), ('L', 0.1915945, 0.09209607), ('L', 0.2215354, 0.2928821), ('M', 0.7704528, 0.2928821), ('L', 0.810374, 0.09209607), ('L', 0.8702559, 0.09209607), ('L', 0.9001969, 0.3385153)], (163, 148, 118), stroke=(89, 71, 45), stroke_width=0.009543936)
        art.path([('M', 0.09179134, 0.4662882), ('L', 0.08181102, 0.7948472), ('Q', 0.08181102, 0.9134934, 0.2315157, 0.9226201), ('Q', 0.4810236, 0.9591266, 0.7804331, 0.9226201), ('Q', 0.9301378, 0.9226201, 0.9201575, 0.7583406), ('L', 0.9101772, 0.4389083), ('Z',)], (203, 189, 152), stroke=(163, 148, 118), stroke_width=0.01908787)
        art.path([('M', 0.1516732, 0.8131004), ('Q', 0.2614567, 0.8861135, 0.4810236, 0.8587336), ('L', 0.4810236, 0.4754148), ('L', 0.1516732, 0.4662882), ('Z',), ('M', 0.5109646, 0.8587336), ('Q', 0.7405118, 0.8861135, 0.8602756, 0.8131004), ('L', 0.8602756, 0.4754148), ('L', 0.5109646, 0.4754148), ('Z',)], (234, 223, 193))
        art.path([('M', 0.2115551, 0.4662882), ('L', 0.8003937, 0.4662882), ('C', 0.8389775, 0.4662882, 0.8702559, 0.4376853, 0.8702559, 0.4024017), ('L', 0.8702559, 0.2655022), ('C', 0.8702559, 0.2302187, 0.8389775, 0.2016157, 0.8003937, 0.2016157), ('L', 0.2115551, 0.2016157), ('C', 0.1729713, 0.2016157, 0.1416929, 0.2302187, 0.1416929, 0.2655022), ('L', 0.1416929, 0.4024017), ('C', 0.1416929, 0.4376853, 0.1729713, 0.4662882, 0.2115551, 0.4662882), ('Z',)], (203, 189, 152), stroke=(163, 148, 118), stroke_width=0.01622469)
        art.path([('M', 0.1816142, 0.4571616), ('Q', 0.3412992, 0.4936681, 0.4810236, 0.4571616), ('L', 0.4810236, 0.3293886), ('Q', 0.301378, 0.2928821, 0.1816142, 0.3293886), ('Z',), ('M', 0.5109646, 0.4571616), ('Q', 0.6706496, 0.4936681, 0.8303346, 0.4571616), ('L', 0.8303346, 0.3293886), ('Q', 0.650689, 0.2928821, 0.5109646, 0.3293886), ('Z',)], (234, 223, 193), stroke=(163, 148, 118), stroke_width=0.009543936)
        art.path([('M', 0.05187008, 0.6123144), ('Q', 0.001968504, 0.6579476, 0.02192913, 0.4936681), ('L', 0.08181102, 0.2381223), ('Q', 0.1516732, 0.1742358, 0.2215354, 0.2381223), ('L', 0.2115551, 0.5301747), ('Q', 0.1516732, 0.621441, 0.05187008, 0.6123144), ('Z',), ('M', 0.9500984, 0.6123144), ('Q', 1, 0.6579476, 0.9800394, 0.4936681), ('L', 0.9201575, 0.2381223), ('Q', 0.8502953, 0.1742358, 0.7804331, 0.2381223), ('L', 0.7904134, 0.5301747), ('Q', 0.8502953, 0.621441, 0.9500984, 0.6123144), ('Z',)], (203, 189, 152), stroke=(163, 148, 118), stroke_width=0.01908787)
        art.path([('M', 0.1317126, 0.5484279), ('L', 0.1616535, 0.2928821), ('M', 0.8702559, 0.5484279), ('L', 0.840315, 0.2928821), ('M', 0.2514764, 0.2381223), ('L', 0.7604724, 0.2381223)], (234, 223, 193), fill=False, stroke_width=0.01908787)


class ArtEnvironmentHouseHousePart09(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 9', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0404040404040404}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.04902913, 0.960404), ('L', 0.9315534, 0.960404), ('C', 0.936969, 0.960404, 0.9413592, 0.9559721, 0.9413592, 0.9505051), ('L', 0.9413592, 0.8812121), ('C', 0.9413592, 0.8757451, 0.936969, 0.8713131, 0.9315534, 0.8713131), ('L', 0.04902913, 0.8713131), ('C', 0.04361352, 0.8713131, 0.0392233, 0.8757451, 0.0392233, 0.8812121), ('L', 0.0392233, 0.9505051), ('C', 0.0392233, 0.9559721, 0.04361352, 0.960404, 0.04902913, 0.960404), ('Z',)], (225, 209, 172))
        art.path([('M', 0.1176699, 0.8713131), ('L', 0.8629126, 0.8713131), ('C', 0.8683282, 0.8713131, 0.8727184, 0.8668812, 0.8727184, 0.8614141), ('L', 0.8727184, 0.09919192), ('C', 0.8727184, 0.09372486, 0.8683282, 0.08929293, 0.8629126, 0.08929293), ('L', 0.1176699, 0.08929293), ('C', 0.1122543, 0.08929293, 0.1078641, 0.09372486, 0.1078641, 0.09919192), ('L', 0.1078641, 0.8614141), ('C', 0.1078641, 0.8668812, 0.1122543, 0.8713131, 0.1176699, 0.8713131), ('Z',)], (187, 170, 133), stroke=(130, 112, 78), stroke_width=0.01970459)
        art.path([('M', 0.1961165, 0.7822222), ('L', 0.7746602, 0.7822222), ('C', 0.7800758, 0.7822222, 0.784466, 0.7777903, 0.784466, 0.7723232), ('L', 0.784466, 0.1783838), ('C', 0.784466, 0.1729168, 0.7800758, 0.1684848, 0.7746602, 0.1684848), ('L', 0.1961165, 0.1684848), ('C', 0.1907009, 0.1684848, 0.1863107, 0.1729168, 0.1863107, 0.1783838), ('L', 0.1863107, 0.7723232), ('C', 0.1863107, 0.7777903, 0.1907009, 0.7822222, 0.1961165, 0.7822222), ('Z',)], (212, 195, 157), fill=False, stroke_width=0.01970459)
        art.ellipse(0.7060194, 0.4753535, 0.01961165, 0.01979798, (117, 97, 69))
        art.rectangle(0.1176699, 0.01010101, 0.08825243, 0.07919192, (170, 152, 116))
        art.rectangle(0.7746602, 0.01010101, 0.08825243, 0.07919192, (170, 152, 116))


class ArtEnvironmentHouseHousePart10(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\house / 10', 'source': 'Environment/house/house.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.216}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.02644737, 0.9356), ('Q', 0.5032895, 0.984, 0.9701974, 0.91624), ('Q', 0.9205263, 0.50968, 0.9900658, 0.07408), ('Q', 0.5231579, 0.016, 0.04631579, 0.07408), ('Q', 0.1059211, 0.50968, 0.02644737, 0.9356), ('Z',)], (223, 210, 171), stroke=(185, 170, 133), stroke_width=0.01961256)
        art.path([('M', 0.1158553, 0.84848), ('Q', 0.4933553, 0.91624, 0.8609211, 0.8388), ('L', 0.9006579, 0.17088), ('Q', 0.4933553, 0.10312, 0.1357237, 0.1612), ('Z',)], (232, 219, 181))


class ArtEnvironmentHouseHouseB1Part01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 1', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 12.142857142857142}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 6.763538e-19, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', -6.763538e-19, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 2', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.7450199203187251}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05, 0), ('L', 0.05, 0.63), ('Q', 0.05, 0.98, 0.5, 0.98), ('Q', 0.95, 0.98, 0.95, 0.63), ('L', 0.95, 0), ('Z',)], (168, 142, 97), stroke=(110, 88, 58), stroke_width=0.02)
        art.path([('M', 0.14, 0), ('L', 0.14, 0.61), ('Q', 0.14, 0.88, 0.5, 0.88), ('Q', 0.86, 0.88, 0.86, 0.61), ('L', 0.86, 0), ('Z',)], (224, 205, 159), fill=False, stroke_width=0.02)
        art.path([('M', 0.33, 0.83), ('L', 0.33, 0.02), ('M', 0.55, 0.87), ('L', 0.55, 0.02), ('M', 0.74, 0.78), ('L', 0.74, 0.02)], (172, 152, 110), fill=False, stroke_width=0.01)
        art.ellipse(0.23, 0.36, 0.03, 0.03, (140, 121, 83))


class ArtEnvironmentHouseHouseB1Part03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 3', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.6796875}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05, 0), ('L', 0.05, 0.63), ('Q', 0.05, 0.98, 0.5, 0.98), ('Q', 0.95, 0.98, 0.95, 0.63), ('L', 0.95, 0), ('Z',)], (168, 142, 97), stroke=(110, 88, 58), stroke_width=0.02)
        art.path([('M', 0.14, 0), ('L', 0.14, 0.61), ('Q', 0.14, 0.88, 0.5, 0.88), ('Q', 0.86, 0.88, 0.86, 0.61), ('L', 0.86, 0), ('Z',)], (224, 205, 159), fill=False, stroke_width=0.02)
        art.path([('M', 0.33, 0.83), ('L', 0.33, 0.02), ('M', 0.55, 0.87), ('L', 0.55, 0.02), ('M', 0.74, 0.78), ('L', 0.74, 0.02)], (172, 152, 110), fill=False, stroke_width=0.01)
        art.ellipse(0.23, 0.36, 0.03, 0.03, (140, 121, 83))


class ArtEnvironmentHouseHouseB1Part04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 4', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 11.63265306122449}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 6.763538e-19, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', -6.763538e-19, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 5', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 9.310344827586206}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 6.763538e-19, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', -6.763538e-19, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 6', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.5714285714285714}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05, 0), ('L', 0.05, 0.63), ('Q', 0.05, 0.98, 0.5, 0.98), ('Q', 0.95, 0.98, 0.95, 0.63), ('L', 0.95, 0), ('Z',)], (168, 142, 97), stroke=(110, 88, 58), stroke_width=0.02)
        art.path([('M', 0.14, 0), ('L', 0.14, 0.61), ('Q', 0.14, 0.88, 0.5, 0.88), ('Q', 0.86, 0.88, 0.86, 0.61), ('L', 0.86, 0), ('Z',)], (224, 205, 159), fill=False, stroke_width=0.02)
        art.path([('M', 0.33, 0.83), ('L', 0.33, 0.02), ('M', 0.55, 0.87), ('L', 0.55, 0.02), ('M', 0.74, 0.78), ('L', 0.74, 0.02)], (172, 152, 110), fill=False, stroke_width=0.01)
        art.ellipse(0.23, 0.36, 0.03, 0.03, (140, 121, 83))


class ArtEnvironmentHouseHouseB1Part07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 7', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.4333333333333333}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05, 0), ('L', 0.05, 0.63), ('Q', 0.05, 0.98, 0.5, 0.98), ('Q', 0.95, 0.98, 0.95, 0.63), ('L', 0.95, 0), ('Z',)], (168, 142, 97), stroke=(110, 88, 58), stroke_width=0.02)
        art.path([('M', 0.14, 0), ('L', 0.14, 0.61), ('Q', 0.14, 0.88, 0.5, 0.88), ('Q', 0.86, 0.88, 0.86, 0.61), ('L', 0.86, 0), ('Z',)], (224, 205, 159), fill=False, stroke_width=0.02)
        art.path([('M', 0.33, 0.83), ('L', 0.33, 0.02), ('M', 0.55, 0.87), ('L', 0.55, 0.02), ('M', 0.74, 0.78), ('L', 0.74, 0.02)], (172, 152, 110), fill=False, stroke_width=0.01)
        art.ellipse(0.23, 0.36, 0.03, 0.03, (140, 121, 83))


class ArtEnvironmentHouseHouseB1Part08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 8', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 4.9}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 6.763538e-19, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', -6.763538e-19, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part09(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 9', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.5967741935483871}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03, 0.98), ('L', 0.97, 0.98), ('C', 0.9755228, 0.98, 0.98, 0.9755228, 0.98, 0.97), ('L', 0.98, 0.03), ('C', 0.98, 0.02447715, 0.9755228, 0.02, 0.97, 0.02), ('L', 0.03, 0.02), ('C', 0.02447715, 0.02, 0.02, 0.02447715, 0.02, 0.03), ('L', 0.02, 0.97), ('C', 0.02, 0.9755228, 0.02447715, 0.98, 0.03, 0.98), ('Z',)], (141, 98, 46), stroke=(107, 92, 67), stroke_width=0.02)
        art.rectangle(0.12, 0.12, 0.76, 0.77, (35, 60, 51))
        art.path([('M', 0.15, 0.86), ('L', 0.83, 0.86), ('L', 0.16, 0.21), ('Z',)], (117, 134, 97), 0.5)
        art.rectangle(0.1, 0.1, 0.04, 0.82, (203, 178, 122))
        art.rectangle(0.48, 0.1, 0.04, 0.82, (203, 178, 122))
        art.rectangle(0.86, 0.1, 0.04, 0.82, (203, 178, 122))
        art.rectangle(0.1, 0.49, 0.8, 0.04, (203, 178, 122))
        art.path([('M', 0.01, 1), ('L', 0.99, 1), ('C', 0.9955228, 1, 1, 0.9955228, 1, 0.99), ('L', 1, 0.95), ('C', 1, 0.9444772, 0.9955228, 0.94, 0.99, 0.94), ('L', 0.01, 0.94), ('C', 0.004477153, 0.94, 6.763538e-19, 0.9444772, 0, 0.95), ('L', 0, 0.99), ('C', -6.763538e-19, 0.9955228, 0.004477153, 1, 0.01, 1), ('Z',)], (203, 178, 122))
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.08), ('C', 0.9955228, 0.08, 1, 0.07552285, 1, 0.07), ('L', 1, 0.01), ('C', 1, 0.004477153, 0.9955228, 0, 0.99, 0), ('L', 0.01, 0), ('C', 0.004477153, 0, 6.763538e-19, 0.004477153, 0, 0.01), ('L', 0, 0.07), ('C', -6.763538e-19, 0.07552285, 0.004477153, 0.08, 0.01, 0.08), ('Z',)], (141, 98, 46))


class ArtEnvironmentHouseHouseB1Part10(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 10', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.8950617283950617}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03, 0.98), ('L', 0.97, 0.98), ('C', 0.9755228, 0.98, 0.98, 0.9755228, 0.98, 0.97), ('L', 0.98, 0.03), ('C', 0.98, 0.02447715, 0.9755228, 0.02, 0.97, 0.02), ('L', 0.03, 0.02), ('C', 0.02447715, 0.02, 0.02, 0.02447715, 0.02, 0.03), ('L', 0.02, 0.97), ('C', 0.02, 0.9755228, 0.02447715, 0.98, 0.03, 0.98), ('Z',)], (141, 98, 46), stroke=(107, 92, 67), stroke_width=0.02)
        art.rectangle(0.12, 0.12, 0.76, 0.77, (35, 60, 51))
        art.path([('M', 0.15, 0.86), ('L', 0.83, 0.86), ('L', 0.16, 0.21), ('Z',)], (117, 134, 97), 0.5)
        art.rectangle(0.1, 0.1, 0.04, 0.82, (203, 178, 122))
        art.rectangle(0.48, 0.1, 0.04, 0.82, (203, 178, 122))
        art.rectangle(0.86, 0.1, 0.04, 0.82, (203, 178, 122))
        art.rectangle(0.1, 0.49, 0.8, 0.04, (203, 178, 122))
        art.path([('M', 0.01, 1), ('L', 0.99, 1), ('C', 0.9955228, 1, 1, 0.9955228, 1, 0.99), ('L', 1, 0.95), ('C', 1, 0.9444772, 0.9955228, 0.94, 0.99, 0.94), ('L', 0.01, 0.94), ('C', 0.004477153, 0.94, 0, 0.9444772, 0, 0.95), ('L', 0, 0.99), ('C', 0, 0.9955228, 0.004477153, 1, 0.01, 1), ('Z',)], (203, 178, 122))
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.08), ('C', 0.9955228, 0.08, 1, 0.07552285, 1, 0.07), ('L', 1, 0.01), ('C', 1, 0.004477153, 0.9955228, 0, 0.99, 0), ('L', 0.01, 0), ('C', 0.004477153, 0, 0, 0.004477153, 0, 0.01), ('L', 0, 0.07), ('C', 0, 0.07552285, 0.004477153, 0.08, 0.01, 0.08), ('Z',)], (141, 98, 46))


class ArtEnvironmentHouseHouseB1Part11(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 11', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.935064935064935}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05, 0), ('L', 0.05, 0.63), ('Q', 0.05, 0.98, 0.5, 0.98), ('Q', 0.95, 0.98, 0.95, 0.63), ('L', 0.95, 0), ('Z',)], (168, 142, 97), stroke=(110, 88, 58), stroke_width=0.02)
        art.path([('M', 0.14, 0), ('L', 0.14, 0.61), ('Q', 0.14, 0.88, 0.5, 0.88), ('Q', 0.86, 0.88, 0.86, 0.61), ('L', 0.86, 0), ('Z',)], (224, 205, 159), fill=False, stroke_width=0.02)
        art.path([('M', 0.33, 0.83), ('L', 0.33, 0.02), ('M', 0.55, 0.87), ('L', 0.55, 0.02), ('M', 0.74, 0.78), ('L', 0.74, 0.02)], (172, 152, 110), fill=False, stroke_width=0.01)
        art.ellipse(0.23, 0.36, 0.03, 0.03, (140, 121, 83))


class ArtEnvironmentHouseHouseB1Part12(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 12', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 4.033333333333333}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part13(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 13', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.316666666666667}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part14(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 14', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 4.11864406779661}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part15(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 15', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.3}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part16(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 16', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6699029126213591}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 6.763538e-19, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', -6.763538e-19, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part17(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 17', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.1693548387096775}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part18(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 18', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.8969072164948454}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.31, 0.34), ('Q', 0.5, 0.41, 0.69, 0.34), ('L', 0.65, 0.09), ('Q', 0.5, -0.04, 0.35, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.015)
        art.ellipse(0.5, 0.34, 0.2, 0.05, (225, 211, 169))
        art.path([('M', 0.5, 0.35), ('Q', 0.15, 0.77, 0.15, 0.72), ('Q', 0.06, 0.55, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.28, 0.98, 0.28, 0.93), ('Q', 0.19, 0.76, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.49, 1.03, 0.49, 0.98), ('Q', 0.4, 0.81, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.73, 0.88, 0.73, 0.83), ('Q', 0.64, 0.66, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.87, 0.69, 0.87, 0.64), ('Q', 0.78, 0.47, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.12, 0.54, 0.12, 0.49), ('Q', 0.03, 0.32, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.74, 0.56, 0.74, 0.51), ('Q', 0.65, 0.34, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)


class ArtEnvironmentHouseHouseB1Part19(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 19', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.7160493827160493}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.31, 0.34), ('Q', 0.5, 0.41, 0.69, 0.34), ('L', 0.65, 0.09), ('Q', 0.5, -0.04, 0.35, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.015)
        art.ellipse(0.5, 0.34, 0.2, 0.05, (225, 211, 169))
        art.path([('M', 0.5, 0.35), ('Q', 0.15, 0.77, 0.15, 0.72), ('Q', 0.06, 0.55, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.28, 0.98, 0.28, 0.93), ('Q', 0.19, 0.76, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.49, 1.03, 0.49, 0.98), ('Q', 0.4, 0.81, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.73, 0.88, 0.73, 0.83), ('Q', 0.64, 0.66, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.87, 0.69, 0.87, 0.64), ('Q', 0.78, 0.47, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.12, 0.54, 0.12, 0.49), ('Q', 0.03, 0.32, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.74, 0.56, 0.74, 0.51), ('Q', 0.65, 0.34, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)


class ArtEnvironmentHouseHouseB1Part20(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 20', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.7980769230769231}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.31, 0.34), ('Q', 0.5, 0.41, 0.69, 0.34), ('L', 0.65, 0.09), ('Q', 0.5, -0.04, 0.35, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.015)
        art.ellipse(0.5, 0.34, 0.2, 0.05, (225, 211, 169))
        art.path([('M', 0.5, 0.35), ('Q', 0.15, 0.77, 0.15, 0.72), ('Q', 0.06, 0.55, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.28, 0.98, 0.28, 0.93), ('Q', 0.19, 0.76, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.49, 1.03, 0.49, 0.98), ('Q', 0.4, 0.81, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.73, 0.88, 0.73, 0.83), ('Q', 0.64, 0.66, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.87, 0.69, 0.87, 0.64), ('Q', 0.78, 0.47, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.12, 0.54, 0.12, 0.49), ('Q', 0.03, 0.32, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.74, 0.56, 0.74, 0.51), ('Q', 0.65, 0.34, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)


class ArtEnvironmentHouseHouseB1Part21(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 21', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.6}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part22(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 22', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0526315789473684}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part23(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 23', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.6272040302267002}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05, 0), ('L', 0.05, 0.63), ('Q', 0.05, 0.98, 0.5, 0.98), ('Q', 0.95, 0.98, 0.95, 0.63), ('L', 0.95, 0), ('Z',)], (168, 142, 97), stroke=(110, 88, 58), stroke_width=0.02)
        art.path([('M', 0.14, 0), ('L', 0.14, 0.61), ('Q', 0.14, 0.88, 0.5, 0.88), ('Q', 0.86, 0.88, 0.86, 0.61), ('L', 0.86, 0), ('Z',)], (224, 205, 159), fill=False, stroke_width=0.02)
        art.path([('M', 0.33, 0.83), ('L', 0.33, 0.02), ('M', 0.55, 0.87), ('L', 0.55, 0.02), ('M', 0.74, 0.78), ('L', 0.74, 0.02)], (172, 152, 110), fill=False, stroke_width=0.01)
        art.ellipse(0.23, 0.36, 0.03, 0.03, (140, 121, 83))


class ArtEnvironmentHouseHouseB1Part24(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 24', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.46017699115044247}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.31, 0.34), ('Q', 0.5, 0.41, 0.69, 0.34), ('L', 0.65, 0.09), ('Q', 0.5, -0.04, 0.35, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.015)
        art.ellipse(0.5, 0.34, 0.2, 0.05, (225, 211, 169))
        art.path([('M', 0.5, 0.35), ('Q', 0.15, 0.77, 0.15, 0.72), ('Q', 0.06, 0.55, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.28, 0.98, 0.28, 0.93), ('Q', 0.19, 0.76, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.49, 1.03, 0.49, 0.98), ('Q', 0.4, 0.81, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.73, 0.88, 0.73, 0.83), ('Q', 0.64, 0.66, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.87, 0.69, 0.87, 0.64), ('Q', 0.78, 0.47, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.12, 0.54, 0.12, 0.49), ('Q', 0.03, 0.32, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.74, 0.56, 0.74, 0.51), ('Q', 0.65, 0.34, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)


class ArtEnvironmentHouseHouseB1Part25(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 25', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.603448275862069}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.31, 0.34), ('Q', 0.5, 0.41, 0.69, 0.34), ('L', 0.65, 0.09), ('Q', 0.5, -0.04, 0.35, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.015)
        art.ellipse(0.5, 0.34, 0.2, 0.05, (225, 211, 169))
        art.path([('M', 0.5, 0.35), ('Q', 0.15, 0.77, 0.15, 0.72), ('Q', 0.06, 0.55, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.28, 0.98, 0.28, 0.93), ('Q', 0.19, 0.76, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.49, 1.03, 0.49, 0.98), ('Q', 0.4, 0.81, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.73, 0.88, 0.73, 0.83), ('Q', 0.64, 0.66, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.87, 0.69, 0.87, 0.64), ('Q', 0.78, 0.47, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.12, 0.54, 0.12, 0.49), ('Q', 0.03, 0.32, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.74, 0.56, 0.74, 0.51), ('Q', 0.65, 0.34, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)


class ArtEnvironmentHouseHouseB1Part26(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 26', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0188679245283019}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.31, 0.34), ('Q', 0.5, 0.41, 0.69, 0.34), ('L', 0.65, 0.09), ('Q', 0.5, -0.04, 0.35, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.015)
        art.ellipse(0.5, 0.34, 0.2, 0.05, (225, 211, 169))
        art.path([('M', 0.5, 0.35), ('Q', 0.15, 0.77, 0.15, 0.72), ('Q', 0.06, 0.55, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.28, 0.98, 0.28, 0.93), ('Q', 0.19, 0.76, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.49, 1.03, 0.49, 0.98), ('Q', 0.4, 0.81, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.73, 0.88, 0.73, 0.83), ('Q', 0.64, 0.66, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.87, 0.69, 0.87, 0.64), ('Q', 0.78, 0.47, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.12, 0.54, 0.12, 0.49), ('Q', 0.03, 0.32, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.74, 0.56, 0.74, 0.51), ('Q', 0.65, 0.34, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)


class ArtEnvironmentHouseHouseB1Part27(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 27', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.6574074074074074}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.31, 0.34), ('Q', 0.5, 0.41, 0.69, 0.34), ('L', 0.65, 0.09), ('Q', 0.5, -0.04, 0.35, 0.09), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.015)
        art.ellipse(0.5, 0.34, 0.2, 0.05, (225, 211, 169))
        art.path([('M', 0.5, 0.35), ('Q', 0.15, 0.77, 0.15, 0.72), ('Q', 0.06, 0.55, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.28, 0.98, 0.28, 0.93), ('Q', 0.19, 0.76, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.49, 1.03, 0.49, 0.98), ('Q', 0.4, 0.81, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.73, 0.88, 0.73, 0.83), ('Q', 0.64, 0.66, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.87, 0.69, 0.87, 0.64), ('Q', 0.78, 0.47, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.12, 0.54, 0.12, 0.49), ('Q', 0.03, 0.32, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)
        art.path([('M', 0.5, 0.35), ('Q', 0.74, 0.56, 0.74, 0.51), ('Q', 0.65, 0.34, 0.5, 0.35), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.007)


class ArtEnvironmentHouseHouseB1Part28(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 28', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.8644067796610169}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part29(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 29', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.7551020408163267}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part30(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 30', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.238095238095238}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part31(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 31', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.9365079365079365}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part32(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 32', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9871794871794872}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05, 0.96), ('L', 0.95, 0.96), ('C', 0.9555228, 0.96, 0.96, 0.9555228, 0.96, 0.95), ('L', 0.96, 0.88), ('C', 0.96, 0.8744772, 0.9555228, 0.87, 0.95, 0.87), ('L', 0.05, 0.87), ('C', 0.04447715, 0.87, 0.04, 0.8744772, 0.04, 0.88), ('L', 0.04, 0.95), ('C', 0.04, 0.9555228, 0.04447715, 0.96, 0.05, 0.96), ('Z',)], (225, 209, 172))
        art.path([('M', 0.12, 0.87), ('L', 0.88, 0.87), ('C', 0.8855228, 0.87, 0.89, 0.8655228, 0.89, 0.86), ('L', 0.89, 0.09), ('C', 0.89, 0.08447715, 0.8855228, 0.08, 0.88, 0.08), ('L', 0.12, 0.08), ('C', 0.1144772, 0.08, 0.11, 0.08447715, 0.11, 0.09), ('L', 0.11, 0.86), ('C', 0.11, 0.8655228, 0.1144772, 0.87, 0.12, 0.87), ('Z',)], (187, 170, 133), stroke=(130, 112, 78), stroke_width=0.02)
        art.path([('M', 0.2, 0.78), ('L', 0.79, 0.78), ('C', 0.7955228, 0.78, 0.8, 0.7755228, 0.8, 0.77), ('L', 0.8, 0.17), ('C', 0.8, 0.1644772, 0.7955228, 0.16, 0.79, 0.16), ('L', 0.2, 0.16), ('C', 0.1944772, 0.16, 0.19, 0.1644772, 0.19, 0.17), ('L', 0.19, 0.77), ('C', 0.19, 0.7755228, 0.1944772, 0.78, 0.2, 0.78), ('Z',)], (212, 195, 157), fill=False, stroke_width=0.02)
        art.ellipse(0.72, 0.47, 0.02, 0.02, (117, 97, 69))
        art.rectangle(0.12, 0, 0.09, 0.08, (170, 152, 116))
        art.rectangle(0.79, 0, 0.09, 0.08, (170, 152, 116))


class ArtEnvironmentHouseHouseB1Part33(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 33', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.140845070422535}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part34(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 34', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.8269230769230769}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part35(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 35', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.4871794871794872}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part36(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 36', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.126984126984127}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part37(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 37', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.13953488372093}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part38(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 38', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 6.5}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseHouseB1Part39(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\houseB1 / 39', 'source': 'Environment/house/houseB1.png.svg', 'frames': 1, 'animated': False, 'aspect': 6.75}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.98), ('L', 0.99, 0.98), ('C', 0.9955228, 0.98, 1, 0.9755228, 1, 0.97), ('L', 1, 0.03), ('C', 1, 0.02447715, 0.9955228, 0.02, 0.99, 0.02), ('L', 0.01, 0.02), ('C', 0.004477153, 0.02, 0, 0.02447715, 0, 0.03), ('L', 0, 0.97), ('C', 0, 0.9755228, 0.004477153, 0.98, 0.01, 0.98), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.02)
        art.path([('M', 0.01, 0.92), ('L', 0.99, 0.93)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.88), ('L', 0.99, 0.89)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.71), ('L', 0.99, 0.72)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.67), ('L', 0.99, 0.68)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.5), ('L', 0.99, 0.51)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.46), ('L', 0.99, 0.47)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.29), ('L', 0.99, 0.3)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.25), ('L', 0.99, 0.26)], (91, 61, 35), fill=False, stroke_width=0.01)
        art.path([('M', 0.01, 0.08), ('L', 0.99, 0.09)], (182, 139, 73), fill=False, stroke_width=0.02)
        art.path([('M', 0.01, 0.04), ('L', 0.99, 0.05)], (91, 61, 35), fill=False, stroke_width=0.01)


class ArtEnvironmentHouseMoreHousePart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 1', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.037190082644628}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03, 0.9810744), ('L', 0.97, 0.9810744), ('C', 0.9755228, 0.9810744, 0.98, 0.9773003, 0.98, 0.9726446), ('L', 0.98, 0.1802479), ('C', 0.98, 0.1755923, 0.9755228, 0.1718182, 0.97, 0.1718182), ('L', 0.03, 0.1718182), ('C', 0.02447715, 0.1718182, 0.02, 0.1755923, 0.02, 0.1802479), ('L', 0.02, 0.9726446), ('C', 0.02, 0.9773003, 0.02447715, 0.9810744, 0.03, 0.9810744), ('Z',)], (141, 98, 46), stroke=(107, 92, 67), stroke_width=0.01836274)
        art.rectangle(0.12, 0.2561157, 0.76, 0.6490909, (35, 60, 51))
        art.path([('M', 0.15, 0.8799174), ('L', 0.83, 0.8799174), ('L', 0.16, 0.3319835), ('Z',)], (117, 134, 97), 0.5)
        art.rectangle(0.1, 0.2392562, 0.04, 0.6912397, (203, 178, 122))
        art.rectangle(0.48, 0.2392562, 0.04, 0.6912397, (203, 178, 122))
        art.rectangle(0.86, 0.2392562, 0.04, 0.6912397, (203, 178, 122))
        art.rectangle(0.1, 0.5680165, 0.8, 0.03371901, (203, 178, 122))
        art.path([('M', 0.01, 0.9979339), ('L', 0.99, 0.9979339), ('C', 0.9955228, 0.9979339, 1, 0.9941598, 1, 0.9895041), ('L', 1, 0.9557851), ('C', 1, 0.9511295, 0.9955228, 0.9473554, 0.99, 0.9473554), ('L', 0.01, 0.9473554), ('C', 0.004477153, 0.9473554, 0, 0.9511295, 0, 0.9557851), ('L', 0, 0.9895041), ('C', 0, 0.9941598, 0.004477153, 0.9979339, 0.01, 0.9979339), ('Z',)], (203, 178, 122))
        art.path([('M', 0.01, 0.2223967), ('L', 0.99, 0.2223967), ('C', 0.9955228, 0.2223967, 1, 0.2186226, 1, 0.2139669), ('L', 1, 0.1633884), ('C', 1, 0.1587328, 0.9955228, 0.1549587, 0.99, 0.1549587), ('L', 0.01, 0.1549587), ('C', 0.004477153, 0.1549587, 0, 0.1587328, 0, 0.1633884), ('L', 0, 0.2139669), ('C', 0, 0.2186226, 0.004477153, 0.2223967, 0.01, 0.2223967), ('Z',)], (141, 98, 46))


class ArtEnvironmentHouseMoreHousePart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 2', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.8208955223880596}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.path([('M', 0.2432238, 0.2782647), ('L', 0.2732904, 0.1176886), ('L', 0.3183904, 0.1176886), ('L', 0.3409404, 0.2485284), ('M', 0.7543571, 0.2485284), ('L', 0.7844238, 0.1176886), ('L', 0.8295238, 0.1176886), ('L', 0.8520738, 0.2782647)], (97, 66, 33), stroke=(89, 71, 45), stroke_width=0.006686075)
        art.path([('M', 0.2432238, 0.3615264), ('L', 0.2357071, 0.5756279), ('Q', 0.2357071, 0.6529423, 0.3484571, 0.6588896), ('Q', 0.5363738, 0.6826786, 0.7618738, 0.6588896), ('Q', 0.8746238, 0.6588896, 0.8671071, 0.5518388), ('L', 0.8595904, 0.3436846), ('Z',)], (177, 133, 66), stroke=(97, 66, 33), stroke_width=0.01337215)
        art.path([('M', 0.2883238, 0.5875224), ('Q', 0.3710071, 0.6351005, 0.5363738, 0.6172587), ('L', 0.5363738, 0.3674736), ('L', 0.2883238, 0.3615264), ('Z',), ('M', 0.5589238, 0.6172587), ('Q', 0.7318071, 0.6351005, 0.8220071, 0.5875224), ('L', 0.8220071, 0.3674736), ('L', 0.5589238, 0.3674736), ('Z',)], (216, 174, 96))
        art.path([('M', 0.3334238, 0.3615264), ('L', 0.7769071, 0.3615264), ('C', 0.8059665, 0.3615264, 0.8295238, 0.3428876, 0.8295238, 0.3198955), ('L', 0.8295238, 0.2306866), ('C', 0.8295238, 0.2076945, 0.8059665, 0.1890557, 0.7769071, 0.1890557), ('L', 0.3334238, 0.1890557), ('C', 0.3043644, 0.1890557, 0.2808071, 0.2076945, 0.2808071, 0.2306866), ('L', 0.2808071, 0.3198955), ('C', 0.2808071, 0.3428876, 0.3043644, 0.3615264, 0.3334238, 0.3615264), ('Z',)], (177, 133, 66), stroke=(97, 66, 33), stroke_width=0.01136633)
        art.path([('M', 0.3108738, 0.3555791), ('Q', 0.4311404, 0.3793682, 0.5363738, 0.3555791), ('L', 0.5363738, 0.2723174), ('Q', 0.4010738, 0.2485284, 0.3108738, 0.2723174), ('Z',), ('M', 0.5589238, 0.3555791), ('Q', 0.6791904, 0.3793682, 0.7994571, 0.3555791), ('L', 0.7994571, 0.2723174), ('Q', 0.6641571, 0.2485284, 0.5589238, 0.2723174), ('Z',)], (216, 174, 96), stroke=(97, 66, 33), stroke_width=0.006686075)
        art.path([('M', 0.2131571, 0.4566826), ('Q', 0.1755738, 0.4864189, 0.1906071, 0.3793682), ('L', 0.2357071, 0.2128448), ('Q', 0.2883238, 0.1712139, 0.3409404, 0.2128448), ('L', 0.3334238, 0.4031572), ('Q', 0.2883238, 0.4626299, 0.2131571, 0.4566826), ('Z',), ('M', 0.8896571, 0.4566826), ('Q', 0.9272404, 0.4864189, 0.9122071, 0.3793682), ('L', 0.8671071, 0.2128448), ('Q', 0.8144904, 0.1712139, 0.7618738, 0.2128448), ('L', 0.7693904, 0.4031572), ('Q', 0.8144904, 0.4626299, 0.8896571, 0.4566826), ('Z',)], (177, 133, 66), stroke=(97, 66, 33), stroke_width=0.01337215)
        art.path([('M', 0.2732904, 0.4150517), ('L', 0.2958404, 0.2485284), ('M', 0.8295238, 0.4150517), ('L', 0.8069738, 0.2485284), ('M', 0.3634904, 0.2128448), ('L', 0.7468404, 0.2128448)], (216, 174, 96), fill=False, stroke_width=0.01337215)
        art.ellipse(0.3634904, 0.5577861, 0.008268333, 0.00654199, (97, 66, 33))
        art.ellipse(0.4762404, 0.5577861, 0.008268333, 0.00654199, (97, 66, 33))
        art.ellipse(0.6115404, 0.5577861, 0.008268333, 0.00654199, (97, 66, 33))
        art.ellipse(0.7318071, 0.5577861, 0.008268333, 0.00654199, (97, 66, 33))
        art.ellipse(0.3634904, 0.4804716, 0.008268333, 0.00654199, (97, 66, 33))
        art.ellipse(0.4762404, 0.4804716, 0.008268333, 0.00654199, (97, 66, 33))
        art.ellipse(0.6115404, 0.4804716, 0.008268333, 0.00654199, (97, 66, 33))
        art.ellipse(0.7318071, 0.4804716, 0.008268333, 0.00654199, (97, 66, 33))
        art.path([('M', 0.6791904, 0.5221025), ('L', 0.7919404, 0.4983134), ('L', 0.7618738, 0.3615264), ('L', 0.6416071, 0.3793682), ('Z',)], (186, 134, 59), stroke=(97, 66, 33), stroke_width=0.006686075)
        art.path([('M', 0.07474044, 0.1117413), ('L', 0.9730738, 0.1117413), ('C', 0.9781364, 0.1117413, 0.9822404, 0.1086452, 0.9822404, 0.1048259), ('L', 0.9822404, 0.02875622), ('C', 0.9822404, 0.02493694, 0.9781364, 0.0218408, 0.9730738, 0.0218408), ('L', 0.07474044, 0.0218408), ('C', 0.06967783, 0.0218408, 0.06557377, 0.02493694, 0.06557377, 0.02875622), ('L', 0.06557377, 0.1048259), ('C', 0.06557377, 0.1086452, 0.06967783, 0.1117413, 0.07474044, 0.1117413), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(108, 72, 41), stroke_width=0.00796187)


class ArtEnvironmentHouseMoreHousePart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 3', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.5587734241908007}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03963415, 0.8197615), ('L', 0.9512195, 0.8197615), ('C', 0.9566918, 0.8197615, 0.961128, 0.8160242, 0.961128, 0.811414), ('L', 0.961128, 0.0350937), ('C', 0.961128, 0.03048348, 0.9566918, 0.02674617, 0.9512195, 0.02674617), ('L', 0.03963415, 0.02674617), ('C', 0.03416181, 0.02674617, 0.02972561, 0.03048348, 0.02972561, 0.0350937), ('L', 0.02972561, 0.811414), ('C', 0.02972561, 0.8160242, 0.03416181, 0.8197615, 0.03963415, 0.8197615), ('Z',)], (124, 75, 41), stroke=(57, 45, 32), stroke_width=0.01818921)
        art.rectangle(0.09908537, 0.1102215, 0.7926829, 0.6511073, (57, 45, 32))
        art.path([('M', 0.1436738, 0.6528109), ('L', 0.1932165, 0.6528109), ('C', 0.1959526, 0.6528109, 0.1981707, 0.6509422, 0.1981707, 0.6486371), ('L', 0.1981707, 0.5067291), ('C', 0.1981707, 0.504424, 0.1959526, 0.5025554, 0.1932165, 0.5025554), ('L', 0.1436738, 0.5025554), ('C', 0.1409376, 0.5025554, 0.1387195, 0.504424, 0.1387195, 0.5067291), ('L', 0.1387195, 0.6486371), ('C', 0.1387195, 0.6509422, 0.1409376, 0.6528109, 0.1436738, 0.6528109), ('Z',)], (155, 98, 58))
        art.path([('M', 0.148628, 0.686201), ('L', 0.148628, 0.5693356)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.2229421, 0.6945486), ('L', 0.2724848, 0.6945486), ('C', 0.2752209, 0.6945486, 0.277439, 0.6926799, 0.277439, 0.6903748), ('L', 0.277439, 0.5067291), ('C', 0.277439, 0.504424, 0.2752209, 0.5025554, 0.2724848, 0.5025554), ('L', 0.2229421, 0.5025554), ('C', 0.2202059, 0.5025554, 0.2179878, 0.504424, 0.2179878, 0.5067291), ('L', 0.2179878, 0.6903748), ('C', 0.2179878, 0.6926799, 0.2202059, 0.6945486, 0.2229421, 0.6945486), ('Z',)], (181, 161, 105))
        art.path([('M', 0.2278963, 0.686201), ('L', 0.2278963, 0.5693356)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.3121189, 0.6528109), ('L', 0.3616616, 0.6528109), ('C', 0.3643978, 0.6528109, 0.3666159, 0.6509422, 0.3666159, 0.6486371), ('L', 0.3666159, 0.5067291), ('C', 0.3666159, 0.504424, 0.3643978, 0.5025554, 0.3616616, 0.5025554), ('L', 0.3121189, 0.5025554), ('C', 0.3093827, 0.5025554, 0.3071646, 0.504424, 0.3071646, 0.5067291), ('L', 0.3071646, 0.6486371), ('C', 0.3071646, 0.6509422, 0.3093827, 0.6528109, 0.3121189, 0.6528109), ('Z',)], (100, 95, 58))
        art.path([('M', 0.3170732, 0.686201), ('L', 0.3170732, 0.5693356)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.3913872, 0.6945486), ('L', 0.4409299, 0.6945486), ('C', 0.443666, 0.6945486, 0.4458841, 0.6926799, 0.4458841, 0.6903748), ('L', 0.4458841, 0.5067291), ('C', 0.4458841, 0.504424, 0.443666, 0.5025554, 0.4409299, 0.5025554), ('L', 0.3913872, 0.5025554), ('C', 0.388651, 0.5025554, 0.3864329, 0.504424, 0.3864329, 0.5067291), ('L', 0.3864329, 0.6903748), ('C', 0.3864329, 0.6926799, 0.388651, 0.6945486, 0.3913872, 0.6945486), ('Z',)], (192, 171, 122))
        art.path([('M', 0.3963415, 0.686201), ('L', 0.3963415, 0.5693356)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.5201982, 0.6528109), ('L', 0.5697409, 0.6528109), ('C', 0.572477, 0.6528109, 0.5746951, 0.6509422, 0.5746951, 0.6486371), ('L', 0.5746951, 0.5067291), ('C', 0.5746951, 0.504424, 0.572477, 0.5025554, 0.5697409, 0.5025554), ('L', 0.5201982, 0.5025554), ('C', 0.517462, 0.5025554, 0.5152439, 0.504424, 0.5152439, 0.5067291), ('L', 0.5152439, 0.6486371), ('C', 0.5152439, 0.6509422, 0.517462, 0.6528109, 0.5201982, 0.6528109), ('Z',)], (155, 98, 58))
        art.path([('M', 0.5251524, 0.686201), ('L', 0.5251524, 0.5693356)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.6192835, 0.6945486), ('L', 0.6688262, 0.6945486), ('C', 0.6715624, 0.6945486, 0.6737805, 0.6926799, 0.6737805, 0.6903748), ('L', 0.6737805, 0.5067291), ('C', 0.6737805, 0.504424, 0.6715624, 0.5025554, 0.6688262, 0.5025554), ('L', 0.6192835, 0.5025554), ('C', 0.6165474, 0.5025554, 0.6143293, 0.504424, 0.6143293, 0.5067291), ('L', 0.6143293, 0.6903748), ('C', 0.6143293, 0.6926799, 0.6165474, 0.6945486, 0.6192835, 0.6945486), ('Z',)], (181, 161, 105))
        art.path([('M', 0.6242378, 0.686201), ('L', 0.6242378, 0.5693356)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.7282774, 0.6528109), ('L', 0.7778201, 0.6528109), ('C', 0.7805563, 0.6528109, 0.7827744, 0.6509422, 0.7827744, 0.6486371), ('L', 0.7827744, 0.5067291), ('C', 0.7827744, 0.504424, 0.7805563, 0.5025554, 0.7778201, 0.5025554), ('L', 0.7282774, 0.5025554), ('C', 0.7255413, 0.5025554, 0.7233232, 0.504424, 0.7233232, 0.5067291), ('L', 0.7233232, 0.6486371), ('C', 0.7233232, 0.6509422, 0.7255413, 0.6528109, 0.7282774, 0.6528109), ('Z',)], (100, 95, 58))
        art.path([('M', 0.7332317, 0.686201), ('L', 0.7332317, 0.5693356)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.1436738, 0.3940375), ('L', 0.1932165, 0.3940375), ('C', 0.1959526, 0.3940375, 0.1981707, 0.3921688, 0.1981707, 0.3898637), ('L', 0.1981707, 0.2479557), ('C', 0.1981707, 0.2456506, 0.1959526, 0.2437819, 0.1932165, 0.2437819), ('L', 0.1436738, 0.2437819), ('C', 0.1409376, 0.2437819, 0.1387195, 0.2456506, 0.1387195, 0.2479557), ('L', 0.1387195, 0.3898637), ('C', 0.1387195, 0.3921688, 0.1409376, 0.3940375, 0.1436738, 0.3940375), ('Z',)], (155, 98, 58))
        art.path([('M', 0.148628, 0.4274276), ('L', 0.148628, 0.3105622)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.2229421, 0.4357751), ('L', 0.2724848, 0.4357751), ('C', 0.2752209, 0.4357751, 0.277439, 0.4339065, 0.277439, 0.4316014), ('L', 0.277439, 0.2479557), ('C', 0.277439, 0.2456506, 0.2752209, 0.2437819, 0.2724848, 0.2437819), ('L', 0.2229421, 0.2437819), ('C', 0.2202059, 0.2437819, 0.2179878, 0.2456506, 0.2179878, 0.2479557), ('L', 0.2179878, 0.4316014), ('C', 0.2179878, 0.4339065, 0.2202059, 0.4357751, 0.2229421, 0.4357751), ('Z',)], (181, 161, 105))
        art.path([('M', 0.2278963, 0.4274276), ('L', 0.2278963, 0.3105622)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.3121189, 0.3940375), ('L', 0.3616616, 0.3940375), ('C', 0.3643978, 0.3940375, 0.3666159, 0.3921688, 0.3666159, 0.3898637), ('L', 0.3666159, 0.2479557), ('C', 0.3666159, 0.2456506, 0.3643978, 0.2437819, 0.3616616, 0.2437819), ('L', 0.3121189, 0.2437819), ('C', 0.3093827, 0.2437819, 0.3071646, 0.2456506, 0.3071646, 0.2479557), ('L', 0.3071646, 0.3898637), ('C', 0.3071646, 0.3921688, 0.3093827, 0.3940375, 0.3121189, 0.3940375), ('Z',)], (100, 95, 58))
        art.path([('M', 0.3170732, 0.4274276), ('L', 0.3170732, 0.3105622)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.3913872, 0.4357751), ('L', 0.4409299, 0.4357751), ('C', 0.443666, 0.4357751, 0.4458841, 0.4339065, 0.4458841, 0.4316014), ('L', 0.4458841, 0.2479557), ('C', 0.4458841, 0.2456506, 0.443666, 0.2437819, 0.4409299, 0.2437819), ('L', 0.3913872, 0.2437819), ('C', 0.388651, 0.2437819, 0.3864329, 0.2456506, 0.3864329, 0.2479557), ('L', 0.3864329, 0.4316014), ('C', 0.3864329, 0.4339065, 0.388651, 0.4357751, 0.3913872, 0.4357751), ('Z',)], (192, 171, 122))
        art.path([('M', 0.3963415, 0.4274276), ('L', 0.3963415, 0.3105622)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.5201982, 0.3940375), ('L', 0.5697409, 0.3940375), ('C', 0.572477, 0.3940375, 0.5746951, 0.3921688, 0.5746951, 0.3898637), ('L', 0.5746951, 0.2479557), ('C', 0.5746951, 0.2456506, 0.572477, 0.2437819, 0.5697409, 0.2437819), ('L', 0.5201982, 0.2437819), ('C', 0.517462, 0.2437819, 0.5152439, 0.2456506, 0.5152439, 0.2479557), ('L', 0.5152439, 0.3898637), ('C', 0.5152439, 0.3921688, 0.517462, 0.3940375, 0.5201982, 0.3940375), ('Z',)], (155, 98, 58))
        art.path([('M', 0.5251524, 0.4274276), ('L', 0.5251524, 0.3105622)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.6192835, 0.4357751), ('L', 0.6688262, 0.4357751), ('C', 0.6715624, 0.4357751, 0.6737805, 0.4339065, 0.6737805, 0.4316014), ('L', 0.6737805, 0.2479557), ('C', 0.6737805, 0.2456506, 0.6715624, 0.2437819, 0.6688262, 0.2437819), ('L', 0.6192835, 0.2437819), ('C', 0.6165474, 0.2437819, 0.6143293, 0.2456506, 0.6143293, 0.2479557), ('L', 0.6143293, 0.4316014), ('C', 0.6143293, 0.4339065, 0.6165474, 0.4357751, 0.6192835, 0.4357751), ('Z',)], (181, 161, 105))
        art.path([('M', 0.6242378, 0.4274276), ('L', 0.6242378, 0.3105622)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.7282774, 0.3940375), ('L', 0.7778201, 0.3940375), ('C', 0.7805563, 0.3940375, 0.7827744, 0.3921688, 0.7827744, 0.3898637), ('L', 0.7827744, 0.2479557), ('C', 0.7827744, 0.2456506, 0.7805563, 0.2437819, 0.7778201, 0.2437819), ('L', 0.7282774, 0.2437819), ('C', 0.7255413, 0.2437819, 0.7233232, 0.2456506, 0.7233232, 0.2479557), ('L', 0.7233232, 0.3898637), ('C', 0.7233232, 0.3921688, 0.7255413, 0.3940375, 0.7282774, 0.3940375), ('Z',)], (100, 95, 58))
        art.path([('M', 0.7332317, 0.4274276), ('L', 0.7332317, 0.3105622)], (180, 137, 72), fill=False, stroke_width=0.006366222)
        art.path([('M', 0.7728659, 0.544293), ('Q', 0.6737805, 0.5860307, 0.7332317, 0.6361158), ('L', 0.7233232, 0.6778535), ('L', 0.8125, 0.6778535), ('L', 0.8025915, 0.6361158), ('Q', 0.8719512, 0.5776831, 0.7728659, 0.544293), ('Z',)], (180, 137, 72))
        art.path([('M', 0.009908537, 0.8197615), ('L', 0.9809451, 0.8197615), ('C', 0.9864175, 0.8197615, 0.9908537, 0.8160242, 0.9908537, 0.811414), ('L', 0.9908537, 0.7863714), ('C', 0.9908537, 0.7817612, 0.9864175, 0.7780239, 0.9809451, 0.7780239), ('L', 0.009908537, 0.7780239), ('C', 0.004436203, 0.7780239, 0, 0.7817612, 0, 0.7863714), ('L', 0, 0.811414), ('C', 0, 0.8160242, 0.004436203, 0.8197615, 0.009908537, 0.8197615), ('Z',)], (180, 137, 72), stroke=(124, 75, 41), stroke_width=0.005456762)
        art.path([('M', 0.009908537, 0.5025554), ('L', 0.9809451, 0.5025554), ('C', 0.9864175, 0.5025554, 0.9908537, 0.498818, 0.9908537, 0.4942078), ('L', 0.9908537, 0.4691652), ('C', 0.9908537, 0.464555, 0.9864175, 0.4608177, 0.9809451, 0.4608177), ('L', 0.009908537, 0.4608177), ('C', 0.004436203, 0.4608177, 0, 0.464555, 0, 0.4691652), ('L', 0, 0.4942078), ('C', 0, 0.498818, 0.004436203, 0.5025554, 0.009908537, 0.5025554), ('Z',)], (180, 137, 72), stroke=(124, 75, 41), stroke_width=0.005456762)
        art.path([('M', 0.009908537, 0.2270869), ('L', 0.9809451, 0.2270869), ('C', 0.9864175, 0.2270869, 0.9908537, 0.2233496, 0.9908537, 0.2187394), ('L', 0.9908537, 0.1936968), ('C', 0.9908537, 0.1890865, 0.9864175, 0.1853492, 0.9809451, 0.1853492), ('L', 0.009908537, 0.1853492), ('C', 0.004436203, 0.1853492, 0, 0.1890865, 0, 0.1936968), ('L', 0, 0.2187394), ('C', 0, 0.2233496, 0.004436203, 0.2270869, 0.009908537, 0.2270869), ('Z',)], (180, 137, 72), stroke=(124, 75, 41), stroke_width=0.005456762)
        art.path([('M', 0.009908537, 0.1018739), ('L', 0.9809451, 0.1018739), ('C', 0.9864175, 0.1018739, 0.9908537, 0.09813662, 0.9908537, 0.09352641), ('L', 0.9908537, 0.06848382), ('C', 0.9908537, 0.0638736, 0.9864175, 0.06013629, 0.9809451, 0.06013629), ('L', 0.009908537, 0.06013629), ('C', 0.004436203, 0.06013629, 0, 0.0638736, 0, 0.06848382), ('L', 0, 0.09352641), ('C', 0, 0.09813662, 0.004436203, 0.1018739, 0.009908537, 0.1018739), ('Z',)], (180, 137, 72), stroke=(124, 75, 41), stroke_width=0.005456762)
        art.path([('M', 0.09908537, 0.1686542), ('L', 0.4557927, 0.1686542), ('C', 0.461265, 0.1686542, 0.4657012, 0.1649169, 0.4657012, 0.1603066), ('L', 0.4657012, 0.06848382), ('C', 0.4657012, 0.0638736, 0.461265, 0.06013629, 0.4557927, 0.06013629), ('L', 0.09908537, 0.06013629), ('C', 0.09361303, 0.06013629, 0.08917683, 0.0638736, 0.08917683, 0.06848382), ('L', 0.08917683, 0.1603066), ('C', 0.08917683, 0.1649169, 0.09361303, 0.1686542, 0.09908537, 0.1686542), ('Z',)], (124, 75, 41), stroke=(180, 137, 72), stroke_width=0.007275682)
        art.path([('M', 0.5152439, 0.1686542), ('L', 0.8818598, 0.1686542), ('C', 0.8873321, 0.1686542, 0.8917683, 0.1649169, 0.8917683, 0.1603066), ('L', 0.8917683, 0.06848382), ('C', 0.8917683, 0.0638736, 0.8873321, 0.06013629, 0.8818598, 0.06013629), ('L', 0.5152439, 0.06013629), ('C', 0.5097716, 0.06013629, 0.5053354, 0.0638736, 0.5053354, 0.06848382), ('L', 0.5053354, 0.1603066), ('C', 0.5053354, 0.1649169, 0.5097716, 0.1686542, 0.5152439, 0.1686542), ('Z',)], (124, 75, 41), stroke=(180, 137, 72), stroke_width=0.007275682)
        art.ellipse(0.4161585, 0.1102215, 0.0128811, 0.01085179, (180, 137, 72))
        art.ellipse(0.554878, 0.1102215, 0.0128811, 0.01085179, (180, 137, 72))
        art.rectangle(0.07926829, 0.00170358, 0.05945122, 0.04173765, (57, 45, 32))
        art.rectangle(0.8521342, 0.00170358, 0.05945122, 0.04173765, (57, 45, 32))


class ArtEnvironmentHouseMoreHousePart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 4', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.6880733944954128}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.path([('M', 0.04616667, 0.9673853), ('L', 0.9705, 0.9673853), ('C', 0.9759308, 0.9673853, 0.9803333, 0.9630519, 0.9803333, 0.9577064), ('L', 0.9803333, 0.02853211), ('C', 0.9803333, 0.0231866, 0.9759308, 0.01885321, 0.9705, 0.01885321), ('L', 0.04616667, 0.01885321), ('C', 0.04073587, 0.01885321, 0.03633333, 0.0231866, 0.03633333, 0.02853211), ('L', 0.03633333, 0.9577064), ('C', 0.03633333, 0.9630519, 0.04073587, 0.9673853, 0.04616667, 0.9673853), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(92, 58, 32), stroke_width=0.01951162)
        art.path([('M', 0.0265, 0.9770642), ('L', 0.9901667, 0.9770642), ('C', 0.9955975, 0.9770642, 1, 0.9727308, 1, 0.9673853), ('L', 1, 0.9189908), ('C', 1, 0.9136453, 0.9955975, 0.9093119, 0.9901667, 0.9093119), ('L', 0.0265, 0.9093119), ('C', 0.0210692, 0.9093119, 0.01666667, 0.9136453, 0.01666667, 0.9189908), ('L', 0.01666667, 0.9673853), ('C', 0.01666667, 0.9727308, 0.0210692, 0.9770642, 0.0265, 0.9770642), ('Z',)], (190, 145, 77))
        art.rectangle(0.01666667, 0.00917431, 0.9833333, 0.0677523, (140, 91, 46))
        art.path([('M', 0.2133333, 0.899633), ('L', 0.2133333, 0.0866055), ('M', 0.41, 0.899633), ('L', 0.41, 0.0866055), ('M', 0.6066667, 0.899633), ('L', 0.6066667, 0.0866055), ('M', 0.8033333, 0.899633), ('L', 0.8033333, 0.0866055)], (99, 62, 36), fill=False, stroke_width=0.01365813)
        art.path([('M', 0.06583333, 0.8899541), ('L', 0.1346667, 0.8899541), ('L', 0.941, 0.3188991), ('L', 0.941, 0.1543578), ('L', 0.06583333, 0.7350917), ('Z',)], (229, 189, 108), 0.24)


class ArtEnvironmentHouseMoreHousePart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 5', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 4.063291139240507}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.ellipse(0.4968847, 0.4493671, 0.486947, 0.395443, (157, 111, 43))
        art.ellipse(0.4968847, 0.4673418, 0.457134, 0.3505063, (211, 164, 75))
        art.ellipse(0.4968847, 0.4673418, 0.3875701, 0.2875949, (193, 145, 59))


class ArtEnvironmentHouseMoreHousePart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 6', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.6151202749140894}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.path([('M', 0.367, 0.571), ('Q', 0.5, 0.6165, 0.633, 0.571), ('L', 0.605, 0.4085), ('Q', 0.5, 0.324, 0.395, 0.4085), ('Z',)], (186, 169, 126), stroke=(117, 100, 72), stroke_width=0.01011805)
        art.ellipse(0.5, 0.571, 0.14, 0.0325, (225, 211, 169))
        art.path([('M', 0.5, 0.5775), ('Q', 0.255, 0.8505, 0.255, 0.818), ('Q', 0.192, 0.7075, 0.5, 0.5775), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.004721758)
        art.path([('M', 0.5, 0.5775), ('Q', 0.346, 0.987, 0.346, 0.9545), ('Q', 0.283, 0.844, 0.5, 0.5775), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.004721758)
        art.path([('M', 0.5, 0.5775), ('Q', 0.493, 1.0195, 0.493, 0.987), ('Q', 0.43, 0.8765, 0.5, 0.5775), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.004721758)
        art.path([('M', 0.5, 0.5775), ('Q', 0.661, 0.922, 0.661, 0.8895), ('Q', 0.598, 0.779, 0.5, 0.5775), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.004721758)
        art.path([('M', 0.5, 0.5775), ('Q', 0.759, 0.7985, 0.759, 0.766), ('Q', 0.696, 0.6555, 0.5, 0.5775), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.004721758)
        art.path([('M', 0.5, 0.5775), ('Q', 0.234, 0.701, 0.234, 0.6685), ('Q', 0.171, 0.558, 0.5, 0.5775), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.004721758)
        art.path([('M', 0.5, 0.5775), ('Q', 0.668, 0.714, 0.668, 0.6815), ('Q', 0.605, 0.571, 0.5, 0.5775), ('Z',)], (163, 177, 132), stroke=(113, 132, 97), stroke_width=0.004721758)
        art.path([('M', 0.03, 0.35), ('L', 0.97, 0.35), ('C', 0.9755228, 0.35, 0.98, 0.3455228, 0.98, 0.34), ('L', 0.98, 0.3), ('C', 0.98, 0.2944772, 0.9755228, 0.29, 0.97, 0.29), ('L', 0.03, 0.29), ('C', 0.02447715, 0.29, 0.02, 0.2944772, 0.02, 0.3), ('L', 0.02, 0.34), ('C', 0.02, 0.3455228, 0.02447715, 0.35, 0.03, 0.35), ('Z',)], (138, 89, 44), gradient=gradient_1)
        art.path([('M', 0.14, 0.29), ('L', 0.09, 0), ('M', 0.84, 0.29), ('L', 0.89, 0), ('M', 0.15, 0.12), ('L', 0.85, 0.12)], (121, 81, 45), fill=False, stroke_width=0.04)


class ArtEnvironmentHouseMoreHousePart07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 7', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.8698224852071004}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03416495, 0.8873373), ('L', 0.9575876, 0.8873373), ('C', 0.9627916, 0.8873373, 0.9670103, 0.8846351, 0.9670103, 0.8813018), ('L', 0.9670103, 0.3139645), ('C', 0.9670103, 0.3106312, 0.9627916, 0.307929, 0.9575876, 0.307929), ('L', 0.03416495, 0.307929), ('C', 0.02896095, 0.307929, 0.02474227, 0.3106312, 0.02474227, 0.3139645), ('L', 0.02474227, 0.8813018), ('C', 0.02474227, 0.8846351, 0.02896095, 0.8873373, 0.03416495, 0.8873373), ('Z',)], (141, 91, 45), stroke=(73, 45, 27), stroke_width=0.01508252)
        art.path([('M', 0.03416495, 0.8511243), ('L', 0.9575876, 0.8571598)], (182, 139, 73), fill=False, stroke_width=0.01508252)
        art.path([('M', 0.03416495, 0.8269822), ('L', 0.9575876, 0.8330178)], (91, 61, 35), fill=False, stroke_width=0.007541261)
        art.path([('M', 0.03416495, 0.7243787), ('L', 0.9575876, 0.7304142)], (182, 139, 73), fill=False, stroke_width=0.01508252)
        art.path([('M', 0.03416495, 0.7002367), ('L', 0.9575876, 0.7062722)], (91, 61, 35), fill=False, stroke_width=0.007541261)
        art.path([('M', 0.03416495, 0.5976331), ('L', 0.9575876, 0.6036686)], (182, 139, 73), fill=False, stroke_width=0.01508252)
        art.path([('M', 0.03416495, 0.5734911), ('L', 0.9575876, 0.5795266)], (91, 61, 35), fill=False, stroke_width=0.007541261)
        art.path([('M', 0.03416495, 0.4708876), ('L', 0.9575876, 0.4769231)], (182, 139, 73), fill=False, stroke_width=0.01508252)
        art.path([('M', 0.03416495, 0.4467456), ('L', 0.9575876, 0.4527811)], (91, 61, 35), fill=False, stroke_width=0.007541261)
        art.path([('M', 0.03416495, 0.344142), ('L', 0.9575876, 0.3501775)], (182, 139, 73), fill=False, stroke_width=0.01508252)
        art.path([('M', 0.03416495, 0.32), ('L', 0.9575876, 0.3260355)], (91, 61, 35), fill=False, stroke_width=0.007541261)


class ArtEnvironmentHouseMoreHousePart08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\house\\more house / 8', 'source': 'Environment/house/more house.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9698275862068966}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.08346667, 0.8600862), ('L', 0.7498667, 0.8600862), ('C', 0.7542481, 0.8600862, 0.7578, 0.8564968, 0.7578, 0.852069), ('L', 0.7578, 0.1706034), ('C', 0.7578, 0.1661756, 0.7542481, 0.1625862, 0.7498667, 0.1625862), ('L', 0.08346667, 0.1625862), ('C', 0.07908521, 0.1625862, 0.07553333, 0.1661756, 0.07553333, 0.1706034), ('L', 0.07553333, 0.852069), ('C', 0.07553333, 0.8564968, 0.07908521, 0.8600862, 0.08346667, 0.8600862), ('Z',)], (104, 69, 46), stroke=(53, 43, 33), stroke_width=0.01595035)
        art.path([('M', 0.02793333, 0.8440517), ('L', 0.8054, 0.8440517), ('C', 0.8097815, 0.8440517, 0.8133333, 0.8404623, 0.8133333, 0.8360345), ('L', 0.8133333, 0.787931), ('C', 0.8133333, 0.7835032, 0.8097815, 0.7799138, 0.8054, 0.7799138), ('L', 0.02793333, 0.7799138), ('C', 0.02355187, 0.7799138, 0.02, 0.7835032, 0.02, 0.787931), ('L', 0.02, 0.8360345), ('C', 0.02, 0.8404623, 0.02355187, 0.8440517, 0.02793333, 0.8440517), ('Z',)], (186, 133, 71))
        art.path([('M', 0.2104, 0.1706034), ('L', 0.2104, 0.4592241), ('Q', 0.2104, 0.6516379, 0.4166667, 0.6516379), ('Q', 0.6229333, 0.6516379, 0.6229333, 0.4592241), ('L', 0.6229333, 0.1706034), ('Z',)], (37, 30, 24), stroke=(157, 112, 62), stroke_width=0.03190071)
        art.path([('M', 0.2976667, 0.2187069), ('Q', 0.2183333, 0.355, 0.3690667, 0.4592241), ('Q', 0.3135333, 0.3149138, 0.4325333, 0.4271552), ('Q', 0.5674, 0.6115517, 0.5356667, 0.2507759), ('L', 0.4880667, 0.1946552), ('Z',)], (232, 144, 46))
        art.path([('M', 0.377, 0.1946552), ('Q', 0.3214667, 0.2828448, 0.4246, 0.355), ('Q', 0.4087333, 0.2828448, 0.4801333, 0.2908621), ('L', 0.4642667, 0.1946552), ('Z',)], (255, 218, 101))
        art.rectangle(0.02, 0.1465517, 0.7933333, 0.03206897, (167, 117, 65))
        art.path([('M', 0.08346667, 0.7077586), ('L', 0.7498667, 0.7077586), ('M', 0.0914, 0.5634483), ('L', 0.2183333, 0.5634483), ('M', 0.615, 0.5634483), ('L', 0.7498667, 0.5634483), ('M', 0.0914, 0.4111207), ('L', 0.2104, 0.4111207), ('M', 0.6308667, 0.4111207), ('L', 0.7498667, 0.4111207), ('M', 0.0914, 0.2668103), ('L', 0.2104, 0.2668103), ('M', 0.6229333, 0.2668103), ('L', 0.7498667, 0.2668103)], (167, 123, 76), fill=False, stroke_width=0.01196277)


class ArtEnvironmentLighting(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\lighting', 'source': 'Environment/lighting.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.5534667, 0.9822222), ('L', 0.4837778, 0.7380556), ('L', 0.5229778, 0.6794556), ('L', 0.4358667, 0.4450556), ('L', 0.4794222, 0.4157556), ('L', 0.3748889, 0.005555556), ('L', 0.5360444, 0.3962222), ('L', 0.4924889, 0.4645889), ('L', 0.5883111, 0.6989889), ('L', 0.5447556, 0.7478222), ('Z',)], (216, 244, 247), stroke=(74, 148, 210), stroke_width=0.006522213)
        art.path([('M', 0.5012, 0.5915556), ('L', 0.3923111, 0.6501556), ('L', 0.3661778, 0.8161889), ('M', 0.4750667, 0.4059889), ('L', 0.5839556, 0.2985556), ('L', 0.6144444, 0.1032222), ('M', 0.4228, 0.2106556), ('L', 0.3400444, 0.2497222), ('L', 0.3052, 0.3962222)], (137, 194, 232), fill=False, stroke_width=0.009783319)


class ArtEnvironmentLiquidsGooDrip(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo drip', 'source': 'Environment/Liquids/goo drip.png.svg', 'frames': 7, 'animated': True, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        index = int(self.animation_time * self.fps) + self.frame
        index = index % 7 if self.loop else min(6, max(0, index))
        if index == 0:
            art = canvas.local(x, y, width, height)
            art.ellipse(0.46875, 0.96875, 0.12, 0.01875, (109, 220, 48))
        elif index == 1:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.418125, 1), ('Q', 0.4946875, 0.9921875, 0.4771875, 0.9546875), ('L', 0.46625, 0.9125), ('Q', 0.5078125, 0.878125, 0.4815625, 0.853125), ('Q', 0.453125, 0.83125, 0.4225, 0.8515625), ('Q', 0.400625, 0.871875, 0.4378125, 0.9078125), ('L', 0.43125, 0.9578125), ('Z',)], (101, 213, 44), stroke=(77, 148, 30), stroke_width=0.001848775)
            art.ellipse(0.453125, 0.8671875, 0.0196875, 0.015625, (176, 236, 79))
        elif index == 2:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.449375, 1), ('Q', 0.5259375, 0.9796875, 0.5084375, 0.8821875), ('L', 0.4975, 0.7725), ('Q', 0.5390625, 0.683125, 0.5128125, 0.618125), ('Q', 0.484375, 0.56125, 0.45375, 0.6140625), ('Q', 0.431875, 0.666875, 0.4690625, 0.7603125), ('L', 0.4625, 0.8903125), ('Z',)], (101, 213, 44), stroke=(77, 148, 30), stroke_width=0.00298106)
            art.ellipse(0.484375, 0.6546875, 0.0196875, 0.040625, (176, 236, 79))
        elif index == 3:
            art = canvas.local(x, y, width, height)
            art.ellipse(0.453125, 0.78125, 0.075, 0.13125, (109, 220, 48))
        elif index == 4:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.44875, 0.75), ('Q', 0.4925, 0.7328125, 0.4825, 0.6503125), ('L', 0.47625, 0.5575), ('Q', 0.5, 0.481875, 0.485, 0.426875), ('Q', 0.46875, 0.37875, 0.45125, 0.4234375), ('Q', 0.43875, 0.468125, 0.46, 0.5471875), ('L', 0.45625, 0.6571875), ('Z',)], (101, 213, 44), stroke=(77, 148, 30), stroke_width=0.00207289)
            art.ellipse(0.46875, 0.4578125, 0.01125, 0.034375, (176, 236, 79))
        elif index == 5:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.490625, 0.46875), ('Q', 0.5453125, 0.45, 0.5328125, 0.36), ('L', 0.525, 0.25875), ('Q', 0.5546875, 0.17625, 0.5359375, 0.11625), ('Q', 0.515625, 0.06375, 0.49375, 0.1125), ('Q', 0.478125, 0.16125, 0.5046875, 0.2475), ('L', 0.5, 0.3675), ('Z',)], (101, 213, 44), stroke=(77, 148, 30), stroke_width=0.002420615)
            art.ellipse(0.515625, 0.15, 0.0140625, 0.0375, (176, 236, 79))
        elif index == 6:
            art = canvas.local(x, y, width, height)
            art.ellipse(0.5, 0.09375, 0.09, 0.05625, (109, 220, 48))


class ArtEnvironmentLiquidsGooStreamsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 1', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.375}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05761905, 0.9964286), ('Q', 0.4904762, 0.8975, 0.9233333, 0.9964286), ('L', 0.9329524, 0.9271786), ('Q', 0.7020952, 0.9073929, 0.6347619, 0.7688929), ('Q', 0.5578095, 0.4918929, 0.6732381, 0.2148929), ('Q', 0.7405714, 0.05660714, 0.9618095, 0.0665), ('L', 0.9618095, 0.007142857), ('L', 0.01914286, 0.007142857), ('L', 0.01914286, 0.0665), ('Q', 0.240381, 0.0665, 0.3077143, 0.2247857), ('Q', 0.4135238, 0.5215714, 0.3077143, 0.7787857), ('Q', 0.259619, 0.9073929, 0.05761905, 0.9271786), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009754992)
        art.path([('M', 0.4135238, 0.8480357), ('Q', 0.5097143, 0.5611429, 0.4231429, 0.27425), ('M', 0.5866667, 0.759), ('Q', 0.5097143, 0.4424286, 0.6347619, 0.13575)], (179, 237, 79), fill=False, stroke_width=0.01950998)


class ArtEnvironmentLiquidsGooStreamsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 2', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.40714285714285714}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05701754, 0.9928571), ('Q', 0.4912281, 0.8942857, 0.9254386, 0.9928571), ('L', 0.9350877, 0.9238571), ('Q', 0.7035088, 0.9041429, 0.6070175, 0.7661429), ('Q', 0.5587719, 0.4901429, 0.6745614, 0.2141429), ('Q', 0.7421053, 0.05642857, 0.9640351, 0.06628571), ('L', 0.9640351, 0.007142857), ('L', 0.01842105, 0.007142857), ('L', 0.01842105, 0.06628571), ('Q', 0.2403509, 0.06628571, 0.3078947, 0.224), ('Q', 0.4140351, 0.5197143, 0.3078947, 0.776), ('Q', 0.2596491, 0.9041429, 0.05701754, 0.9238571), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009752578)
        art.path([('M', 0.4140351, 0.845), ('Q', 0.5105263, 0.5591429, 0.4236842, 0.2732857), ('M', 0.5877193, 0.7562857), ('Q', 0.5105263, 0.4408571, 0.6359649, 0.1352857)], (179, 237, 79), fill=False, stroke_width=0.01950516)


class ArtEnvironmentLiquidsGooStreamsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 3', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.4357142857142857}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.09590164, 0.9928571), ('Q', 0.5163934, 0.8942857, 0.9368852, 0.9928571), ('L', 0.9462295, 0.9238571), ('Q', 0.7219672, 0.9041429, 0.6004918, 0.7661429), ('Q', 0.5818033, 0.4901429, 0.6939344, 0.2141429), ('Q', 0.7593443, 0.05642857, 0.9742623, 0.06628571), ('L', 0.9742623, 0.007142857), ('L', 0.05852459, 0.007142857), ('L', 0.05852459, 0.06628571), ('Q', 0.2734426, 0.06628571, 0.3388525, 0.224), ('Q', 0.4416393, 0.5197143, 0.3388525, 0.776), ('Q', 0.2921311, 0.9041429, 0.09590164, 0.9238571), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009597277)
        art.path([('M', 0.4416393, 0.845), ('Q', 0.535082, 0.5591429, 0.4509836, 0.2732857), ('M', 0.6098361, 0.7562857), ('Q', 0.535082, 0.4408571, 0.6565574, 0.1352857)], (179, 237, 79), fill=False, stroke_width=0.01919455)


class ArtEnvironmentLiquidsGooStreamsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 4', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.45}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05674603, 0.9928571), ('Q', 0.4960317, 0.8942857, 0.9353175, 0.9928571), ('L', 0.9450794, 0.9238571), ('Q', 0.7107937, 0.9041429, 0.6424603, 0.7661429), ('Q', 0.5643651, 0.4901429, 0.6815079, 0.2141429), ('Q', 0.7498413, 0.05642857, 0.9743651, 0.06628571), ('L', 0.9743651, 0.007142857), ('L', 0.01769841, 0.007142857), ('L', 0.01769841, 0.06628571), ('Q', 0.2422222, 0.06628571, 0.3105556, 0.224), ('Q', 0.4179365, 0.5197143, 0.3105556, 0.776), ('Q', 0.261746, 0.9041429, 0.05674603, 0.9238571), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009809408)
        art.path([('M', 0.4179365, 0.845), ('Q', 0.5155556, 0.5591429, 0.4276984, 0.2732857), ('M', 0.5936508, 0.7562857), ('Q', 0.5155556, 0.4408571, 0.6424603, 0.1352857)], (179, 237, 79), fill=False, stroke_width=0.01961882)


class ArtEnvironmentLiquidsGooStreamsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 5', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.45714285714285713}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05664062, 0.9928571), ('Q', 0.4960938, 0.8942857, 0.9355469, 0.9928571), ('L', 0.9453125, 0.9238571), ('Q', 0.7109375, 0.9041429, 0.6132812, 0.7661429), ('Q', 0.5644531, 0.4901429, 0.6816406, 0.2141429), ('Q', 0.75, 0.05642857, 0.9746094, 0.06628571), ('L', 0.9746094, 0.007142857), ('L', 0.01757812, 0.007142857), ('L', 0.01757812, 0.06628571), ('Q', 0.2421875, 0.06628571, 0.3105469, 0.224), ('Q', 0.4179688, 0.5197143, 0.3105469, 0.776), ('Q', 0.2617188, 0.9041429, 0.05664062, 0.9238571), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009811277)
        art.path([('M', 0.4179688, 0.845), ('Q', 0.515625, 0.5591429, 0.4277344, 0.2732857), ('M', 0.59375, 0.7562857), ('Q', 0.515625, 0.4408571, 0.6425781, 0.1352857)], (179, 237, 79), fill=False, stroke_width=0.01962255)


class ArtEnvironmentLiquidsGooStreamsPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 6', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.46715328467153283}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.06367187, 0.9890511), ('Q', 0.4960938, 0.890146, 0.9285156, 0.9890511), ('L', 0.938125, 0.9198175), ('Q', 0.7075, 0.9000365, 0.5825781, 0.7615693), ('Q', 0.5633594, 0.484635, 0.6786719, 0.2077007), ('Q', 0.7459375, 0.04945255, 0.9669531, 0.05934307), ('L', 0.9669531, 0), ('L', 0.02523438, 0), ('L', 0.02523438, 0.05934307), ('Q', 0.24625, 0.05934307, 0.3135156, 0.2175912), ('Q', 0.4192187, 0.5143066, 0.3135156, 0.7714599), ('Q', 0.2654688, 0.9000365, 0.06367187, 0.9198175), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.00974893)
        art.path([('M', 0.4192187, 0.8406934), ('Q', 0.5153125, 0.5538686, 0.4288281, 0.2670438), ('M', 0.5921875, 0.7516788), ('Q', 0.5153125, 0.4351825, 0.6402344, 0.1285766)], (179, 237, 79), fill=False, stroke_width=0.01949786)


class ArtEnvironmentLiquidsGooStreamsPart07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 7', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.4601449275362319}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05708661, 0.9927536), ('Q', 0.5, 0.8945652, 0.9429134, 0.9927536), ('L', 0.9527559, 0.9240217), ('Q', 0.7165354, 0.9043841, 0.6476378, 0.7669203), ('Q', 0.5688976, 0.4919928, 0.6870079, 0.2170652), ('Q', 0.7559055, 0.05996377, 0.9822835, 0.06978261), ('L', 0.9822835, 0.01086957), ('L', 0.01771654, 0.01086957), ('L', 0.01771654, 0.06978261), ('Q', 0.2440945, 0.06978261, 0.3129921, 0.2268841), ('Q', 0.4212598, 0.5214493, 0.3129921, 0.7767391), ('Q', 0.2637795, 0.9043841, 0.05708661, 0.9240217), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009830673)
        art.path([('M', 0.4212598, 0.845471), ('Q', 0.519685, 0.5607246, 0.4311024, 0.2759783), ('M', 0.5984252, 0.7571014), ('Q', 0.519685, 0.4428986, 0.6476378, 0.1385145)], (179, 237, 79), fill=False, stroke_width=0.01966135)


class ArtEnvironmentLiquidsGooStreamsPart08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 8', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.4117647058823529}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05758929, 0.9926471), ('Q', 0.4955357, 0.89375, 0.9334821, 0.9926471), ('L', 0.9432143, 0.9234191), ('Q', 0.7096429, 0.9036397, 0.6123214, 0.7651838), ('Q', 0.5636607, 0.4882721, 0.6804464, 0.2113603), ('Q', 0.7485714, 0.053125, 0.9724107, 0.06301471), ('L', 0.9724107, 0.003676471), ('L', 0.01866071, 0.003676471), ('L', 0.01866071, 0.06301471), ('Q', 0.2425, 0.06301471, 0.310625, 0.22125), ('Q', 0.4176786, 0.5179412, 0.310625, 0.7750735), ('Q', 0.2619643, 0.9036397, 0.05758929, 0.9234191), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009810608)
        art.path([('M', 0.4176786, 0.8443015), ('Q', 0.515, 0.5575, 0.4274107, 0.2706985), ('M', 0.5928571, 0.7552941), ('Q', 0.515, 0.4388235, 0.6415179, 0.1322426)], (179, 237, 79), fill=False, stroke_width=0.01962122)


class ArtEnvironmentLiquidsGooStreamsPart09(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 9', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.4485294117647059}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05696721, 0.9926471), ('Q', 0.4959016, 0.8941176, 0.9348361, 0.9926471), ('L', 0.9445902, 0.9236765), ('Q', 0.7104918, 0.9039706, 0.5836885, 0.7660294), ('Q', 0.5641803, 0.4901471, 0.6812295, 0.2142647), ('Q', 0.7495082, 0.05661765, 0.9738525, 0.06647059), ('L', 0.9738525, 0.007352941), ('L', 0.01795082, 0.007352941), ('L', 0.01795082, 0.06647059), ('Q', 0.2422951, 0.06647059, 0.3105738, 0.2241176), ('Q', 0.4178689, 0.5197059, 0.3105738, 0.7758824), ('Q', 0.2618033, 0.9039706, 0.05696721, 0.9236765), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009803395)
        art.path([('M', 0.4178689, 0.8448529), ('Q', 0.5154098, 0.5591176, 0.427623, 0.2733824), ('M', 0.5934426, 0.7561765), ('Q', 0.5154098, 0.4408824, 0.6422131, 0.1354412)], (179, 237, 79), fill=False, stroke_width=0.01960679)


class ArtEnvironmentLiquidsGooStreamsPart10(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 10', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.44485294117647056}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05702479, 0.9926471), ('Q', 0.4958678, 0.8941176, 0.9347107, 0.9926471), ('L', 0.9444628, 0.9236765), ('Q', 0.7104132, 0.9039706, 0.6421488, 0.7660294), ('Q', 0.5641322, 0.4901471, 0.681157, 0.2142647), ('Q', 0.7494215, 0.05661765, 0.973719, 0.06647059), ('L', 0.973719, 0.007352941), ('L', 0.01801653, 0.007352941), ('L', 0.01801653, 0.06647059), ('Q', 0.242314, 0.06647059, 0.3105785, 0.2241176), ('Q', 0.4178512, 0.5197059, 0.3105785, 0.7758824), ('Q', 0.2618182, 0.9039706, 0.05702479, 0.9236765), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009802374)
        art.path([('M', 0.4178512, 0.8448529), ('Q', 0.5153719, 0.5591176, 0.4276033, 0.2733824), ('M', 0.5933884, 0.7561765), ('Q', 0.5153719, 0.4408824, 0.6421488, 0.1354412)], (179, 237, 79), fill=False, stroke_width=0.01960475)


class ArtEnvironmentLiquidsGooStreamsPart11(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 11', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.48161764705882354}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.06412214, 0.9926471), ('Q', 0.5038168, 0.8941176, 0.9435115, 0.9926471), ('L', 0.9532824, 0.9236765), ('Q', 0.7187786, 0.9039706, 0.6210687, 0.7660294), ('Q', 0.5722137, 0.4901471, 0.6894656, 0.2142647), ('Q', 0.7578626, 0.05661765, 0.9825954, 0.06647059), ('L', 0.9825954, 0.007352941), ('L', 0.02503817, 0.007352941), ('L', 0.02503817, 0.06647059), ('Q', 0.249771, 0.06647059, 0.3181679, 0.2241176), ('Q', 0.4256489, 0.5197059, 0.3181679, 0.7758824), ('Q', 0.269313, 0.9039706, 0.06412214, 0.9236765), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009811881)
        art.path([('M', 0.4256489, 0.8448529), ('Q', 0.5233588, 0.5591176, 0.4354198, 0.2733824), ('M', 0.6015267, 0.7561765), ('Q', 0.5233588, 0.4408824, 0.6503817, 0.1354412)], (179, 237, 79), fill=False, stroke_width=0.01962376)


class ArtEnvironmentLiquidsGooStreamsPart12(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Liquids\\goo streams / 12', 'source': 'Environment/Liquids/goo streams.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.4944649446494465}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07761194, 0.9926199), ('Q', 0.5074627, 0.8940959, 0.9373134, 0.9926199), ('L', 0.9468657, 0.9236531), ('Q', 0.7176119, 0.9039483, 0.5934328, 0.7660148), ('Q', 0.5743284, 0.4901476, 0.6889552, 0.2142804), ('Q', 0.7558209, 0.05664207, 0.9755224, 0.06649446), ('L', 0.9755224, 0.007380074), ('L', 0.03940299, 0.007380074), ('L', 0.03940299, 0.06649446), ('Q', 0.2591045, 0.06649446, 0.3259701, 0.2241328), ('Q', 0.4310448, 0.5197048, 0.3259701, 0.7758672), ('Q', 0.278209, 0.9039483, 0.07761194, 0.9236531), ('Z',)], (99, 203, 40), stroke=(64, 140, 27), stroke_width=0.009701158)
        art.path([('M', 0.4310448, 0.8448339), ('Q', 0.5265672, 0.5591144, 0.440597, 0.2733948), ('M', 0.6029851, 0.7561624), ('Q', 0.5265672, 0.4408856, 0.6507463, 0.1354613)], (179, 237, 79), fill=False, stroke_width=0.01940232)


class ArtEnvironmentMetalsStaircaseBroken(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Metals\\staircase broken', 'source': 'Environment/Metals/staircase broken.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05142578, 0.3909434), ('L', 0.2055895, 0.3909434), ('L', 0.3854471, 0.5726285), ('L', 0.4625289, 0.5423477), ('L', 0.5224814, 0.6122266), ('L', 0.6509512, 0.5423477), ('L', 0.7194684, 0.5726285), ('L', 0.8393734, 0.4561637), ('L', 0.9078906, 0.4887738)], (79, 53, 41), fill=False, stroke_width=0.05359798)
        art.path([('M', 0.05142578, 0.3909434), ('L', 0.2055895, 0.3909434), ('L', 0.3854471, 0.5726285), ('L', 0.4625289, 0.5423477), ('L', 0.5224814, 0.6122266), ('L', 0.6509512, 0.5423477), ('L', 0.7194684, 0.5726285), ('L', 0.8393734, 0.4561637), ('L', 0.9078906, 0.4887738)], (173, 116, 61), fill=False, stroke_width=0.02233249)


class ArtEnvironmentNobackgroundnewbridge(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\nobackgroundnewbridge', 'source': 'Environment/nobackgroundnewbridge.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.7983870967741935}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0, 0, 1, 1, (8, 23, 43))
        art.rectangle(0, 0.92, 1, 0.06, (24, 52, 73))
        art.rectangle(0.07, 0.01, 0.1, 0.9, (18, 42, 64))
        art.rectangle(0.07, 0.01, 0.02, 0.9, (36, 71, 86))
        art.rectangle(0.04, 0.89, 0.17, 0.04, (45, 77, 91))
        art.rectangle(0.65, 0.01, 0.1, 0.9, (18, 42, 64))
        art.rectangle(0.65, 0.01, 0.02, 0.9, (36, 71, 86))
        art.rectangle(0.62, 0.89, 0.17, 0.04, (45, 77, 91))
        art.rectangle(0, 0.15, 1, 0.08, (66, 107, 114))
        art.rectangle(0, 0.24, 1, 0.03, (143, 175, 160))
        art.rectangle(0, 0.36, 1, 0.02, (160, 183, 160))
        art.rectangle(0.09, 0.26, 0.02, 0.1, (138, 165, 147))
        art.rectangle(0.29, 0.26, 0.02, 0.1, (138, 165, 147))
        art.rectangle(0.49, 0.26, 0.02, 0.1, (138, 165, 147))
        art.rectangle(0.69, 0.26, 0.02, 0.1, (138, 165, 147))
        art.rectangle(0.89, 0.26, 0.02, 0.1, (138, 165, 147))
        art.rectangle(0, 0, 1, 0.04, (23, 55, 75))


class ArtEnvironmentRamp(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\ramp', 'source': 'Environment/ramp.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.2420212765957446}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0, 0.9973404), ('Q', 0.2297537, 0.9079388, 0.4395289, 0.5900665), ('Q', 0.6792719, 0.2026596, 0.9989293, 0.133125), ('L', 0.9989293, 0.003989362), ('L', 0, 0.003989362), ('Z',)], (73, 50, 40), gradient=gradient_1, stroke=(66, 48, 36), stroke_width=0.009961363)
        art.path([('M', 0, 0.9973404), ('Q', 0.239743, 0.9079388, 0.4495182, 0.5900665), ('Q', 0.6792719, 0.1927261, 0.9989293, 0.133125), ('L', 0.9989293, 0.08345745), ('Q', 0.6592934, 0.133125, 0.3995717, 0.5503324), ('Q', 0.1897966, 0.8384043, 0, 0.9079388), ('Z',)], (82, 125, 50), gradient=gradient_2)


class ArtEnvironmentRocksFlatRock(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\rocks\\flat_rock', 'source': 'Environment/rocks/flat_rock.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.7777777777777778}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [161, 162, 139]), (0.45, [98, 105, 88]), (1.0, [48, 60, 53])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        art.path([('M', 0.03, 0.98), ('L', 0.75, 0.98), ('L', 0.77, 0.43), ('L', 0.97, 0.41), ('L', 0.99, 0.02), ('L', 0, 0.01), ('Z',)], (98, 105, 88), gradient=gradient_1, stroke=(59, 70, 58), stroke_width=0.02)
        art.path([('M', 0.14, 0.92), ('L', 0.45, 0.93), ('L', 0.4, 0.61), ('L', 0.54, 0.49), ('L', 0.39, 0.24), ('L', 0.2, 0.11), ('L', 0.16, 0.41), ('L', 0.05, 0.55), ('Z',)], (135, 144, 120))
        art.path([('M', 0.6, 0.88), ('L', 0.57, 0.62), ('L', 0.65, 0.47), ('M', 0.43, 0.42), ('L', 0.31, 0.23), ('M', 0.83, 0.32), ('L', 0.75, 0.12)], (79, 89, 72), fill=False, stroke_width=0.02)


class ArtEnvironmentRocksRock1(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\rocks\\rock_1', 'source': 'Environment/rocks/rock_1.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.9042553191489362}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [161, 162, 139]), (0.45, [98, 105, 88]), (1.0, [48, 60, 53])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        art.path([('M', 0, 0.02), ('Q', 0.009664804, 0.35, 0.2029609, 0.41), ('Q', 0.2029609, 0.8, 0.4059218, 0.85), ('Q', 0.5798883, 1.02, 0.7151955, 0.7), ('Q', 0.8794972, 0.68, 0.9084916, 0.34), ('Q', 0.9761453, 0.23, 0.9568156, 0.02), ('Z',)], (98, 105, 88), gradient=gradient_1, stroke=(61, 70, 60), stroke_width=0.01966195)
        art.path([('M', 0.06765363, 0.11), ('Q', 0.08698324, 0.32, 0.2609497, 0.32), ('Q', 0.2319553, 0.56, 0.3575978, 0.71), ('L', 0.444581, 0.79), ('L', 0.492905, 0.47), ('L', 0.3575978, 0.36), ('L', 0.3286034, 0.12), ('Z',)], (148, 155, 131))
        art.path([('M', 0.5122346, 0.77), ('Q', 0.6668715, 0.8, 0.6862011, 0.6), ('L', 0.8021788, 0.52), ('L', 0.7538547, 0.31), ('L', 0.5992179, 0.36), ('L', 0.6378771, 0.11), ('L', 0.444581, 0.06), ('L', 0.4252514, 0.25), ('L', 0.5412291, 0.46), ('Z',)], (115, 124, 106))
        art.path([('M', 0.2706145, 0.32), ('L', 0.4059218, 0.26), ('L', 0.444581, 0.05), ('M', 0.7151955, 0.6), ('L', 0.6282123, 0.49), ('M', 0.7441899, 0.31), ('L', 0.8794972, 0.22)], (64, 77, 64), fill=False, stroke_width=0.01966195)


class ArtEnvironmentRocksRocks(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\rocks\\rocks', 'source': 'Environment/rocks/rocks.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.1719745222929936}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [161, 162, 139]), (0.45, [98, 105, 88]), (1.0, [48, 60, 53])], 'axis': (0.0, 0.0, 0.8, 1.0)}
        art.path([('M', 0.02717391, 0.02471338), ('Q', 0.03237826, 0.3273885, 0.1364652, 0.3824204), ('Q', 0.1364652, 0.7401274, 0.2457565, 0.7859873), ('Q', 0.3394348, 0.9419108, 0.4122957, 0.6484076), ('Q', 0.5007696, 0.6300637, 0.5163826, 0.3182166), ('Q', 0.552813, 0.2173248, 0.5424043, 0.02471338), ('Z',)], (98, 105, 88), gradient=gradient_1, stroke=(61, 70, 60), stroke_width=0.01381798)
        art.path([('M', 0.06360435, 0.1072611), ('Q', 0.07401304, 0.2998726, 0.1676913, 0.2998726), ('Q', 0.1520783, 0.52, 0.2197348, 0.6575796), ('L', 0.2665739, 0.7309554), ('L', 0.2925957, 0.4374522), ('L', 0.2197348, 0.3365605), ('L', 0.2041217, 0.1164331), ('Z',)], (148, 155, 131))
        art.path([('M', 0.3030043, 0.7126115), ('Q', 0.3862739, 0.7401274, 0.3966826, 0.5566879), ('L', 0.4591348, 0.4833121), ('L', 0.433113, 0.2907006), ('L', 0.3498435, 0.3365605), ('L', 0.3706609, 0.1072611), ('L', 0.2665739, 0.06140127), ('L', 0.2561652, 0.2356688), ('L', 0.3186174, 0.4282803), ('Z',)], (115, 124, 106))
        art.path([('M', 0.1728957, 0.2998726), ('L', 0.2457565, 0.2448408), ('L', 0.2665739, 0.0522293), ('M', 0.4122957, 0.5566879), ('L', 0.3654565, 0.4557962), ('M', 0.4279087, 0.2907006), ('L', 0.5007696, 0.2081529)], (64, 77, 64), fill=False, stroke_width=0.01381798)
        art.path([('M', 0.4745652, 0.01847643), ('Q', 0.4790391, 0.218242, 0.5685174, 0.2545631), ('Q', 0.5685174, 0.4906497, 0.6624696, 0.5209172), ('Q', 0.743, 0.6238268, 0.8056348, 0.4301146), ('Q', 0.8816913, 0.4180076, 0.895113, 0.2121885), ('Q', 0.9264304, 0.1456, 0.9174826, 0.01847643), ('Z',)], (98, 105, 88), gradient=gradient_1, stroke=(61, 70, 60), stroke_width=0.01040824)
        art.path([('M', 0.5058826, 0.07295796), ('Q', 0.5148304, 0.2000815, 0.5953609, 0.2000815), ('Q', 0.5819391, 0.3453656, 0.6401, 0.4361682), ('L', 0.6803652, 0.4845962), ('L', 0.7027348, 0.2908841), ('L', 0.6401, 0.2242955), ('L', 0.6266783, 0.07901146), ('Z',)], (148, 155, 131))
        art.path([('M', 0.7116826, 0.4724892), ('Q', 0.7832652, 0.4906497, 0.792213, 0.3695796), ('L', 0.8459, 0.3211516), ('L', 0.8235304, 0.194028), ('L', 0.7519478, 0.2242955), ('L', 0.7698435, 0.07295796), ('L', 0.6803652, 0.04269045), ('L', 0.6714174, 0.157707), ('L', 0.7251043, 0.2848306), ('Z',)], (115, 124, 106))
        art.path([('M', 0.5998348, 0.2000815), ('L', 0.6624696, 0.1637605), ('L', 0.6803652, 0.03663694), ('M', 0.8056348, 0.3695796), ('L', 0.7653696, 0.3029911), ('M', 0.8190565, 0.194028), ('L', 0.8816913, 0.1395465)], (64, 77, 64), fill=False, stroke_width=0.01040824)
        art.path([('M', 0.3741304, 0.01187261), ('Q', 0.3768696, 0.1026752, 0.4316522, 0.1191847), ('Q', 0.4316522, 0.2264968, 0.4891739, 0.2402548), ('Q', 0.5384783, 0.2870318, 0.5768261, 0.1989809), ('Q', 0.6233913, 0.1934777, 0.6316087, 0.09992357), ('Q', 0.6507826, 0.06965605, 0.6453043, 0.01187261), ('Z',)], (98, 105, 88), gradient=gradient_1, stroke=(61, 70, 60), stroke_width=0.005490709)
        art.path([('M', 0.3933043, 0.03663694), ('Q', 0.3987826, 0.09442038, 0.448087, 0.09442038), ('Q', 0.4398696, 0.1604586, 0.4754783, 0.2017325), ('L', 0.5001304, 0.2237452), ('L', 0.5138261, 0.1356943), ('L', 0.4754783, 0.1054268), ('L', 0.4672609, 0.03938854), ('Z',)], (148, 155, 131))
        art.path([('M', 0.5193043, 0.218242), ('Q', 0.5631304, 0.2264968, 0.5686087, 0.171465), ('L', 0.6014783, 0.1494522), ('L', 0.5877826, 0.09166879), ('L', 0.5439565, 0.1054268), ('L', 0.554913, 0.03663694), ('L', 0.5001304, 0.02287898), ('L', 0.4946522, 0.07515924), ('L', 0.5275217, 0.1329427), ('Z',)], (115, 124, 106))
        art.path([('M', 0.4508261, 0.09442038), ('L', 0.4891739, 0.07791083), ('L', 0.5001304, 0.02012739), ('M', 0.5768261, 0.171465), ('L', 0.5521739, 0.1411975), ('M', 0.5850435, 0.09166879), ('L', 0.6233913, 0.06690446)], (64, 77, 64), fill=False, stroke_width=0.005490709)


class ArtEnvironmentRocksSquareRock(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\rocks\\square_rock', 'source': 'Environment/rocks/square_rock.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.1118881118881119}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.0418239, 0.953007), ('L', 0.9484277, 0.9434965), ('L', 0.977673, 0.7913287), ('L', 0.9679245, 0.03048951), ('L', 0.02232704, 0.03048951), ('L', 0.02232704, 0.8483916), ('Z',)], (143, 112, 60), stroke=(73, 63, 43), stroke_width=0.01925745)
        art.path([('M', 0.06132075, 0.9244755), ('L', 0.9484277, 0.9244755), ('L', 0.9289308, 0.8103497), ('L', 0.07106918, 0.8103497), ('Z',)], (180, 147, 83))
        art.path([('M', 0.09056604, 0.6201399), ('L', 0.3147799, 0.6296503), ('L', 0.4220126, 0.5630769), ('L', 0.6754717, 0.5916084), ('L', 0.8704403, 0.5535664), ('L', 0.9679245, 0.6011189), ('M', 0.431761, 0.5630769), ('L', 0.3927673, 0.3538462), ('L', 0.2757862, 0.2967832), ('L', 0.3050314, 0.04), ('M', 0.6754717, 0.5820979), ('L', 0.6949686, 0.3538462), ('L', 0.8314465, 0.2967832), ('L', 0.8216981, 0.03048951), ('M', 0.03207547, 0.3062937), ('L', 0.2757862, 0.2967832), ('M', 0.6949686, 0.3443357), ('L', 0.9679245, 0.3728671)], (90, 73, 47), fill=False, stroke_width=0.02888617)


class ArtEnvironmentRocksStalgamites(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\rocks\\stalgamites', 'source': 'Environment/rocks/stalgamites.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.path([('M', 0.0024, 0.0258), ('L', 0.036, 0.0838), ('L', 0.0648, 0.1331), ('L', 0.0984, 0.2723), ('L', 0.1128, 0.3071), ('L', 0.1296, 0.2955), ('L', 0.1464, 0.1505), ('L', 0.18, 0.0751), ('L', 0.2352, 0.0287), ('Q', 0.1224, 0.0084, 0.0024, 0.0258), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(87, 62, 40), stroke_width=0.005276362)
        art.path([('M', 0.0384, 0.0432), ('L', 0.0912, 0.1389), ('L', 0.1104, 0.2868), ('L', 0.1152, 0.0548), ('L', 0.1536, 0.0287), ('Z',)], (202, 161, 107))
        art.path([('M', 0.1464, 0.136), ('L', 0.1608, 0.0606), ('M', 0.0648, 0.0838), ('L', 0.0576, 0.0461)], (139, 99, 61), fill=False, stroke_width=0.005276362)
        art.path([('M', 0.2623, 0.0148), ('L', 0.2945, 0.1628), ('L', 0.3221, 0.2886), ('L', 0.3543, 0.6438), ('L', 0.3681, 0.7326), ('L', 0.3842, 0.703), ('L', 0.4003, 0.333), ('L', 0.4325, 0.1406), ('L', 0.4854, 0.0222), ('Q', 0.3773, -0.0296, 0.2623, 0.0148), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(87, 62, 40), stroke_width=0.008251061)
        art.path([('M', 0.2968, 0.0592), ('L', 0.3474, 0.3034), ('L', 0.3658, 0.6808), ('L', 0.3704, 0.0888), ('L', 0.4072, 0.0222), ('Z',)], (202, 161, 107))
        art.path([('M', 0.4003, 0.296), ('L', 0.4141, 0.1036), ('M', 0.3221, 0.1628), ('L', 0.3152, 0.0666)], (139, 99, 61), fill=False, stroke_width=0.008251061)
        art.path([('M', 0.4829, 0.0492), ('L', 0.5235, 0.2412), ('L', 0.5583, 0.4044), ('L', 0.5989, 0.8652), ('L', 0.6163, 0.9804), ('L', 0.6366, 0.942), ('L', 0.6569, 0.462), ('L', 0.6975, 0.2124), ('L', 0.7642, 0.0588), ('Q', 0.6279, -0.0084, 0.4829, 0.0492), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(87, 62, 40), stroke_width=0.01055272)
        art.path([('M', 0.5264, 0.1068), ('L', 0.5902, 0.4236), ('L', 0.6134, 0.9132), ('L', 0.6192, 0.1452), ('L', 0.6656, 0.0588), ('Z',)], (202, 161, 107))
        art.path([('M', 0.6569, 0.414), ('L', 0.6743, 0.1644), ('M', 0.5583, 0.2412), ('L', 0.5496, 0.1164)], (139, 99, 61), fill=False, stroke_width=0.01055272)
        art.path([('M', 0.7821, 0.0282), ('L', 0.8115, 0.1102), ('L', 0.8367, 0.1799), ('L', 0.8661, 0.3767), ('L', 0.8787, 0.4259), ('L', 0.8934, 0.4095), ('L', 0.9081, 0.2045), ('L', 0.9375, 0.0979), ('L', 0.9858, 0.0323), ('Q', 0.8871, 0.0036, 0.7821, 0.0282), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(87, 62, 40), stroke_width=0.00586856)
        art.path([('M', 0.8136, 0.0528), ('L', 0.8598, 0.1881), ('L', 0.8766, 0.3972), ('L', 0.8808, 0.0692), ('L', 0.9144, 0.0323), ('Z',)], (202, 161, 107))
        art.path([('M', 0.9081, 0.184), ('L', 0.9207, 0.0774), ('M', 0.8367, 0.1102), ('L', 0.8304, 0.0569)], (139, 99, 61), fill=False, stroke_width=0.00586856)



class ArtEnvironmentTVsAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 1', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9814814814814815}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.4551887, 0.55625), ('L', 0.09858491, 1), ('L', 0.3759434, 0.6154167), ('L', 0.445283, 1), ('L', 0.5146226, 0.6055556), ('L', 0.8117925, 0.9408333), ('L', 0.5839623, 0.5463889), ('L', 1, 0.6154167), ('L', 0.6235849, 0.4872222), ('L', 0.9009434, 0.1223611), ('L', 0.5443396, 0.3984722), ('L', 0.4353774, 0.01388889), ('L', 0.4353774, 0.4181944), ('L', 0.009433962, 0.1913889), ('L', 0.3660377, 0.4872222), ('L', 0.009433962, 0.6745833), ('Z',)], (124, 140, 129), fill=False, stroke_width=0.01581338)


class ArtEnvironmentTVsAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 2', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.1483870967741936}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03987988, 0.264), ('L', 0.1771664, 0.38), ('L', 0.3090691, 0.2147), ('L', 0.2310042, 0.09), ('L', 0.07218258, 0.1422), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.005588018)
        art.path([('M', 0.2492492, 0.459), ('L', 0.3150511, 0.624), ('L', 0.4316997, 0.69), ('L', 0.5393754, 0.5646), ('L', 0.4675916, 0.3897), ('L', 0.338979, 0.36), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.006283397)
        art.path([('M', 0.4785586, 0.368), ('L', 0.6565225, 0.5), ('L', 0.8275075, 0.3119), ('L', 0.7263123, 0.17), ('L', 0.5204324, 0.2294), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.006786845)
        art.path([('M', 0.6978979, 0.59), ('L', 0.7527327, 0.74), ('L', 0.8499399, 0.8), ('L', 0.9396697, 0.686), ('L', 0.8798498, 0.527), ('L', 0.7726727, 0.5), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.005468995)
        art.path([('M', 0.2093694, 0.16), ('L', 0.3568252, 0.24), ('L', 0.4984985, 0.126), ('L', 0.4146511, 0.04), ('L', 0.2440649, 0.076), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.0048094)
        art.path([('M', 0.7278078, 0.093), ('L', 0.7804492, 0.198), ('L', 0.8737682, 0.24), ('L', 0.9599087, 0.1602), ('L', 0.9024817, 0.0489), ('L', 0.7995916, 0.03), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.004483242)


class ArtEnvironmentTVsAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 3', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.4642857142857142}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.1092683, 0.3597143), ('L', 0.2335341, 0.455), ('L', 0.3529268, 0.3192179), ('L', 0.2822659, 0.2167857), ('L', 0.1385073, 0.2596643), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.004818421)
        art.path([('M', 0.2987805, 0.5198929), ('L', 0.3583415, 0.6554286), ('L', 0.4639268, 0.7096429), ('L', 0.5613902, 0.6066357), ('L', 0.4964146, 0.4629679), ('L', 0.38, 0.4385714), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.00541803)
        art.path([('M', 0.5063415, 0.4451429), ('L', 0.6674268, 0.5535714), ('L', 0.8221951, 0.3990607), ('L', 0.7305976, 0.2825), ('L', 0.5442439, 0.3312929), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.005852142)
        art.path([('M', 0.704878, 0.6275), ('L', 0.7545122, 0.7507143), ('L', 0.8425, 0.8), ('L', 0.9237195, 0.7063571), ('L', 0.8695732, 0.57575), ('L', 0.772561, 0.5535714), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.00471579)
        art.path([('M', 0.2626829, 0.2742857), ('L', 0.3961537, 0.34), ('L', 0.5243902, 0.2463571), ('L', 0.4484951, 0.1757143), ('L', 0.2940878, 0.2052857), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.004147036)
        art.path([('M', 0.7319512, 0.21925), ('L', 0.7796, 0.3055), ('L', 0.8640683, 0.34), ('L', 0.942039, 0.27445), ('L', 0.8900585, 0.183025), ('L', 0.7969268, 0.1675), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.003865797)


class ArtEnvironmentTVsAssetsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 4', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.45}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07034483, 0.2758), ('L', 0.1938, 0.386), ('L', 0.3124138, 0.228965), ('L', 0.2422138, 0.1105), ('L', 0.0993931, 0.16009), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005164881)
        art.path([('M', 0.2586207, 0.46105), ('L', 0.3177931, 0.6178), ('L', 0.4226897, 0.6805), ('L', 0.5195172, 0.56137), ('L', 0.4549655, 0.395215), ('L', 0.3393103, 0.367), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.005807605)
        art.path([('M', 0.4648276, 0.3746), ('L', 0.6248621, 0.5), ('L', 0.7786207, 0.321305), ('L', 0.6876207, 0.1865), ('L', 0.5024828, 0.24293), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.00627293)
        art.path([('M', 0.662069, 0.5855), ('L', 0.7113793, 0.728), ('L', 0.7987931, 0.785), ('L', 0.8794828, 0.6767), ('L', 0.8256897, 0.52565), ('L', 0.7293103, 0.5), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005054871)
        art.path([('M', 0.2227586, 0.177), ('L', 0.3553586, 0.253), ('L', 0.4827586, 0.1447), ('L', 0.4073586, 0.063), ('L', 0.2539586, 0.0972), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.004445222)
        art.path([('M', 0.6889655, 0.11335), ('L', 0.7363034, 0.2131), ('L', 0.8202207, 0.253), ('L', 0.8976828, 0.17719), ('L', 0.8460414, 0.071455), ('L', 0.7535172, 0.0535), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.004143761)


class ArtEnvironmentTVsAssetsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 5', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.302325581395349}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07285714, 0.3153488), ('L', 0.2007214, 0.4232558), ('L', 0.3235714, 0.2694884), ('L', 0.2508643, 0.1534884), ('L', 0.1029429, 0.2020465), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.005201329)
        art.path([('M', 0.2678571, 0.4967442), ('L', 0.3291429, 0.6502326), ('L', 0.4377857, 0.7116279), ('L', 0.5380714, 0.5949767), ('L', 0.4712143, 0.4322791), ('L', 0.3514286, 0.4046512), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005848588)
        art.path([('M', 0.4814286, 0.412093), ('L', 0.6471786, 0.5348837), ('L', 0.8064286, 0.359907), ('L', 0.7121786, 0.227907), ('L', 0.5204286, 0.2831628), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.006317197)
        art.path([('M', 0.6857143, 0.6186047), ('L', 0.7367857, 0.7581395), ('L', 0.8273214, 0.8139535), ('L', 0.9108929, 0.707907), ('L', 0.8551786, 0.56), ('L', 0.7553571, 0.5348837), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.005090542)
        art.path([('M', 0.2307143, 0.2186047), ('L', 0.36805, 0.2930233), ('L', 0.5, 0.1869767), ('L', 0.4219071, 0.1069767), ('L', 0.2630286, 0.1404651), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.004476591)
        art.path([('M', 0.7135714, 0.1562791), ('L', 0.7626, 0.2539535), ('L', 0.8495143, 0.2930233), ('L', 0.9297429, 0.2187907), ('L', 0.8762571, 0.1152558), ('L', 0.7804286, 0.09767442), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.004173003)


class ArtEnvironmentTVsAssetsPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 6', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.25}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03854545, 0.3249091), ('L', 0.1712382, 0.4277273), ('L', 0.2987273, 0.2812114), ('L', 0.2232745, 0.1706818), ('L', 0.06976727, 0.21695), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005172178)
        art.path([('M', 0.2409091, 0.49775), ('L', 0.3045091, 0.644), ('L', 0.4172545, 0.7025), ('L', 0.5213273, 0.59135), ('L', 0.4519455, 0.436325), ('L', 0.3276364, 0.41), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.005815809)
        art.path([('M', 0.4625455, 0.4170909), ('L', 0.6345545, 0.5340909), ('L', 0.7998182, 0.3673659), ('L', 0.7020091, 0.2415909), ('L', 0.5030182, 0.2942409), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.006281792)
        art.path([('M', 0.6745455, 0.6138636), ('L', 0.7275455, 0.7468182), ('L', 0.8215, 0.8), ('L', 0.9082273, 0.6989545), ('L', 0.8504091, 0.5580227), ('L', 0.7468182, 0.5340909), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005062012)
        art.path([('M', 0.2023636, 0.2327273), ('L', 0.3448855, 0.3036364), ('L', 0.4818182, 0.2025909), ('L', 0.4007764, 0.1263636), ('L', 0.2358982, 0.1582727), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.004451502)
        art.path([('M', 0.7034545, 0.1733409), ('L', 0.7543345, 0.2664091), ('L', 0.8445309, 0.3036364), ('L', 0.9277891, 0.2329045), ('L', 0.8722836, 0.1342523), ('L', 0.7728364, 0.1175), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.004149615)


class ArtEnvironmentTVsAssetsPart07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 7', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.9736842105263157}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.04, 0.264), ('L', 0.1777, 0.38), ('L', 0.31, 0.2147), ('L', 0.2317, 0.09), ('L', 0.0724, 0.1422), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005596427)
        art.path([('M', 0.25, 0.459), ('L', 0.316, 0.624), ('L', 0.433, 0.69), ('L', 0.541, 0.5646), ('L', 0.469, 0.3897), ('L', 0.34, 0.36), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.006292853)
        art.path([('M', 0.48, 0.368), ('L', 0.6585, 0.5), ('L', 0.83, 0.3119), ('L', 0.7285, 0.17), ('L', 0.522, 0.2294), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.006797058)
        art.path([('M', 0.7, 0.59), ('L', 0.755, 0.74), ('L', 0.8525, 0.8), ('L', 0.9425, 0.686), ('L', 0.8825, 0.527), ('L', 0.775, 0.5), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005477226)
        art.path([('M', 0.21, 0.16), ('L', 0.3579, 0.24), ('L', 0.5, 0.126), ('L', 0.4159, 0.04), ('L', 0.2448, 0.076), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.004816638)
        art.path([('M', 0.73, 0.093), ('L', 0.7828, 0.198), ('L', 0.8764, 0.24), ('L', 0.9628, 0.1602), ('L', 0.9052, 0.0489), ('L', 0.802, 0.03), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.004489989)


class ArtEnvironmentTVsAssetsPart08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\assets / 8', 'source': 'Environment/TVs/assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.5}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.05882353, 0.264), ('L', 0.1938235, 0.38), ('L', 0.3235294, 0.2147), ('L', 0.2467647, 0.09), ('L', 0.09058824, 0.1422), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005541289)
        art.path([('M', 0.2647059, 0.459), ('L', 0.3294118, 0.624), ('L', 0.4441176, 0.69), ('L', 0.55, 0.5646), ('L', 0.4794118, 0.3897), ('L', 0.3529412, 0.36), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.006230853)
        art.path([('M', 0.4901961, 0.368), ('L', 0.6651961, 0.5), ('L', 0.8333333, 0.3119), ('L', 0.7338235, 0.17), ('L', 0.5313725, 0.2294), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.00673009)
        art.path([('M', 0.7058824, 0.59), ('L', 0.7598039, 0.74), ('L', 0.8553922, 0.8), ('L', 0.9436275, 0.686), ('L', 0.8848039, 0.527), ('L', 0.7794118, 0.5), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005423261)
        art.path([('M', 0.2254902, 0.16), ('L', 0.3704902, 0.24), ('L', 0.5098039, 0.126), ('L', 0.4273529, 0.04), ('L', 0.2596078, 0.076), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.004769182)
        art.path([('M', 0.7352941, 0.093), ('L', 0.7870588, 0.198), ('L', 0.8788235, 0.24), ('L', 0.9635294, 0.1602), ('L', 0.9070588, 0.0489), ('L', 0.8058824, 0.03), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.004445751)


class ArtEnvironmentTVsTvRoomAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 1', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.1764705882352942}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.0780625, 0.98), ('L', 0.9219375, 0.98), ('C', 0.9544533, 0.98, 0.9808125, 0.9531371, 0.9808125, 0.92), ('L', 0.9808125, 0.08), ('C', 0.9808125, 0.04686292, 0.9544533, 0.02, 0.9219375, 0.02), ('L', 0.0780625, 0.02), ('C', 0.04554674, 0.02, 0.0191875, 0.04686292, 0.0191875, 0.08), ('L', 0.0191875, 0.92), ('C', 0.0191875, 0.9531371, 0.04554674, 0.98, 0.0780625, 0.98), ('Z',)], (34, 46, 48), stroke=(17, 27, 32), stroke_width=0.01981161)
        art.path([('M', 0.0976875, 0.94), ('L', 0.8925, 0.94), ('C', 0.9141772, 0.94, 0.93175, 0.9220914, 0.93175, 0.9), ('L', 0.93175, 0.12), ('C', 0.93175, 0.09790861, 0.9141772, 0.08, 0.8925, 0.08), ('L', 0.0976875, 0.08), ('C', 0.07601032, 0.08, 0.0584375, 0.09790861, 0.0584375, 0.12), ('L', 0.0584375, 0.9), ('C', 0.0584375, 0.9220914, 0.07601032, 0.94, 0.0976875, 0.94), ('Z',)], (84, 99, 101), stroke=(121, 130, 122), stroke_width=0.009905806)
        art.path([('M', 0.14675, 0.89), ('L', 0.7649375, 0.89), ('C', 0.7866147, 0.89, 0.8041875, 0.8720914, 0.8041875, 0.85), ('L', 0.8041875, 0.18), ('C', 0.8041875, 0.1579086, 0.7866147, 0.14, 0.7649375, 0.14), ('L', 0.14675, 0.14), ('C', 0.1250728, 0.14, 0.1075, 0.1579086, 0.1075, 0.18), ('L', 0.1075, 0.85), ('C', 0.1075, 0.8720914, 0.1250728, 0.89, 0.14675, 0.89), ('Z',)], (20, 41, 51), stroke=(21, 34, 42), stroke_width=0.01981161)
        art.ellipse(0.872875, 0.75, 0.019625, 0.02, (155, 161, 138))
        art.ellipse(0.872875, 0.55, 0.019625, 0.02, (155, 161, 138))
        art.ellipse(0.872875, 0.35, 0.019625, 0.02, (155, 161, 138))
        art.path([('M', 0.4116875, 0.57), ('L', 0.3135625, 0.75), ('L', 0.244875, 0.89)], (130, 151, 148), fill=False, stroke_width=0.007924645)
        art.path([('M', 0.4116875, 0.57), ('L', 0.5785, 0.78), ('L', 0.69625, 0.88)], (130, 151, 148), fill=False, stroke_width=0.007924645)
        art.path([('M', 0.4116875, 0.57), ('L', 0.6668125, 0.54), ('L', 0.8041875, 0.36)], (130, 151, 148), fill=False, stroke_width=0.007924645)
        art.path([('M', 0.4116875, 0.57), ('L', 0.284125, 0.36), ('L', 0.205625, 0.16)], (130, 151, 148), fill=False, stroke_width=0.007924645)
        art.path([('M', 0.4116875, 0.57), ('L', 0.14675, 0.65)], (130, 151, 148), fill=False, stroke_width=0.007924645)
        art.path([('M', 0.4116875, 0.57), ('L', 0.5, 0.17)], (130, 151, 148), fill=False, stroke_width=0.007924645)
        art.path([('M', 0.205625, 0.69), ('L', 0.323375, 0.66), ('L', 0.3724375, 0.75), ('M', 0.2939375, 0.43), ('L', 0.46075, 0.41), ('L', 0.5883125, 0.55), ('M', 0.5098125, 0.67), ('L', 0.6275625, 0.63), ('L', 0.6864375, 0.71)], (130, 151, 148), fill=False, stroke_width=0.007924645)


class ArtEnvironmentTVsTvRoomAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 2', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.2887931034482758}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07551839, 0.9673276), ('L', 0.9211371, 0.9673276), ('C', 0.9537201, 0.9673276, 0.9801338, 0.940812, 0.9801338, 0.9081034), ('L', 0.9801338, 0.07896552), ('C', 0.9801338, 0.04625693, 0.9537201, 0.01974138, 0.9211371, 0.01974138), ('L', 0.07551839, 0.01974138), ('C', 0.04293544, 0.01974138, 0.01652174, 0.04625693, 0.01652174, 0.07896552), ('L', 0.01652174, 0.9081034), ('C', 0.01652174, 0.940812, 0.04293544, 0.9673276, 0.07551839, 0.9673276), ('Z',)], (34, 46, 48), stroke=(17, 27, 32), stroke_width=0.01970343)
        art.path([('M', 0.09518395, 0.9278448), ('L', 0.8916388, 0.9278448), ('C', 0.9133608, 0.9278448, 0.9309699, 0.9101678, 0.9309699, 0.8883621), ('L', 0.9309699, 0.1184483), ('C', 0.9309699, 0.09664255, 0.9133608, 0.07896552, 0.8916388, 0.07896552), ('L', 0.09518395, 0.07896552), ('C', 0.07346198, 0.07896552, 0.05585284, 0.09664255, 0.05585284, 0.1184483), ('L', 0.05585284, 0.8883621), ('C', 0.05585284, 0.9101678, 0.07346198, 0.9278448, 0.09518395, 0.9278448), ('Z',)], (84, 99, 101), stroke=(121, 130, 122), stroke_width=0.009851715)
        art.path([('M', 0.1443478, 0.8784914), ('L', 0.7638127, 0.8784914), ('C', 0.7855347, 0.8784914, 0.8031438, 0.8608143, 0.8031438, 0.8390086), ('L', 0.8031438, 0.1776724), ('C', 0.8031438, 0.1558667, 0.7855347, 0.1381897, 0.7638127, 0.1381897), ('L', 0.1443478, 0.1381897), ('C', 0.1226259, 0.1381897, 0.1050167, 0.1558667, 0.1050167, 0.1776724), ('L', 0.1050167, 0.8390086), ('C', 0.1050167, 0.8608143, 0.1226259, 0.8784914, 0.1443478, 0.8784914), ('Z',)], (20, 41, 51), stroke=(21, 34, 42), stroke_width=0.01970343)
        art.ellipse(0.8719732, 0.7403017, 0.01966555, 0.01974138, (155, 161, 138))
        art.ellipse(0.8719732, 0.5428879, 0.01966555, 0.01974138, (155, 161, 138))
        art.ellipse(0.8719732, 0.3454741, 0.01966555, 0.01974138, (155, 161, 138))


class ArtEnvironmentTVsTvRoomAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 3', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.303964757709251}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.06929054, 0.9714537), ('L', 0.9205743, 0.9714537), ('C', 0.9533756, 0.9714537, 0.9799662, 0.9449458, 0.9799662, 0.9122467), ('L', 0.9799662, 0.08334802), ('C', 0.9799662, 0.05064887, 0.9533756, 0.02414097, 0.9205743, 0.02414097), ('L', 0.06929054, 0.02414097), ('C', 0.0364893, 0.02414097, 0.009898649, 0.05064887, 0.009898649, 0.08334802), ('L', 0.009898649, 0.9122467), ('C', 0.009898649, 0.9449458, 0.0364893, 0.9714537, 0.06929054, 0.9714537), ('Z',)], (34, 46, 48), stroke=(17, 27, 32), stroke_width=0.01976647)
        art.path([('M', 0.08908784, 0.9319824), ('L', 0.8908784, 0.9319824), ('C', 0.9127459, 0.9319824, 0.930473, 0.9143104, 0.930473, 0.892511), ('L', 0.930473, 0.1228194), ('C', 0.930473, 0.1010199, 0.9127459, 0.08334802, 0.8908784, 0.08334802), ('L', 0.08908784, 0.08334802), ('C', 0.06722035, 0.08334802, 0.04949324, 0.1010199, 0.04949324, 0.1228194), ('L', 0.04949324, 0.892511), ('C', 0.04949324, 0.9143104, 0.06722035, 0.9319824, 0.08908784, 0.9319824), ('Z',)], (84, 99, 101), stroke=(121, 130, 122), stroke_width=0.009883233)
        art.path([('M', 0.1385811, 0.8826432), ('L', 0.7621959, 0.8826432), ('C', 0.7840634, 0.8826432, 0.8017905, 0.8649712, 0.8017905, 0.8431718), ('L', 0.8017905, 0.1820264), ('C', 0.8017905, 0.160227, 0.7840634, 0.1425551, 0.7621959, 0.1425551), ('L', 0.1385811, 0.1425551), ('C', 0.1167136, 0.1425551, 0.09898649, 0.160227, 0.09898649, 0.1820264), ('L', 0.09898649, 0.8431718), ('C', 0.09898649, 0.8649712, 0.1167136, 0.8826432, 0.1385811, 0.8826432), ('Z',)], (20, 41, 51), stroke=(21, 34, 42), stroke_width=0.01976647)
        art.ellipse(0.8710811, 0.7444934, 0.0197973, 0.01973568, (155, 161, 138))
        art.ellipse(0.8710811, 0.5471366, 0.0197973, 0.01973568, (155, 161, 138))
        art.ellipse(0.8710811, 0.3497797, 0.0197973, 0.01973568, (155, 161, 138))


class ArtEnvironmentTVsTvRoomAssetsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 4', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.176470588235294}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0.01351351, 0.01470588, 0.9797297, 0.9632353, (36, 50, 58))
        art.path([('M', 0.05678491, 0.7804779), ('L', 0.05678491, 0.8238235), ('L', 0.08617682, 0.8238235), ('L', 0.08617682, 0.8021507), ('L', 0.09597412, 0.8021507), ('L', 0.09597412, 0.7371324), ('L', 0.08617682, 0.7371324), ('L', 0.08617682, 0.672114), ('L', 0.09597412, 0.672114), ('L', 0.09597412, 0.6504412), ('L', 0.1057714, 0.6504412), ('L', 0.1057714, 0.672114), ('L', 0.1155687, 0.672114), ('L', 0.1155687, 0.7154596), ('L', 0.1057714, 0.7154596), ('L', 0.1057714, 0.7804779), ('L', 0.1155687, 0.7804779), ('L', 0.1155687, 0.8021507), ('L', 0.1351633, 0.8021507), ('L', 0.1351633, 0.7804779), ('L', 0.1449606, 0.7804779), ('L', 0.1449606, 0.7371324), ('L', 0.1547579, 0.7371324), ('L', 0.1547579, 0.6287684), ('L', 0.1449606, 0.6287684), ('L', 0.1449606, 0.5854228), ('L', 0.1351633, 0.5854228), ('L', 0.1351633, 0.56375), ('L', 0.06658221, 0.56375), ('L', 0.06658221, 0.5854228), ('L', 0.05678491, 0.5854228), ('L', 0.05678491, 0.6287684), ('L', 0.04698761, 0.6287684), ('L', 0.04698761, 0.7804779), ('Z',)], (161, 178, 172))
        art.path([('M', 0.1841498, 0.8021507), ('L', 0.1841498, 0.8238235), ('L', 0.2135417, 0.8238235), ('L', 0.2135417, 0.8021507), ('L', 0.223339, 0.8021507), ('L', 0.223339, 0.7588051), ('L', 0.2331363, 0.7588051), ('L', 0.2331363, 0.6937868), ('L', 0.2429336, 0.6937868), ('L', 0.2429336, 0.8021507), ('L', 0.2527309, 0.8021507), ('L', 0.2527309, 0.8238235), ('L', 0.2723255, 0.8238235), ('L', 0.2723255, 0.8021507), ('L', 0.2821228, 0.8021507), ('L', 0.2821228, 0.672114), ('L', 0.2723255, 0.672114), ('L', 0.2723255, 0.5854228), ('L', 0.2625282, 0.5854228), ('L', 0.2625282, 0.56375), ('L', 0.2331363, 0.56375), ('L', 0.2331363, 0.5854228), ('L', 0.223339, 0.5854228), ('L', 0.223339, 0.6287684), ('L', 0.2135417, 0.6287684), ('L', 0.2135417, 0.6937868), ('L', 0.2037444, 0.6937868), ('L', 0.2037444, 0.5854228), ('L', 0.1939471, 0.5854228), ('L', 0.1939471, 0.56375), ('L', 0.1743525, 0.56375), ('L', 0.1743525, 0.5854228), ('L', 0.1645552, 0.5854228), ('L', 0.1645552, 0.7154596), ('L', 0.1743525, 0.7154596), ('L', 0.1743525, 0.8021507), ('Z',)], (161, 178, 172))
        art.path([('M', 0.321312, 0.8021507), ('L', 0.321312, 0.8238235), ('L', 0.3409066, 0.8238235), ('L', 0.3409066, 0.8021507), ('L', 0.3507039, 0.8021507), ('L', 0.3507039, 0.7371324), ('L', 0.3409066, 0.7371324), ('L', 0.3409066, 0.6937868), ('L', 0.3311093, 0.6937868), ('L', 0.3311093, 0.6504412), ('L', 0.3507039, 0.6504412), ('L', 0.3507039, 0.6287684), ('L', 0.3605012, 0.6287684), ('L', 0.3605012, 0.5854228), ('L', 0.3507039, 0.5854228), ('L', 0.3507039, 0.56375), ('L', 0.3017174, 0.56375), ('L', 0.3017174, 0.5854228), ('L', 0.2919201, 0.5854228), ('L', 0.2919201, 0.6937868), ('L', 0.3017174, 0.6937868), ('L', 0.3017174, 0.7588051), ('L', 0.3115147, 0.7588051), ('L', 0.3115147, 0.8021507), ('Z',)], (161, 178, 172))
        art.path([('M', 0.3800958, 0.8021507), ('L', 0.3800958, 0.8238235), ('L', 0.3996904, 0.8238235), ('L', 0.3996904, 0.8021507), ('L', 0.4094877, 0.8021507), ('L', 0.4094877, 0.672114), ('L', 0.419285, 0.672114), ('L', 0.419285, 0.5854228), ('L', 0.4094877, 0.5854228), ('L', 0.4094877, 0.56375), ('L', 0.3800958, 0.56375), ('L', 0.3800958, 0.5854228), ('L', 0.3702985, 0.5854228), ('L', 0.3702985, 0.8021507), ('Z',)], (161, 178, 172))
        art.path([('M', 0.4486769, 0.8021507), ('L', 0.4486769, 0.8238235), ('L', 0.4780688, 0.8238235), ('L', 0.4780688, 0.8021507), ('L', 0.4878661, 0.8021507), ('L', 0.4878661, 0.7804779), ('L', 0.4976634, 0.7804779), ('L', 0.4976634, 0.8021507), ('L', 0.5074607, 0.8021507), ('L', 0.5074607, 0.8238235), ('L', 0.5270553, 0.8238235), ('L', 0.5270553, 0.8021507), ('L', 0.5368526, 0.8021507), ('L', 0.5368526, 0.7588051), ('L', 0.5466499, 0.7588051), ('L', 0.5466499, 0.672114), ('L', 0.5564472, 0.672114), ('L', 0.5564472, 0.5854228), ('L', 0.5466499, 0.5854228), ('L', 0.5466499, 0.56375), ('L', 0.5270553, 0.56375), ('L', 0.5270553, 0.5854228), ('L', 0.517258, 0.5854228), ('L', 0.517258, 0.6937868), ('L', 0.5074607, 0.6937868), ('L', 0.5074607, 0.672114), ('L', 0.4878661, 0.672114), ('L', 0.4878661, 0.6937868), ('L', 0.4780688, 0.6937868), ('L', 0.4780688, 0.7154596), ('L', 0.4682715, 0.7154596), ('L', 0.4682715, 0.6504412), ('L', 0.4780688, 0.6504412), ('L', 0.4780688, 0.5854228), ('L', 0.4682715, 0.5854228), ('L', 0.4682715, 0.56375), ('L', 0.4388796, 0.56375), ('L', 0.4388796, 0.5854228), ('L', 0.4290823, 0.5854228), ('L', 0.4290823, 0.7154596), ('L', 0.4388796, 0.7154596), ('L', 0.4388796, 0.8021507), ('Z',)], (161, 178, 172))
        art.path([('M', 0.5760418, 0.8021507), ('L', 0.5760418, 0.8238235), ('L', 0.5956364, 0.8238235), ('L', 0.5956364, 0.8021507), ('L', 0.6054337, 0.8021507), ('L', 0.6054337, 0.672114), ('L', 0.615231, 0.672114), ('L', 0.615231, 0.5854228), ('L', 0.6054337, 0.5854228), ('L', 0.6054337, 0.56375), ('L', 0.5760418, 0.56375), ('L', 0.5760418, 0.5854228), ('L', 0.5662445, 0.5854228), ('L', 0.5662445, 0.8021507), ('Z',)], (161, 178, 172))
        art.path([('M', 0.6544202, 0.8021507), ('L', 0.6544202, 0.8238235), ('L', 0.7230013, 0.8238235), ('L', 0.7230013, 0.8021507), ('L', 0.7327986, 0.8021507), ('L', 0.7327986, 0.7588051), ('L', 0.7230013, 0.7588051), ('L', 0.7230013, 0.7371324), ('L', 0.7034067, 0.7371324), ('L', 0.7034067, 0.6504412), ('L', 0.713204, 0.6504412), ('L', 0.713204, 0.5854228), ('L', 0.7034067, 0.5854228), ('L', 0.7034067, 0.56375), ('L', 0.6740148, 0.56375), ('L', 0.6740148, 0.6070956), ('L', 0.6642175, 0.6070956), ('L', 0.6642175, 0.7154596), ('L', 0.6544202, 0.7154596), ('L', 0.6544202, 0.6937868), ('L', 0.6348256, 0.6937868), ('L', 0.6348256, 0.7154596), ('L', 0.6250283, 0.7154596), ('L', 0.6250283, 0.7804779), ('L', 0.6348256, 0.7804779), ('L', 0.6348256, 0.8021507), ('Z',)], (161, 178, 172))
        art.path([('M', 0.7719878, 0.8021507), ('L', 0.7719878, 0.8238235), ('L', 0.8307716, 0.8238235), ('L', 0.8307716, 0.8021507), ('L', 0.8405689, 0.8021507), ('L', 0.8405689, 0.7588051), ('L', 0.8307716, 0.7588051), ('L', 0.8307716, 0.7371324), ('L', 0.7915824, 0.7371324), ('L', 0.7915824, 0.7154596), ('L', 0.8209743, 0.7154596), ('L', 0.8209743, 0.672114), ('L', 0.811177, 0.672114), ('L', 0.811177, 0.6504412), ('L', 0.7817851, 0.6504412), ('L', 0.7817851, 0.6287684), ('L', 0.8307716, 0.6287684), ('L', 0.8307716, 0.5854228), ('L', 0.8209743, 0.5854228), ('L', 0.8209743, 0.56375), ('L', 0.7523932, 0.56375), ('L', 0.7523932, 0.5854228), ('L', 0.7425959, 0.5854228), ('L', 0.7425959, 0.6937868), ('L', 0.7523932, 0.6937868), ('L', 0.7523932, 0.7588051), ('L', 0.7621905, 0.7588051), ('L', 0.7621905, 0.8021507), ('Z',)], (161, 178, 172))
        art.path([('M', 0.8601635, 0.8021507), ('L', 0.8601635, 0.8238235), ('L', 0.9189474, 0.8238235), ('L', 0.9189474, 0.8021507), ('L', 0.938542, 0.8021507), ('L', 0.938542, 0.7804779), ('L', 0.9483393, 0.7804779), ('L', 0.9483393, 0.7371324), ('L', 0.9581366, 0.7371324), ('L', 0.9581366, 0.6070956), ('L', 0.9483393, 0.6070956), ('L', 0.9483393, 0.5854228), ('L', 0.938542, 0.5854228), ('L', 0.938542, 0.56375), ('L', 0.8601635, 0.56375), ('L', 0.8601635, 0.6504412), ('L', 0.8503662, 0.6504412), ('L', 0.8503662, 0.8021507), ('Z',), ('M', 0.9091501, 0.7371324), ('L', 0.8895555, 0.7371324), ('L', 0.8895555, 0.672114), ('L', 0.8993528, 0.672114), ('L', 0.8993528, 0.6504412), ('L', 0.9091501, 0.6504412), ('L', 0.9091501, 0.672114), ('L', 0.9189474, 0.672114), ('L', 0.9189474, 0.7154596), ('L', 0.9091501, 0.7154596), ('Z',)], (161, 178, 172))
        art.path([('M', 0.06674302, 0.4349213), ('L', 0.06674302, 0.452384), ('L', 0.08069675, 0.452384), ('L', 0.08069675, 0.4349213), ('L', 0.08767362, 0.4349213), ('L', 0.08767362, 0.3825333), ('L', 0.08069675, 0.3825333), ('L', 0.08069675, 0.3476079), ('L', 0.07371989, 0.3476079), ('L', 0.07371989, 0.3126826), ('L', 0.08767362, 0.3126826), ('L', 0.08767362, 0.2952199), ('L', 0.09465048, 0.2952199), ('L', 0.09465048, 0.2602945), ('L', 0.08767362, 0.2602945), ('L', 0.08767362, 0.2428318), ('L', 0.0527893, 0.2428318), ('L', 0.0527893, 0.2602945), ('L', 0.04581243, 0.2602945), ('L', 0.04581243, 0.3476079), ('L', 0.0527893, 0.3476079), ('L', 0.0527893, 0.399996), ('L', 0.05976616, 0.399996), ('L', 0.05976616, 0.4349213), ('Z',)], (161, 178, 172))
        art.path([('M', 0.1365117, 0.4349213), ('L', 0.1365117, 0.452384), ('L', 0.1644191, 0.452384), ('L', 0.1644191, 0.4349213), ('L', 0.171396, 0.4349213), ('L', 0.171396, 0.399996), ('L', 0.1783728, 0.399996), ('L', 0.1783728, 0.2602945), ('L', 0.171396, 0.2602945), ('L', 0.171396, 0.2428318), ('L', 0.1574423, 0.2428318), ('L', 0.1574423, 0.2602945), ('L', 0.1504654, 0.2602945), ('L', 0.1504654, 0.2777572), ('L', 0.1434885, 0.2777572), ('L', 0.1434885, 0.2952199), ('L', 0.1295348, 0.2952199), ('L', 0.1295348, 0.2777572), ('L', 0.1225579, 0.2777572), ('L', 0.1225579, 0.2602945), ('L', 0.1086042, 0.2602945), ('L', 0.1086042, 0.2777572), ('L', 0.1016273, 0.2777572), ('L', 0.1016273, 0.3301453), ('L', 0.1086042, 0.3301453), ('L', 0.1086042, 0.3650706), ('L', 0.1155811, 0.3650706), ('L', 0.1155811, 0.399996), ('L', 0.1225579, 0.399996), ('L', 0.1225579, 0.4174587), ('L', 0.1295348, 0.4174587), ('L', 0.1295348, 0.4349213), ('Z',), ('M', 0.1574423, 0.3825333), ('L', 0.1434885, 0.3825333), ('L', 0.1434885, 0.3650706), ('L', 0.1365117, 0.3650706), ('L', 0.1365117, 0.3476079), ('L', 0.1504654, 0.3476079), ('L', 0.1504654, 0.3301453), ('L', 0.1574423, 0.3301453), ('Z',)], (161, 178, 172))
        art.path([('M', 0.2062803, 0.4349213), ('L', 0.2062803, 0.452384), ('L', 0.2341878, 0.452384), ('L', 0.2341878, 0.4349213), ('L', 0.2481415, 0.4349213), ('L', 0.2481415, 0.4174587), ('L', 0.2551183, 0.4174587), ('L', 0.2551183, 0.3650706), ('L', 0.2481415, 0.3650706), ('L', 0.2481415, 0.3476079), ('L', 0.2551183, 0.3476079), ('L', 0.2551183, 0.3301453), ('L', 0.2620952, 0.3301453), ('L', 0.2620952, 0.2602945), ('L', 0.2481415, 0.2602945), ('L', 0.2481415, 0.2428318), ('L', 0.1923266, 0.2428318), ('L', 0.1923266, 0.2602945), ('L', 0.1853497, 0.2602945), ('L', 0.1853497, 0.3476079), ('L', 0.1923266, 0.3476079), ('L', 0.1923266, 0.399996), ('L', 0.1993034, 0.399996), ('L', 0.1993034, 0.4349213), ('Z',), ('M', 0.2272109, 0.399996), ('L', 0.220234, 0.399996), ('L', 0.220234, 0.3825333), ('L', 0.2132572, 0.3825333), ('L', 0.2132572, 0.3650706), ('L', 0.2272109, 0.3650706), ('Z',), ('M', 0.2272109, 0.3301453), ('L', 0.2132572, 0.3301453), ('L', 0.2132572, 0.2952199), ('L', 0.2272109, 0.2952199), ('Z',)], (161, 178, 172))
        art.path([('M', 0.2969795, 0.4349213), ('L', 0.2969795, 0.452384), ('L', 0.3179101, 0.452384), ('L', 0.3179101, 0.4349213), ('L', 0.3318639, 0.4349213), ('L', 0.3318639, 0.4174587), ('L', 0.3388407, 0.4174587), ('L', 0.3388407, 0.3825333), ('L', 0.3458176, 0.3825333), ('L', 0.3458176, 0.2952199), ('L', 0.3388407, 0.2952199), ('L', 0.3388407, 0.2602945), ('L', 0.324887, 0.2602945), ('L', 0.324887, 0.2428318), ('L', 0.2900027, 0.2428318), ('L', 0.2900027, 0.2602945), ('L', 0.2760489, 0.2602945), ('L', 0.2760489, 0.2952199), ('L', 0.2690721, 0.2952199), ('L', 0.2690721, 0.3825333), ('L', 0.2760489, 0.3825333), ('L', 0.2760489, 0.4174587), ('L', 0.2830258, 0.4174587), ('L', 0.2830258, 0.4349213), ('Z',), ('M', 0.3109333, 0.399996), ('L', 0.2969795, 0.399996), ('L', 0.2969795, 0.3825333), ('L', 0.2900027, 0.3825333), ('L', 0.2900027, 0.3476079), ('L', 0.2969795, 0.3476079), ('L', 0.2969795, 0.3301453), ('L', 0.3109333, 0.3301453), ('L', 0.3109333, 0.3476079), ('L', 0.3179101, 0.3476079), ('L', 0.3179101, 0.3825333), ('L', 0.3109333, 0.3825333), ('Z',)], (161, 178, 172))
        art.path([('M', 0.373725, 0.4349213), ('L', 0.373725, 0.452384), ('L', 0.4155862, 0.452384), ('L', 0.4155862, 0.4349213), ('L', 0.4225631, 0.4349213), ('L', 0.4225631, 0.4174587), ('L', 0.4295399, 0.4174587), ('L', 0.4295399, 0.3476079), ('L', 0.4225631, 0.3476079), ('L', 0.4225631, 0.3301453), ('L', 0.4155862, 0.3301453), ('L', 0.4155862, 0.3126826), ('L', 0.4225631, 0.3126826), ('L', 0.4225631, 0.2952199), ('L', 0.4295399, 0.2952199), ('L', 0.4295399, 0.2602945), ('L', 0.4225631, 0.2602945), ('L', 0.4225631, 0.2428318), ('L', 0.4016325, 0.2428318), ('L', 0.4016325, 0.2602945), ('L', 0.3946556, 0.2602945), ('L', 0.3946556, 0.2777572), ('L', 0.3876788, 0.2777572), ('L', 0.3876788, 0.2952199), ('L', 0.3807019, 0.2952199), ('L', 0.3807019, 0.2602945), ('L', 0.373725, 0.2602945), ('L', 0.373725, 0.2428318), ('L', 0.3597713, 0.2428318), ('L', 0.3597713, 0.2602945), ('L', 0.3527944, 0.2602945), ('L', 0.3527944, 0.3476079), ('L', 0.3597713, 0.3476079), ('L', 0.3597713, 0.399996), ('L', 0.3667482, 0.399996), ('L', 0.3667482, 0.4349213), ('Z',), ('M', 0.4016325, 0.399996), ('L', 0.3876788, 0.399996), ('L', 0.3876788, 0.3825333), ('L', 0.3807019, 0.3825333), ('L', 0.3807019, 0.3476079), ('L', 0.3946556, 0.3476079), ('L', 0.3946556, 0.3650706), ('L', 0.4016325, 0.3650706), ('Z',)], (161, 178, 172))
        art.path([('M', 0.4714011, 0.4349213), ('L', 0.4714011, 0.452384), ('L', 0.4993086, 0.452384), ('L', 0.4993086, 0.4349213), ('L', 0.5062854, 0.4349213), ('L', 0.5062854, 0.399996), ('L', 0.5132623, 0.399996), ('L', 0.5132623, 0.2602945), ('L', 0.5062854, 0.2602945), ('L', 0.5062854, 0.2428318), ('L', 0.4923317, 0.2428318), ('L', 0.4923317, 0.2602945), ('L', 0.4853549, 0.2602945), ('L', 0.4853549, 0.2777572), ('L', 0.478378, 0.2777572), ('L', 0.478378, 0.2952199), ('L', 0.4644243, 0.2952199), ('L', 0.4644243, 0.2777572), ('L', 0.4574474, 0.2777572), ('L', 0.4574474, 0.2602945), ('L', 0.4434937, 0.2602945), ('L', 0.4434937, 0.2777572), ('L', 0.4365168, 0.2777572), ('L', 0.4365168, 0.3301453), ('L', 0.4434937, 0.3301453), ('L', 0.4434937, 0.3650706), ('L', 0.4504705, 0.3650706), ('L', 0.4504705, 0.399996), ('L', 0.4574474, 0.399996), ('L', 0.4574474, 0.4174587), ('L', 0.4644243, 0.4174587), ('L', 0.4644243, 0.4349213), ('Z',), ('M', 0.4923317, 0.3825333), ('L', 0.478378, 0.3825333), ('L', 0.478378, 0.3650706), ('L', 0.4714011, 0.3650706), ('L', 0.4714011, 0.3476079), ('L', 0.4853549, 0.3476079), ('L', 0.4853549, 0.3301453), ('L', 0.4923317, 0.3301453), ('Z',)], (161, 178, 172))
        art.path([('M', 0.5411698, 0.4349213), ('L', 0.5411698, 0.452384), ('L', 0.5900078, 0.452384), ('L', 0.5900078, 0.4349213), ('L', 0.5969847, 0.4349213), ('L', 0.5969847, 0.399996), ('L', 0.5900078, 0.399996), ('L', 0.5900078, 0.3825333), ('L', 0.5760541, 0.3825333), ('L', 0.5760541, 0.3126826), ('L', 0.583031, 0.3126826), ('L', 0.583031, 0.2602945), ('L', 0.5760541, 0.2602945), ('L', 0.5760541, 0.2428318), ('L', 0.5551235, 0.2428318), ('L', 0.5551235, 0.2777572), ('L', 0.5481466, 0.2777572), ('L', 0.5481466, 0.3650706), ('L', 0.5411698, 0.3650706), ('L', 0.5411698, 0.3476079), ('L', 0.527216, 0.3476079), ('L', 0.527216, 0.3650706), ('L', 0.5202392, 0.3650706), ('L', 0.5202392, 0.4174587), ('L', 0.527216, 0.4174587), ('L', 0.527216, 0.4349213), ('Z',)], (161, 178, 172))
        art.path([('M', 0.631869, 0.4349213), ('L', 0.631869, 0.452384), ('L', 0.6527996, 0.452384), ('L', 0.6527996, 0.4349213), ('L', 0.6667533, 0.4349213), ('L', 0.6667533, 0.4174587), ('L', 0.6737302, 0.4174587), ('L', 0.6737302, 0.3825333), ('L', 0.680707, 0.3825333), ('L', 0.680707, 0.2952199), ('L', 0.6737302, 0.2952199), ('L', 0.6737302, 0.2602945), ('L', 0.6597765, 0.2602945), ('L', 0.6597765, 0.2428318), ('L', 0.6248921, 0.2428318), ('L', 0.6248921, 0.2602945), ('L', 0.6109384, 0.2602945), ('L', 0.6109384, 0.2952199), ('L', 0.6039615, 0.2952199), ('L', 0.6039615, 0.3825333), ('L', 0.6109384, 0.3825333), ('L', 0.6109384, 0.4174587), ('L', 0.6179153, 0.4174587), ('L', 0.6179153, 0.4349213), ('Z',), ('M', 0.6458227, 0.399996), ('L', 0.631869, 0.399996), ('L', 0.631869, 0.3825333), ('L', 0.6248921, 0.3825333), ('L', 0.6248921, 0.3476079), ('L', 0.631869, 0.3476079), ('L', 0.631869, 0.3301453), ('L', 0.6458227, 0.3301453), ('L', 0.6458227, 0.3476079), ('L', 0.6527996, 0.3476079), ('L', 0.6527996, 0.3825333), ('L', 0.6458227, 0.3825333), ('Z',)], (161, 178, 172))
        art.path([('M', 0.7086145, 0.4349213), ('L', 0.7086145, 0.452384), ('L', 0.7504757, 0.452384), ('L', 0.7504757, 0.4349213), ('L', 0.7574525, 0.4349213), ('L', 0.7574525, 0.4174587), ('L', 0.7644294, 0.4174587), ('L', 0.7644294, 0.3476079), ('L', 0.7574525, 0.3476079), ('L', 0.7574525, 0.3301453), ('L', 0.7504757, 0.3301453), ('L', 0.7504757, 0.3126826), ('L', 0.7574525, 0.3126826), ('L', 0.7574525, 0.2952199), ('L', 0.7644294, 0.2952199), ('L', 0.7644294, 0.2602945), ('L', 0.7574525, 0.2602945), ('L', 0.7574525, 0.2428318), ('L', 0.736522, 0.2428318), ('L', 0.736522, 0.2602945), ('L', 0.7295451, 0.2602945), ('L', 0.7295451, 0.2777572), ('L', 0.7225682, 0.2777572), ('L', 0.7225682, 0.2952199), ('L', 0.7155914, 0.2952199), ('L', 0.7155914, 0.2602945), ('L', 0.7086145, 0.2602945), ('L', 0.7086145, 0.2428318), ('L', 0.6946608, 0.2428318), ('L', 0.6946608, 0.2602945), ('L', 0.6876839, 0.2602945), ('L', 0.6876839, 0.3476079), ('L', 0.6946608, 0.3476079), ('L', 0.6946608, 0.399996), ('L', 0.7016376, 0.399996), ('L', 0.7016376, 0.4349213), ('Z',), ('M', 0.736522, 0.399996), ('L', 0.7225682, 0.399996), ('L', 0.7225682, 0.3825333), ('L', 0.7155914, 0.3825333), ('L', 0.7155914, 0.3476079), ('L', 0.7295451, 0.3476079), ('L', 0.7295451, 0.3650706), ('L', 0.736522, 0.3650706), ('Z',)], (161, 178, 172))
        art.path([('M', 0.7783831, 0.4349213), ('L', 0.7783831, 0.452384), ('L', 0.7923369, 0.452384), ('L', 0.7923369, 0.4349213), ('L', 0.7993137, 0.4349213), ('L', 0.7993137, 0.3301453), ('L', 0.8062906, 0.3301453), ('L', 0.8062906, 0.2602945), ('L', 0.7993137, 0.2602945), ('L', 0.7993137, 0.2428318), ('L', 0.7783831, 0.2428318), ('L', 0.7783831, 0.2602945), ('L', 0.7714063, 0.2602945), ('L', 0.7714063, 0.4349213), ('Z',)], (161, 178, 172))
        art.path([('M', 0.8341981, 0.4349213), ('L', 0.8341981, 0.452384), ('L', 0.8760592, 0.452384), ('L', 0.8760592, 0.4349213), ('L', 0.8830361, 0.4349213), ('L', 0.8830361, 0.399996), ('L', 0.8760592, 0.399996), ('L', 0.8760592, 0.3825333), ('L', 0.8481518, 0.3825333), ('L', 0.8481518, 0.3650706), ('L', 0.8690824, 0.3650706), ('L', 0.8690824, 0.3301453), ('L', 0.8621055, 0.3301453), ('L', 0.8621055, 0.3126826), ('L', 0.8411749, 0.3126826), ('L', 0.8411749, 0.2952199), ('L', 0.8760592, 0.2952199), ('L', 0.8760592, 0.2602945), ('L', 0.8690824, 0.2602945), ('L', 0.8690824, 0.2428318), ('L', 0.8202443, 0.2428318), ('L', 0.8202443, 0.2602945), ('L', 0.8132675, 0.2602945), ('L', 0.8132675, 0.3476079), ('L', 0.8202443, 0.3476079), ('L', 0.8202443, 0.399996), ('L', 0.8272212, 0.399996), ('L', 0.8272212, 0.4349213), ('Z',)], (161, 178, 172))
        art.path([('M', 0.9109436, 0.4349213), ('L', 0.9109436, 0.452384), ('L', 0.9458279, 0.452384), ('L', 0.9458279, 0.4349213), ('L', 0.9528047, 0.4349213), ('L', 0.9528047, 0.399996), ('L', 0.9458279, 0.399996), ('L', 0.9458279, 0.3825333), ('L', 0.9318741, 0.3825333), ('L', 0.9318741, 0.399996), ('L', 0.9248973, 0.399996), ('L', 0.9248973, 0.3825333), ('L', 0.9318741, 0.3825333), ('L', 0.9318741, 0.3650706), ('L', 0.9458279, 0.3650706), ('L', 0.9458279, 0.3476079), ('L', 0.9528047, 0.3476079), ('L', 0.9528047, 0.3301453), ('L', 0.9597816, 0.3301453), ('L', 0.9597816, 0.2777572), ('L', 0.9528047, 0.2777572), ('L', 0.9528047, 0.2602945), ('L', 0.938851, 0.2602945), ('L', 0.938851, 0.2428318), ('L', 0.8969898, 0.2428318), ('L', 0.8969898, 0.2602945), ('L', 0.890013, 0.2602945), ('L', 0.890013, 0.3126826), ('L', 0.8969898, 0.3126826), ('L', 0.8969898, 0.3301453), ('L', 0.9109436, 0.3301453), ('L', 0.9109436, 0.3126826), ('L', 0.9248973, 0.3126826), ('L', 0.9248973, 0.3301453), ('L', 0.9109436, 0.3301453), ('L', 0.9109436, 0.3476079), ('L', 0.9039667, 0.3476079), ('L', 0.9039667, 0.3650706), ('L', 0.8969898, 0.3650706), ('L', 0.8969898, 0.4174587), ('L', 0.9039667, 0.4174587), ('L', 0.9039667, 0.4349213), ('Z',)], (161, 178, 172))


class ArtEnvironmentTVsTvRoomAssetsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 5', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6129032258064515}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.0388, 0.264), ('L', 0.172369, 0.38), ('L', 0.3007, 0.2147), ('L', 0.224749, 0.09), ('L', 0.070228, 0.1422), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005511842)
        art.path([('M', 0.2425, 0.459), ('L', 0.30652, 0.624), ('L', 0.42001, 0.69), ('L', 0.52477, 0.5646), ('L', 0.45493, 0.3897), ('L', 0.3298, 0.36), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.006197742)
        art.path([('M', 0.4656, 0.368), ('L', 0.638745, 0.5), ('L', 0.8051, 0.3119), ('L', 0.706645, 0.17), ('L', 0.50634, 0.2294), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.006694326)
        art.path([('M', 0.679, 0.59), ('L', 0.73235, 0.74), ('L', 0.826925, 0.8), ('L', 0.914225, 0.686), ('L', 0.856025, 0.527), ('L', 0.75175, 0.5), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.005394442)
        art.path([('M', 0.2037, 0.16), ('L', 0.347163, 0.24), ('L', 0.485, 0.126), ('L', 0.403423, 0.04), ('L', 0.237456, 0.076), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.004743838)
        art.path([('M', 0.7081, 0.093), ('L', 0.759316, 0.198), ('L', 0.850108, 0.24), ('L', 0.933916, 0.1602), ('L', 0.878044, 0.0489), ('L', 0.77794, 0.03), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.004422126)


class ArtEnvironmentTVsTvRoomAssetsPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 6', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.234848484848485}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.rectangle(0.00677966, 0.01515152, 0.9864407, 0.9772727, (36, 50, 58))
        art.path([('M', 0.05034746, 0.7920833), ('L', 0.05034746, 0.8360606), ('L', 0.07994069, 0.8360606), ('L', 0.07994069, 0.814072), ('L', 0.0898051, 0.814072), ('L', 0.0898051, 0.7481061), ('L', 0.07994069, 0.7481061), ('L', 0.07994069, 0.6821402), ('L', 0.0898051, 0.6821402), ('L', 0.0898051, 0.6601515), ('L', 0.09966951, 0.6601515), ('L', 0.09966951, 0.6821402), ('L', 0.1095339, 0.6821402), ('L', 0.1095339, 0.7261174), ('L', 0.09966951, 0.7261174), ('L', 0.09966951, 0.7920833), ('L', 0.1095339, 0.7920833), ('L', 0.1095339, 0.814072), ('L', 0.1292627, 0.814072), ('L', 0.1292627, 0.7920833), ('L', 0.1391272, 0.7920833), ('L', 0.1391272, 0.7481061), ('L', 0.1489916, 0.7481061), ('L', 0.1489916, 0.6381629), ('L', 0.1391272, 0.6381629), ('L', 0.1391272, 0.5941856), ('L', 0.1292627, 0.5941856), ('L', 0.1292627, 0.572197), ('L', 0.06021187, 0.572197), ('L', 0.06021187, 0.5941856), ('L', 0.05034746, 0.5941856), ('L', 0.05034746, 0.6381629), ('L', 0.04048305, 0.6381629), ('L', 0.04048305, 0.7920833), ('Z',)], (161, 178, 172))
        art.path([('M', 0.1785848, 0.814072), ('L', 0.1785848, 0.8360606), ('L', 0.208178, 0.8360606), ('L', 0.208178, 0.814072), ('L', 0.2180424, 0.814072), ('L', 0.2180424, 0.7700947), ('L', 0.2279068, 0.7700947), ('L', 0.2279068, 0.7041288), ('L', 0.2377713, 0.7041288), ('L', 0.2377713, 0.814072), ('L', 0.2476357, 0.814072), ('L', 0.2476357, 0.8360606), ('L', 0.2673645, 0.8360606), ('L', 0.2673645, 0.814072), ('L', 0.2772289, 0.814072), ('L', 0.2772289, 0.6821402), ('L', 0.2673645, 0.6821402), ('L', 0.2673645, 0.5941856), ('L', 0.2575001, 0.5941856), ('L', 0.2575001, 0.572197), ('L', 0.2279068, 0.572197), ('L', 0.2279068, 0.5941856), ('L', 0.2180424, 0.5941856), ('L', 0.2180424, 0.6381629), ('L', 0.208178, 0.6381629), ('L', 0.208178, 0.7041288), ('L', 0.1983136, 0.7041288), ('L', 0.1983136, 0.5941856), ('L', 0.1884492, 0.5941856), ('L', 0.1884492, 0.572197), ('L', 0.1687204, 0.572197), ('L', 0.1687204, 0.5941856), ('L', 0.158856, 0.5941856), ('L', 0.158856, 0.7261174), ('L', 0.1687204, 0.7261174), ('L', 0.1687204, 0.814072), ('Z',)], (161, 178, 172))
        art.path([('M', 0.3166865, 0.814072), ('L', 0.3166865, 0.8360606), ('L', 0.3364154, 0.8360606), ('L', 0.3364154, 0.814072), ('L', 0.3462798, 0.814072), ('L', 0.3462798, 0.7481061), ('L', 0.3364154, 0.7481061), ('L', 0.3364154, 0.7041288), ('L', 0.3265509, 0.7041288), ('L', 0.3265509, 0.6601515), ('L', 0.3462798, 0.6601515), ('L', 0.3462798, 0.6381629), ('L', 0.3561442, 0.6381629), ('L', 0.3561442, 0.5941856), ('L', 0.3462798, 0.5941856), ('L', 0.3462798, 0.572197), ('L', 0.2969577, 0.572197), ('L', 0.2969577, 0.5941856), ('L', 0.2870933, 0.5941856), ('L', 0.2870933, 0.7041288), ('L', 0.2969577, 0.7041288), ('L', 0.2969577, 0.7700947), ('L', 0.3068221, 0.7700947), ('L', 0.3068221, 0.814072), ('Z',)], (161, 178, 172))
        art.path([('M', 0.375873, 0.814072), ('L', 0.375873, 0.8360606), ('L', 0.3956018, 0.8360606), ('L', 0.3956018, 0.814072), ('L', 0.4054662, 0.814072), ('L', 0.4054662, 0.6821402), ('L', 0.4153306, 0.6821402), ('L', 0.4153306, 0.5941856), ('L', 0.4054662, 0.5941856), ('L', 0.4054662, 0.572197), ('L', 0.375873, 0.572197), ('L', 0.375873, 0.5941856), ('L', 0.3660086, 0.5941856), ('L', 0.3660086, 0.814072), ('Z',)], (161, 178, 172))
        art.path([('M', 0.4449239, 0.814072), ('L', 0.4449239, 0.8360606), ('L', 0.4745171, 0.8360606), ('L', 0.4745171, 0.814072), ('L', 0.4843815, 0.814072), ('L', 0.4843815, 0.7920833), ('L', 0.4942459, 0.7920833), ('L', 0.4942459, 0.814072), ('L', 0.5041103, 0.814072), ('L', 0.5041103, 0.8360606), ('L', 0.5238391, 0.8360606), ('L', 0.5238391, 0.814072), ('L', 0.5337035, 0.814072), ('L', 0.5337035, 0.7700947), ('L', 0.543568, 0.7700947), ('L', 0.543568, 0.6821402), ('L', 0.5534324, 0.6821402), ('L', 0.5534324, 0.5941856), ('L', 0.543568, 0.5941856), ('L', 0.543568, 0.572197), ('L', 0.5238391, 0.572197), ('L', 0.5238391, 0.5941856), ('L', 0.5139747, 0.5941856), ('L', 0.5139747, 0.7041288), ('L', 0.5041103, 0.7041288), ('L', 0.5041103, 0.6821402), ('L', 0.4843815, 0.6821402), ('L', 0.4843815, 0.7041288), ('L', 0.4745171, 0.7041288), ('L', 0.4745171, 0.7261174), ('L', 0.4646527, 0.7261174), ('L', 0.4646527, 0.6601515), ('L', 0.4745171, 0.6601515), ('L', 0.4745171, 0.5941856), ('L', 0.4646527, 0.5941856), ('L', 0.4646527, 0.572197), ('L', 0.4350594, 0.572197), ('L', 0.4350594, 0.5941856), ('L', 0.425195, 0.5941856), ('L', 0.425195, 0.7261174), ('L', 0.4350594, 0.7261174), ('L', 0.4350594, 0.814072), ('Z',)], (161, 178, 172))
        art.path([('M', 0.5731612, 0.814072), ('L', 0.5731612, 0.8360606), ('L', 0.59289, 0.8360606), ('L', 0.59289, 0.814072), ('L', 0.6027544, 0.814072), ('L', 0.6027544, 0.6821402), ('L', 0.6126188, 0.6821402), ('L', 0.6126188, 0.5941856), ('L', 0.6027544, 0.5941856), ('L', 0.6027544, 0.572197), ('L', 0.5731612, 0.572197), ('L', 0.5731612, 0.5941856), ('L', 0.5632968, 0.5941856), ('L', 0.5632968, 0.814072), ('Z',)], (161, 178, 172))
        art.path([('M', 0.6520765, 0.814072), ('L', 0.6520765, 0.8360606), ('L', 0.7211273, 0.8360606), ('L', 0.7211273, 0.814072), ('L', 0.7309917, 0.814072), ('L', 0.7309917, 0.7700947), ('L', 0.7211273, 0.7700947), ('L', 0.7211273, 0.7481061), ('L', 0.7013985, 0.7481061), ('L', 0.7013985, 0.6601515), ('L', 0.7112629, 0.6601515), ('L', 0.7112629, 0.5941856), ('L', 0.7013985, 0.5941856), ('L', 0.7013985, 0.572197), ('L', 0.6718053, 0.572197), ('L', 0.6718053, 0.6161742), ('L', 0.6619409, 0.6161742), ('L', 0.6619409, 0.7261174), ('L', 0.6520765, 0.7261174), ('L', 0.6520765, 0.7041288), ('L', 0.6323476, 0.7041288), ('L', 0.6323476, 0.7261174), ('L', 0.6224832, 0.7261174), ('L', 0.6224832, 0.7920833), ('L', 0.6323476, 0.7920833), ('L', 0.6323476, 0.814072), ('Z',)], (161, 178, 172))
        art.path([('M', 0.7704494, 0.814072), ('L', 0.7704494, 0.8360606), ('L', 0.8296358, 0.8360606), ('L', 0.8296358, 0.814072), ('L', 0.8395003, 0.814072), ('L', 0.8395003, 0.7700947), ('L', 0.8296358, 0.7700947), ('L', 0.8296358, 0.7481061), ('L', 0.7901782, 0.7481061), ('L', 0.7901782, 0.7261174), ('L', 0.8197714, 0.7261174), ('L', 0.8197714, 0.6821402), ('L', 0.809907, 0.6821402), ('L', 0.809907, 0.6601515), ('L', 0.7803138, 0.6601515), ('L', 0.7803138, 0.6381629), ('L', 0.8296358, 0.6381629), ('L', 0.8296358, 0.5941856), ('L', 0.8197714, 0.5941856), ('L', 0.8197714, 0.572197), ('L', 0.7507206, 0.572197), ('L', 0.7507206, 0.5941856), ('L', 0.7408562, 0.5941856), ('L', 0.7408562, 0.7041288), ('L', 0.7507206, 0.7041288), ('L', 0.7507206, 0.7700947), ('L', 0.760585, 0.7700947), ('L', 0.760585, 0.814072), ('Z',)], (161, 178, 172))
        art.path([('M', 0.8592291, 0.814072), ('L', 0.8592291, 0.8360606), ('L', 0.9184155, 0.8360606), ('L', 0.9184155, 0.814072), ('L', 0.9381444, 0.814072), ('L', 0.9381444, 0.7920833), ('L', 0.9480088, 0.7920833), ('L', 0.9480088, 0.7481061), ('L', 0.9578732, 0.7481061), ('L', 0.9578732, 0.6161742), ('L', 0.9480088, 0.6161742), ('L', 0.9480088, 0.5941856), ('L', 0.9381444, 0.5941856), ('L', 0.9381444, 0.572197), ('L', 0.8592291, 0.572197), ('L', 0.8592291, 0.6601515), ('L', 0.8493647, 0.6601515), ('L', 0.8493647, 0.814072), ('Z',), ('M', 0.9085511, 0.7481061), ('L', 0.8888223, 0.7481061), ('L', 0.8888223, 0.6821402), ('L', 0.8986867, 0.6821402), ('L', 0.8986867, 0.6601515), ('L', 0.9085511, 0.6601515), ('L', 0.9085511, 0.6821402), ('L', 0.9184155, 0.6821402), ('L', 0.9184155, 0.7261174), ('L', 0.9085511, 0.7261174), ('Z',)], (161, 178, 172))
        art.path([('M', 0.06037378, 0.4418276), ('L', 0.06037378, 0.4598815), ('L', 0.07442309, 0.4598815), ('L', 0.07442309, 0.4418276), ('L', 0.08144774, 0.4418276), ('L', 0.08144774, 0.3876659), ('L', 0.07442309, 0.3876659), ('L', 0.07442309, 0.3515581), ('L', 0.06739844, 0.3515581), ('L', 0.06739844, 0.3154503), ('L', 0.08144774, 0.3154503), ('L', 0.08144774, 0.2973964), ('L', 0.0884724, 0.2973964), ('L', 0.0884724, 0.2612886), ('L', 0.08144774, 0.2612886), ('L', 0.08144774, 0.2432348), ('L', 0.04632447, 0.2432348), ('L', 0.04632447, 0.2612886), ('L', 0.03929982, 0.2612886), ('L', 0.03929982, 0.3515581), ('L', 0.04632447, 0.3515581), ('L', 0.04632447, 0.4057198), ('L', 0.05334913, 0.4057198), ('L', 0.05334913, 0.4418276), ('Z',)], (161, 178, 172))
        art.path([('M', 0.1306203, 0.4418276), ('L', 0.1306203, 0.4598815), ('L', 0.1587189, 0.4598815), ('L', 0.1587189, 0.4418276), ('L', 0.1657436, 0.4418276), ('L', 0.1657436, 0.4057198), ('L', 0.1727682, 0.4057198), ('L', 0.1727682, 0.2612886), ('L', 0.1657436, 0.2612886), ('L', 0.1657436, 0.2432348), ('L', 0.1516943, 0.2432348), ('L', 0.1516943, 0.2612886), ('L', 0.1446696, 0.2612886), ('L', 0.1446696, 0.2793425), ('L', 0.137645, 0.2793425), ('L', 0.137645, 0.2973964), ('L', 0.1235957, 0.2973964), ('L', 0.1235957, 0.2793425), ('L', 0.116571, 0.2793425), ('L', 0.116571, 0.2612886), ('L', 0.1025217, 0.2612886), ('L', 0.1025217, 0.2793425), ('L', 0.09549705, 0.2793425), ('L', 0.09549705, 0.3335042), ('L', 0.1025217, 0.3335042), ('L', 0.1025217, 0.369612), ('L', 0.1095464, 0.369612), ('L', 0.1095464, 0.4057198), ('L', 0.116571, 0.4057198), ('L', 0.116571, 0.4237737), ('L', 0.1235957, 0.4237737), ('L', 0.1235957, 0.4418276), ('Z',), ('M', 0.1516943, 0.3876659), ('L', 0.137645, 0.3876659), ('L', 0.137645, 0.369612), ('L', 0.1306203, 0.369612), ('L', 0.1306203, 0.3515581), ('L', 0.1446696, 0.3515581), ('L', 0.1446696, 0.3335042), ('L', 0.1516943, 0.3335042), ('Z',)], (161, 178, 172))
        art.path([('M', 0.2008669, 0.4418276), ('L', 0.2008669, 0.4598815), ('L', 0.2289655, 0.4598815), ('L', 0.2289655, 0.4418276), ('L', 0.2430148, 0.4418276), ('L', 0.2430148, 0.4237737), ('L', 0.2500394, 0.4237737), ('L', 0.2500394, 0.369612), ('L', 0.2430148, 0.369612), ('L', 0.2430148, 0.3515581), ('L', 0.2500394, 0.3515581), ('L', 0.2500394, 0.3335042), ('L', 0.2570641, 0.3335042), ('L', 0.2570641, 0.2612886), ('L', 0.2430148, 0.2612886), ('L', 0.2430148, 0.2432348), ('L', 0.1868176, 0.2432348), ('L', 0.1868176, 0.2612886), ('L', 0.1797929, 0.2612886), ('L', 0.1797929, 0.3515581), ('L', 0.1868176, 0.3515581), ('L', 0.1868176, 0.4057198), ('L', 0.1938422, 0.4057198), ('L', 0.1938422, 0.4418276), ('Z',), ('M', 0.2219408, 0.4057198), ('L', 0.2149162, 0.4057198), ('L', 0.2149162, 0.3876659), ('L', 0.2078915, 0.3876659), ('L', 0.2078915, 0.369612), ('L', 0.2219408, 0.369612), ('Z',), ('M', 0.2219408, 0.3335042), ('L', 0.2078915, 0.3335042), ('L', 0.2078915, 0.2973964), ('L', 0.2219408, 0.2973964), ('Z',)], (161, 178, 172))
        art.path([('M', 0.2921874, 0.4418276), ('L', 0.2921874, 0.4598815), ('L', 0.3132613, 0.4598815), ('L', 0.3132613, 0.4418276), ('L', 0.3273106, 0.4418276), ('L', 0.3273106, 0.4237737), ('L', 0.3343353, 0.4237737), ('L', 0.3343353, 0.3876659), ('L', 0.3413599, 0.3876659), ('L', 0.3413599, 0.2973964), ('L', 0.3343353, 0.2973964), ('L', 0.3343353, 0.2612886), ('L', 0.320286, 0.2612886), ('L', 0.320286, 0.2432348), ('L', 0.2851627, 0.2432348), ('L', 0.2851627, 0.2612886), ('L', 0.2711134, 0.2612886), ('L', 0.2711134, 0.2973964), ('L', 0.2640887, 0.2973964), ('L', 0.2640887, 0.3876659), ('L', 0.2711134, 0.3876659), ('L', 0.2711134, 0.4237737), ('L', 0.2781381, 0.4237737), ('L', 0.2781381, 0.4418276), ('Z',), ('M', 0.3062367, 0.4057198), ('L', 0.2921874, 0.4057198), ('L', 0.2921874, 0.3876659), ('L', 0.2851627, 0.3876659), ('L', 0.2851627, 0.3515581), ('L', 0.2921874, 0.3515581), ('L', 0.2921874, 0.3335042), ('L', 0.3062367, 0.3335042), ('L', 0.3062367, 0.3515581), ('L', 0.3132613, 0.3515581), ('L', 0.3132613, 0.3876659), ('L', 0.3062367, 0.3876659), ('Z',)], (161, 178, 172))
        art.path([('M', 0.3694586, 0.4418276), ('L', 0.3694586, 0.4598815), ('L', 0.4116065, 0.4598815), ('L', 0.4116065, 0.4418276), ('L', 0.4186311, 0.4418276), ('L', 0.4186311, 0.4237737), ('L', 0.4256558, 0.4237737), ('L', 0.4256558, 0.3515581), ('L', 0.4186311, 0.3515581), ('L', 0.4186311, 0.3335042), ('L', 0.4116065, 0.3335042), ('L', 0.4116065, 0.3154503), ('L', 0.4186311, 0.3154503), ('L', 0.4186311, 0.2973964), ('L', 0.4256558, 0.2973964), ('L', 0.4256558, 0.2612886), ('L', 0.4186311, 0.2612886), ('L', 0.4186311, 0.2432348), ('L', 0.3975572, 0.2432348), ('L', 0.3975572, 0.2612886), ('L', 0.3905325, 0.2612886), ('L', 0.3905325, 0.2793425), ('L', 0.3835079, 0.2793425), ('L', 0.3835079, 0.2973964), ('L', 0.3764832, 0.2973964), ('L', 0.3764832, 0.2612886), ('L', 0.3694586, 0.2612886), ('L', 0.3694586, 0.2432348), ('L', 0.3554092, 0.2432348), ('L', 0.3554092, 0.2612886), ('L', 0.3483846, 0.2612886), ('L', 0.3483846, 0.3515581), ('L', 0.3554092, 0.3515581), ('L', 0.3554092, 0.4057198), ('L', 0.3624339, 0.4057198), ('L', 0.3624339, 0.4418276), ('Z',), ('M', 0.3975572, 0.4057198), ('L', 0.3835079, 0.4057198), ('L', 0.3835079, 0.3876659), ('L', 0.3764832, 0.3876659), ('L', 0.3764832, 0.3515581), ('L', 0.3905325, 0.3515581), ('L', 0.3905325, 0.369612), ('L', 0.3975572, 0.369612), ('Z',)], (161, 178, 172))
        art.path([('M', 0.4678037, 0.4418276), ('L', 0.4678037, 0.4598815), ('L', 0.4959023, 0.4598815), ('L', 0.4959023, 0.4418276), ('L', 0.502927, 0.4418276), ('L', 0.502927, 0.4057198), ('L', 0.5099516, 0.4057198), ('L', 0.5099516, 0.2612886), ('L', 0.502927, 0.2612886), ('L', 0.502927, 0.2432348), ('L', 0.4888777, 0.2432348), ('L', 0.4888777, 0.2612886), ('L', 0.481853, 0.2612886), ('L', 0.481853, 0.2793425), ('L', 0.4748284, 0.2793425), ('L', 0.4748284, 0.2973964), ('L', 0.4607791, 0.2973964), ('L', 0.4607791, 0.2793425), ('L', 0.4537544, 0.2793425), ('L', 0.4537544, 0.2612886), ('L', 0.4397051, 0.2612886), ('L', 0.4397051, 0.2793425), ('L', 0.4326804, 0.2793425), ('L', 0.4326804, 0.3335042), ('L', 0.4397051, 0.3335042), ('L', 0.4397051, 0.369612), ('L', 0.4467298, 0.369612), ('L', 0.4467298, 0.4057198), ('L', 0.4537544, 0.4057198), ('L', 0.4537544, 0.4237737), ('L', 0.4607791, 0.4237737), ('L', 0.4607791, 0.4418276), ('Z',), ('M', 0.4888777, 0.3876659), ('L', 0.4748284, 0.3876659), ('L', 0.4748284, 0.369612), ('L', 0.4678037, 0.369612), ('L', 0.4678037, 0.3515581), ('L', 0.481853, 0.3515581), ('L', 0.481853, 0.3335042), ('L', 0.4888777, 0.3335042), ('Z',)], (161, 178, 172))
        art.path([('M', 0.5380503, 0.4418276), ('L', 0.5380503, 0.4598815), ('L', 0.5872228, 0.4598815), ('L', 0.5872228, 0.4418276), ('L', 0.5942475, 0.4418276), ('L', 0.5942475, 0.4057198), ('L', 0.5872228, 0.4057198), ('L', 0.5872228, 0.3876659), ('L', 0.5731735, 0.3876659), ('L', 0.5731735, 0.3154503), ('L', 0.5801982, 0.3154503), ('L', 0.5801982, 0.2612886), ('L', 0.5731735, 0.2612886), ('L', 0.5731735, 0.2432348), ('L', 0.5520996, 0.2432348), ('L', 0.5520996, 0.2793425), ('L', 0.5450749, 0.2793425), ('L', 0.5450749, 0.369612), ('L', 0.5380503, 0.369612), ('L', 0.5380503, 0.3515581), ('L', 0.5240009, 0.3515581), ('L', 0.5240009, 0.369612), ('L', 0.5169763, 0.369612), ('L', 0.5169763, 0.4237737), ('L', 0.5240009, 0.4237737), ('L', 0.5240009, 0.4418276), ('Z',)], (161, 178, 172))
        art.path([('M', 0.6293708, 0.4418276), ('L', 0.6293708, 0.4598815), ('L', 0.6504447, 0.4598815), ('L', 0.6504447, 0.4418276), ('L', 0.664494, 0.4418276), ('L', 0.664494, 0.4237737), ('L', 0.6715187, 0.4237737), ('L', 0.6715187, 0.3876659), ('L', 0.6785433, 0.3876659), ('L', 0.6785433, 0.2973964), ('L', 0.6715187, 0.2973964), ('L', 0.6715187, 0.2612886), ('L', 0.6574694, 0.2612886), ('L', 0.6574694, 0.2432348), ('L', 0.6223461, 0.2432348), ('L', 0.6223461, 0.2612886), ('L', 0.6082968, 0.2612886), ('L', 0.6082968, 0.2973964), ('L', 0.6012721, 0.2973964), ('L', 0.6012721, 0.3876659), ('L', 0.6082968, 0.3876659), ('L', 0.6082968, 0.4237737), ('L', 0.6153214, 0.4237737), ('L', 0.6153214, 0.4418276), ('Z',), ('M', 0.6434201, 0.4057198), ('L', 0.6293708, 0.4057198), ('L', 0.6293708, 0.3876659), ('L', 0.6223461, 0.3876659), ('L', 0.6223461, 0.3515581), ('L', 0.6293708, 0.3515581), ('L', 0.6293708, 0.3335042), ('L', 0.6434201, 0.3335042), ('L', 0.6434201, 0.3515581), ('L', 0.6504447, 0.3515581), ('L', 0.6504447, 0.3876659), ('L', 0.6434201, 0.3876659), ('Z',)], (161, 178, 172))
        art.path([('M', 0.7066419, 0.4418276), ('L', 0.7066419, 0.4598815), ('L', 0.7487899, 0.4598815), ('L', 0.7487899, 0.4418276), ('L', 0.7558145, 0.4418276), ('L', 0.7558145, 0.4237737), ('L', 0.7628392, 0.4237737), ('L', 0.7628392, 0.3515581), ('L', 0.7558145, 0.3515581), ('L', 0.7558145, 0.3335042), ('L', 0.7487899, 0.3335042), ('L', 0.7487899, 0.3154503), ('L', 0.7558145, 0.3154503), ('L', 0.7558145, 0.2973964), ('L', 0.7628392, 0.2973964), ('L', 0.7628392, 0.2612886), ('L', 0.7558145, 0.2612886), ('L', 0.7558145, 0.2432348), ('L', 0.7347406, 0.2432348), ('L', 0.7347406, 0.2612886), ('L', 0.7277159, 0.2612886), ('L', 0.7277159, 0.2793425), ('L', 0.7206913, 0.2793425), ('L', 0.7206913, 0.2973964), ('L', 0.7136666, 0.2973964), ('L', 0.7136666, 0.2612886), ('L', 0.7066419, 0.2612886), ('L', 0.7066419, 0.2432348), ('L', 0.6925926, 0.2432348), ('L', 0.6925926, 0.2612886), ('L', 0.685568, 0.2612886), ('L', 0.685568, 0.3515581), ('L', 0.6925926, 0.3515581), ('L', 0.6925926, 0.4057198), ('L', 0.6996173, 0.4057198), ('L', 0.6996173, 0.4418276), ('Z',), ('M', 0.7347406, 0.4057198), ('L', 0.7206913, 0.4057198), ('L', 0.7206913, 0.3876659), ('L', 0.7136666, 0.3876659), ('L', 0.7136666, 0.3515581), ('L', 0.7277159, 0.3515581), ('L', 0.7277159, 0.369612), ('L', 0.7347406, 0.369612), ('Z',)], (161, 178, 172))
        art.path([('M', 0.7768885, 0.4418276), ('L', 0.7768885, 0.4598815), ('L', 0.7909378, 0.4598815), ('L', 0.7909378, 0.4418276), ('L', 0.7979625, 0.4418276), ('L', 0.7979625, 0.3335042), ('L', 0.8049871, 0.3335042), ('L', 0.8049871, 0.2612886), ('L', 0.7979625, 0.2612886), ('L', 0.7979625, 0.2432348), ('L', 0.7768885, 0.2432348), ('L', 0.7768885, 0.2612886), ('L', 0.7698638, 0.2612886), ('L', 0.7698638, 0.4418276), ('Z',)], (161, 178, 172))
        art.path([('M', 0.8330857, 0.4418276), ('L', 0.8330857, 0.4598815), ('L', 0.8752336, 0.4598815), ('L', 0.8752336, 0.4418276), ('L', 0.8822583, 0.4418276), ('L', 0.8822583, 0.4057198), ('L', 0.8752336, 0.4057198), ('L', 0.8752336, 0.3876659), ('L', 0.847135, 0.3876659), ('L', 0.847135, 0.369612), ('L', 0.868209, 0.369612), ('L', 0.868209, 0.3335042), ('L', 0.8611843, 0.3335042), ('L', 0.8611843, 0.3154503), ('L', 0.8401104, 0.3154503), ('L', 0.8401104, 0.2973964), ('L', 0.8752336, 0.2973964), ('L', 0.8752336, 0.2612886), ('L', 0.868209, 0.2612886), ('L', 0.868209, 0.2432348), ('L', 0.8190364, 0.2432348), ('L', 0.8190364, 0.2612886), ('L', 0.8120118, 0.2612886), ('L', 0.8120118, 0.3515581), ('L', 0.8190364, 0.3515581), ('L', 0.8190364, 0.4057198), ('L', 0.8260611, 0.4057198), ('L', 0.8260611, 0.4418276), ('Z',)], (161, 178, 172))
        art.path([('M', 0.9103569, 0.4418276), ('L', 0.9103569, 0.4598815), ('L', 0.9454802, 0.4598815), ('L', 0.9454802, 0.4418276), ('L', 0.9525048, 0.4418276), ('L', 0.9525048, 0.4057198), ('L', 0.9454802, 0.4057198), ('L', 0.9454802, 0.3876659), ('L', 0.9314309, 0.3876659), ('L', 0.9314309, 0.4057198), ('L', 0.9244062, 0.4057198), ('L', 0.9244062, 0.3876659), ('L', 0.9314309, 0.3876659), ('L', 0.9314309, 0.369612), ('L', 0.9454802, 0.369612), ('L', 0.9454802, 0.3515581), ('L', 0.9525048, 0.3515581), ('L', 0.9525048, 0.3335042), ('L', 0.9595295, 0.3335042), ('L', 0.9595295, 0.2793425), ('L', 0.9525048, 0.2793425), ('L', 0.9525048, 0.2612886), ('L', 0.9384555, 0.2612886), ('L', 0.9384555, 0.2432348), ('L', 0.8963076, 0.2432348), ('L', 0.8963076, 0.2612886), ('L', 0.889283, 0.2612886), ('L', 0.889283, 0.3154503), ('L', 0.8963076, 0.3154503), ('L', 0.8963076, 0.3335042), ('L', 0.9103569, 0.3335042), ('L', 0.9103569, 0.3154503), ('L', 0.9244062, 0.3154503), ('L', 0.9244062, 0.3335042), ('L', 0.9103569, 0.3335042), ('L', 0.9103569, 0.3515581), ('L', 0.9033323, 0.3515581), ('L', 0.9033323, 0.369612), ('L', 0.8963076, 0.369612), ('L', 0.8963076, 0.4237737), ('L', 0.9033323, 0.4237737), ('L', 0.9033323, 0.4418276), ('Z',)], (161, 178, 172))


class ArtEnvironmentTVsTvRoomAssetsPart07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 7', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.8928571428571428}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.04, 0.3691429), ('L', 0.1777, 0.4685714), ('L', 0.31, 0.3268857), ('L', 0.2317, 0.22), ('L', 0.0724, 0.2647429), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.005181285)
        art.path([('M', 0.25, 0.5362857), ('L', 0.316, 0.6777143), ('L', 0.433, 0.7342857), ('L', 0.541, 0.6268), ('L', 0.469, 0.4768857), ('L', 0.34, 0.4514286), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.00582605)
        art.path([('M', 0.48, 0.4582857), ('L', 0.6585, 0.5714286), ('L', 0.83, 0.4102), ('L', 0.7285, 0.2885714), ('L', 0.522, 0.3394857), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.006292853)
        art.path([('M', 0.7, 0.6485714), ('L', 0.755, 0.7771429), ('L', 0.8525, 0.8285714), ('L', 0.9425, 0.7308571), ('L', 0.8825, 0.5945714), ('L', 0.775, 0.5714286), ('Z',)], (125, 139, 126), stroke=(29, 44, 45), stroke_width=0.005070926)
        art.path([('M', 0.21, 0.28), ('L', 0.3579, 0.3485714), ('L', 0.5, 0.2508571), ('L', 0.4159, 0.1771429), ('L', 0.2448, 0.208), ('Z',)], (59, 75, 73), stroke=(29, 44, 45), stroke_width=0.00445934)
        art.path([('M', 0.73, 0.2225714), ('L', 0.7828, 0.3125714), ('L', 0.8764, 0.3485714), ('L', 0.9628, 0.2801714), ('L', 0.9052, 0.1847714), ('L', 0.802, 0.1685714), ('Z',)], (82, 99, 94), stroke=(29, 44, 45), stroke_width=0.004156922)


class ArtEnvironmentTVsTvRoomAssetsPart08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 8', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.4390243902439024}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03389831, 0.5156098), ('Q', 0.2237288, 0.7658537, 0.3850847, 0.5804878), ('Q', 0.5749153, 0.9512195, 0.7172881, 0.5897561), ('Q', 0.9830508, 0.682439, 0.9545763, 0.3765854), ('Q', 0.7552542, 0.1819512, 0.5654237, 0.3580488), ('Q', 0.299661, 0.02439024, 0.1952542, 0.3765854), ('Z',)], (120, 37, 42))


class ArtEnvironmentTVsTvRoomAssetsPart09(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 9', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.32}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07352273, 0.9604), ('L', 0.9302652, 0.9604), ('C', 0.9632767, 0.9604, 0.9900379, 0.9340743, 0.9900379, 0.9016), ('L', 0.9900379, 0.0784), ('C', 0.9900379, 0.04592566, 0.9632767, 0.0196, 0.9302652, 0.0196), ('L', 0.07352273, 0.0196), ('C', 0.04051116, 0.0196, 0.01375, 0.04592566, 0.01375, 0.0784), ('L', 0.01375, 0.9016), ('C', 0.01375, 0.9340743, 0.04051116, 0.9604, 0.07352273, 0.9604), ('Z',)], (34, 46, 48), stroke=(17, 27, 32), stroke_width=0.01976146)
        art.path([('M', 0.09344697, 0.9212), ('L', 0.9003788, 0.9212), ('C', 0.9223865, 0.9212, 0.9402273, 0.9036496, 0.9402273, 0.882), ('L', 0.9402273, 0.1176), ('C', 0.9402273, 0.09595044, 0.9223865, 0.0784, 0.9003788, 0.0784), ('L', 0.09344697, 0.0784), ('C', 0.07143926, 0.0784, 0.05359848, 0.09595044, 0.05359848, 0.1176), ('L', 0.05359848, 0.882), ('C', 0.05359848, 0.9036496, 0.07143926, 0.9212, 0.09344697, 0.9212), ('Z',)], (84, 99, 101), stroke=(121, 130, 122), stroke_width=0.009880728)
        art.path([('M', 0.1432576, 0.8722), ('L', 0.7708712, 0.8722), ('C', 0.7928789, 0.8722, 0.8107197, 0.8546496, 0.8107197, 0.833), ('L', 0.8107197, 0.1764), ('C', 0.8107197, 0.1547504, 0.7928789, 0.1372, 0.7708712, 0.1372), ('L', 0.1432576, 0.1372), ('C', 0.1212499, 0.1372, 0.1034091, 0.1547504, 0.1034091, 0.1764), ('L', 0.1034091, 0.833), ('C', 0.1034091, 0.8546496, 0.1212499, 0.8722, 0.1432576, 0.8722), ('Z',)], (20, 41, 51), stroke=(21, 34, 42), stroke_width=0.01976146)
        art.ellipse(0.8804545, 0.735, 0.01992424, 0.0196, (155, 161, 138))
        art.ellipse(0.8804545, 0.539, 0.01992424, 0.0196, (155, 161, 138))
        art.ellipse(0.8804545, 0.343, 0.01992424, 0.0196, (155, 161, 138))
        art.path([('M', 0.4122348, 0.5586), ('L', 0.3126136, 0.735), ('L', 0.2428788, 0.8722)], (130, 151, 148), fill=False, stroke_width=0.007904582)
        art.path([('M', 0.4122348, 0.5586), ('L', 0.5815909, 0.7644), ('L', 0.7011364, 0.8624)], (130, 151, 148), fill=False, stroke_width=0.007904582)
        art.path([('M', 0.4122348, 0.5586), ('L', 0.67125, 0.5292), ('L', 0.8107197, 0.3528)], (130, 151, 148), fill=False, stroke_width=0.007904582)
        art.path([('M', 0.4122348, 0.5586), ('L', 0.2827273, 0.3528), ('L', 0.2030303, 0.1568)], (130, 151, 148), fill=False, stroke_width=0.007904582)
        art.path([('M', 0.4122348, 0.5586), ('L', 0.1432576, 0.637)], (130, 151, 148), fill=False, stroke_width=0.007904582)
        art.path([('M', 0.4122348, 0.5586), ('L', 0.5018939, 0.1666)], (130, 151, 148), fill=False, stroke_width=0.007904582)
        art.path([('M', 0.2030303, 0.6762), ('L', 0.3225758, 0.6468), ('L', 0.3723864, 0.735), ('M', 0.2926894, 0.4214), ('L', 0.4620455, 0.4018), ('L', 0.591553, 0.539), ('M', 0.5118561, 0.6566), ('L', 0.6314015, 0.6174), ('L', 0.6911742, 0.6958)], (130, 151, 148), fill=False, stroke_width=0.007904582)


class ArtEnvironmentTVsTvRoomAssetsPart10(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 10', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9240506329113924}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.04109589, 0.5165823), ('Q', 0.2219178, 0.7797468, 0.3756164, 0.5848101), ('Q', 0.5564384, 0.9746835, 0.6920548, 0.594557), ('Q', 0.9452055, 0.6920253, 0.9180822, 0.3703797), ('Q', 0.7282192, 0.1656962, 0.5473973, 0.3508861), ('Q', 0.2942466, 0, 0.1947945, 0.3703797), ('Z',)], (120, 37, 42))


class ArtEnvironmentTVsTvRoomAssetsPart11(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 11', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.4567901234567901}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.02702703, 0.522716), ('Q', 0.2108108, 0.782716, 0.367027, 0.5901235), ('Q', 0.5508108, 0.9753086, 0.6886486, 0.5997531), ('Q', 0.9459459, 0.6960494, 0.9183784, 0.3782716), ('Q', 0.7254054, 0.1760494, 0.5416216, 0.3590123), ('Q', 0.2843243, 0.01234568, 0.1832432, 0.3782716), ('Z',)], (120, 37, 42))


class ArtEnvironmentTVsTvRoomAssetsPart12(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\TVs\\tv room assets / 12', 'source': 'Environment/TVs/tv room assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.4080717488789238}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07296178, 0.98), ('L', 0.9302229, 0.98), ('C', 0.9632545, 0.98, 0.9900318, 0.9531371, 0.9900318, 0.92), ('L', 0.9900318, 0.08), ('C', 0.9900318, 0.04686292, 0.9632545, 0.02, 0.9302229, 0.02), ('L', 0.07296178, 0.02), ('C', 0.03993023, 0.02, 0.01315287, 0.04686292, 0.01315287, 0.08), ('L', 0.01315287, 0.92), ('C', 0.01315287, 0.9531371, 0.03993023, 0.98, 0.07296178, 0.98), ('Z',)], (34, 46, 48), stroke=(17, 27, 32), stroke_width=0.01996813)
        art.path([('M', 0.09289809, 0.94), ('L', 0.9003185, 0.94), ('C', 0.9223395, 0.94, 0.9401911, 0.9220914, 0.9401911, 0.9), ('L', 0.9401911, 0.12), ('C', 0.9401911, 0.09790861, 0.9223395, 0.08, 0.9003185, 0.08), ('L', 0.09289809, 0.08), ('C', 0.07087705, 0.08, 0.05302548, 0.09790861, 0.05302548, 0.12), ('L', 0.05302548, 0.9), ('C', 0.05302548, 0.9220914, 0.07087705, 0.94, 0.09289809, 0.94), ('Z',)], (84, 99, 101), stroke=(121, 130, 122), stroke_width=0.009984064)
        art.path([('M', 0.1427389, 0.89), ('L', 0.7707325, 0.89), ('C', 0.7927535, 0.89, 0.8106051, 0.8720914, 0.8106051, 0.85), ('L', 0.8106051, 0.18), ('C', 0.8106051, 0.1579086, 0.7927535, 0.14, 0.7707325, 0.14), ('L', 0.1427389, 0.14), ('C', 0.1207178, 0.14, 0.1028662, 0.1579086, 0.1028662, 0.18), ('L', 0.1028662, 0.85), ('C', 0.1028662, 0.8720914, 0.1207178, 0.89, 0.1427389, 0.89), ('Z',)], (20, 41, 51), stroke=(21, 34, 42), stroke_width=0.01996813)
        art.ellipse(0.8803822, 0.75, 0.01993631, 0.02, (155, 161, 138))
        art.ellipse(0.8803822, 0.55, 0.01993631, 0.02, (155, 161, 138))
        art.ellipse(0.8803822, 0.35, 0.01993631, 0.02, (155, 161, 138))


class ArtEnvironmentVegetationBush(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\bush', 'source': 'Environment/Vegetation/bush.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.4256756756756757}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.1459716, 0), ('Q', 0.2210427, 0.4, 0.1741232, 0.95), ('Q', 0.3148815, 0.83, 0.2679621, 0.33), ('L', 0.2210427, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2210427, 0.67), ('Q', -0.07924171, 0.92, -0.06047393, 0.77), ('Q', 0.06151659, 0.69, 0.2210427, 0.67), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2210427, 0.48), ('Q', -0.07924171, 0.73, -0.06047393, 0.58), ('Q', 0.06151659, 0.5, 0.2210427, 0.48), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2210427, 0.31), ('Q', -0.07924171, 0.56, -0.06047393, 0.41), ('Q', 0.06151659, 0.33, 0.2210427, 0.31), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2210427, 0.67), ('Q', 0.3711848, 0.92, 0.3524171, 0.77), ('Q', 0.2304265, 0.69, 0.2210427, 0.67), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2210427, 0.48), ('Q', 0.3711848, 0.73, 0.3524171, 0.58), ('Q', 0.2304265, 0.5, 0.2210427, 0.48), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2210427, 0.31), ('Q', 0.3711848, 0.56, 0.3524171, 0.41), ('Q', 0.2304265, 0.33, 0.2210427, 0.31), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2585782, 0), ('Q', 0.3336493, 0.4, 0.2867299, 0.72), ('Q', 0.4274882, 0.6, 0.3805687, 0.33), ('L', 0.3336493, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3336493, 0.44), ('Q', 0.03336493, 0.69, 0.0521327, 0.54), ('Q', 0.1741232, 0.46, 0.3336493, 0.44), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3336493, 0.25), ('Q', 0.03336493, 0.5, 0.0521327, 0.35), ('Q', 0.1741232, 0.27, 0.3336493, 0.25), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3336493, 0.08), ('Q', 0.03336493, 0.33, 0.0521327, 0.18), ('Q', 0.1741232, 0.1, 0.3336493, 0.08), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3336493, 0.44), ('Q', 0.4837915, 0.69, 0.4650237, 0.54), ('Q', 0.3430332, 0.46, 0.3336493, 0.44), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3336493, 0.25), ('Q', 0.4837915, 0.5, 0.4650237, 0.35), ('Q', 0.3430332, 0.27, 0.3336493, 0.25), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3336493, 0.08), ('Q', 0.4837915, 0.33, 0.4650237, 0.18), ('Q', 0.3430332, 0.1, 0.3336493, 0.08), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3711848, 0), ('Q', 0.4462559, 0.4, 0.3993365, 0.87), ('Q', 0.5400948, 0.75, 0.4931754, 0.33), ('L', 0.4462559, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4462559, 0.59), ('Q', 0.1459716, 0.84, 0.1647393, 0.69), ('Q', 0.2867299, 0.61, 0.4462559, 0.59), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4462559, 0.4), ('Q', 0.1459716, 0.65, 0.1647393, 0.5), ('Q', 0.2867299, 0.42, 0.4462559, 0.4), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4462559, 0.23), ('Q', 0.1459716, 0.48, 0.1647393, 0.33), ('Q', 0.2867299, 0.25, 0.4462559, 0.23), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4462559, 0.59), ('Q', 0.5963981, 0.84, 0.5776303, 0.69), ('Q', 0.4556398, 0.61, 0.4462559, 0.59), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4462559, 0.4), ('Q', 0.5963981, 0.65, 0.5776303, 0.5), ('Q', 0.4556398, 0.42, 0.4462559, 0.4), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4462559, 0.23), ('Q', 0.5963981, 0.48, 0.5776303, 0.33), ('Q', 0.4556398, 0.25, 0.4462559, 0.23), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4837915, 0), ('Q', 0.5588626, 0.4, 0.5119431, 0.64), ('Q', 0.6527014, 0.52, 0.605782, 0.33), ('L', 0.5588626, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5588626, 0.36), ('Q', 0.2585782, 0.61, 0.277346, 0.46), ('Q', 0.3993365, 0.38, 0.5588626, 0.36), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5588626, 0.17), ('Q', 0.2585782, 0.42, 0.277346, 0.27), ('Q', 0.3993365, 0.19, 0.5588626, 0.17), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5588626, 0), ('Q', 0.2585782, 0.25, 0.277346, 0.1), ('Q', 0.3993365, 0.02, 0.5588626, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5588626, 0.36), ('Q', 0.7090047, 0.61, 0.690237, 0.46), ('Q', 0.5682464, 0.38, 0.5588626, 0.36), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5588626, 0.17), ('Q', 0.7090047, 0.42, 0.690237, 0.27), ('Q', 0.5682464, 0.19, 0.5588626, 0.17), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5588626, 0), ('Q', 0.7090047, 0.25, 0.690237, 0.1), ('Q', 0.5682464, 0.02, 0.5588626, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5963981, 0), ('Q', 0.6714692, 0.4, 0.6245498, 0.79), ('Q', 0.7653081, 0.67, 0.7183886, 0.33), ('L', 0.6714692, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.6714692, 0.51), ('Q', 0.3711848, 0.76, 0.3899526, 0.61), ('Q', 0.5119431, 0.53, 0.6714692, 0.51), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.6714692, 0.32), ('Q', 0.3711848, 0.57, 0.3899526, 0.42), ('Q', 0.5119431, 0.34, 0.6714692, 0.32), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.6714692, 0.15), ('Q', 0.3711848, 0.4, 0.3899526, 0.25), ('Q', 0.5119431, 0.17, 0.6714692, 0.15), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.6714692, 0.51), ('Q', 0.8216114, 0.76, 0.8028436, 0.61), ('Q', 0.6808531, 0.53, 0.6714692, 0.51), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.6714692, 0.32), ('Q', 0.8216114, 0.57, 0.8028436, 0.42), ('Q', 0.6808531, 0.34, 0.6714692, 0.32), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.6714692, 0.15), ('Q', 0.8216114, 0.4, 0.8028436, 0.25), ('Q', 0.6808531, 0.17, 0.6714692, 0.15), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.7090047, 0), ('Q', 0.7840758, 0.4, 0.7371564, 0.94), ('Q', 0.8779147, 0.82, 0.8309953, 0.33), ('L', 0.7840758, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.7840758, 0.66), ('Q', 0.4837915, 0.91, 0.5025592, 0.76), ('Q', 0.6245498, 0.68, 0.7840758, 0.66), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.7840758, 0.47), ('Q', 0.4837915, 0.72, 0.5025592, 0.57), ('Q', 0.6245498, 0.49, 0.7840758, 0.47), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.7840758, 0.3), ('Q', 0.4837915, 0.55, 0.5025592, 0.4), ('Q', 0.6245498, 0.32, 0.7840758, 0.3), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.7840758, 0.66), ('Q', 0.934218, 0.91, 0.9154502, 0.76), ('Q', 0.7934597, 0.68, 0.7840758, 0.66), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.7840758, 0.47), ('Q', 0.934218, 0.72, 0.9154502, 0.57), ('Q', 0.7934597, 0.49, 0.7840758, 0.47), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.7840758, 0.3), ('Q', 0.934218, 0.55, 0.9154502, 0.4), ('Q', 0.7934597, 0.32, 0.7840758, 0.3), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.8216114, 0), ('Q', 0.8966825, 0.4, 0.849763, 0.71), ('Q', 0.9905213, 0.59, 0.9436019, 0.33), ('L', 0.8966825, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.8966825, 0.43), ('Q', 0.5963981, 0.68, 0.6151659, 0.53), ('Q', 0.7371564, 0.45, 0.8966825, 0.43), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.8966825, 0.24), ('Q', 0.5963981, 0.49, 0.6151659, 0.34), ('Q', 0.7371564, 0.26, 0.8966825, 0.24), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.8966825, 0.07), ('Q', 0.5963981, 0.32, 0.6151659, 0.17), ('Q', 0.7371564, 0.09, 0.8966825, 0.07), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.8966825, 0.43), ('Q', 1.046825, 0.68, 1.028057, 0.53), ('Q', 0.9060664, 0.45, 0.8966825, 0.43), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.8966825, 0.24), ('Q', 1.046825, 0.49, 1.028057, 0.34), ('Q', 0.9060664, 0.26, 0.8966825, 0.24), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.8966825, 0.07), ('Q', 1.046825, 0.32, 1.028057, 0.17), ('Q', 0.9060664, 0.09, 0.8966825, 0.07), ('Z',)], (82, 125, 50), gradient=gradient_1)


class ArtEnvironmentVegetationLogBack(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\log_back', 'source': 'Environment/Vegetation/log_back.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.853932584269663}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.path([('M', 0.06181818, 0.8876404), ('L', 0.1421818, 0.8876404), ('L', 0.1875152, 0.7683146), ('L', 0.204, 0.5097753), ('L', 0.1689697, 0.284382), ('L', 0.1174545, 0.2247191), ('L', 0.04327273, 0.284382), ('L', 0, 0.4434831), ('L', 0, 0.7152809), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(59, 48, 35), stroke_width=0.005913553)
        art.path([('M', 0.06387879, 0.7550562), ('Q', 0.1339394, 0.8213483, 0.1607273, 0.6489888), ('L', 0.1586667, 0.3838202), ('L', 0.1030303, 0.284382), ('L', 0.04533333, 0.4169663), ('L', 0.04327273, 0.6489888), ('Z',)], (24, 31, 26))
        art.path([('M', 0.0350303, 0.7417978), ('L', 0.05563636, 0.7683146), ('M', 0.1339394, 0.8346067), ('L', 0.1648485, 0.748427)], (173, 148, 101), fill=False, stroke_width=0.007391941)


class ArtEnvironmentVegetationLogFront(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\log_front', 'source': 'Environment/Vegetation/log_front.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.853932584269663}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.path([('M', 0.00969697, 0.8606742), ('Q', 0.06787879, 0.9213483, 0.1648485, 0.8876404), ('L', 0.9406061, 0.9011236), ('L', 0.969697, 0.3280899), ('L', 0.8921212, 0.2539326), ('L', 0.05818182, 0.2808989), ('L', 0.03878788, 0.3685393), ('L', 0.1648485, 0.4089888), ('L', 0.1745455, 0.6786517), ('L', 0.03878788, 0.7191011), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(60, 48, 36), stroke_width=0.01131949)
        art.path([('M', 0, 0.705618), ('L', 0.1745455, 0.6921348), ('L', 0.1745455, 0.4089888), ('L', 0.01939394, 0.3752809), ('Z',)], (25, 37, 29))
        art.path([('M', 0.1357576, 0.8606742), ('L', 0.9212121, 0.8674157), ('M', 0.2230303, 0.7730337), ('Q', 0.5236364, 0.8134831, 0.8727273, 0.752809), ('M', 0.2327273, 0.3820225), ('Q', 0.5721212, 0.3348315, 0.9406061, 0.3617978), ('M', 0.3878788, 0.6651685), ('L', 0.5624242, 0.6853933), ('M', 0.6206061, 0.4966292), ('L', 0.8242424, 0.5303371), ('M', 0.1939394, 0.3078652), ('L', 0.3781818, 0.3213483)], (154, 128, 80), fill=False, stroke_width=0.01293655)
        art.path([('M', 0.03878788, 0.705618), ('L', 0.1648485, 0.6651685), ('L', 0.1551515, 0.4359551), ('L', 0.02909091, 0.388764), ('Z',)], (149, 145, 134), 0.3)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 1', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.8153846153846156}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.path([('M', 0, 0.6061538), ('L', 0.55, 0.6652308), ('L', 0.68, 0.9310769), ('L', 0.73, 0.9803077), ('L', 0.75, 0.9015385), ('L', 0.67, 0.6553846), ('L', 0.83, 0.7144615), ('L', 0.88, 0.9409231), ('L', 0.94, 1), ('L', 0.94, 0.8916923), ('L', 0.88, 0.6455385), ('L', 0.99, 0.5175385), ('L', 0.95, 0.36), ('L', 1, 0.1236923), ('L', 0.72, 0.1926154), ('L', 0.6, 0.07446154), ('L', 0.12, 0.1236923), ('L', 0.04, 0.01538462), ('L', 0.08, 0.2910769), ('L', 0, 0.36), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(76, 80, 41), stroke_width=0.009922779)
        art.path([('M', 0.06, 0.5667692), ('L', 0.56, 0.6061538), ('L', 0.65, 0.7538462), ('L', 0.69, 0.744), ('L', 0.65, 0.5470769), ('L', 0.89, 0.6061538), ('L', 0.94, 0.4683077), ('L', 0.82, 0.3895385), ('L', 0.12, 0.3796923), ('Z',)], (100, 117, 53))


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 2', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.893617021276596}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0, 0.8255319), ('Q', 0.16, 1.017021, 0.33, 0.8351064), ('Q', 0.55, 0.3755319, 0.75, 0.2414894), ('Q', 0.89, 0.06914894, 1, 0.4617021), ('L', 0.98, 0.2702128), ('Q', 0.84, -0.06489362, 0.6, 0.193617), ('Q', 0.38, 0.4234043, 0.28, 0.7106383), ('Q', 0.15, 0.9021277, 0, 0.7297872), ('Z',)], (139, 139, 107), stroke=(101, 110, 75), stroke_width=0.009784921)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 3', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.9714285714285715}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0, 0.2268571), ('Q', 0.34, 0.3305714, 0.49, 0.5757143), ('Q', 0.74, 0.7265714, 1, 1), ('L', 0.9, 0.6794286), ('Q', 0.69, 0.2645714, 0.31, 0.06657143), ('L', 0.03, 0.076), ('Z',)], (98, 120, 51), stroke=(75, 98, 46), stroke_width=0.009710083)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 4', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.4067796610169492}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07, 0.04915254), ('Q', 0.03, 0.2261017, 0.12, 0.5111864), ('L', 0.18, 0.5308475), ('L', 0.15, 0.3735593), ('Q', 0.08, 0.1277966, 0.15, 0.07864407), ('Q', 0.27, 0.2752542, 0.35, 0.3244068), ('L', 0.38, 0.2654237), ('L', 0.25, 0.04915254), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005948935)
        art.path([('M', 0.23, 0.01966102), ('Q', 0.19, 0.5013559, 0.28, 0.7864407), ('L', 0.34, 0.8061017), ('L', 0.31, 0.6488136), ('Q', 0.24, 0.4030508, 0.31, 0.07864407), ('Q', 0.43, 0.2752542, 0.51, 0.3244068), ('L', 0.54, 0.2654237), ('L', 0.41, 0.04915254), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005948935)
        art.path([('M', 0.43, 0.02949153), ('Q', 0.39, 0.6979661, 0.48, 0.9830508), ('L', 0.54, 1.002712), ('L', 0.51, 0.8454237), ('Q', 0.44, 0.599661, 0.51, 0.07864407), ('Q', 0.63, 0.2752542, 0.71, 0.3244068), ('L', 0.74, 0.2654237), ('L', 0.61, 0.04915254), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005948935)
        art.path([('M', 0.6, 0.009830508), ('Q', 0.56, 0.3244068, 0.65, 0.6094915), ('L', 0.71, 0.6291525), ('L', 0.68, 0.4718644), ('Q', 0.61, 0.2261017, 0.68, 0.07864407), ('Q', 0.8, 0.2752542, 0.88, 0.3244068), ('L', 0.91, 0.2654237), ('L', 0.78, 0.04915254), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005948935)
        art.path([('M', 0.8, 0.01966102), ('Q', 0.76, 0.1277966, 0.85, 0.4128814), ('L', 0.91, 0.4325424), ('L', 0.88, 0.2752542), ('Q', 0.81, 0.02949153, 0.88, 0.07864407), ('Q', 1, 0.2752542, 1.08, 0.3244068), ('L', 1.11, 0.2654237), ('L', 0.98, 0.04915254), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005948935)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 5', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 5.0344827586206895}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0, 0.6303448), ('Q', 0.13, 0.9748276, 0.31, 0.797931), ('Q', 0.66, 0.09965517, 1, 0.9655172), ('L', 0.98, 0.6862069), ('Q', 0.67, -0.01206897, 0.28, 0.5651724), ('Q', 0.12, 0.8072414, 0, 0.4813793), ('Z',)], (139, 139, 107), stroke=(101, 110, 75), stroke_width=0.009649013)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart06(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 6', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 3.3684210526315788}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0, 0.62), ('Q', 0.354375, 0.26, 0.984375, 0.99), ('L', 0.945, 0.5), ('Q', 0.590625, 0, 0.08859375, 0.12), ('Z',)], (98, 120, 51), stroke=(75, 98, 46), stroke_width=0.009921567)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart07(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 7', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.235294117647059}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0, 0.7882353), ('Q', 0.38, 0.1252941, 0.72, 0.2501961), ('Q', 1, 0.3654902, 0.85, 0.807451), ('Q', 0.77, 1.009216, 0.6, 0.9035294), ('L', 0.58, 0.8170588), ('Q', 0.8, 0.9227451, 0.85, 0.7113725), ('Q', 0.92, 0.3558824, 0.7, 0.3462745), ('Q', 0.4, 0.2309804, 0, 0.6633333), ('Z',)], (139, 139, 107), stroke=(101, 110, 75), stroke_width=0.009801961)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart08(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 8', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.3}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.08615385, 0.65), ('L', 0.4369231, 1), ('L', 0.8707692, 0.85), ('L', 1, 0.39), ('L', 0.6307692, 0.01), ('L', 0.1969231, 0.17), ('Z',)], (154, 148, 100), stroke=(119, 118, 72), stroke_width=0.009607689)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart09(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 9', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.009333333, 0.6066667), ('L', 0.364, 0.9333333), ('L', 0.8026667, 0.7933333), ('L', 0.9333333, 0.364), ('L', 0.56, 0.009333333), ('L', 0.1213333, 0.1586667), ('Z',)], (154, 148, 100), stroke=(119, 118, 72), stroke_width=0.009333333)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart10(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 10', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.5}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.01, 0.5416667), ('L', 0.39, 0.8333333), ('L', 0.86, 0.7083333), ('L', 1, 0.325), ('L', 0.6, 0.008333333), ('L', 0.13, 0.1416667), ('Z',)], (154, 148, 100), stroke=(119, 118, 72), stroke_width=0.009128709)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart11(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 11', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6666666666666667}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07, 0.08958333), ('Q', 0.03, 0.2620833, 0.12, 0.54), ('L', 0.18, 0.5591667), ('L', 0.15, 0.4058333), ('Q', 0.08, 0.16625, 0.15, 0.1183333), ('Q', 0.27, 0.31, 0.35, 0.3579167), ('L', 0.38, 0.3004167), ('L', 0.25, 0.08958333), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.00587367)
        art.path([('M', 0.23, 0.06083333), ('Q', 0.19, 0.5304167, 0.28, 0.8083333), ('L', 0.34, 0.8275), ('L', 0.31, 0.6741667), ('Q', 0.24, 0.4345833, 0.31, 0.1183333), ('Q', 0.43, 0.31, 0.51, 0.3579167), ('L', 0.54, 0.3004167), ('L', 0.41, 0.08958333), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.00587367)
        art.path([('M', 0.43, 0.07041667), ('Q', 0.39, 0.7220833, 0.48, 1), ('L', 0.54, 1.019167), ('L', 0.51, 0.8658333), ('Q', 0.44, 0.62625, 0.51, 0.1183333), ('Q', 0.63, 0.31, 0.71, 0.3579167), ('L', 0.74, 0.3004167), ('L', 0.61, 0.08958333), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.00587367)
        art.path([('M', 0.6, 0.05125), ('Q', 0.56, 0.3579167, 0.65, 0.6358333), ('L', 0.71, 0.655), ('L', 0.68, 0.5016667), ('Q', 0.61, 0.2620833, 0.68, 0.1183333), ('Q', 0.8, 0.31, 0.88, 0.3579167), ('L', 0.91, 0.3004167), ('L', 0.78, 0.08958333), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.00587367)
        art.path([('M', 0.8, 0.06083333), ('Q', 0.76, 0.16625, 0.85, 0.4441667), ('L', 0.91, 0.4633333), ('L', 0.88, 0.31), ('Q', 0.81, 0.07041667, 0.88, 0.1183333), ('Q', 1, 0.31, 1.08, 0.3579167), ('L', 1.11, 0.3004167), ('L', 0.98, 0.08958333), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.00587367)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart12(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 12', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07533333, 0.6733333), ('L', 0.4046667, 1), ('L', 0.812, 0.86), ('L', 0.9333333, 0.4306667), ('L', 0.5866667, 0.076), ('L', 0.1793333, 0.2253333), ('Z',)], (154, 148, 100), stroke=(119, 118, 72), stroke_width=0.008993825)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart13(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 13', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.974025974025974}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.0824, 0.05), ('Q', 0.04293333, 0.23, 0.1317333, 0.52), ('L', 0.1909333, 0.54), ('L', 0.1613333, 0.38), ('Q', 0.09226667, 0.13, 0.1613333, 0.08), ('Q', 0.2797333, 0.28, 0.3586667, 0.33), ('L', 0.3882667, 0.27), ('L', 0.26, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005959866)
        art.path([('M', 0.2402667, 0.02), ('Q', 0.2008, 0.51, 0.2896, 0.8), ('L', 0.3488, 0.82), ('L', 0.3192, 0.66), ('Q', 0.2501333, 0.41, 0.3192, 0.08), ('Q', 0.4376, 0.28, 0.5165333, 0.33), ('L', 0.5461333, 0.27), ('L', 0.4178667, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005959866)
        art.path([('M', 0.4376, 0.03), ('Q', 0.3981333, 0.71, 0.4869333, 1), ('L', 0.5461333, 1.02), ('L', 0.5165333, 0.86), ('Q', 0.4474667, 0.61, 0.5165333, 0.08), ('Q', 0.6349333, 0.28, 0.7138667, 0.33), ('L', 0.7434667, 0.27), ('L', 0.6152, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005959866)
        art.path([('M', 0.6053333, 0.01), ('Q', 0.5658667, 0.33, 0.6546667, 0.62), ('L', 0.7138667, 0.64), ('L', 0.6842667, 0.48), ('Q', 0.6152, 0.23, 0.6842667, 0.08), ('Q', 0.8026667, 0.28, 0.8816, 0.33), ('L', 0.9112, 0.27), ('L', 0.7829333, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005959866)
        art.path([('M', 0.8026667, 0.02), ('Q', 0.7632, 0.13, 0.852, 0.42), ('L', 0.9112, 0.44), ('L', 0.8816, 0.28), ('Q', 0.8125333, 0.03, 0.8816, 0.08), ('Q', 1, 0.28, 1.078933, 0.33), ('L', 1.108533, 0.27), ('L', 0.9802667, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005959866)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart14(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 14', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.25}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.08094118, 0.05), ('Q', 0.04141176, 0.23, 0.1303529, 0.52), ('L', 0.1896471, 0.54), ('L', 0.16, 0.38), ('Q', 0.09082353, 0.13, 0.16, 0.08), ('Q', 0.2785882, 0.28, 0.3576471, 0.33), ('L', 0.3872941, 0.27), ('L', 0.2588235, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005964601)
        art.path([('M', 0.2390588, 0.02), ('Q', 0.1995294, 0.51, 0.2884706, 0.8), ('L', 0.3477647, 0.82), ('L', 0.3181176, 0.66), ('Q', 0.2489412, 0.41, 0.3181176, 0.08), ('Q', 0.4367059, 0.28, 0.5157647, 0.33), ('L', 0.5454118, 0.27), ('L', 0.4169412, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005964601)
        art.path([('M', 0.4367059, 0.03), ('Q', 0.3971765, 0.71, 0.4861176, 1), ('L', 0.5454118, 1.02), ('L', 0.5157647, 0.86), ('Q', 0.4465882, 0.61, 0.5157647, 0.08), ('Q', 0.6343529, 0.28, 0.7134118, 0.33), ('L', 0.7430588, 0.27), ('L', 0.6145882, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005964601)
        art.path([('M', 0.6047059, 0.01), ('Q', 0.5651765, 0.33, 0.6541176, 0.62), ('L', 0.7134118, 0.64), ('L', 0.6837647, 0.48), ('Q', 0.6145882, 0.23, 0.6837647, 0.08), ('Q', 0.8023529, 0.28, 0.8814118, 0.33), ('L', 0.9110588, 0.27), ('L', 0.7825882, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005964601)
        art.path([('M', 0.8023529, 0.02), ('Q', 0.7628235, 0.13, 0.8517647, 0.42), ('L', 0.9110588, 0.44), ('L', 0.8814118, 0.28), ('Q', 0.8122353, 0.03, 0.8814118, 0.08), ('Q', 1, 0.28, 1.079059, 0.33), ('L', 1.108706, 0.27), ('L', 0.9802353, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005964601)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart15(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 15', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.9571428571428572}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.07, 0.05), ('Q', 0.03, 0.23, 0.12, 0.52), ('L', 0.18, 0.54), ('L', 0.15, 0.38), ('Q', 0.08, 0.13, 0.15, 0.08), ('Q', 0.27, 0.28, 0.35, 0.33), ('L', 0.38, 0.27), ('L', 0.25, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.006)
        art.path([('M', 0.23, 0.02), ('Q', 0.19, 0.51, 0.28, 0.8), ('L', 0.34, 0.82), ('L', 0.31, 0.66), ('Q', 0.24, 0.41, 0.31, 0.08), ('Q', 0.43, 0.28, 0.51, 0.33), ('L', 0.54, 0.27), ('L', 0.41, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.006)
        art.path([('M', 0.43, 0.03), ('Q', 0.39, 0.71, 0.48, 1), ('L', 0.54, 1.02), ('L', 0.51, 0.86), ('Q', 0.44, 0.61, 0.51, 0.08), ('Q', 0.63, 0.28, 0.71, 0.33), ('L', 0.74, 0.27), ('L', 0.61, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.006)
        art.path([('M', 0.6, 0.01), ('Q', 0.56, 0.33, 0.65, 0.62), ('L', 0.71, 0.64), ('L', 0.68, 0.48), ('Q', 0.61, 0.23, 0.68, 0.08), ('Q', 0.8, 0.28, 0.88, 0.33), ('L', 0.91, 0.27), ('L', 0.78, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.006)
        art.path([('M', 0.8, 0.02), ('Q', 0.76, 0.13, 0.85, 0.42), ('L', 0.91, 0.44), ('L', 0.88, 0.28), ('Q', 0.81, 0.03, 0.88, 0.08), ('Q', 1, 0.28, 1.08, 0.33), ('L', 1.11, 0.27), ('L', 0.98, 0.05), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.006)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart16(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 16', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.8888888888888888}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.009375, 0.65), ('L', 0.365625, 1), ('L', 0.80625, 0.85), ('L', 0.9375, 0.39), ('L', 0.5625, 0.01), ('L', 0.121875, 0.17), ('Z',)], (154, 148, 100), stroke=(119, 118, 72), stroke_width=0.009682458)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart17(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 17', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6666666666666667}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.06892308, 0.07307692), ('Q', 0.02953846, 0.2438462, 0.1181538, 0.5189744), ('L', 0.1772308, 0.5379487), ('L', 0.1476923, 0.3861538), ('Q', 0.07876923, 0.1489744, 0.1476923, 0.1015385), ('Q', 0.2658462, 0.2912821, 0.3446154, 0.3387179), ('L', 0.3741538, 0.2817949), ('L', 0.2461538, 0.07307692), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005799)
        art.path([('M', 0.2264615, 0.04461538), ('Q', 0.1870769, 0.5094872, 0.2756923, 0.7846154), ('L', 0.3347692, 0.8035897), ('L', 0.3052308, 0.6517949), ('Q', 0.2363077, 0.4146154, 0.3052308, 0.1015385), ('Q', 0.4233846, 0.2912821, 0.5021538, 0.3387179), ('L', 0.5316923, 0.2817949), ('L', 0.4036923, 0.07307692), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005799)
        art.path([('M', 0.4233846, 0.05410256), ('Q', 0.384, 0.6992308, 0.4726154, 0.974359), ('L', 0.5316923, 0.9933333), ('L', 0.5021538, 0.8415385), ('Q', 0.4332308, 0.604359, 0.5021538, 0.1015385), ('Q', 0.6203077, 0.2912821, 0.6990769, 0.3387179), ('L', 0.7286154, 0.2817949), ('L', 0.6006154, 0.07307692), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005799)
        art.path([('M', 0.5907692, 0.03512821), ('Q', 0.5513846, 0.3387179, 0.64, 0.6138462), ('L', 0.6990769, 0.6328205), ('L', 0.6695385, 0.4810256), ('Q', 0.6006154, 0.2438462, 0.6695385, 0.1015385), ('Q', 0.7876923, 0.2912821, 0.8664615, 0.3387179), ('L', 0.896, 0.2817949), ('L', 0.768, 0.07307692), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005799)
        art.path([('M', 0.7876923, 0.04461538), ('Q', 0.7483077, 0.1489744, 0.8369231, 0.4241026), ('L', 0.896, 0.4430769), ('L', 0.8664615, 0.2912821), ('Q', 0.7975385, 0.05410256, 0.8664615, 0.1015385), ('Q', 0.9846154, 0.2912821, 1.063385, 0.3387179), ('L', 1.092923, 0.2817949), ('L', 0.9649231, 0.07307692), ('Z',)], (100, 125, 50), stroke=(80, 105, 47), stroke_width=0.005799)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart18(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 18', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.894736842105263}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.02777778, 0.62), ('Q', 0.3577778, 0.26, 0.9444444, 0.99), ('L', 0.9077778, 0.5), ('Q', 0.5777778, 0, 0.1102778, 0.12), ('Z',)], (98, 120, 51), stroke=(75, 98, 46), stroke_width=0.009574271)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart19(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 19', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.3571428571428572}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0, 0.2092857), ('Q', 0.34, 0.3153571, 0.49, 0.5660714), ('Q', 0.74, 0.7203571, 1, 1), ('L', 0.9, 0.6721429), ('Q', 0.69, 0.2478571, 0.31, 0.04535714), ('L', 0.03, 0.055), ('Z',)], (98, 120, 51), stroke=(75, 98, 46), stroke_width=0.009819805)


class ArtEnvironmentVegetationMoreVegetationAssetsRemovebgPart20(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\more_vegetation_assets-removebg / 20', 'source': 'Environment/Vegetation/more_vegetation_assets-removebg.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.5416666666666666}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.03846154, 0.1970833), ('Q', 0.3523077, 0.3047917, 0.4907692, 0.559375), ('Q', 0.7215385, 0.7160417, 0.9615385, 1), ('L', 0.8692308, 0.6670833), ('Q', 0.6753846, 0.23625, 0.3246154, 0.030625), ('L', 0.06615385, 0.04041667), ('Z',)], (98, 120, 51), stroke=(75, 98, 46), stroke_width=0.009507082)


class ArtEnvironmentVegetationPlant2(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\plant_2', 'source': 'Environment/Vegetation/plant_2.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.9148936170212767}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.13, 0), ('Q', 0.2073333, 0.3744681, 0.159, 0.8893617), ('Q', 0.304, 0.7770213, 0.2556667, 0.3089362), ('L', 0.2073333, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2073333, 0.627234), ('Q', -0.102, 0.8612766, -0.08266667, 0.7208511), ('Q', 0.043, 0.6459574, 0.2073333, 0.627234), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2073333, 0.4493617), ('Q', -0.102, 0.6834043, -0.08266667, 0.5429787), ('Q', 0.043, 0.4680851, 0.2073333, 0.4493617), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2073333, 0.2902128), ('Q', -0.102, 0.5242553, -0.08266667, 0.3838298), ('Q', 0.043, 0.3089362, 0.2073333, 0.2902128), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2073333, 0.627234), ('Q', 0.362, 0.8612766, 0.3426667, 0.7208511), ('Q', 0.217, 0.6459574, 0.2073333, 0.627234), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2073333, 0.4493617), ('Q', 0.362, 0.6834043, 0.3426667, 0.5429787), ('Q', 0.217, 0.4680851, 0.2073333, 0.4493617), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2073333, 0.2902128), ('Q', 0.362, 0.5242553, 0.3426667, 0.3838298), ('Q', 0.217, 0.3089362, 0.2073333, 0.2902128), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.246, 0), ('Q', 0.3233333, 0.3744681, 0.275, 0.6740426), ('Q', 0.42, 0.5617021, 0.3716667, 0.3089362), ('L', 0.3233333, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3233333, 0.4119149), ('Q', 0.014, 0.6459574, 0.03333333, 0.5055319), ('Q', 0.159, 0.4306383, 0.3233333, 0.4119149), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3233333, 0.2340426), ('Q', 0.014, 0.4680851, 0.03333333, 0.3276596), ('Q', 0.159, 0.252766, 0.3233333, 0.2340426), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3233333, 0.07489362), ('Q', 0.014, 0.3089362, 0.03333333, 0.1685106), ('Q', 0.159, 0.09361702, 0.3233333, 0.07489362), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3233333, 0.4119149), ('Q', 0.478, 0.6459574, 0.4586667, 0.5055319), ('Q', 0.333, 0.4306383, 0.3233333, 0.4119149), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3233333, 0.2340426), ('Q', 0.478, 0.4680851, 0.4586667, 0.3276596), ('Q', 0.333, 0.252766, 0.3233333, 0.2340426), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3233333, 0.07489362), ('Q', 0.478, 0.3089362, 0.4586667, 0.1685106), ('Q', 0.333, 0.09361702, 0.3233333, 0.07489362), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.362, 0), ('Q', 0.4393333, 0.3744681, 0.391, 0.8144681), ('Q', 0.536, 0.7021277, 0.4876667, 0.3089362), ('L', 0.4393333, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4393333, 0.5523404), ('Q', 0.13, 0.786383, 0.1493333, 0.6459574), ('Q', 0.275, 0.5710638, 0.4393333, 0.5523404), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4393333, 0.3744681), ('Q', 0.13, 0.6085106, 0.1493333, 0.4680851), ('Q', 0.275, 0.3931915, 0.4393333, 0.3744681), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4393333, 0.2153191), ('Q', 0.13, 0.4493617, 0.1493333, 0.3089362), ('Q', 0.275, 0.2340426, 0.4393333, 0.2153191), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4393333, 0.5523404), ('Q', 0.594, 0.786383, 0.5746667, 0.6459574), ('Q', 0.449, 0.5710638, 0.4393333, 0.5523404), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4393333, 0.3744681), ('Q', 0.594, 0.6085106, 0.5746667, 0.4680851), ('Q', 0.449, 0.3931915, 0.4393333, 0.3744681), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4393333, 0.2153191), ('Q', 0.594, 0.4493617, 0.5746667, 0.3089362), ('Q', 0.449, 0.2340426, 0.4393333, 0.2153191), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.478, 0), ('Q', 0.5553333, 0.3744681, 0.507, 0.5991489), ('Q', 0.652, 0.4868085, 0.6036667, 0.3089362), ('L', 0.5553333, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5553333, 0.3370213), ('Q', 0.246, 0.5710638, 0.2653333, 0.4306383), ('Q', 0.391, 0.3557447, 0.5553333, 0.3370213), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5553333, 0.1591489), ('Q', 0.246, 0.3931915, 0.2653333, 0.252766), ('Q', 0.391, 0.1778723, 0.5553333, 0.1591489), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5553333, 0), ('Q', 0.246, 0.2340426, 0.2653333, 0.09361702), ('Q', 0.391, 0.0187234, 0.5553333, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5553333, 0.3370213), ('Q', 0.71, 0.5710638, 0.6906667, 0.4306383), ('Q', 0.565, 0.3557447, 0.5553333, 0.3370213), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5553333, 0.1591489), ('Q', 0.71, 0.3931915, 0.6906667, 0.252766), ('Q', 0.565, 0.1778723, 0.5553333, 0.1591489), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5553333, 0), ('Q', 0.71, 0.2340426, 0.6906667, 0.09361702), ('Q', 0.565, 0.0187234, 0.5553333, 0), ('Z',)], (82, 125, 50), gradient=gradient_1)


class ArtEnvironmentVegetationPlant4(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\plant_4', 'source': 'Environment/Vegetation/plant_4.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0632911392405062}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.1059524, 0.164557), ('Q', 0.1811905, 0.4987342, 0.1341667, 0.9582278), ('Q', 0.2752381, 0.8579747, 0.2282143, 0.4402532), ('L', 0.1811905, 0.164557), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.1811905, 0.7243038), ('Q', -0.1197619, 0.9331646, -0.1009524, 0.8078481), ('Q', 0.02130952, 0.7410127, 0.1811905, 0.7243038), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.1811905, 0.5655696), ('Q', -0.1197619, 0.7744304, -0.1009524, 0.6491139), ('Q', 0.02130952, 0.5822785, 0.1811905, 0.5655696), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.1811905, 0.4235443), ('Q', -0.1197619, 0.6324051, -0.1009524, 0.5070886), ('Q', 0.02130952, 0.4402532, 0.1811905, 0.4235443), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.1811905, 0.7243038), ('Q', 0.3316667, 0.9331646, 0.3128571, 0.8078481), ('Q', 0.1905952, 0.7410127, 0.1811905, 0.7243038), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.1811905, 0.5655696), ('Q', 0.3316667, 0.7744304, 0.3128571, 0.6491139), ('Q', 0.1905952, 0.5822785, 0.1811905, 0.5655696), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.1811905, 0.4235443), ('Q', 0.3316667, 0.6324051, 0.3128571, 0.5070886), ('Q', 0.1905952, 0.4402532, 0.1811905, 0.4235443), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2188095, 0.164557), ('Q', 0.2940476, 0.4987342, 0.2470238, 0.7660759), ('Q', 0.3880952, 0.6658228, 0.3410714, 0.4402532), ('L', 0.2940476, 0.164557), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2940476, 0.5321519), ('Q', -0.006904762, 0.7410127, 0.01190476, 0.6156962), ('Q', 0.1341667, 0.5488608, 0.2940476, 0.5321519), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2940476, 0.3734177), ('Q', -0.006904762, 0.5822785, 0.01190476, 0.456962), ('Q', 0.1341667, 0.3901266, 0.2940476, 0.3734177), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2940476, 0.2313924), ('Q', -0.006904762, 0.4402532, 0.01190476, 0.3149367), ('Q', 0.1341667, 0.2481013, 0.2940476, 0.2313924), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2940476, 0.5321519), ('Q', 0.4445238, 0.7410127, 0.4257143, 0.6156962), ('Q', 0.3034524, 0.5488608, 0.2940476, 0.5321519), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2940476, 0.3734177), ('Q', 0.4445238, 0.5822785, 0.4257143, 0.456962), ('Q', 0.3034524, 0.3901266, 0.2940476, 0.3734177), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.2940476, 0.2313924), ('Q', 0.4445238, 0.4402532, 0.4257143, 0.3149367), ('Q', 0.3034524, 0.2481013, 0.2940476, 0.2313924), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3316667, 0.164557), ('Q', 0.4069048, 0.4987342, 0.359881, 0.8913924), ('Q', 0.5009524, 0.7911392, 0.4539286, 0.4402532), ('L', 0.4069048, 0.164557), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4069048, 0.6574684), ('Q', 0.1059524, 0.8663291, 0.1247619, 0.7410127), ('Q', 0.2470238, 0.6741772, 0.4069048, 0.6574684), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4069048, 0.4987342), ('Q', 0.1059524, 0.7075949, 0.1247619, 0.5822785), ('Q', 0.2470238, 0.515443, 0.4069048, 0.4987342), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4069048, 0.3567089), ('Q', 0.1059524, 0.5655696, 0.1247619, 0.4402532), ('Q', 0.2470238, 0.3734177, 0.4069048, 0.3567089), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4069048, 0.6574684), ('Q', 0.557381, 0.8663291, 0.5385714, 0.7410127), ('Q', 0.4163095, 0.6741772, 0.4069048, 0.6574684), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4069048, 0.4987342), ('Q', 0.557381, 0.7075949, 0.5385714, 0.5822785), ('Q', 0.4163095, 0.515443, 0.4069048, 0.4987342), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4069048, 0.3567089), ('Q', 0.557381, 0.5655696, 0.5385714, 0.4402532), ('Q', 0.4163095, 0.3734177, 0.4069048, 0.3567089), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4445238, 0.164557), ('Q', 0.5197619, 0.4987342, 0.4727381, 0.6992405), ('Q', 0.6138095, 0.5989873, 0.5667857, 0.4402532), ('L', 0.5197619, 0.164557), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5197619, 0.4653165), ('Q', 0.2188095, 0.6741772, 0.237619, 0.5488608), ('Q', 0.359881, 0.4820253, 0.5197619, 0.4653165), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5197619, 0.3065823), ('Q', 0.2188095, 0.515443, 0.237619, 0.3901266), ('Q', 0.359881, 0.3232911, 0.5197619, 0.3065823), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5197619, 0.164557), ('Q', 0.2188095, 0.3734177, 0.237619, 0.2481013), ('Q', 0.359881, 0.1812658, 0.5197619, 0.164557), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5197619, 0.4653165), ('Q', 0.6702381, 0.6741772, 0.6514286, 0.5488608), ('Q', 0.5291667, 0.4820253, 0.5197619, 0.4653165), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5197619, 0.3065823), ('Q', 0.6702381, 0.515443, 0.6514286, 0.3901266), ('Q', 0.5291667, 0.3232911, 0.5197619, 0.3065823), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5197619, 0.164557), ('Q', 0.6702381, 0.3734177, 0.6514286, 0.2481013), ('Q', 0.5291667, 0.1812658, 0.5197619, 0.164557), ('Z',)], (82, 125, 50), gradient=gradient_1)


class ArtEnvironmentVegetationTree(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\tree', 'source': 'Environment/Vegetation/tree.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.5365853658536586}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.3574545, 0.9118537), ('L', 0.6425455, 0.9118537), ('L', 0.6425455, 0.2353171), ('Q', 0.6514545, 0.1176585, 0.7850909, 0.03921951), ('L', 0.5801818, 0.03921951), ('L', 0.5089091, 0.0882439), ('L', 0.4198182, 0.009804878), ('L', 0.2149091, 0.01960976), ('Q', 0.3841818, 0.1176585, 0.3574545, 0.9118537), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(65, 68, 42), stroke_width=0.01869252)
        art.path([('M', 0.3752727, 0.8628293), ('L', 0.4643636, 0.8726341), ('L', 0.4465455, 0.1372683), ('L', 0.3396364, 0.03921951), ('L', 0.2594545, 0.03921951), ('L', 0.402, 0.1862927), ('Z',)], (165, 138, 76))
        art.path([('M', 0.5623636, 0.8334146), ('L', 0.5445455, 0.6177073), ('L', 0.598, 0.4902439), ('L', 0.5534545, 0.2353171), ('M', 0.4465455, 0.6765366), ('L', 0.4910909, 0.6275122), ('M', 0.3663636, 0.3921951), ('L', 0.4465455, 0.3627805)], (102, 84, 52), fill=False, stroke_width=0.01401939)
        art.path([('M', 0.1760655, 0.9138146), ('Q', 0.2125927, 0.9804878, 0.3221745, 0.9491122), ('Q', 0.40984, 0.9844098, 0.4828945, 0.9491122), ('Q', 0.6143927, 0.9765659, 0.6728364, 0.9412683), ('Q', 0.8189455, 0.9726439, 0.8846945, 0.9451902), ('L', 0.8846945, 0.8902829), ('L', 0.7385855, 0.9020488), ('L', 0.7093636, 0.8628293), ('L', 0.5997818, 0.9020488), ('L', 0.4902, 0.882439), ('L', 0.4171455, 0.9059707), ('L', 0.2856473, 0.8667512), ('L', 0.2929527, 0.9020488), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.6033455, 0.5902537), ('Q', 0.6167091, 0.6569268, 0.6568, 0.6255512), ('Q', 0.6888727, 0.6608488, 0.7156, 0.6255512), ('Q', 0.7637091, 0.6530049, 0.7850909, 0.6177073), ('Q', 0.8385455, 0.6490829, 0.8626, 0.6216293), ('L', 0.8626, 0.566722), ('L', 0.8091455, 0.5784878), ('L', 0.7984545, 0.5392683), ('L', 0.7583636, 0.5784878), ('L', 0.7182727, 0.558878), ('L', 0.6915455, 0.5824098), ('L', 0.6434364, 0.5431902), ('L', 0.6461091, 0.5784878), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.1846182, 0.4333756), ('Q', 0.1979818, 0.5000488, 0.2380727, 0.4686732), ('Q', 0.2701455, 0.5039707, 0.2968727, 0.4686732), ('Q', 0.3449818, 0.4961268, 0.3663636, 0.4608293), ('Q', 0.4198182, 0.4922049, 0.4438727, 0.4647512), ('L', 0.4438727, 0.4098439), ('L', 0.3904182, 0.4216098), ('L', 0.3797273, 0.3823902), ('L', 0.3396364, 0.4216098), ('L', 0.2995455, 0.402), ('L', 0.2728182, 0.4255317), ('L', 0.2247091, 0.3863122), ('L', 0.2273818, 0.4216098), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5944364, 0.1882537), ('Q', 0.6078, 0.2549268, 0.6478909, 0.2235512), ('Q', 0.6799636, 0.2588488, 0.7066909, 0.2235512), ('Q', 0.7548, 0.2510049, 0.7761818, 0.2157073), ('Q', 0.8296364, 0.2470829, 0.8536909, 0.2196293), ('L', 0.8536909, 0.164722), ('L', 0.8002364, 0.1764878), ('L', 0.7895455, 0.1372683), ('L', 0.7494545, 0.1764878), ('L', 0.7093636, 0.156878), ('L', 0.6826364, 0.1804098), ('L', 0.6345273, 0.1411902), ('L', 0.6372, 0.1764878), ('Z',)], (82, 125, 50), gradient=gradient_2)


class ArtEnvironmentVegetationVine(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\vine', 'source': 'Environment/Vegetation/vine.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.44387755102040816}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.4645977, 0.994898), ('C', 0.425977, 0.7760204, 0.508046, 0.6068878, 0.4549425, 0.3979592), ('C', 0.4018391, 0.1890306, 0.4983908, 0.1591837, 0.4404598, 0)], (69, 102, 42), fill=False, stroke_width=0.03465168)
        art.path([('M', 0.4597701, 0.9451531), ('Q', 0.3487356, 1.064541, 0.3777011, 0.8954082), ('Q', 0.425977, 0.8456633, 0.4597701, 0.9451531), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4887233, 0.8058673), ('Q', 0.5997578, 0.9252551, 0.5707922, 0.7561224), ('Q', 0.5225164, 0.7063776, 0.4887233, 0.8058673), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4580793, 0.6665816), ('Q', 0.3470448, 0.7859694, 0.3760103, 0.6168367), ('Q', 0.4242862, 0.5670918, 0.4580793, 0.6665816), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4309157, 0.5272959), ('Q', 0.5419502, 0.6466837, 0.5129847, 0.477551), ('Q', 0.4647088, 0.4278061, 0.4309157, 0.5272959), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.463146, 0.3880102), ('Q', 0.3521115, 0.507398, 0.3810771, 0.3382653), ('Q', 0.4293529, 0.2885204, 0.463146, 0.3880102), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4884274, 0.2487245), ('Q', 0.5994619, 0.3681122, 0.5704964, 0.1989796), ('Q', 0.5222205, 0.1492347, 0.4884274, 0.2487245), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4547206, 0.1094388), ('Q', 0.3436862, 0.2288265, 0.3726517, 0.05969388), ('Q', 0.4209275, 0.00994898, 0.4547206, 0.1094388), ('Z',)], (82, 125, 50), gradient=gradient_1)


class ArtEnvironmentVegetationWildAssetsFrontBranch(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\wild-assets-frontBranch', 'source': 'Environment/Vegetation/wild-assets-frontBranch.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.2457142857142858}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.1280734, 0.05257143), ('Q', 0.2777982, 0.3005714, 0.3042202, 0.4954286), ('Q', 0.3394495, 0.6902857, 0.6124771, 0.7965714), ('Q', 0.7886239, 0.8762857, 0.9911927, 0.894), ('L', 1, 0.6637143), ('Q', 0.7622018, 0.6991429, 0.6124771, 0.584), ('Q', 0.453945, 0.4688571, 0.4715596, 0.3005714), ('Q', 0.4715596, 0.1411429, 0.6388991, 0.03485714), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(60, 61, 36), stroke_width=0.01324831)
        art.path([('M', 0.1544954, 0.07028571), ('Q', 0.3306422, 0.2562857, 0.3306422, 0.4688571), ('Q', 0.3482569, 0.6814286, 0.6300917, 0.7788571), ('Q', 0.8150459, 0.8585714, 0.9911927, 0.8762857), ('L', 1, 0.7611429), ('Q', 0.7886239, 0.7788571, 0.6300917, 0.6725714), ('Q', 0.4099083, 0.5397143, 0.4187156, 0.3891429), ('L', 0.3658716, 0.1057143), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.4275229, 0.2031429), ('Q', 0.3306422, 0.4245714, 0.5508257, 0.6017143), ('M', 0.5155963, 0.1234286), ('Q', 0.4099083, 0.3537143, 0.559633, 0.4777143), ('M', 0.6653211, 0.708), ('L', 0.8678899, 0.7788571)], (89, 71, 42), fill=False, stroke_width=0.01766441)
        art.path([('M', 0.1351193, 0.01926857), ('Q', 0.2143853, 0.06178286, 0.2936514, 0.08304), ('Q', 0.2064587, 0.03627429, 0.2143853, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.2143853, 0.01926857), ('Q', 0.2936514, 0.09792, 0.3729174, 0.1191771), ('Q', 0.2857248, 0.05434286, 0.2936514, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.2936514, 0.01926857), ('Q', 0.3729174, 0.1340571, 0.4521835, 0.1553143), ('Q', 0.3649908, 0.07241143, 0.3729174, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.3729174, 0.01926857), ('Q', 0.4521835, 0.1701943, 0.5314495, 0.1914514), ('Q', 0.4442569, 0.09048, 0.4521835, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.4521835, 0.01926857), ('Q', 0.5314495, 0.09366857, 0.6107156, 0.1149257), ('Q', 0.5235229, 0.05221714, 0.5314495, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5314495, 0.01926857), ('Q', 0.6107156, 0.1298057, 0.6899817, 0.1510629), ('Q', 0.602789, 0.07028571, 0.6107156, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.6107156, 0.01926857), ('Q', 0.6899817, 0.1659429, 0.7692477, 0.1872), ('Q', 0.682055, 0.08835429, 0.6899817, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.6899817, 0.01926857), ('Q', 0.7692477, 0.08941714, 0.8485138, 0.1106743), ('Q', 0.7613211, 0.05009143, 0.7692477, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.7692477, 0.01926857), ('Q', 0.8485138, 0.1255543, 0.9277798, 0.1468114), ('Q', 0.8405872, 0.06816, 0.8485138, 0.01926857), ('Z',)], (82, 125, 50), gradient=gradient_2)


class ArtEnvironmentVegetationWildAssetsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\wild-assets / 1', 'source': 'Environment/Vegetation/wild-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.200594353640416}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.009554455, 0.009509658), ('Q', 0.02866337, 0.1711738, 0.1528713, 0.2092125), ('Q', 0.2675248, 0.2567608, 0.3439604, 0.1711738), ('Q', 0.420396, 0.1806835, 0.4490594, 0.3043091), ('L', 0.4586139, 0.4754829), ('Q', 0.3344059, 0.4945022, 0.2579703, 0.5991085), ('L', 0.2866337, 0.6276374), ('Q', 0.3726238, 0.5420505, 0.4681683, 0.5420505), ('L', 0.4586139, 0.6656761), ('L', 0.5063861, 0.6751857), ('L', 0.5350495, 0.5515602), ('Q', 0.6114851, 0.5991085, 0.6401485, 0.6846954), ('L', 0.6879208, 0.6656761), ('Q', 0.6688119, 0.5515602, 0.5732673, 0.4849926), ('L', 0.5637129, 0.2947994), ('Q', 0.544604, 0.1426449, 0.5828218, 0.05705795), ('L', 0.6592574, 0), ('L', 0.4777228, 0), ('L', 0.420396, 0.04754829), ('Q', 0.3917327, 0.04754829, 0.3821782, 0), ('L', 0.2770792, 0), ('Q', 0.2675248, 0.1331352, 0.1815347, 0.1426449), ('Q', 0.09554455, 0.1521545, 0.07643564, 0.009509658), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(73, 81, 43), stroke_width=0.006672421)
        art.path([('M', 0.02866337, 0.03803863), ('Q', 0.05732673, 0.1711738, 0.1624257, 0.1901932), ('Q', 0.2675248, 0.2187221, 0.3344059, 0.1426449), ('Q', 0.4586139, 0.1331352, 0.4872772, 0.3043091), ('L', 0.4968317, 0.4659733), ('L', 0.5350495, 0.4945022), ('L', 0.525495, 0.2852897), ('Q', 0.5159406, 0.09509658, 0.3917327, 0.04754829), ('L', 0.315297, 0.08558692), ('Q', 0.2675248, 0.1806835, 0.1624257, 0.1711738), ('Q', 0.07643564, 0.1616642, 0.04777228, 0.01901932), ('Z',)], (122, 150, 57))
        art.path([('M', 0.4777228, 0.06656761), ('Q', 0.5063861, 0.2092125, 0.5159406, 0.332838), ('M', 0.439505, 0.5135215), ('Q', 0.3535149, 0.5420505, 0.3057426, 0.5895988), ('M', 0.5541584, 0.5230312), ('L', 0.6210396, 0.6086181), ('M', 0.105099, 0.1711738), ('Q', 0.2293069, 0.2092125, 0.3248515, 0.1236256)], (177, 151, 81), fill=False, stroke_width=0.007625624)
        art.path([('M', 0.07643564, 0.5515602), ('Q', 0.02866337, 0.6181278, 0.1242079, 0.6466568), ('Q', 0.09554455, 0.722734, 0.2293069, 0.7322437), ('Q', 0.2197525, 0.7893016, 0.3630693, 0.7988113), ('Q', 0.4012871, 0.8653789, 0.525495, 0.8463596), ('Q', 0.6114851, 0.9509658, 0.6974752, 0.9224368), ('Q', 0.7452475, 0.9414562, 0.7930198, 0.8558692), ('Q', 0.9172277, 0.8368499, 0.9172277, 0.7132244), ('Q', 1.003218, 0.6561664, 0.9363366, 0.5991085), ('L', 0.9554455, 0.5420505), ('L', 0.8790099, 0.5515602), ('L', 0.8981188, 0.4849926), ('L', 0.8025743, 0.5135215), ('L', 0.7739109, 0.4469539), ('L', 0.7261386, 0.4849926), ('L', 0.6783663, 0.4469539), ('L', 0.6210396, 0.5040119), ('L', 0.5541584, 0.4564636), ('L', 0.4968317, 0.4945022), ('L', 0.4490594, 0.4374443), ('L', 0.4108416, 0.4849926), ('L', 0.3344059, 0.4564636), ('L', 0.2866337, 0.5040119), ('L', 0.2197525, 0.4754829), ('L', 0.1910891, 0.5325409), ('L', 0.1242079, 0.5040119), ('L', 0.1433168, 0.5515602), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.105099, 0.6276374), ('Q', 0.1624257, 0.722734, 0.2961881, 0.7132244), ('Q', 0.3821782, 0.808321, 0.5063861, 0.7893016), ('Q', 0.544604, 0.8653789, 0.6783663, 0.8558692), ('Q', 0.7834653, 0.8939079, 0.8216832, 0.779792), ('Q', 0.9172277, 0.7607727, 0.9076733, 0.6656761), ('Q', 0.8216832, 0.722734, 0.7165842, 0.6942051), ('Q', 0.6210396, 0.779792, 0.525495, 0.7132244), ('Q', 0.4012871, 0.7417533, 0.3248515, 0.6466568), ('Q', 0.2006436, 0.6751857, 0.105099, 0.5800892), ('Z',)], (110, 149, 60))
        art.path([('M', 0.2197525, 0.722734), ('Q', 0.3630693, 0.7988113, 0.4586139, 0.7702823), ('Q', 0.5159406, 0.8463596, 0.6114851, 0.8178306), ('Q', 0.6879208, 0.9129272, 0.7452475, 0.8653789), ('L', 0.7070297, 0.7893016), ('Q', 0.5923762, 0.7988113, 0.525495, 0.7322437), ('Q', 0.4012871, 0.779792, 0.3344059, 0.6942051), ('Z',)], (140, 167, 59))
        art.path([('M', 0.09554455, 0.5610698), ('Q', 0.2293069, 0.6181278, 0.3248515, 0.5800892), ('Q', 0.4586139, 0.6561664, 0.544604, 0.5991085), ('Q', 0.6688119, 0.7037147, 0.7643564, 0.6276374), ('Q', 0.8694554, 0.6751857, 0.9458911, 0.5800892), ('L', 0.8981188, 0.5325409), ('L', 0.8312376, 0.5705795), ('L', 0.7834653, 0.5040119), ('L', 0.7261386, 0.5420505), ('L', 0.6688119, 0.4849926), ('L', 0.6019307, 0.5325409), ('L', 0.544604, 0.4849926), ('L', 0.4872772, 0.5420505), ('L', 0.4108416, 0.4849926), ('L', 0.3439604, 0.5325409), ('L', 0.2866337, 0.4945022), ('L', 0.210198, 0.5420505), ('L', 0.1433168, 0.5135215), ('Z',)], (62, 100, 46))
        art.path([('M', 0.01910891, 0), ('L', 0, 0.04754829), ('L', 0.02866337, 0.02852897), ('L', 0.03821782, 0.07607727), ('L', 0.05732673, 0.02852897), ('L', 0.09554455, 0.04754829), ('L', 0.07643564, 0), ('Z',)], (119, 147, 59))
        art.path([('M', 0.0859901, 0), ('L', 0.06688119, 0.04754829), ('L', 0.09554455, 0.02852897), ('L', 0.105099, 0.07607727), ('L', 0.1242079, 0.02852897), ('L', 0.1624257, 0.04754829), ('L', 0.1433168, 0), ('Z',)], (119, 147, 59))
        art.path([('M', 0.2961881, 0), ('L', 0.2770792, 0.04754829), ('L', 0.3057426, 0.02852897), ('L', 0.315297, 0.07607727), ('L', 0.3344059, 0.02852897), ('L', 0.3726238, 0.04754829), ('L', 0.3535149, 0), ('Z',)], (119, 147, 59))
        art.path([('M', 0.3630693, 0), ('L', 0.3439604, 0.04754829), ('L', 0.3726238, 0.02852897), ('L', 0.3821782, 0.07607727), ('L', 0.4012871, 0.02852897), ('L', 0.439505, 0.04754829), ('L', 0.420396, 0), ('Z',)], (119, 147, 59))
        art.path([('M', 0.439505, 0), ('L', 0.420396, 0.04754829), ('L', 0.4490594, 0.02852897), ('L', 0.4586139, 0.07607727), ('L', 0.4777228, 0.02852897), ('L', 0.5159406, 0.04754829), ('L', 0.4968317, 0), ('Z',)], (119, 147, 59))
        art.path([('M', 0.5541584, 0), ('L', 0.5350495, 0.04754829), ('L', 0.5637129, 0.02852897), ('L', 0.5732673, 0.07607727), ('L', 0.5923762, 0.02852897), ('L', 0.6305941, 0.04754829), ('L', 0.6114851, 0), ('Z',)], (119, 147, 59))
        art.path([('M', 0.6114851, 0), ('L', 0.5923762, 0.04754829), ('L', 0.6210396, 0.02852897), ('L', 0.6305941, 0.07607727), ('L', 0.649703, 0.02852897), ('L', 0.6879208, 0.04754829), ('L', 0.6688119, 0), ('Z',)], (119, 147, 59))


class ArtEnvironmentVegetationWildAssetsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\wild-assets / 2', 'source': 'Environment/Vegetation/wild-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 0.5946745562130178}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.4500498, 0.327071), ('L', 0.5771393, 0.327071), ('L', 0.6064677, 0.07257396), ('L', 0.391393, 0.07257396), ('Z',)], (138, 89, 44), gradient=gradient_1)
        art.path([('M', 0.5087065, 0.7986391), ('Q', 0.4168109, 0.6938462, 0.2789677, 0.5591124), ('L', 0.4397848, 0.5890533), ('L', 0.5087065, 0.5516272), ('L', 0.5914124, 0.5890533), ('L', 0.7384453, 0.5591124), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5087065, 0.6788757), ('Q', 0.3777065, 0.5740828, 0.1812065, 0.4393491), ('L', 0.4104565, 0.4692899), ('L', 0.5087065, 0.4318639), ('L', 0.6266065, 0.4692899), ('L', 0.8362065, 0.4393491), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5087065, 0.5516272), ('Q', 0.3425124, 0.4468343, 0.09322139, 0.3121006), ('L', 0.3840609, 0.3420414), ('L', 0.5087065, 0.3046154), ('L', 0.6582811, 0.3420414), ('L', 0.9241915, 0.3121006), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5087065, 0.4243787), ('Q', 0.3131841, 0.3195858, 0.0199005, 0.1848521), ('L', 0.3620647, 0.2147929), ('L', 0.5087065, 0.1773669), ('L', 0.6846766, 0.2147929), ('L', 0.9975124, 0.1848521), ('Z',)], (82, 125, 50), gradient=gradient_2)


class ArtEnvironmentVegetationWildAssetsPart03(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\wild-assets / 3', 'source': 'Environment/Vegetation/wild-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 4.611374407582939}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [119, 81, 57]), (0.35, [73, 50, 40]), (1.0, [40, 34, 35])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0, 0.7882464), ('L', 0.6672456, 0.7882464), ('Q', 0.7967112, 0.7694787, 0.995889, 0.0656872), ('L', 0.995889, 0), ('L', 0, 0), ('Z',)], (73, 50, 40), gradient=gradient_1)
        art.path([('M', 0, 0.8914692), ('L', 0.637369, 0.8914692), ('Q', 0.7967112, 0.8820853, 0.995889, 0.1126066), ('L', 0.995889, 0.009383886), ('Q', 0.7668345, 0.7694787, 0.6274101, 0.7694787), ('L', 0, 0.7694787), ('Z',)], (82, 125, 50), gradient=gradient_2)


class ArtEnvironmentVegetationWildAssetsPart04(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\wild-assets / 4', 'source': 'Environment/Vegetation/wild-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.381679389312977}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.2619295, 0.009923664), ('Q', 0.3015449, 0.2083969, 0.3411603, 0.3076336), ('Q', 0.2975833, 0.08931298, 0.3015449, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3015449, 0.009923664), ('Q', 0.3411603, 0.3770992, 0.3807756, 0.4763359), ('Q', 0.3371987, 0.1736641, 0.3411603, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3411603, 0.009923664), ('Q', 0.3807756, 0.5458015, 0.420391, 0.6450382), ('Q', 0.3768141, 0.2580153, 0.3807756, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.3807756, 0.009923664), ('Q', 0.420391, 0.7145038, 0.4600064, 0.8137405), ('Q', 0.4164295, 0.3423664, 0.420391, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.420391, 0.009923664), ('Q', 0.4600064, 0.3572519, 0.4996218, 0.4564885), ('Q', 0.4560449, 0.1637405, 0.4600064, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4600064, 0.009923664), ('Q', 0.4996218, 0.5259542, 0.5392372, 0.6251908), ('Q', 0.4956603, 0.2480916, 0.4996218, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.4996218, 0.009923664), ('Q', 0.5392372, 0.6946565, 0.5788526, 0.7938931), ('Q', 0.5352756, 0.3324427, 0.5392372, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5392372, 0.009923664), ('Q', 0.5788526, 0.3374046, 0.6184679, 0.4366412), ('Q', 0.574891, 0.1538168, 0.5788526, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.5788526, 0.009923664), ('Q', 0.6184679, 0.5061069, 0.6580833, 0.6053435), ('Q', 0.6145064, 0.2381679, 0.6184679, 0.009923664), ('Z',)], (82, 125, 50), gradient=gradient_1)
        art.path([('M', 0.02621795, 0), ('L', 0.02621795, 0.4961832), ('Q', 0.1054487, 0.6450382, 0.1846795, 0.4862595), ('L', 0.1846795, 0.01984733), ('M', 0.5808333, 0.009923664), ('L', 0.5808333, 0.7145038), ('Q', 0.7194872, 0.9129771, 0.8284295, 0.7145038), ('L', 0.8284295, 0.01984733)], (152, 185, 57), stroke=(70, 103, 44), stroke_width=0.00991375)
        art.ellipse(0.7392949, 0.7442748, 0.1584615, 0.1290076, (212, 200, 77))
        art.ellipse(0.1153526, 0.4068702, 0.08913462, 0.07938931, (73, 140, 121))


class ArtEnvironmentVegetationWildAssetsPart05(ArtworkEntity):
    _asset_entry = {'label': 'Environment\\Vegetation\\wild-assets / 5', 'source': 'Environment/Vegetation/wild-assets.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.2704918032786885}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        gradient_2 = {'stops': [(0.0, [150, 181, 65]), (0.4, [82, 125, 50]), (1.0, [32, 62, 41])], 'axis': (0.0, 0.0, 0.4, 1.0)}
        art.path([('M', 0.4524731, 0.3314208), ('L', 0.5601075, 0.3314208), ('L', 0.5849462, 0.03601093), ('L', 0.4027957, 0.03601093), ('Z',)], (138, 89, 44), gradient=gradient_1)
        art.path([('M', 0.5021505, 0.8787978), ('Q', 0.4243226, 0.7571585, 0.3075806, 0.600765), ('L', 0.4437796, 0.6355191), ('L', 0.5021505, 0.5920765), ('L', 0.5721957, 0.6355191), ('L', 0.6967204, 0.600765), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5021505, 0.7397814), ('Q', 0.3912043, 0.6181421, 0.2247849, 0.4617486), ('L', 0.4189409, 0.4965027), ('L', 0.5021505, 0.4530601), ('L', 0.6020022, 0.4965027), ('L', 0.7795161, 0.4617486), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5021505, 0.5920765), ('Q', 0.3613978, 0.4704372, 0.1502688, 0.3140437), ('L', 0.396586, 0.3487978), ('L', 0.5021505, 0.3053552), ('L', 0.628828, 0.3487978), ('L', 0.8540323, 0.3140437), ('Z',)], (82, 125, 50), gradient=gradient_2)
        art.path([('M', 0.5021505, 0.4443716), ('Q', 0.3365591, 0.3227322, 0.08817204, 0.1663388), ('L', 0.377957, 0.2010929), ('L', 0.5021505, 0.1576503), ('L', 0.6511828, 0.2010929), ('L', 0.916129, 0.1663388), ('Z',)], (82, 125, 50), gradient=gradient_2)


class ArtParticlesCloudParticle(ArtworkEntity):
    _asset_entry = {'label': 'Particles\\cloud_particle', 'source': 'Particles/cloud_particle.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.064516129032258}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.3666667, 0.9187097), ('Q', 0.4893939, 0.9690323, 0.5630303, 0.8180645), ('Q', 0.7348485, 0.9019355, 0.7512121, 0.7090323), ('Q', 0.9393939, 0.7090323, 0.9066667, 0.5245161), ('Q', 0.9475758, 0.3316129, 0.7593939, 0.3064516), ('Q', 0.7512121, 0.1219355, 0.5793939, 0.1722581), ('Q', 0.4157576, 0.04645161, 0.3421212, 0.2393548), ('Q', 0.1457576, 0.2058065, 0.1866667, 0.3903226), ('Q', 0.06393939, 0.5496774, 0.2521212, 0.6419355), ('Q', 0.1948485, 0.8096774, 0.3666667, 0.8012903), ('Z',)], (229, 226, 201))


class ArtParticlesSteam(ArtworkEntity):
    _asset_entry = {'label': 'Particles\\steam', 'source': 'Particles/steam.png.svg', 'frames': 4, 'animated': True, 'aspect': 0.2153209109730849}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        index = int(self.animation_time * self.fps) + self.frame
        index = index % 4 if self.loop else min(3, max(0, index))
        if index == 0:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.28, 0), ('C', 0.04, 0.1369772, 0.805, 0.1883437, 0.46, 0.3081988), ('C', 0.055, 0.4708592, 0.79, 0.5222257, 0.55, 0.6506418), ('C', 0.415, 0.7105694, 0.58, 0.8133023, 0.655, 0.8561077), ('C', 0.445, 0.6848861, 0.985, 0.6763251, 0.775, 0.5222257), ('C', 0.55, 0.3595652, 0.97, 0.3081988, 0.67, 0.1797826), ('Q', 0.43, 0.07704969, 0.64, 0), ('Z',)], (167, 156, 52), 0.55)
            art.path([('M', 0.415, 0.008561077), ('C', 0.22, 0.1369772, 0.88, 0.2054658, 0.58, 0.333882), ('C', 0.31, 0.4794203, 0.91, 0.5136646, 0.67, 0.6763251)], (192, 174, 64), 0.35, fill=False, stroke_width=0.06799251)
        elif index == 1:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.28, 1.110223e-16), ('C', 0.04, 0.1426267, 0.805, 0.1961117, 0.46, 0.32091), ('C', 0.055, 0.4902792, 0.79, 0.5437642, 0.55, 0.6774767), ('C', 0.415, 0.7398759, 0.58, 0.8468459, 0.655, 0.8914168), ('C', 0.445, 0.7131334, 0.985, 0.7042192, 0.775, 0.5437642), ('C', 0.55, 0.374395, 0.97, 0.32091, 0.67, 0.1871975), ('Q', 0.43, 0.08022751, 0.64, 1.110223e-16), ('Z',)], (167, 156, 52), 0.55)
            art.path([('M', 0.415, 0.008914168), ('C', 0.22, 0.1426267, 0.88, 0.21394, 0.58, 0.3476525), ('C', 0.31, 0.4991934, 0.91, 0.5348501, 0.67, 0.7042192)], (192, 174, 64), 0.35, fill=False, stroke_width=0.06938048)
        elif index == 2:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.2768182, 1.110223e-16), ('C', 0.03954545, 0.1393814, 0.7958523, 0.1916495, 0.4547727, 0.3136082), ('C', 0.054375, 0.4791237, 0.7810227, 0.5313918, 0.54375, 0.6620619), ('C', 0.4102841, 0.7230412, 0.5734091, 0.8275773, 0.6475568, 0.871134), ('C', 0.4399432, 0.6969072, 0.9738068, 0.6881959, 0.7661932, 0.5313918), ('C', 0.54375, 0.3658763, 0.9589773, 0.3136082, 0.6623864, 0.1829381), ('Q', 0.4251136, 0.07840206, 0.6327273, 1.110223e-16), ('Z',)], (167, 156, 52), 0.55)
            art.path([('M', 0.4102841, 0.00871134), ('C', 0.2175, 0.1393814, 0.87, 0.2090722, 0.5734091, 0.3397423), ('C', 0.3064773, 0.4878351, 0.8996591, 0.5226804, 0.6623864, 0.6881959)], (192, 174, 64), 0.35, fill=False, stroke_width=0.0681958)
        elif index == 3:
            art = canvas.local(x, y, width, height)
            art.path([('M', 0.28, 0), ('C', 0.04, 0.1338843, 0.805, 0.1840909, 0.46, 0.3012397), ('C', 0.055, 0.4602273, 0.79, 0.5104339, 0.55, 0.6359504), ('C', 0.415, 0.6945248, 0.58, 0.794938, 0.655, 0.8367769), ('C', 0.445, 0.6694215, 0.985, 0.6610537, 0.775, 0.5104339), ('C', 0.55, 0.3514463, 0.97, 0.3012397, 0.67, 0.1757231), ('Q', 0.43, 0.07530992, 0.64, 0), ('Z',)], (167, 156, 52), 0.55)
            art.path([('M', 0.415, 0.008367769), ('C', 0.22, 0.1338843, 0.88, 0.2008264, 0.58, 0.326343), ('C', 0.31, 0.468595, 0.91, 0.5020661, 0.67, 0.6610537)], (192, 174, 64), 0.35, fill=False, stroke_width=0.0672205)


class ArtTextDangerSignsPart01(ArtworkEntity):
    _asset_entry = {'label': 'Text\\danger signs / 1', 'source': 'Text/danger signs.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.6646586345381527}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.rectangle(0.3698914, 0, 0.1216888, 0.9879518, (89, 69, 46))
        art.path([('M', 0.3698914, 0.9879518), ('L', 0.4915802, 0.9879518), ('L', 0.4915802, 0), ('L', 0.3698914, 0), ('L', 0.3698914, 0.9879518)], (48, 43, 34), fill=False)
        art.path([('M', 0.9408926, 0.8891566), ('L', 0.238842, 0.8891566), ('L', 0.01418577, 0.533494), ('L', 0.238842, 0.1778313), ('L', 0.9408926, 0.1778313), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(48, 43, 32), stroke_width=0.0192332)
        art.path([('M', 0.2579261, 0.7480648), ('L', 0.2579261, 0.7730723), ('L', 0.3737373, 0.7730723), ('L', 0.3737373, 0.7480648), ('L', 0.3902817, 0.7480648), ('L', 0.3902817, 0.6980497), ('L', 0.3737373, 0.6980497), ('L', 0.3737373, 0.6730422), ('L', 0.3406484, 0.6730422), ('L', 0.3406484, 0.573012), ('L', 0.3571928, 0.573012), ('L', 0.3571928, 0.4979895), ('L', 0.3406484, 0.4979895), ('L', 0.3406484, 0.4729819), ('L', 0.291015, 0.4729819), ('L', 0.291015, 0.522997), ('L', 0.2744706, 0.522997), ('L', 0.2744706, 0.6480346), ('L', 0.2579261, 0.6480346), ('L', 0.2579261, 0.6230271), ('L', 0.2248372, 0.6230271), ('L', 0.2248372, 0.6480346), ('L', 0.2082928, 0.6480346), ('L', 0.2082928, 0.7230572), ('L', 0.2248372, 0.7230572), ('L', 0.2248372, 0.7480648), ('Z',)], (47, 43, 34))
        art.path([('M', 0.4233706, 0.7480648), ('L', 0.4233706, 0.7730723), ('L', 0.4564595, 0.7730723), ('L', 0.4564595, 0.7480648), ('L', 0.473004, 0.7480648), ('L', 0.473004, 0.5980196), ('L', 0.4895484, 0.5980196), ('L', 0.4895484, 0.4979895), ('L', 0.473004, 0.4979895), ('L', 0.473004, 0.4729819), ('L', 0.4233706, 0.4729819), ('L', 0.4233706, 0.4979895), ('L', 0.4068262, 0.4979895), ('L', 0.4068262, 0.7480648), ('Z',)], (47, 43, 34))
        art.path([('M', 0.5391817, 0.7480648), ('L', 0.5391817, 0.7730723), ('L', 0.5888151, 0.7730723), ('L', 0.5888151, 0.7480648), ('L', 0.6053595, 0.7480648), ('L', 0.6053595, 0.7230572), ('L', 0.621904, 0.7230572), ('L', 0.621904, 0.7480648), ('L', 0.6384484, 0.7480648), ('L', 0.6384484, 0.7730723), ('L', 0.6715373, 0.7730723), ('L', 0.6715373, 0.7480648), ('L', 0.6880818, 0.7480648), ('L', 0.6880818, 0.6980497), ('L', 0.7046262, 0.6980497), ('L', 0.7046262, 0.5980196), ('L', 0.7211707, 0.5980196), ('L', 0.7211707, 0.4979895), ('L', 0.7046262, 0.4979895), ('L', 0.7046262, 0.4729819), ('L', 0.6715373, 0.4729819), ('L', 0.6715373, 0.4979895), ('L', 0.6549929, 0.4979895), ('L', 0.6549929, 0.6230271), ('L', 0.6384484, 0.6230271), ('L', 0.6384484, 0.5980196), ('L', 0.6053595, 0.5980196), ('L', 0.6053595, 0.6230271), ('L', 0.5888151, 0.6230271), ('L', 0.5888151, 0.6480346), ('L', 0.5722706, 0.6480346), ('L', 0.5722706, 0.573012), ('L', 0.5888151, 0.573012), ('L', 0.5888151, 0.4979895), ('L', 0.5722706, 0.4979895), ('L', 0.5722706, 0.4729819), ('L', 0.5226373, 0.4729819), ('L', 0.5226373, 0.4979895), ('L', 0.5060928, 0.4979895), ('L', 0.5060928, 0.6480346), ('L', 0.5226373, 0.6480346), ('L', 0.5226373, 0.7480648), ('Z',)], (47, 43, 34))
        art.path([('M', 0.7873485, 0.7480648), ('L', 0.7873485, 0.7730723), ('L', 0.8866151, 0.7730723), ('L', 0.8866151, 0.7480648), ('L', 0.9031596, 0.7480648), ('L', 0.9031596, 0.6980497), ('L', 0.8866151, 0.6980497), ('L', 0.8866151, 0.6730422), ('L', 0.8204373, 0.6730422), ('L', 0.8204373, 0.6480346), ('L', 0.8700707, 0.6480346), ('L', 0.8700707, 0.5980196), ('L', 0.8535262, 0.5980196), ('L', 0.8535262, 0.573012), ('L', 0.8038929, 0.573012), ('L', 0.8038929, 0.5480045), ('L', 0.8866151, 0.5480045), ('L', 0.8866151, 0.4979895), ('L', 0.8700707, 0.4979895), ('L', 0.8700707, 0.4729819), ('L', 0.7542596, 0.4729819), ('L', 0.7542596, 0.4979895), ('L', 0.7377151, 0.4979895), ('L', 0.7377151, 0.6230271), ('L', 0.7542596, 0.6230271), ('L', 0.7542596, 0.6980497), ('L', 0.770804, 0.6980497), ('L', 0.770804, 0.7480648), ('Z',)], (47, 43, 34))
        art.path([('M', 0.2168508, 0.4643429), ('L', 0.2168508, 0.4834899), ('L', 0.2568581, 0.4834899), ('L', 0.2568581, 0.4643429), ('L', 0.2768617, 0.4643429), ('L', 0.2768617, 0.4451958), ('L', 0.2868636, 0.4451958), ('L', 0.2868636, 0.3877546), ('L', 0.2768617, 0.3877546), ('L', 0.2768617, 0.3686076), ('L', 0.2868636, 0.3686076), ('L', 0.2868636, 0.3494605), ('L', 0.2968654, 0.3494605), ('L', 0.2968654, 0.2728723), ('L', 0.2768617, 0.2728723), ('L', 0.2768617, 0.2537252), ('L', 0.1968472, 0.2537252), ('L', 0.1968472, 0.2728723), ('L', 0.1868454, 0.2728723), ('L', 0.1868454, 0.3686076), ('L', 0.1968472, 0.3686076), ('L', 0.1968472, 0.4260487), ('L', 0.206849, 0.4260487), ('L', 0.206849, 0.4643429), ('Z',), ('M', 0.2468563, 0.4260487), ('L', 0.2368545, 0.4260487), ('L', 0.2368545, 0.4069017), ('L', 0.2268526, 0.4069017), ('L', 0.2268526, 0.3877546), ('L', 0.2468563, 0.3877546), ('Z',), ('M', 0.2468563, 0.3494605), ('L', 0.2268526, 0.3494605), ('L', 0.2268526, 0.3111664), ('L', 0.2468563, 0.3111664), ('Z',)], (47, 43, 34))
        art.path([('M', 0.316869, 0.4451958), ('L', 0.316869, 0.4834899), ('L', 0.3468745, 0.4834899), ('L', 0.3468745, 0.4643429), ('L', 0.3568763, 0.4643429), ('L', 0.3568763, 0.4069017), ('L', 0.3468745, 0.4069017), ('L', 0.3468745, 0.3494605), ('L', 0.3568763, 0.3494605), ('L', 0.3568763, 0.3303135), ('L', 0.3668781, 0.3303135), ('L', 0.3668781, 0.3494605), ('L', 0.3768799, 0.3494605), ('L', 0.3768799, 0.3877546), ('L', 0.3668781, 0.3877546), ('L', 0.3668781, 0.4451958), ('L', 0.3768799, 0.4451958), ('L', 0.3768799, 0.4643429), ('L', 0.3968836, 0.4643429), ('L', 0.3968836, 0.4451958), ('L', 0.4068854, 0.4451958), ('L', 0.4068854, 0.4069017), ('L', 0.4168872, 0.4069017), ('L', 0.4168872, 0.3111664), ('L', 0.4068854, 0.3111664), ('L', 0.4068854, 0.2728723), ('L', 0.3968836, 0.2728723), ('L', 0.3968836, 0.2537252), ('L', 0.3268708, 0.2537252), ('L', 0.3268708, 0.2728723), ('L', 0.316869, 0.2728723), ('L', 0.316869, 0.3111664), ('L', 0.3068672, 0.3111664), ('L', 0.3068672, 0.4451958), ('Z',)], (47, 43, 34))
        art.path([('M', 0.4568945, 0.4643429), ('L', 0.4568945, 0.4834899), ('L', 0.5269072, 0.4834899), ('L', 0.5269072, 0.4643429), ('L', 0.5369091, 0.4643429), ('L', 0.5369091, 0.4260487), ('L', 0.5269072, 0.4260487), ('L', 0.5269072, 0.4069017), ('L', 0.5069036, 0.4069017), ('L', 0.5069036, 0.3303135), ('L', 0.5169054, 0.3303135), ('L', 0.5169054, 0.2728723), ('L', 0.5069036, 0.2728723), ('L', 0.5069036, 0.2537252), ('L', 0.4768981, 0.2537252), ('L', 0.4768981, 0.2920193), ('L', 0.4668963, 0.2920193), ('L', 0.4668963, 0.3877546), ('L', 0.4568945, 0.3877546), ('L', 0.4568945, 0.3686076), ('L', 0.4368909, 0.3686076), ('L', 0.4368909, 0.3877546), ('L', 0.426889, 0.3877546), ('L', 0.426889, 0.4451958), ('L', 0.4368909, 0.4451958), ('L', 0.4368909, 0.4643429), ('Z',)], (47, 43, 34))
        art.path([('M', 0.5769163, 0.4643429), ('L', 0.5769163, 0.4834899), ('L', 0.6469291, 0.4834899), ('L', 0.6469291, 0.4643429), ('L', 0.6569309, 0.4643429), ('L', 0.6569309, 0.4260487), ('L', 0.6469291, 0.4260487), ('L', 0.6469291, 0.4069017), ('L', 0.6269254, 0.4069017), ('L', 0.6269254, 0.3303135), ('L', 0.6369273, 0.3303135), ('L', 0.6369273, 0.2728723), ('L', 0.6269254, 0.2728723), ('L', 0.6269254, 0.2537252), ('L', 0.59692, 0.2537252), ('L', 0.59692, 0.2920193), ('L', 0.5869182, 0.2920193), ('L', 0.5869182, 0.3877546), ('L', 0.5769163, 0.3877546), ('L', 0.5769163, 0.3686076), ('L', 0.5569127, 0.3686076), ('L', 0.5569127, 0.3877546), ('L', 0.5469109, 0.3877546), ('L', 0.5469109, 0.4451958), ('L', 0.5569127, 0.4451958), ('L', 0.5569127, 0.4643429), ('Z',)], (47, 43, 34))
        art.path([('M', 0.70694, 0.4643429), ('L', 0.70694, 0.4834899), ('L', 0.7369455, 0.4834899), ('L', 0.7369455, 0.4643429), ('L', 0.7569491, 0.4643429), ('L', 0.7569491, 0.4451958), ('L', 0.7669509, 0.4451958), ('L', 0.7669509, 0.4069017), ('L', 0.7769528, 0.4069017), ('L', 0.7769528, 0.3111664), ('L', 0.7669509, 0.3111664), ('L', 0.7669509, 0.2728723), ('L', 0.7469473, 0.2728723), ('L', 0.7469473, 0.2537252), ('L', 0.6969382, 0.2537252), ('L', 0.6969382, 0.2728723), ('L', 0.6769345, 0.2728723), ('L', 0.6769345, 0.3111664), ('L', 0.6669327, 0.3111664), ('L', 0.6669327, 0.4069017), ('L', 0.6769345, 0.4069017), ('L', 0.6769345, 0.4451958), ('L', 0.6869364, 0.4451958), ('L', 0.6869364, 0.4643429), ('Z',), ('M', 0.7269437, 0.4260487), ('L', 0.70694, 0.4260487), ('L', 0.70694, 0.4069017), ('L', 0.6969382, 0.4069017), ('L', 0.6969382, 0.3686076), ('L', 0.70694, 0.3686076), ('L', 0.70694, 0.3494605), ('L', 0.7269437, 0.3494605), ('L', 0.7269437, 0.3686076), ('L', 0.7369455, 0.3686076), ('L', 0.7369455, 0.4069017), ('L', 0.7269437, 0.4069017), ('Z',)], (47, 43, 34))
        art.path([('M', 0.8069582, 0.4643429), ('L', 0.8069582, 0.4834899), ('L', 0.8369637, 0.4834899), ('L', 0.8369637, 0.4643429), ('L', 0.8469655, 0.4643429), ('L', 0.8469655, 0.4260487), ('L', 0.8569673, 0.4260487), ('L', 0.8569673, 0.3686076), ('L', 0.8669691, 0.3686076), ('L', 0.8669691, 0.4643429), ('L', 0.876971, 0.4643429), ('L', 0.876971, 0.4834899), ('L', 0.8969746, 0.4834899), ('L', 0.8969746, 0.4643429), ('L', 0.9069764, 0.4643429), ('L', 0.9069764, 0.3494605), ('L', 0.8969746, 0.3494605), ('L', 0.8969746, 0.2728723), ('L', 0.8869728, 0.2728723), ('L', 0.8869728, 0.2537252), ('L', 0.8569673, 0.2537252), ('L', 0.8569673, 0.2728723), ('L', 0.8469655, 0.2728723), ('L', 0.8469655, 0.3111664), ('L', 0.8369637, 0.3111664), ('L', 0.8369637, 0.3686076), ('L', 0.8269619, 0.3686076), ('L', 0.8269619, 0.2728723), ('L', 0.81696, 0.2728723), ('L', 0.81696, 0.2537252), ('L', 0.7969564, 0.2537252), ('L', 0.7969564, 0.2728723), ('L', 0.7869546, 0.2728723), ('L', 0.7869546, 0.3877546), ('L', 0.7969564, 0.3877546), ('L', 0.7969564, 0.4643429), ('Z',)], (47, 43, 34))


class ArtTextDangerSignsPart02(ArtworkEntity):
    _asset_entry = {'label': 'Text\\danger signs / 2', 'source': 'Text/danger signs.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.065610859728507}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [188, 145, 73]), (0.5, [138, 89, 44]), (1.0, [79, 50, 30])], 'axis': (0.0, 0.0, 0.3, 1.0)}
        art.rectangle(0.368368, 0.01809955, 0.1156188, 0.9751131, (89, 69, 46))
        art.path([('M', 0.368368, 0.9932127), ('L', 0.4839869, 0.9932127), ('L', 0.4839869, 0.01809955), ('L', 0.368368, 0.01809955), ('L', 0.368368, 0.9932127)], (48, 43, 34), fill=False)
        art.path([('M', 0.04819277, 0.8761991), ('L', 0.7152245, 0.8761991), ('L', 0.9286747, 0.5251584), ('L', 0.7152245, 0.1936199), ('L', 0.04819277, 0.1936199), ('Z',)], (138, 89, 44), gradient=gradient_1, stroke=(48, 43, 32), stroke_width=0.01862516)
        art.path([('M', 0.1326423, 0.6090128), ('L', 0.1326423, 0.6313132), ('L', 0.1889694, 0.6313132), ('L', 0.1889694, 0.6090128), ('L', 0.2077451, 0.6090128), ('L', 0.2077451, 0.5867124), ('L', 0.217133, 0.5867124), ('L', 0.217133, 0.5421116), ('L', 0.2265208, 0.5421116), ('L', 0.2265208, 0.4083092), ('L', 0.217133, 0.4083092), ('L', 0.217133, 0.3860088), ('L', 0.2077451, 0.3860088), ('L', 0.2077451, 0.3637084), ('L', 0.1326423, 0.3637084), ('L', 0.1326423, 0.45291), ('L', 0.1232544, 0.45291), ('L', 0.1232544, 0.6090128), ('Z',), ('M', 0.1795816, 0.5421116), ('L', 0.1608058, 0.5421116), ('L', 0.1608058, 0.4752104), ('L', 0.1701937, 0.4752104), ('L', 0.1701937, 0.45291), ('L', 0.1795816, 0.45291), ('L', 0.1795816, 0.4752104), ('L', 0.1889694, 0.4752104), ('L', 0.1889694, 0.5198112), ('L', 0.1795816, 0.5198112), ('Z',)], (47, 43, 34))
        art.path([('M', 0.282848, 0.6090128), ('L', 0.282848, 0.6313132), ('L', 0.3203994, 0.6313132), ('L', 0.3203994, 0.6090128), ('L', 0.3297872, 0.6090128), ('L', 0.3297872, 0.564412), ('L', 0.3391751, 0.564412), ('L', 0.3391751, 0.3860088), ('L', 0.3297872, 0.3860088), ('L', 0.3297872, 0.3637084), ('L', 0.3110115, 0.3637084), ('L', 0.3110115, 0.3860088), ('L', 0.3016237, 0.3860088), ('L', 0.3016237, 0.4083092), ('L', 0.2922358, 0.4083092), ('L', 0.2922358, 0.4306096), ('L', 0.2734601, 0.4306096), ('L', 0.2734601, 0.4083092), ('L', 0.2640722, 0.4083092), ('L', 0.2640722, 0.3860088), ('L', 0.2452965, 0.3860088), ('L', 0.2452965, 0.4083092), ('L', 0.2359087, 0.4083092), ('L', 0.2359087, 0.4752104), ('L', 0.2452965, 0.4752104), ('L', 0.2452965, 0.5198112), ('L', 0.2546844, 0.5198112), ('L', 0.2546844, 0.564412), ('L', 0.2640722, 0.564412), ('L', 0.2640722, 0.5867124), ('L', 0.2734601, 0.5867124), ('L', 0.2734601, 0.6090128), ('Z',), ('M', 0.3110115, 0.5421116), ('L', 0.2922358, 0.5421116), ('L', 0.2922358, 0.5198112), ('L', 0.282848, 0.5198112), ('L', 0.282848, 0.4975108), ('L', 0.3016237, 0.4975108), ('L', 0.3016237, 0.4752104), ('L', 0.3110115, 0.4752104), ('Z',)], (47, 43, 34))
        art.path([('M', 0.3673386, 0.6090128), ('L', 0.3673386, 0.6313132), ('L', 0.3955022, 0.6313132), ('L', 0.3955022, 0.6090128), ('L', 0.4048901, 0.6090128), ('L', 0.4048901, 0.564412), ('L', 0.4142779, 0.564412), ('L', 0.4142779, 0.4975108), ('L', 0.4236658, 0.4975108), ('L', 0.4236658, 0.6090128), ('L', 0.4330536, 0.6090128), ('L', 0.4330536, 0.6313132), ('L', 0.4518293, 0.6313132), ('L', 0.4518293, 0.6090128), ('L', 0.4612172, 0.6090128), ('L', 0.4612172, 0.4752104), ('L', 0.4518293, 0.4752104), ('L', 0.4518293, 0.3860088), ('L', 0.4424415, 0.3860088), ('L', 0.4424415, 0.3637084), ('L', 0.4142779, 0.3637084), ('L', 0.4142779, 0.3860088), ('L', 0.4048901, 0.3860088), ('L', 0.4048901, 0.4306096), ('L', 0.3955022, 0.4306096), ('L', 0.3955022, 0.4975108), ('L', 0.3861143, 0.4975108), ('L', 0.3861143, 0.3860088), ('L', 0.3767265, 0.3860088), ('L', 0.3767265, 0.3637084), ('L', 0.3579508, 0.3637084), ('L', 0.3579508, 0.3860088), ('L', 0.3485629, 0.3860088), ('L', 0.3485629, 0.5198112), ('L', 0.3579508, 0.5198112), ('L', 0.3579508, 0.6090128), ('Z',)], (47, 43, 34))
        art.path([('M', 0.5081565, 0.6090128), ('L', 0.5081565, 0.6313132), ('L', 0.5550957, 0.6313132), ('L', 0.5550957, 0.6090128), ('L', 0.5644836, 0.6090128), ('L', 0.5644836, 0.564412), ('L', 0.5550957, 0.564412), ('L', 0.5550957, 0.5421116), ('L', 0.5175443, 0.5421116), ('L', 0.5175443, 0.5198112), ('L', 0.5081565, 0.5198112), ('L', 0.5081565, 0.45291), ('L', 0.5175443, 0.45291), ('L', 0.5175443, 0.4306096), ('L', 0.53632, 0.4306096), ('L', 0.53632, 0.45291), ('L', 0.5175443, 0.45291), ('L', 0.5175443, 0.4975108), ('L', 0.5269322, 0.4975108), ('L', 0.5269322, 0.5198112), ('L', 0.5644836, 0.5198112), ('L', 0.5644836, 0.4975108), ('L', 0.5738714, 0.4975108), ('L', 0.5738714, 0.4306096), ('L', 0.5644836, 0.4306096), ('L', 0.5644836, 0.3860088), ('L', 0.5457079, 0.3860088), ('L', 0.5457079, 0.3637084), ('L', 0.4987686, 0.3637084), ('L', 0.4987686, 0.3860088), ('L', 0.4799929, 0.3860088), ('L', 0.4799929, 0.4306096), ('L', 0.470605, 0.4306096), ('L', 0.470605, 0.5421116), ('L', 0.4799929, 0.5421116), ('L', 0.4799929, 0.5867124), ('L', 0.4893807, 0.5867124), ('L', 0.4893807, 0.6090128), ('Z',)], (47, 43, 34))
        art.path([('M', 0.6114228, 0.6090128), ('L', 0.6114228, 0.6313132), ('L', 0.66775, 0.6313132), ('L', 0.66775, 0.6090128), ('L', 0.6771378, 0.6090128), ('L', 0.6771378, 0.564412), ('L', 0.66775, 0.564412), ('L', 0.66775, 0.5421116), ('L', 0.6301986, 0.5421116), ('L', 0.6301986, 0.5198112), ('L', 0.6583621, 0.5198112), ('L', 0.6583621, 0.4752104), ('L', 0.6489743, 0.4752104), ('L', 0.6489743, 0.45291), ('L', 0.6208107, 0.45291), ('L', 0.6208107, 0.4306096), ('L', 0.66775, 0.4306096), ('L', 0.66775, 0.3860088), ('L', 0.6583621, 0.3860088), ('L', 0.6583621, 0.3637084), ('L', 0.5926471, 0.3637084), ('L', 0.5926471, 0.3860088), ('L', 0.5832593, 0.3860088), ('L', 0.5832593, 0.4975108), ('L', 0.5926471, 0.4975108), ('L', 0.5926471, 0.564412), ('L', 0.602035, 0.564412), ('L', 0.602035, 0.6090128), ('Z',)], (47, 43, 34))
        art.path([('M', 0.7146892, 0.6090128), ('L', 0.7146892, 0.6313132), ('L', 0.7710164, 0.6313132), ('L', 0.7710164, 0.6090128), ('L', 0.7804042, 0.6090128), ('L', 0.7804042, 0.5867124), ('L', 0.7897921, 0.5867124), ('L', 0.7897921, 0.4975108), ('L', 0.7804042, 0.4975108), ('L', 0.7804042, 0.4752104), ('L', 0.7710164, 0.4752104), ('L', 0.7710164, 0.45291), ('L', 0.7804042, 0.45291), ('L', 0.7804042, 0.4306096), ('L', 0.7897921, 0.4306096), ('L', 0.7897921, 0.3860088), ('L', 0.7804042, 0.3860088), ('L', 0.7804042, 0.3637084), ('L', 0.7522407, 0.3637084), ('L', 0.7522407, 0.3860088), ('L', 0.7428528, 0.3860088), ('L', 0.7428528, 0.4083092), ('L', 0.733465, 0.4083092), ('L', 0.733465, 0.4306096), ('L', 0.7240771, 0.4306096), ('L', 0.7240771, 0.3860088), ('L', 0.7146892, 0.3860088), ('L', 0.7146892, 0.3637084), ('L', 0.6959135, 0.3637084), ('L', 0.6959135, 0.3860088), ('L', 0.6865257, 0.3860088), ('L', 0.6865257, 0.4975108), ('L', 0.6959135, 0.4975108), ('L', 0.6959135, 0.564412), ('L', 0.7053014, 0.564412), ('L', 0.7053014, 0.6090128), ('Z',), ('M', 0.7522407, 0.564412), ('L', 0.733465, 0.564412), ('L', 0.733465, 0.5421116), ('L', 0.7240771, 0.5421116), ('L', 0.7240771, 0.4975108), ('L', 0.7428528, 0.4975108), ('L', 0.7428528, 0.5198112), ('L', 0.7522407, 0.5198112), ('Z',)], (47, 43, 34))




class ArtTextDontTrustHimBlood(ArtworkEntity):
    _asset_entry = {'label': 'Text\\dont trust him -blood', 'source': 'Text/dont trust him -blood.png.svg', 'frames': 1, 'animated': False, 'aspect': 1.0}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        art.path([('M', 0.02676773, 0.8044089), ('L', 0.02676773, 0.8251978), ('L', 0.1439369, 0.8251978), ('L', 0.1439369, 0.8044089), ('L', 0.1829933, 0.8044089), ('L', 0.1829933, 0.78362), ('L', 0.2025215, 0.78362), ('L', 0.2025215, 0.7420422), ('L', 0.2220497, 0.7420422), ('L', 0.2220497, 0.617309), ('L', 0.2025215, 0.617309), ('L', 0.2025215, 0.5965201), ('L', 0.1829933, 0.5965201), ('L', 0.1829933, 0.5757312), ('L', 0.02676773, 0.5757312), ('L', 0.02676773, 0.6588867), ('L', 0.007239533, 0.6588867), ('L', 0.007239533, 0.8044089), ('Z',), ('M', 0.1244087, 0.7420422), ('L', 0.08535233, 0.7420422), ('L', 0.08535233, 0.6796756), ('L', 0.1048805, 0.6796756), ('L', 0.1048805, 0.6588867), ('L', 0.1244087, 0.6588867), ('L', 0.1244087, 0.6796756), ('L', 0.1439369, 0.6796756), ('L', 0.1439369, 0.7212534), ('L', 0.1244087, 0.7212534), ('Z',)], (138, 32, 31))
        art.path([('M', 0.3196907, 0.8044089), ('L', 0.3196907, 0.8251978), ('L', 0.3782753, 0.8251978), ('L', 0.3782753, 0.8044089), ('L', 0.4173317, 0.8044089), ('L', 0.4173317, 0.78362), ('L', 0.4368599, 0.78362), ('L', 0.4368599, 0.7420422), ('L', 0.4563881, 0.7420422), ('L', 0.4563881, 0.6380978), ('L', 0.4368599, 0.6380978), ('L', 0.4368599, 0.5965201), ('L', 0.3978035, 0.5965201), ('L', 0.3978035, 0.5757312), ('L', 0.3001625, 0.5757312), ('L', 0.3001625, 0.5965201), ('L', 0.2611061, 0.5965201), ('L', 0.2611061, 0.6380978), ('L', 0.2415779, 0.6380978), ('L', 0.2415779, 0.7420422), ('L', 0.2611061, 0.7420422), ('L', 0.2611061, 0.78362), ('L', 0.2806343, 0.78362), ('L', 0.2806343, 0.8044089), ('Z',), ('M', 0.3587471, 0.7628311), ('L', 0.3196907, 0.7628311), ('L', 0.3196907, 0.7420422), ('L', 0.3001625, 0.7420422), ('L', 0.3001625, 0.7004645), ('L', 0.3196907, 0.7004645), ('L', 0.3196907, 0.6796756), ('L', 0.3587471, 0.6796756), ('L', 0.3587471, 0.7004645), ('L', 0.3782753, 0.7004645), ('L', 0.3782753, 0.7420422), ('L', 0.3587471, 0.7420422), ('Z',)], (138, 32, 31))
        art.path([('M', 0.5149727, 0.8044089), ('L', 0.5149727, 0.8251978), ('L', 0.5735573, 0.8251978), ('L', 0.5735573, 0.8044089), ('L', 0.5930855, 0.8044089), ('L', 0.5930855, 0.7628311), ('L', 0.6126137, 0.7628311), ('L', 0.6126137, 0.7004645), ('L', 0.6321419, 0.7004645), ('L', 0.6321419, 0.8044089), ('L', 0.6516701, 0.8044089), ('L', 0.6516701, 0.8251978), ('L', 0.6907265, 0.8251978), ('L', 0.6907265, 0.8044089), ('L', 0.7102547, 0.8044089), ('L', 0.7102547, 0.6796756), ('L', 0.6907265, 0.6796756), ('L', 0.6907265, 0.5965201), ('L', 0.6711983, 0.5965201), ('L', 0.6711983, 0.5757312), ('L', 0.6126137, 0.5757312), ('L', 0.6126137, 0.5965201), ('L', 0.5930855, 0.5965201), ('L', 0.5930855, 0.6380978), ('L', 0.5735573, 0.6380978), ('L', 0.5735573, 0.7004645), ('L', 0.5540291, 0.7004645), ('L', 0.5540291, 0.5965201), ('L', 0.5345009, 0.5965201), ('L', 0.5345009, 0.5757312), ('L', 0.4954445, 0.5757312), ('L', 0.4954445, 0.5965201), ('L', 0.4759163, 0.5965201), ('L', 0.4759163, 0.7212534), ('L', 0.4954445, 0.7212534), ('L', 0.4954445, 0.8044089), ('Z',)], (138, 32, 31))
        art.path([('M', 0.7297829, 0.7628311), ('L', 0.7297829, 0.8459867), ('L', 0.7688393, 0.8459867), ('L', 0.7688393, 0.78362), ('L', 0.7493111, 0.78362), ('L', 0.7493111, 0.7628311), ('Z',)], (138, 32, 31))
        art.path([('M', 0.8469521, 0.8044089), ('L', 0.8469521, 0.8251978), ('L', 0.9836495, 0.8251978), ('L', 0.9836495, 0.8044089), ('L', 1.003178, 0.8044089), ('L', 1.003178, 0.7628311), ('L', 0.9836495, 0.7628311), ('L', 0.9836495, 0.7420422), ('L', 0.9445931, 0.7420422), ('L', 0.9445931, 0.6588867), ('L', 0.9641213, 0.6588867), ('L', 0.9641213, 0.5965201), ('L', 0.9445931, 0.5965201), ('L', 0.9445931, 0.5757312), ('L', 0.8860085, 0.5757312), ('L', 0.8860085, 0.617309), ('L', 0.8664803, 0.617309), ('L', 0.8664803, 0.7212534), ('L', 0.8469521, 0.7212534), ('L', 0.8469521, 0.7004645), ('L', 0.8078957, 0.7004645), ('L', 0.8078957, 0.7212534), ('L', 0.7883675, 0.7212534), ('L', 0.7883675, 0.78362), ('L', 0.8078957, 0.78362), ('L', 0.8078957, 0.8044089), ('Z',)], (138, 32, 31))
        art.path([('M', 0.01634062, 0.5526324), ('L', 0.01634062, 0.5726513), ('L', 0.1479751, 0.5726513), ('L', 0.1479751, 0.5526324), ('L', 0.16678, 0.5526324), ('L', 0.16678, 0.5125946), ('L', 0.1479751, 0.5125946), ('L', 0.1479751, 0.4925757), ('L', 0.1103653, 0.4925757), ('L', 0.1103653, 0.4125), ('L', 0.1291702, 0.4125), ('L', 0.1291702, 0.3524432), ('L', 0.1103653, 0.3524432), ('L', 0.1103653, 0.3324243), ('L', 0.05395048, 0.3324243), ('L', 0.05395048, 0.3724622), ('L', 0.03514555, 0.3724622), ('L', 0.03514555, 0.4725568), ('L', 0.01634062, 0.4725568), ('L', 0.01634062, 0.4525378), ('L', -0.02126923, 0.4525378), ('L', -0.02126923, 0.4725568), ('L', -0.04007416, 0.4725568), ('L', -0.04007416, 0.5326135), ('L', -0.02126923, 0.5326135), ('L', -0.02126923, 0.5526324), ('Z',)], (138, 32, 31))
        art.path([('M', 0.2419998, 0.5526324), ('L', 0.2419998, 0.5726513), ('L', 0.3548293, 0.5726513), ('L', 0.3548293, 0.5526324), ('L', 0.3736343, 0.5526324), ('L', 0.3736343, 0.5326135), ('L', 0.3924392, 0.5326135), ('L', 0.3924392, 0.4525378), ('L', 0.3736343, 0.4525378), ('L', 0.3736343, 0.4325189), ('L', 0.3548293, 0.4325189), ('L', 0.3548293, 0.4125), ('L', 0.3736343, 0.4125), ('L', 0.3736343, 0.3924811), ('L', 0.3924392, 0.3924811), ('L', 0.3924392, 0.3524432), ('L', 0.3736343, 0.3524432), ('L', 0.3736343, 0.3324243), ('L', 0.3172195, 0.3324243), ('L', 0.3172195, 0.3524432), ('L', 0.2984145, 0.3524432), ('L', 0.2984145, 0.3724622), ('L', 0.2796096, 0.3724622), ('L', 0.2796096, 0.3924811), ('L', 0.2608047, 0.3924811), ('L', 0.2608047, 0.3524432), ('L', 0.2419998, 0.3524432), ('L', 0.2419998, 0.3324243), ('L', 0.2043899, 0.3324243), ('L', 0.2043899, 0.3524432), ('L', 0.185585, 0.3524432), ('L', 0.185585, 0.4525378), ('L', 0.2043899, 0.4525378), ('L', 0.2043899, 0.5125946), ('L', 0.2231948, 0.5125946), ('L', 0.2231948, 0.5526324), ('Z',), ('M', 0.3172195, 0.5125946), ('L', 0.2796096, 0.5125946), ('L', 0.2796096, 0.4925757), ('L', 0.2608047, 0.4925757), ('L', 0.2608047, 0.4525378), ('L', 0.2984145, 0.4525378), ('L', 0.2984145, 0.4725568), ('L', 0.3172195, 0.4725568), ('Z',)], (138, 32, 31))
        art.path([('M', 0.430049, 0.5326135), ('L', 0.430049, 0.5726513), ('L', 0.4864638, 0.5726513), ('L', 0.4864638, 0.5526324), ('L', 0.5052688, 0.5526324), ('L', 0.5052688, 0.4925757), ('L', 0.4864638, 0.4925757), ('L', 0.4864638, 0.4325189), ('L', 0.5052688, 0.4325189), ('L', 0.5052688, 0.4125), ('L', 0.5240737, 0.4125), ('L', 0.5240737, 0.4325189), ('L', 0.5428786, 0.4325189), ('L', 0.5428786, 0.4725568), ('L', 0.5240737, 0.4725568), ('L', 0.5240737, 0.5326135), ('L', 0.5428786, 0.5326135), ('L', 0.5428786, 0.5526324), ('L', 0.5804885, 0.5526324), ('L', 0.5804885, 0.5326135), ('L', 0.5992934, 0.5326135), ('L', 0.5992934, 0.4925757), ('L', 0.6180983, 0.4925757), ('L', 0.6180983, 0.3924811), ('L', 0.5992934, 0.3924811), ('L', 0.5992934, 0.3524432), ('L', 0.5804885, 0.3524432), ('L', 0.5804885, 0.3324243), ('L', 0.448854, 0.3324243), ('L', 0.448854, 0.3524432), ('L', 0.430049, 0.3524432), ('L', 0.430049, 0.3924811), ('L', 0.4112441, 0.3924811), ('L', 0.4112441, 0.5326135), ('Z',)], (138, 32, 31))
        art.path([('M', 0.693318, 0.5526324), ('L', 0.693318, 0.5726513), ('L', 0.7873427, 0.5726513), ('L', 0.7873427, 0.5526324), ('L', 0.8061476, 0.5526324), ('L', 0.8061476, 0.5125946), ('L', 0.7873427, 0.5125946), ('L', 0.7873427, 0.4925757), ('L', 0.7497328, 0.4925757), ('L', 0.7497328, 0.5125946), ('L', 0.7309279, 0.5125946), ('L', 0.7309279, 0.4925757), ('L', 0.7497328, 0.4925757), ('L', 0.7497328, 0.4725568), ('L', 0.7873427, 0.4725568), ('L', 0.7873427, 0.4525378), ('L', 0.8061476, 0.4525378), ('L', 0.8061476, 0.4325189), ('L', 0.8249525, 0.4325189), ('L', 0.8249525, 0.3724622), ('L', 0.8061476, 0.3724622), ('L', 0.8061476, 0.3524432), ('L', 0.7685377, 0.3524432), ('L', 0.7685377, 0.3324243), ('L', 0.6557082, 0.3324243), ('L', 0.6557082, 0.3524432), ('L', 0.6369032, 0.3524432), ('L', 0.6369032, 0.4125), ('L', 0.6557082, 0.4125), ('L', 0.6557082, 0.4325189), ('L', 0.693318, 0.4325189), ('L', 0.693318, 0.4125), ('L', 0.7309279, 0.4125), ('L', 0.7309279, 0.4325189), ('L', 0.693318, 0.4325189), ('L', 0.693318, 0.4525378), ('L', 0.6745131, 0.4525378), ('L', 0.6745131, 0.4725568), ('L', 0.6557082, 0.4725568), ('L', 0.6557082, 0.5326135), ('L', 0.6745131, 0.5326135), ('L', 0.6745131, 0.5526324), ('Z',)], (138, 32, 31))
        art.path([('M', 0.9001722, 0.5526324), ('L', 0.9001722, 0.5726513), ('L', 1.031807, 0.5726513), ('L', 1.031807, 0.5526324), ('L', 1.050612, 0.5526324), ('L', 1.050612, 0.5125946), ('L', 1.031807, 0.5125946), ('L', 1.031807, 0.4925757), ('L', 0.9941969, 0.4925757), ('L', 0.9941969, 0.4125), ('L', 1.013002, 0.4125), ('L', 1.013002, 0.3524432), ('L', 0.9941969, 0.3524432), ('L', 0.9941969, 0.3324243), ('L', 0.9377821, 0.3324243), ('L', 0.9377821, 0.3724622), ('L', 0.9189772, 0.3724622), ('L', 0.9189772, 0.4725568), ('L', 0.9001722, 0.4725568), ('L', 0.9001722, 0.4525378), ('L', 0.8625624, 0.4525378), ('L', 0.8625624, 0.4725568), ('L', 0.8437575, 0.4725568), ('L', 0.8437575, 0.5326135), ('L', 0.8625624, 0.5326135), ('L', 0.8625624, 0.5526324), ('Z',)], (138, 32, 31))
        art.path([('M', 0.2220497, 0.3116355), ('L', 0.2220497, 0.3324243), ('L', 0.2611061, 0.3324243), ('L', 0.2611061, 0.3116355), ('L', 0.2806343, 0.3116355), ('L', 0.2806343, 0.2492688), ('L', 0.3196907, 0.2492688), ('L', 0.3196907, 0.3116355), ('L', 0.3392189, 0.3116355), ('L', 0.3392189, 0.3324243), ('L', 0.3782753, 0.3324243), ('L', 0.3782753, 0.2908466), ('L', 0.3978035, 0.2908466), ('L', 0.3978035, 0.207691), ('L', 0.4173317, 0.207691), ('L', 0.4173317, 0.1037466), ('L', 0.3978035, 0.1037466), ('L', 0.3978035, 0.08295776), ('L', 0.3587471, 0.08295776), ('L', 0.3587471, 0.1037466), ('L', 0.3392189, 0.1037466), ('L', 0.3392189, 0.1661133), ('L', 0.2806343, 0.1661133), ('L', 0.2806343, 0.1037466), ('L', 0.2611061, 0.1037466), ('L', 0.2611061, 0.08295776), ('L', 0.2220497, 0.08295776), ('L', 0.2220497, 0.1037466), ('L', 0.2025215, 0.1037466), ('L', 0.2025215, 0.3116355), ('Z',)], (138, 32, 31))
        art.path([('M', 0.4563881, 0.3116355), ('L', 0.4563881, 0.3324243), ('L', 0.4954445, 0.3324243), ('L', 0.4954445, 0.3116355), ('L', 0.5149727, 0.3116355), ('L', 0.5149727, 0.1869022), ('L', 0.5345009, 0.1869022), ('L', 0.5345009, 0.1037466), ('L', 0.5149727, 0.1037466), ('L', 0.5149727, 0.08295776), ('L', 0.4563881, 0.08295776), ('L', 0.4563881, 0.1037466), ('L', 0.4368599, 0.1037466), ('L', 0.4368599, 0.3116355), ('Z',)], (138, 32, 31))
        art.path([('M', 0.5930855, 0.3116355), ('L', 0.5930855, 0.3324243), ('L', 0.6516701, 0.3324243), ('L', 0.6516701, 0.3116355), ('L', 0.6711983, 0.3116355), ('L', 0.6711983, 0.2908466), ('L', 0.6907265, 0.2908466), ('L', 0.6907265, 0.3116355), ('L', 0.7102547, 0.3116355), ('L', 0.7102547, 0.3324243), ('L', 0.7493111, 0.3324243), ('L', 0.7493111, 0.3116355), ('L', 0.7688393, 0.3116355), ('L', 0.7688393, 0.2700577), ('L', 0.7883675, 0.2700577), ('L', 0.7883675, 0.1869022), ('L', 0.8078957, 0.1869022), ('L', 0.8078957, 0.1037466), ('L', 0.7883675, 0.1037466), ('L', 0.7883675, 0.08295776), ('L', 0.7493111, 0.08295776), ('L', 0.7493111, 0.1037466), ('L', 0.7297829, 0.1037466), ('L', 0.7297829, 0.207691), ('L', 0.7102547, 0.207691), ('L', 0.7102547, 0.1869022), ('L', 0.6711983, 0.1869022), ('L', 0.6711983, 0.207691), ('L', 0.6516701, 0.207691), ('L', 0.6516701, 0.2284799), ('L', 0.6321419, 0.2284799), ('L', 0.6321419, 0.1661133), ('L', 0.6516701, 0.1661133), ('L', 0.6516701, 0.1037466), ('L', 0.6321419, 0.1037466), ('L', 0.6321419, 0.08295776), ('L', 0.5735573, 0.08295776), ('L', 0.5735573, 0.1037466), ('L', 0.5540291, 0.1037466), ('L', 0.5540291, 0.2284799), ('L', 0.5735573, 0.2284799), ('L', 0.5735573, 0.3116355), ('Z',)], (138, 32, 31))
        art.path([('M', 0.2985352, 0.6588867), ('L', 0.30625, 0.5767578), ('M', 0.6688477, 0.4125), ('L', 0.6611328, 0.338584), ('M', 0.4836914, 0.1825391), ('L', 0.4836914, 0.08398438)], (104, 24, 27), fill=False, stroke_width=0.009551967)



class ArtTextTitlePart01(ArtworkEntity):
    _asset_entry = {'label': 'Text\\title / 1', 'source': 'Text/title.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.405940594059406}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [255, 240, 161]), (0.25, [225, 207, 91]), (0.62, [180, 168, 59]), (1.0, [113, 129, 58])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [159, 180, 60]), (1.0, [53, 95, 48])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.1058642, 0.2919325), ('C', 0.07657407, 0.2019325, 0.0668107, 0.18, 0.1156276, 0.09), ('L', 0.1253909, 0.11)], (53, 85, 44), fill=False, stroke_width=0.01383337)
        art.path([('M', 0.1058642, 0.2219325), ('Q', 0.05704733, 0.2919325, 0.0668107, 0.2119325), ('Q', 0.08633745, 0.1819325, 0.1058642, 0.2219325), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.1058642, 0.16), ('Q', 0.1546811, 0.23, 0.1449177, 0.15), ('Q', 0.1253909, 0.12, 0.1058642, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.2425514, 0.2919325), ('C', 0.2620782, 0.2019325, 0.2034979, 0.25, 0.2523148, 0.16), ('L', 0.2620782, 0.18)], (53, 85, 44), fill=False, stroke_width=0.01383337)
        art.path([('M', 0.2425514, 0.2219325), ('Q', 0.1937346, 0.2919325, 0.2034979, 0.2119325), ('Q', 0.2230247, 0.1819325, 0.2425514, 0.2219325), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.2425514, 0.23), ('Q', 0.2913683, 0.3, 0.2816049, 0.22), ('Q', 0.2620782, 0.19, 0.2425514, 0.23), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.4182922, 0.2919325), ('C', 0.3987654, 0.2019325, 0.3792387, 0.15, 0.4280556, 0.06), ('L', 0.4378189, 0.08)], (53, 85, 44), fill=False, stroke_width=0.01383337)
        art.path([('M', 0.4182922, 0.2219325), ('Q', 0.3694753, 0.2919325, 0.3792387, 0.2119325), ('Q', 0.3987654, 0.1819325, 0.4182922, 0.2219325), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.4182922, 0.13), ('Q', 0.4671091, 0.2, 0.4573457, 0.12), ('Q', 0.4378189, 0.09, 0.4182922, 0.13), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.623323, 0.2919325), ('C', 0.6526132, 0.2019325, 0.5842695, 0.23, 0.6330864, 0.14), ('L', 0.6428498, 0.16)], (53, 85, 44), fill=False, stroke_width=0.01383337)
        art.path([('M', 0.623323, 0.2219325), ('Q', 0.5745062, 0.2919325, 0.5842695, 0.2119325), ('Q', 0.6037963, 0.1819325, 0.623323, 0.2219325), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.623323, 0.21), ('Q', 0.6721399, 0.28, 0.6623765, 0.2), ('Q', 0.6428498, 0.17, 0.623323, 0.21), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.8283539, 0.2919325), ('C', 0.8088272, 0.2019325, 0.7893004, 0.17, 0.8381173, 0.08), ('L', 0.8478807, 0.1)], (53, 85, 44), fill=False, stroke_width=0.01383337)
        art.path([('M', 0.8283539, 0.2219325), ('Q', 0.779537, 0.2919325, 0.7893004, 0.2119325), ('Q', 0.8088272, 0.1819325, 0.8283539, 0.2219325), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.8283539, 0.15), ('Q', 0.8771708, 0.22, 0.8674074, 0.14), ('Q', 0.8478807, 0.11, 0.8283539, 0.15), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.9162243, 0.2919325), ('C', 0.9259877, 0.2019325, 0.8771708, 0.29, 0.9259877, 0.2), ('L', 0.935751, 0.22)], (53, 85, 44), fill=False, stroke_width=0.01383337)
        art.path([('M', 0.9162243, 0.2219325), ('Q', 0.8674074, 0.2919325, 0.8771708, 0.2119325), ('Q', 0.8966975, 0.1819325, 0.9162243, 0.2219325), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.9162243, 0.27), ('Q', 0.9650412, 0.34, 0.9552778, 0.26), ('Q', 0.935751, 0.23, 0.9162243, 0.27), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.003458343)
        art.path([('M', 0.1006655, 0.6500563), ('L', 0.1006655, 0.6880675), ('L', 0.1796601, 0.6880675), ('L', 0.1796601, 0.6500563), ('L', 0.190945, 0.6500563), ('L', 0.190945, 0.5740338), ('L', 0.1796601, 0.5740338), ('L', 0.1796601, 0.5360225), ('L', 0.1570902, 0.5360225), ('L', 0.1570902, 0.3839775), ('L', 0.1683752, 0.3839775), ('L', 0.1683752, 0.2699437), ('L', 0.1570902, 0.2699437), ('L', 0.1570902, 0.2319325), ('L', 0.1232354, 0.2319325), ('L', 0.1232354, 0.307955), ('L', 0.1119505, 0.307955), ('L', 0.1119505, 0.4980113), ('L', 0.1006655, 0.4980113), ('L', 0.1006655, 0.46), ('L', 0.07809564, 0.46), ('L', 0.07809564, 0.4980113), ('L', 0.0668107, 0.4980113), ('L', 0.0668107, 0.612045), ('L', 0.07809564, 0.612045), ('L', 0.07809564, 0.6500563), ('Z',), ('M', 0.2135149, 0.6500563), ('L', 0.2135149, 0.6880675), ('L', 0.2360848, 0.6880675), ('L', 0.2360848, 0.6500563), ('L', 0.2473697, 0.6500563), ('L', 0.2473697, 0.4219887), ('L', 0.2586547, 0.4219887), ('L', 0.2586547, 0.2699437), ('L', 0.2473697, 0.2699437), ('L', 0.2473697, 0.2319325), ('L', 0.2135149, 0.2319325), ('L', 0.2135149, 0.2699437), ('L', 0.20223, 0.2699437), ('L', 0.20223, 0.6500563), ('Z',), ('M', 0.2925095, 0.6500563), ('L', 0.2925095, 0.6880675), ('L', 0.3263643, 0.6880675), ('L', 0.3263643, 0.6500563), ('L', 0.3376492, 0.6500563), ('L', 0.3376492, 0.612045), ('L', 0.3489342, 0.612045), ('L', 0.3489342, 0.6500563), ('L', 0.3602191, 0.6500563), ('L', 0.3602191, 0.6880675), ('L', 0.382789, 0.6880675), ('L', 0.382789, 0.6500563), ('L', 0.3940739, 0.6500563), ('L', 0.3940739, 0.5740338), ('L', 0.4053589, 0.5740338), ('L', 0.4053589, 0.4219887), ('L', 0.4166438, 0.4219887), ('L', 0.4166438, 0.2699437), ('L', 0.4053589, 0.2699437), ('L', 0.4053589, 0.2319325), ('L', 0.382789, 0.2319325), ('L', 0.382789, 0.2699437), ('L', 0.3715041, 0.2699437), ('L', 0.3715041, 0.46), ('L', 0.3602191, 0.46), ('L', 0.3602191, 0.4219887), ('L', 0.3376492, 0.4219887), ('L', 0.3376492, 0.46), ('L', 0.3263643, 0.46), ('L', 0.3263643, 0.4980113), ('L', 0.3150794, 0.4980113), ('L', 0.3150794, 0.3839775), ('L', 0.3263643, 0.3839775), ('L', 0.3263643, 0.2699437), ('L', 0.3150794, 0.2699437), ('L', 0.3150794, 0.2319325), ('L', 0.2812245, 0.2319325), ('L', 0.2812245, 0.2699437), ('L', 0.2699396, 0.2699437), ('L', 0.2699396, 0.4980113), ('L', 0.2812245, 0.4980113), ('L', 0.2812245, 0.6500563), ('Z',), ('M', 0.4617836, 0.6500563), ('L', 0.4617836, 0.6880675), ('L', 0.5294932, 0.6880675), ('L', 0.5294932, 0.6500563), ('L', 0.5407782, 0.6500563), ('L', 0.5407782, 0.5740338), ('L', 0.5294932, 0.5740338), ('L', 0.5294932, 0.5360225), ('L', 0.4843535, 0.5360225), ('L', 0.4843535, 0.4980113), ('L', 0.5182083, 0.4980113), ('L', 0.5182083, 0.4219887), ('L', 0.5069233, 0.4219887), ('L', 0.5069233, 0.3839775), ('L', 0.4730685, 0.3839775), ('L', 0.4730685, 0.3459662), ('L', 0.5294932, 0.3459662), ('L', 0.5294932, 0.2699437), ('L', 0.5182083, 0.2699437), ('L', 0.5182083, 0.2319325), ('L', 0.4392137, 0.2319325), ('L', 0.4392137, 0.2699437), ('L', 0.4279288, 0.2699437), ('L', 0.4279288, 0.46), ('L', 0.4392137, 0.46), ('L', 0.4392137, 0.5740338), ('L', 0.4504986, 0.5740338), ('L', 0.4504986, 0.6500563), ('Z',), ('M', 0.5972028, 0.6500563), ('L', 0.5972028, 0.6880675), ('L', 0.6423426, 0.6880675), ('L', 0.6423426, 0.6500563), ('L', 0.6536275, 0.6500563), ('L', 0.6536275, 0.5740338), ('L', 0.6423426, 0.5740338), ('L', 0.6423426, 0.5360225), ('L', 0.6084878, 0.5360225), ('L', 0.6084878, 0.4980113), ('L', 0.5972028, 0.4980113), ('L', 0.5972028, 0.4219887), ('L', 0.6084878, 0.4219887), ('L', 0.6084878, 0.3839775), ('L', 0.6310577, 0.3839775), ('L', 0.6310577, 0.4219887), ('L', 0.6536275, 0.4219887), ('L', 0.6536275, 0.3839775), ('L', 0.6649125, 0.3839775), ('L', 0.6649125, 0.2699437), ('L', 0.6423426, 0.2699437), ('L', 0.6423426, 0.2319325), ('L', 0.5972028, 0.2319325), ('L', 0.5972028, 0.2699437), ('L', 0.574633, 0.2699437), ('L', 0.574633, 0.307955), ('L', 0.563348, 0.307955), ('L', 0.563348, 0.3839775), ('L', 0.5520631, 0.3839775), ('L', 0.5520631, 0.5360225), ('L', 0.563348, 0.5360225), ('L', 0.563348, 0.612045), ('L', 0.574633, 0.612045), ('L', 0.574633, 0.6500563), ('Z',), ('M', 0.7326221, 0.6500563), ('L', 0.7326221, 0.6880675), ('L', 0.7777619, 0.6880675), ('L', 0.7777619, 0.6500563), ('L', 0.7890468, 0.6500563), ('L', 0.7890468, 0.5740338), ('L', 0.8003318, 0.5740338), ('L', 0.8003318, 0.2699437), ('L', 0.7890468, 0.2699437), ('L', 0.7890468, 0.2319325), ('L', 0.7664769, 0.2319325), ('L', 0.7664769, 0.2699437), ('L', 0.755192, 0.2699437), ('L', 0.755192, 0.307955), ('L', 0.7439071, 0.307955), ('L', 0.7439071, 0.3459662), ('L', 0.7213372, 0.3459662), ('L', 0.7213372, 0.307955), ('L', 0.7100522, 0.307955), ('L', 0.7100522, 0.2699437), ('L', 0.6874824, 0.2699437), ('L', 0.6874824, 0.307955), ('L', 0.6761974, 0.307955), ('L', 0.6761974, 0.4219887), ('L', 0.6874824, 0.4219887), ('L', 0.6874824, 0.4980113), ('L', 0.6987673, 0.4980113), ('L', 0.6987673, 0.5740338), ('L', 0.7100522, 0.5740338), ('L', 0.7100522, 0.612045), ('L', 0.7213372, 0.612045), ('L', 0.7213372, 0.6500563), ('Z',), ('M', 0.7664769, 0.5360225), ('L', 0.7439071, 0.5360225), ('L', 0.7439071, 0.4980113), ('L', 0.7326221, 0.4980113), ('L', 0.7326221, 0.46), ('L', 0.755192, 0.46), ('L', 0.755192, 0.4219887), ('L', 0.7664769, 0.4219887), ('Z',), ('M', 0.8454715, 0.6500563), ('L', 0.8454715, 0.6880675), ('L', 0.9244661, 0.6880675), ('L', 0.9244661, 0.6500563), ('L', 0.935751, 0.6500563), ('L', 0.935751, 0.5740338), ('L', 0.9244661, 0.5740338), ('L', 0.9244661, 0.5360225), ('L', 0.9018962, 0.5360225), ('L', 0.9018962, 0.3839775), ('L', 0.9131812, 0.3839775), ('L', 0.9131812, 0.2699437), ('L', 0.9018962, 0.2699437), ('L', 0.9018962, 0.2319325), ('L', 0.8680414, 0.2319325), ('L', 0.8680414, 0.307955), ('L', 0.8567565, 0.307955), ('L', 0.8567565, 0.4980113), ('L', 0.8454715, 0.4980113), ('L', 0.8454715, 0.46), ('L', 0.8229016, 0.46), ('L', 0.8229016, 0.4980113), ('L', 0.8116167, 0.4980113), ('L', 0.8116167, 0.612045), ('L', 0.8229016, 0.612045), ('L', 0.8229016, 0.6500563), ('Z',)], (67, 61, 37), stroke=(32, 60, 40), stroke_width=0.04940489)
        art.path([('M', 0.1006655, 0.6660563), ('L', 0.1006655, 0.7040675), ('L', 0.1796601, 0.7040675), ('L', 0.1796601, 0.6660563), ('L', 0.190945, 0.6660563), ('L', 0.190945, 0.5900338), ('L', 0.1796601, 0.5900338), ('L', 0.1796601, 0.5520225), ('L', 0.1570902, 0.5520225), ('L', 0.1570902, 0.3999775), ('L', 0.1683752, 0.3999775), ('L', 0.1683752, 0.2859437), ('L', 0.1570902, 0.2859437), ('L', 0.1570902, 0.2479325), ('L', 0.1232354, 0.2479325), ('L', 0.1232354, 0.323955), ('L', 0.1119505, 0.323955), ('L', 0.1119505, 0.5140113), ('L', 0.1006655, 0.5140113), ('L', 0.1006655, 0.476), ('L', 0.07809564, 0.476), ('L', 0.07809564, 0.5140113), ('L', 0.0668107, 0.5140113), ('L', 0.0668107, 0.628045), ('L', 0.07809564, 0.628045), ('L', 0.07809564, 0.6660563), ('Z',), ('M', 0.2135149, 0.6660563), ('L', 0.2135149, 0.7040675), ('L', 0.2360848, 0.7040675), ('L', 0.2360848, 0.6660563), ('L', 0.2473697, 0.6660563), ('L', 0.2473697, 0.4379887), ('L', 0.2586547, 0.4379887), ('L', 0.2586547, 0.2859437), ('L', 0.2473697, 0.2859437), ('L', 0.2473697, 0.2479325), ('L', 0.2135149, 0.2479325), ('L', 0.2135149, 0.2859437), ('L', 0.20223, 0.2859437), ('L', 0.20223, 0.6660563), ('Z',), ('M', 0.2925095, 0.6660563), ('L', 0.2925095, 0.7040675), ('L', 0.3263643, 0.7040675), ('L', 0.3263643, 0.6660563), ('L', 0.3376492, 0.6660563), ('L', 0.3376492, 0.628045), ('L', 0.3489342, 0.628045), ('L', 0.3489342, 0.6660563), ('L', 0.3602191, 0.6660563), ('L', 0.3602191, 0.7040675), ('L', 0.382789, 0.7040675), ('L', 0.382789, 0.6660563), ('L', 0.3940739, 0.6660563), ('L', 0.3940739, 0.5900338), ('L', 0.4053589, 0.5900338), ('L', 0.4053589, 0.4379887), ('L', 0.4166438, 0.4379887), ('L', 0.4166438, 0.2859437), ('L', 0.4053589, 0.2859437), ('L', 0.4053589, 0.2479325), ('L', 0.382789, 0.2479325), ('L', 0.382789, 0.2859437), ('L', 0.3715041, 0.2859437), ('L', 0.3715041, 0.476), ('L', 0.3602191, 0.476), ('L', 0.3602191, 0.4379887), ('L', 0.3376492, 0.4379887), ('L', 0.3376492, 0.476), ('L', 0.3263643, 0.476), ('L', 0.3263643, 0.5140113), ('L', 0.3150794, 0.5140113), ('L', 0.3150794, 0.3999775), ('L', 0.3263643, 0.3999775), ('L', 0.3263643, 0.2859437), ('L', 0.3150794, 0.2859437), ('L', 0.3150794, 0.2479325), ('L', 0.2812245, 0.2479325), ('L', 0.2812245, 0.2859437), ('L', 0.2699396, 0.2859437), ('L', 0.2699396, 0.5140113), ('L', 0.2812245, 0.5140113), ('L', 0.2812245, 0.6660563), ('Z',), ('M', 0.4617836, 0.6660563), ('L', 0.4617836, 0.7040675), ('L', 0.5294932, 0.7040675), ('L', 0.5294932, 0.6660563), ('L', 0.5407782, 0.6660563), ('L', 0.5407782, 0.5900338), ('L', 0.5294932, 0.5900338), ('L', 0.5294932, 0.5520225), ('L', 0.4843535, 0.5520225), ('L', 0.4843535, 0.5140113), ('L', 0.5182083, 0.5140113), ('L', 0.5182083, 0.4379887), ('L', 0.5069233, 0.4379887), ('L', 0.5069233, 0.3999775), ('L', 0.4730685, 0.3999775), ('L', 0.4730685, 0.3619662), ('L', 0.5294932, 0.3619662), ('L', 0.5294932, 0.2859437), ('L', 0.5182083, 0.2859437), ('L', 0.5182083, 0.2479325), ('L', 0.4392137, 0.2479325), ('L', 0.4392137, 0.2859437), ('L', 0.4279288, 0.2859437), ('L', 0.4279288, 0.476), ('L', 0.4392137, 0.476), ('L', 0.4392137, 0.5900338), ('L', 0.4504986, 0.5900338), ('L', 0.4504986, 0.6660563), ('Z',), ('M', 0.5972028, 0.6660563), ('L', 0.5972028, 0.7040675), ('L', 0.6423426, 0.7040675), ('L', 0.6423426, 0.6660563), ('L', 0.6536275, 0.6660563), ('L', 0.6536275, 0.5900338), ('L', 0.6423426, 0.5900338), ('L', 0.6423426, 0.5520225), ('L', 0.6084878, 0.5520225), ('L', 0.6084878, 0.5140113), ('L', 0.5972028, 0.5140113), ('L', 0.5972028, 0.4379887), ('L', 0.6084878, 0.4379887), ('L', 0.6084878, 0.3999775), ('L', 0.6310577, 0.3999775), ('L', 0.6310577, 0.4379887), ('L', 0.6536275, 0.4379887), ('L', 0.6536275, 0.3999775), ('L', 0.6649125, 0.3999775), ('L', 0.6649125, 0.2859437), ('L', 0.6423426, 0.2859437), ('L', 0.6423426, 0.2479325), ('L', 0.5972028, 0.2479325), ('L', 0.5972028, 0.2859437), ('L', 0.574633, 0.2859437), ('L', 0.574633, 0.323955), ('L', 0.563348, 0.323955), ('L', 0.563348, 0.3999775), ('L', 0.5520631, 0.3999775), ('L', 0.5520631, 0.5520225), ('L', 0.563348, 0.5520225), ('L', 0.563348, 0.628045), ('L', 0.574633, 0.628045), ('L', 0.574633, 0.6660563), ('Z',), ('M', 0.7326221, 0.6660563), ('L', 0.7326221, 0.7040675), ('L', 0.7777619, 0.7040675), ('L', 0.7777619, 0.6660563), ('L', 0.7890468, 0.6660563), ('L', 0.7890468, 0.5900338), ('L', 0.8003318, 0.5900338), ('L', 0.8003318, 0.2859437), ('L', 0.7890468, 0.2859437), ('L', 0.7890468, 0.2479325), ('L', 0.7664769, 0.2479325), ('L', 0.7664769, 0.2859437), ('L', 0.755192, 0.2859437), ('L', 0.755192, 0.323955), ('L', 0.7439071, 0.323955), ('L', 0.7439071, 0.3619662), ('L', 0.7213372, 0.3619662), ('L', 0.7213372, 0.323955), ('L', 0.7100522, 0.323955), ('L', 0.7100522, 0.2859437), ('L', 0.6874824, 0.2859437), ('L', 0.6874824, 0.323955), ('L', 0.6761974, 0.323955), ('L', 0.6761974, 0.4379887), ('L', 0.6874824, 0.4379887), ('L', 0.6874824, 0.5140113), ('L', 0.6987673, 0.5140113), ('L', 0.6987673, 0.5900338), ('L', 0.7100522, 0.5900338), ('L', 0.7100522, 0.628045), ('L', 0.7213372, 0.628045), ('L', 0.7213372, 0.6660563), ('Z',), ('M', 0.7664769, 0.5520225), ('L', 0.7439071, 0.5520225), ('L', 0.7439071, 0.5140113), ('L', 0.7326221, 0.5140113), ('L', 0.7326221, 0.476), ('L', 0.755192, 0.476), ('L', 0.755192, 0.4379887), ('L', 0.7664769, 0.4379887), ('Z',), ('M', 0.8454715, 0.6660563), ('L', 0.8454715, 0.7040675), ('L', 0.9244661, 0.7040675), ('L', 0.9244661, 0.6660563), ('L', 0.935751, 0.6660563), ('L', 0.935751, 0.5900338), ('L', 0.9244661, 0.5900338), ('L', 0.9244661, 0.5520225), ('L', 0.9018962, 0.5520225), ('L', 0.9018962, 0.3999775), ('L', 0.9131812, 0.3999775), ('L', 0.9131812, 0.2859437), ('L', 0.9018962, 0.2859437), ('L', 0.9018962, 0.2479325), ('L', 0.8680414, 0.2479325), ('L', 0.8680414, 0.323955), ('L', 0.8567565, 0.323955), ('L', 0.8567565, 0.5140113), ('L', 0.8454715, 0.5140113), ('L', 0.8454715, 0.476), ('L', 0.8229016, 0.476), ('L', 0.8229016, 0.5140113), ('L', 0.8116167, 0.5140113), ('L', 0.8116167, 0.628045), ('L', 0.8229016, 0.628045), ('L', 0.8229016, 0.6660563), ('Z',)], (101, 83, 46), stroke=(104, 85, 46), stroke_width=0.02766674)
        art.path([('M', 0.09578383, 0.6900563), ('L', 0.09578383, 0.7280675), ('L', 0.1747784, 0.7280675), ('L', 0.1747784, 0.6900563), ('L', 0.1860633, 0.6900563), ('L', 0.1860633, 0.6140338), ('L', 0.1747784, 0.6140338), ('L', 0.1747784, 0.5760225), ('L', 0.1522085, 0.5760225), ('L', 0.1522085, 0.4239775), ('L', 0.1634935, 0.4239775), ('L', 0.1634935, 0.3099437), ('L', 0.1522085, 0.3099437), ('L', 0.1522085, 0.2719325), ('L', 0.1183537, 0.2719325), ('L', 0.1183537, 0.347955), ('L', 0.1070688, 0.347955), ('L', 0.1070688, 0.5380113), ('L', 0.09578383, 0.5380113), ('L', 0.09578383, 0.5), ('L', 0.07321395, 0.5), ('L', 0.07321395, 0.5380113), ('L', 0.06192901, 0.5380113), ('L', 0.06192901, 0.652045), ('L', 0.07321395, 0.652045), ('L', 0.07321395, 0.6900563), ('Z',), ('M', 0.2086332, 0.6900563), ('L', 0.2086332, 0.7280675), ('L', 0.2312031, 0.7280675), ('L', 0.2312031, 0.6900563), ('L', 0.242488, 0.6900563), ('L', 0.242488, 0.4619887), ('L', 0.253773, 0.4619887), ('L', 0.253773, 0.3099437), ('L', 0.242488, 0.3099437), ('L', 0.242488, 0.2719325), ('L', 0.2086332, 0.2719325), ('L', 0.2086332, 0.3099437), ('L', 0.1973483, 0.3099437), ('L', 0.1973483, 0.6900563), ('Z',), ('M', 0.2876278, 0.6900563), ('L', 0.2876278, 0.7280675), ('L', 0.3214826, 0.7280675), ('L', 0.3214826, 0.6900563), ('L', 0.3327676, 0.6900563), ('L', 0.3327676, 0.652045), ('L', 0.3440525, 0.652045), ('L', 0.3440525, 0.6900563), ('L', 0.3553374, 0.6900563), ('L', 0.3553374, 0.7280675), ('L', 0.3779073, 0.7280675), ('L', 0.3779073, 0.6900563), ('L', 0.3891923, 0.6900563), ('L', 0.3891923, 0.6140338), ('L', 0.4004772, 0.6140338), ('L', 0.4004772, 0.4619887), ('L', 0.4117621, 0.4619887), ('L', 0.4117621, 0.3099437), ('L', 0.4004772, 0.3099437), ('L', 0.4004772, 0.2719325), ('L', 0.3779073, 0.2719325), ('L', 0.3779073, 0.3099437), ('L', 0.3666224, 0.3099437), ('L', 0.3666224, 0.5), ('L', 0.3553374, 0.5), ('L', 0.3553374, 0.4619887), ('L', 0.3327676, 0.4619887), ('L', 0.3327676, 0.5), ('L', 0.3214826, 0.5), ('L', 0.3214826, 0.5380113), ('L', 0.3101977, 0.5380113), ('L', 0.3101977, 0.4239775), ('L', 0.3214826, 0.4239775), ('L', 0.3214826, 0.3099437), ('L', 0.3101977, 0.3099437), ('L', 0.3101977, 0.2719325), ('L', 0.2763429, 0.2719325), ('L', 0.2763429, 0.3099437), ('L', 0.2650579, 0.3099437), ('L', 0.2650579, 0.5380113), ('L', 0.2763429, 0.5380113), ('L', 0.2763429, 0.6900563), ('Z',), ('M', 0.4569019, 0.6900563), ('L', 0.4569019, 0.7280675), ('L', 0.5246115, 0.7280675), ('L', 0.5246115, 0.6900563), ('L', 0.5358965, 0.6900563), ('L', 0.5358965, 0.6140338), ('L', 0.5246115, 0.6140338), ('L', 0.5246115, 0.5760225), ('L', 0.4794718, 0.5760225), ('L', 0.4794718, 0.5380113), ('L', 0.5133266, 0.5380113), ('L', 0.5133266, 0.4619887), ('L', 0.5020416, 0.4619887), ('L', 0.5020416, 0.4239775), ('L', 0.4681868, 0.4239775), ('L', 0.4681868, 0.3859662), ('L', 0.5246115, 0.3859662), ('L', 0.5246115, 0.3099437), ('L', 0.5133266, 0.3099437), ('L', 0.5133266, 0.2719325), ('L', 0.434332, 0.2719325), ('L', 0.434332, 0.3099437), ('L', 0.4230471, 0.3099437), ('L', 0.4230471, 0.5), ('L', 0.434332, 0.5), ('L', 0.434332, 0.6140338), ('L', 0.4456169, 0.6140338), ('L', 0.4456169, 0.6900563), ('Z',), ('M', 0.5923212, 0.6900563), ('L', 0.5923212, 0.7280675), ('L', 0.6374609, 0.7280675), ('L', 0.6374609, 0.6900563), ('L', 0.6487459, 0.6900563), ('L', 0.6487459, 0.6140338), ('L', 0.6374609, 0.6140338), ('L', 0.6374609, 0.5760225), ('L', 0.6036061, 0.5760225), ('L', 0.6036061, 0.5380113), ('L', 0.5923212, 0.5380113), ('L', 0.5923212, 0.4619887), ('L', 0.6036061, 0.4619887), ('L', 0.6036061, 0.4239775), ('L', 0.626176, 0.4239775), ('L', 0.626176, 0.4619887), ('L', 0.6487459, 0.4619887), ('L', 0.6487459, 0.4239775), ('L', 0.6600308, 0.4239775), ('L', 0.6600308, 0.3099437), ('L', 0.6374609, 0.3099437), ('L', 0.6374609, 0.2719325), ('L', 0.5923212, 0.2719325), ('L', 0.5923212, 0.3099437), ('L', 0.5697513, 0.3099437), ('L', 0.5697513, 0.347955), ('L', 0.5584663, 0.347955), ('L', 0.5584663, 0.4239775), ('L', 0.5471814, 0.4239775), ('L', 0.5471814, 0.5760225), ('L', 0.5584663, 0.5760225), ('L', 0.5584663, 0.652045), ('L', 0.5697513, 0.652045), ('L', 0.5697513, 0.6900563), ('Z',), ('M', 0.7277404, 0.6900563), ('L', 0.7277404, 0.7280675), ('L', 0.7728802, 0.7280675), ('L', 0.7728802, 0.6900563), ('L', 0.7841651, 0.6900563), ('L', 0.7841651, 0.6140338), ('L', 0.7954501, 0.6140338), ('L', 0.7954501, 0.3099437), ('L', 0.7841651, 0.3099437), ('L', 0.7841651, 0.2719325), ('L', 0.7615953, 0.2719325), ('L', 0.7615953, 0.3099437), ('L', 0.7503103, 0.3099437), ('L', 0.7503103, 0.347955), ('L', 0.7390254, 0.347955), ('L', 0.7390254, 0.3859662), ('L', 0.7164555, 0.3859662), ('L', 0.7164555, 0.347955), ('L', 0.7051706, 0.347955), ('L', 0.7051706, 0.3099437), ('L', 0.6826007, 0.3099437), ('L', 0.6826007, 0.347955), ('L', 0.6713157, 0.347955), ('L', 0.6713157, 0.4619887), ('L', 0.6826007, 0.4619887), ('L', 0.6826007, 0.5380113), ('L', 0.6938856, 0.5380113), ('L', 0.6938856, 0.6140338), ('L', 0.7051706, 0.6140338), ('L', 0.7051706, 0.652045), ('L', 0.7164555, 0.652045), ('L', 0.7164555, 0.6900563), ('Z',), ('M', 0.7615953, 0.5760225), ('L', 0.7390254, 0.5760225), ('L', 0.7390254, 0.5380113), ('L', 0.7277404, 0.5380113), ('L', 0.7277404, 0.5), ('L', 0.7503103, 0.5), ('L', 0.7503103, 0.4619887), ('L', 0.7615953, 0.4619887), ('Z',), ('M', 0.8405898, 0.6900563), ('L', 0.8405898, 0.7280675), ('L', 0.9195844, 0.7280675), ('L', 0.9195844, 0.6900563), ('L', 0.9308693, 0.6900563), ('L', 0.9308693, 0.6140338), ('L', 0.9195844, 0.6140338), ('L', 0.9195844, 0.5760225), ('L', 0.8970145, 0.5760225), ('L', 0.8970145, 0.4239775), ('L', 0.9082995, 0.4239775), ('L', 0.9082995, 0.3099437), ('L', 0.8970145, 0.3099437), ('L', 0.8970145, 0.2719325), ('L', 0.8631597, 0.2719325), ('L', 0.8631597, 0.347955), ('L', 0.8518748, 0.347955), ('L', 0.8518748, 0.5380113), ('L', 0.8405898, 0.5380113), ('L', 0.8405898, 0.5), ('L', 0.8180199, 0.5), ('L', 0.8180199, 0.5380113), ('L', 0.806735, 0.5380113), ('L', 0.806735, 0.652045), ('L', 0.8180199, 0.652045), ('L', 0.8180199, 0.6900563), ('Z',)], (180, 168, 59), gradient=gradient_1, stroke=(217, 206, 117), stroke_width=0.01185717)
        art.path([('M', 0.03752058, 0.2419325), ('L', 0.1644444, 0.7580675), ('L', 0.1839712, 0.7580675), ('L', 0.05704733, 0.2419325), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.2230247, 0.2419325), ('L', 0.3499486, 0.7580675), ('L', 0.3694753, 0.7580675), ('L', 0.2425514, 0.2419325), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.4182922, 0.2419325), ('L', 0.545216, 0.7580675), ('L', 0.5647428, 0.7580675), ('L', 0.4378189, 0.2419325), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.6135597, 0.2419325), ('L', 0.7404835, 0.7580675), ('L', 0.7600103, 0.7580675), ('L', 0.6330864, 0.2419325), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.8088272, 0.2419325), ('L', 0.935751, 0.7580675), ('L', 0.9552778, 0.7580675), ('L', 0.8283539, 0.2419325), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.04240226, 0.6880675), ('Q', 0.03263889, 0.7280675, 0.0668107, 0.7180675), ('L', 0.08633745, 0.7480675), ('L', 0.1058642, 0.7180675), ('Q', 0.1302726, 0.7480675, 0.1302726, 0.6880675), ('L', 0.1156276, 0.6780675), ('L', 0.09610082, 0.6480675), ('L', 0.07657407, 0.6780675), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.003952392)
        art.path([('M', 0.0668107, 0.7080675), ('L', 0.1058642, 0.7180675)], (192, 197, 88), fill=False, stroke_width=0.005928587)
        art.path([('M', 0.1888529, 0.7180675), ('Q', 0.1790895, 0.7580675, 0.2034979, 0.7480675), ('L', 0.2230247, 0.7780675), ('L', 0.2425514, 0.7480675), ('Q', 0.2571965, 0.7780675, 0.2571965, 0.7180675), ('L', 0.2523148, 0.7080675), ('L', 0.2327881, 0.6780675), ('L', 0.2132613, 0.7080675), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.003952392)
        art.path([('M', 0.2034979, 0.7380675), ('L', 0.2425514, 0.7480675)], (192, 197, 88), fill=False, stroke_width=0.005928587)
        art.path([('M', 0.3792387, 0.6780675), ('Q', 0.3694753, 0.7180675, 0.3987654, 0.7080675), ('L', 0.4182922, 0.7380675), ('L', 0.4378189, 0.7080675), ('Q', 0.4573457, 0.7380675, 0.4573457, 0.6780675), ('L', 0.4475823, 0.6680675), ('L', 0.4280556, 0.6380675), ('L', 0.4085288, 0.6680675), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.003952392)
        art.path([('M', 0.3987654, 0.6980675), ('L', 0.4378189, 0.7080675)], (192, 197, 88), fill=False, stroke_width=0.005928587)
        art.path([('M', 0.5549794, 0.6980675), ('Q', 0.545216, 0.7380675, 0.5647428, 0.7280675), ('L', 0.5842695, 0.7580675), ('L', 0.6037963, 0.7280675), ('Q', 0.6135597, 0.7580675, 0.6135597, 0.6980675), ('L', 0.6135597, 0.6880675), ('L', 0.5940329, 0.6580675), ('L', 0.5745062, 0.6880675), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.003952392)
        art.path([('M', 0.5647428, 0.7180675), ('L', 0.6037963, 0.7280675)], (192, 197, 88), fill=False, stroke_width=0.005928587)
        art.path([('M', 0.70143, 0.7180675), ('Q', 0.6916667, 0.7580675, 0.7209568, 0.7480675), ('L', 0.7404835, 0.7780675), ('L', 0.7600103, 0.7480675), ('Q', 0.779537, 0.7780675, 0.779537, 0.7180675), ('L', 0.7697737, 0.7080675), ('L', 0.7502469, 0.6780675), ('L', 0.7307202, 0.7080675), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.003952392)
        art.path([('M', 0.7209568, 0.7380675), ('L', 0.7600103, 0.7480675)], (192, 197, 88), fill=False, stroke_width=0.005928587)
        art.path([('M', 0.842999, 0.6780675), ('Q', 0.8332356, 0.7180675, 0.857644, 0.7080675), ('L', 0.8771708, 0.7380675), ('L', 0.8966975, 0.7080675), ('Q', 0.9113426, 0.7380675, 0.9113426, 0.6780675), ('L', 0.9064609, 0.6680675), ('L', 0.8869342, 0.6380675), ('L', 0.8674074, 0.6680675), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.003952392)
        art.path([('M', 0.857644, 0.6980675), ('L', 0.8966975, 0.7080675)], (192, 197, 88), fill=False, stroke_width=0.005928587)
        art.path([('M', 0.1644444, 0.6980675), ('Q', 0.1351543, 0.8080675, 0.08633745, 0.8480675)], (66, 101, 49), fill=False, stroke_width=0.009880979)
        art.path([('M', 0.1351543, 0.7680675), ('Q', 0.05704733, 0.7680675, 0.07657407, 0.7080675), ('Q', 0.1253909, 0.6980675, 0.1351543, 0.7680675), ('Z',)], (119, 155, 61), stroke=(63, 99, 46), stroke_width=0.004940489)
        art.path([('M', 0.1156276, 0.8080675), ('Q', 0.1449177, 0.8980675, 0.08633745, 0.8880675), ('Q', 0.04728395, 0.8680675, 0.1156276, 0.8080675), ('Z',)], (145, 170, 66), stroke=(63, 99, 46), stroke_width=0.004940489)
        art.path([('M', 0.7893004, 0.6980675), ('Q', 0.8185905, 0.8080675, 0.8674074, 0.8480675)], (66, 101, 49), fill=False, stroke_width=0.009880979)
        art.path([('M', 0.8185905, 0.7680675), ('Q', 0.8966975, 0.7680675, 0.8771708, 0.7080675), ('Q', 0.8283539, 0.6980675, 0.8185905, 0.7680675), ('Z',)], (119, 155, 61), stroke=(63, 99, 46), stroke_width=0.004940489)
        art.path([('M', 0.8381173, 0.8080675), ('Q', 0.8088272, 0.8980675, 0.8674074, 0.8880675), ('Q', 0.9064609, 0.8680675, 0.8381173, 0.8080675), ('Z',)], (145, 170, 66), stroke=(63, 99, 46), stroke_width=0.004940489)
        art.ellipse(0.8674074, 0.8180675, 0.03319547, 0.07986634, (56, 72, 43))
        art.ellipse(0.8674074, 0.8180675, 0.02636111, 0.06389307, (213, 196, 122))
        art.ellipse(0.8674074, 0.8180675, 0.02050309, 0.05191312, (52, 77, 54))
        art.path([('M', 0.8674074, 0.8540074), ('L', 0.8674074, 0.8180675), ('L', 0.8810761, 0.8060876)], (239, 223, 161), fill=False, stroke_width=0.005434538)


class ArtTextTitlePart02(ArtworkEntity):
    _asset_entry = {'label': 'Text\\title / 2', 'source': 'Text/title.png.svg', 'frames': 1, 'animated': False, 'aspect': 2.454183266932271}
    def draw(self, game, canvas):
        x, y, width, height = self.x, self.y, self.width, self.height
        art = canvas.local(x, y, width, height)
        gradient_1 = {'stops': [(0.0, [255, 240, 161]), (0.25, [225, 207, 91]), (0.62, [180, 168, 59]), (1.0, [113, 129, 58])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        gradient_2 = {'stops': [(0.0, [159, 180, 60]), (1.0, [53, 95, 48])], 'axis': (0.0, 0.0, 0.0, 1.0)}
        art.path([('M', 0.1, 0.23), ('C', 0.07, 0.14, 0.06, 0.18, 0.11, 0.09), ('L', 0.12, 0.11)], (53, 85, 44), fill=False, stroke_width=0.014)
        art.path([('M', 0.1, 0.16), ('Q', 0.05, 0.23, 0.06, 0.15), ('Q', 0.08, 0.12, 0.1, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.1, 0.16), ('Q', 0.15, 0.23, 0.14, 0.15), ('Q', 0.12, 0.12, 0.1, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.24, 0.23), ('C', 0.26, 0.14, 0.2, 0.25, 0.25, 0.16), ('L', 0.26, 0.18)], (53, 85, 44), fill=False, stroke_width=0.014)
        art.path([('M', 0.24, 0.16), ('Q', 0.19, 0.23, 0.2, 0.15), ('Q', 0.22, 0.12, 0.24, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.24, 0.23), ('Q', 0.29, 0.3, 0.28, 0.22), ('Q', 0.26, 0.19, 0.24, 0.23), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.42, 0.23), ('C', 0.4, 0.14, 0.38, 0.15, 0.43, 0.06), ('L', 0.44, 0.08)], (53, 85, 44), fill=False, stroke_width=0.014)
        art.path([('M', 0.42, 0.16), ('Q', 0.37, 0.23, 0.38, 0.15), ('Q', 0.4, 0.12, 0.42, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.42, 0.13), ('Q', 0.47, 0.2, 0.46, 0.12), ('Q', 0.44, 0.09, 0.42, 0.13), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.63, 0.23), ('C', 0.66, 0.14, 0.59, 0.23, 0.64, 0.14), ('L', 0.65, 0.16)], (53, 85, 44), fill=False, stroke_width=0.014)
        art.path([('M', 0.63, 0.16), ('Q', 0.58, 0.23, 0.59, 0.15), ('Q', 0.61, 0.12, 0.63, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.63, 0.21), ('Q', 0.68, 0.28, 0.67, 0.2), ('Q', 0.65, 0.17, 0.63, 0.21), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.84, 0.23), ('C', 0.82, 0.14, 0.8, 0.17, 0.85, 0.08), ('L', 0.86, 0.1)], (53, 85, 44), fill=False, stroke_width=0.014)
        art.path([('M', 0.84, 0.16), ('Q', 0.79, 0.23, 0.8, 0.15), ('Q', 0.82, 0.12, 0.84, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.84, 0.15), ('Q', 0.89, 0.22, 0.88, 0.14), ('Q', 0.86, 0.11, 0.84, 0.15), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.93, 0.23), ('C', 0.94, 0.14, 0.89, 0.29, 0.94, 0.2), ('L', 0.95, 0.22)], (53, 85, 44), fill=False, stroke_width=0.014)
        art.path([('M', 0.93, 0.16), ('Q', 0.88, 0.23, 0.89, 0.15), ('Q', 0.91, 0.12, 0.93, 0.16), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.93, 0.27), ('Q', 0.98, 0.34, 0.97, 0.26), ('Q', 0.95, 0.23, 0.93, 0.27), ('Z',)], (102, 134, 55), stroke=(53, 85, 44), stroke_width=0.0035)
        art.path([('M', 0.07854167, 0.7016667), ('L', 0.07854167, 0.75), ('L', 0.1897917, 0.75), ('L', 0.1897917, 0.7016667), ('L', 0.226875, 0.7016667), ('L', 0.226875, 0.6533333), ('L', 0.2454167, 0.6533333), ('L', 0.2454167, 0.5566667), ('L', 0.2639583, 0.5566667), ('L', 0.2639583, 0.2666667), ('L', 0.2454167, 0.2666667), ('L', 0.2454167, 0.2183333), ('L', 0.226875, 0.2183333), ('L', 0.226875, 0.17), ('L', 0.07854167, 0.17), ('L', 0.07854167, 0.3633333), ('L', 0.06, 0.3633333), ('L', 0.06, 0.7016667), ('Z',), ('M', 0.17125, 0.5566667), ('L', 0.1341667, 0.5566667), ('L', 0.1341667, 0.4116667), ('L', 0.1527083, 0.4116667), ('L', 0.1527083, 0.3633333), ('L', 0.17125, 0.3633333), ('L', 0.17125, 0.4116667), ('L', 0.1897917, 0.4116667), ('L', 0.1897917, 0.5083333), ('L', 0.17125, 0.5083333), ('Z',), ('M', 0.338125, 0.7016667), ('L', 0.338125, 0.75), ('L', 0.449375, 0.75), ('L', 0.449375, 0.7016667), ('L', 0.4679167, 0.7016667), ('L', 0.4679167, 0.605), ('L', 0.449375, 0.605), ('L', 0.449375, 0.5566667), ('L', 0.3752083, 0.5566667), ('L', 0.3752083, 0.5083333), ('L', 0.4308333, 0.5083333), ('L', 0.4308333, 0.4116667), ('L', 0.4122917, 0.4116667), ('L', 0.4122917, 0.3633333), ('L', 0.3566667, 0.3633333), ('L', 0.3566667, 0.315), ('L', 0.449375, 0.315), ('L', 0.449375, 0.2183333), ('L', 0.4308333, 0.2183333), ('L', 0.4308333, 0.17), ('L', 0.3010417, 0.17), ('L', 0.3010417, 0.2183333), ('L', 0.2825, 0.2183333), ('L', 0.2825, 0.46), ('L', 0.3010417, 0.46), ('L', 0.3010417, 0.605), ('L', 0.3195833, 0.605), ('L', 0.3195833, 0.7016667), ('Z',), ('M', 0.5235417, 0.7016667), ('L', 0.5235417, 0.75), ('L', 0.5791667, 0.75), ('L', 0.5791667, 0.7016667), ('L', 0.5977083, 0.7016667), ('L', 0.5977083, 0.6533333), ('L', 0.61625, 0.6533333), ('L', 0.61625, 0.7016667), ('L', 0.6347917, 0.7016667), ('L', 0.6347917, 0.75), ('L', 0.671875, 0.75), ('L', 0.671875, 0.7016667), ('L', 0.6904167, 0.7016667), ('L', 0.6904167, 0.605), ('L', 0.7089583, 0.605), ('L', 0.7089583, 0.4116667), ('L', 0.7275, 0.4116667), ('L', 0.7275, 0.2183333), ('L', 0.7089583, 0.2183333), ('L', 0.7089583, 0.17), ('L', 0.671875, 0.17), ('L', 0.671875, 0.2183333), ('L', 0.6533333, 0.2183333), ('L', 0.6533333, 0.46), ('L', 0.6347917, 0.46), ('L', 0.6347917, 0.4116667), ('L', 0.5977083, 0.4116667), ('L', 0.5977083, 0.46), ('L', 0.5791667, 0.46), ('L', 0.5791667, 0.5083333), ('L', 0.560625, 0.5083333), ('L', 0.560625, 0.3633333), ('L', 0.5791667, 0.3633333), ('L', 0.5791667, 0.2183333), ('L', 0.560625, 0.2183333), ('L', 0.560625, 0.17), ('L', 0.505, 0.17), ('L', 0.505, 0.2183333), ('L', 0.4864583, 0.2183333), ('L', 0.4864583, 0.5083333), ('L', 0.505, 0.5083333), ('L', 0.505, 0.7016667), ('Z',), ('M', 0.8202083, 0.7016667), ('L', 0.8202083, 0.75), ('L', 0.8758333, 0.75), ('L', 0.8758333, 0.7016667), ('L', 0.9129167, 0.7016667), ('L', 0.9129167, 0.6533333), ('L', 0.9314583, 0.6533333), ('L', 0.9314583, 0.5566667), ('L', 0.95, 0.5566667), ('L', 0.95, 0.315), ('L', 0.9314583, 0.315), ('L', 0.9314583, 0.2183333), ('L', 0.894375, 0.2183333), ('L', 0.894375, 0.17), ('L', 0.8016667, 0.17), ('L', 0.8016667, 0.2183333), ('L', 0.7645833, 0.2183333), ('L', 0.7645833, 0.315), ('L', 0.7460417, 0.315), ('L', 0.7460417, 0.5566667), ('L', 0.7645833, 0.5566667), ('L', 0.7645833, 0.6533333), ('L', 0.783125, 0.6533333), ('L', 0.783125, 0.7016667), ('Z',), ('M', 0.8572917, 0.605), ('L', 0.8202083, 0.605), ('L', 0.8202083, 0.5566667), ('L', 0.8016667, 0.5566667), ('L', 0.8016667, 0.46), ('L', 0.8202083, 0.46), ('L', 0.8202083, 0.4116667), ('L', 0.8572917, 0.4116667), ('L', 0.8572917, 0.46), ('L', 0.8758333, 0.46), ('L', 0.8758333, 0.5566667), ('L', 0.8572917, 0.5566667), ('Z',)], (67, 61, 37), stroke=(32, 60, 40), stroke_width=0.05)
        art.path([('M', 0.07854167, 0.7176667), ('L', 0.07854167, 0.766), ('L', 0.1897917, 0.766), ('L', 0.1897917, 0.7176667), ('L', 0.226875, 0.7176667), ('L', 0.226875, 0.6693333), ('L', 0.2454167, 0.6693333), ('L', 0.2454167, 0.5726667), ('L', 0.2639583, 0.5726667), ('L', 0.2639583, 0.2826667), ('L', 0.2454167, 0.2826667), ('L', 0.2454167, 0.2343333), ('L', 0.226875, 0.2343333), ('L', 0.226875, 0.186), ('L', 0.07854167, 0.186), ('L', 0.07854167, 0.3793333), ('L', 0.06, 0.3793333), ('L', 0.06, 0.7176667), ('Z',), ('M', 0.17125, 0.5726667), ('L', 0.1341667, 0.5726667), ('L', 0.1341667, 0.4276667), ('L', 0.1527083, 0.4276667), ('L', 0.1527083, 0.3793333), ('L', 0.17125, 0.3793333), ('L', 0.17125, 0.4276667), ('L', 0.1897917, 0.4276667), ('L', 0.1897917, 0.5243333), ('L', 0.17125, 0.5243333), ('Z',), ('M', 0.338125, 0.7176667), ('L', 0.338125, 0.766), ('L', 0.449375, 0.766), ('L', 0.449375, 0.7176667), ('L', 0.4679167, 0.7176667), ('L', 0.4679167, 0.621), ('L', 0.449375, 0.621), ('L', 0.449375, 0.5726667), ('L', 0.3752083, 0.5726667), ('L', 0.3752083, 0.5243333), ('L', 0.4308333, 0.5243333), ('L', 0.4308333, 0.4276667), ('L', 0.4122917, 0.4276667), ('L', 0.4122917, 0.3793333), ('L', 0.3566667, 0.3793333), ('L', 0.3566667, 0.331), ('L', 0.449375, 0.331), ('L', 0.449375, 0.2343333), ('L', 0.4308333, 0.2343333), ('L', 0.4308333, 0.186), ('L', 0.3010417, 0.186), ('L', 0.3010417, 0.2343333), ('L', 0.2825, 0.2343333), ('L', 0.2825, 0.476), ('L', 0.3010417, 0.476), ('L', 0.3010417, 0.621), ('L', 0.3195833, 0.621), ('L', 0.3195833, 0.7176667), ('Z',), ('M', 0.5235417, 0.7176667), ('L', 0.5235417, 0.766), ('L', 0.5791667, 0.766), ('L', 0.5791667, 0.7176667), ('L', 0.5977083, 0.7176667), ('L', 0.5977083, 0.6693333), ('L', 0.61625, 0.6693333), ('L', 0.61625, 0.7176667), ('L', 0.6347917, 0.7176667), ('L', 0.6347917, 0.766), ('L', 0.671875, 0.766), ('L', 0.671875, 0.7176667), ('L', 0.6904167, 0.7176667), ('L', 0.6904167, 0.621), ('L', 0.7089583, 0.621), ('L', 0.7089583, 0.4276667), ('L', 0.7275, 0.4276667), ('L', 0.7275, 0.2343333), ('L', 0.7089583, 0.2343333), ('L', 0.7089583, 0.186), ('L', 0.671875, 0.186), ('L', 0.671875, 0.2343333), ('L', 0.6533333, 0.2343333), ('L', 0.6533333, 0.476), ('L', 0.6347917, 0.476), ('L', 0.6347917, 0.4276667), ('L', 0.5977083, 0.4276667), ('L', 0.5977083, 0.476), ('L', 0.5791667, 0.476), ('L', 0.5791667, 0.5243333), ('L', 0.560625, 0.5243333), ('L', 0.560625, 0.3793333), ('L', 0.5791667, 0.3793333), ('L', 0.5791667, 0.2343333), ('L', 0.560625, 0.2343333), ('L', 0.560625, 0.186), ('L', 0.505, 0.186), ('L', 0.505, 0.2343333), ('L', 0.4864583, 0.2343333), ('L', 0.4864583, 0.5243333), ('L', 0.505, 0.5243333), ('L', 0.505, 0.7176667), ('Z',), ('M', 0.8202083, 0.7176667), ('L', 0.8202083, 0.766), ('L', 0.8758333, 0.766), ('L', 0.8758333, 0.7176667), ('L', 0.9129167, 0.7176667), ('L', 0.9129167, 0.6693333), ('L', 0.9314583, 0.6693333), ('L', 0.9314583, 0.5726667), ('L', 0.95, 0.5726667), ('L', 0.95, 0.331), ('L', 0.9314583, 0.331), ('L', 0.9314583, 0.2343333), ('L', 0.894375, 0.2343333), ('L', 0.894375, 0.186), ('L', 0.8016667, 0.186), ('L', 0.8016667, 0.2343333), ('L', 0.7645833, 0.2343333), ('L', 0.7645833, 0.331), ('L', 0.7460417, 0.331), ('L', 0.7460417, 0.5726667), ('L', 0.7645833, 0.5726667), ('L', 0.7645833, 0.6693333), ('L', 0.783125, 0.6693333), ('L', 0.783125, 0.7176667), ('Z',), ('M', 0.8572917, 0.621), ('L', 0.8202083, 0.621), ('L', 0.8202083, 0.5726667), ('L', 0.8016667, 0.5726667), ('L', 0.8016667, 0.476), ('L', 0.8202083, 0.476), ('L', 0.8202083, 0.4276667), ('L', 0.8572917, 0.4276667), ('L', 0.8572917, 0.476), ('L', 0.8758333, 0.476), ('L', 0.8758333, 0.5726667), ('L', 0.8572917, 0.5726667), ('Z',)], (101, 83, 46), stroke=(104, 85, 46), stroke_width=0.028)
        art.path([('M', 0.07354167, 0.7416667), ('L', 0.07354167, 0.79), ('L', 0.1847917, 0.79), ('L', 0.1847917, 0.7416667), ('L', 0.221875, 0.7416667), ('L', 0.221875, 0.6933333), ('L', 0.2404167, 0.6933333), ('L', 0.2404167, 0.5966667), ('L', 0.2589583, 0.5966667), ('L', 0.2589583, 0.3066667), ('L', 0.2404167, 0.3066667), ('L', 0.2404167, 0.2583333), ('L', 0.221875, 0.2583333), ('L', 0.221875, 0.21), ('L', 0.07354167, 0.21), ('L', 0.07354167, 0.4033333), ('L', 0.055, 0.4033333), ('L', 0.055, 0.7416667), ('Z',), ('M', 0.16625, 0.5966667), ('L', 0.1291667, 0.5966667), ('L', 0.1291667, 0.4516667), ('L', 0.1477083, 0.4516667), ('L', 0.1477083, 0.4033333), ('L', 0.16625, 0.4033333), ('L', 0.16625, 0.4516667), ('L', 0.1847917, 0.4516667), ('L', 0.1847917, 0.5483333), ('L', 0.16625, 0.5483333), ('Z',), ('M', 0.333125, 0.7416667), ('L', 0.333125, 0.79), ('L', 0.444375, 0.79), ('L', 0.444375, 0.7416667), ('L', 0.4629167, 0.7416667), ('L', 0.4629167, 0.645), ('L', 0.444375, 0.645), ('L', 0.444375, 0.5966667), ('L', 0.3702083, 0.5966667), ('L', 0.3702083, 0.5483333), ('L', 0.4258333, 0.5483333), ('L', 0.4258333, 0.4516667), ('L', 0.4072917, 0.4516667), ('L', 0.4072917, 0.4033333), ('L', 0.3516667, 0.4033333), ('L', 0.3516667, 0.355), ('L', 0.444375, 0.355), ('L', 0.444375, 0.2583333), ('L', 0.4258333, 0.2583333), ('L', 0.4258333, 0.21), ('L', 0.2960417, 0.21), ('L', 0.2960417, 0.2583333), ('L', 0.2775, 0.2583333), ('L', 0.2775, 0.5), ('L', 0.2960417, 0.5), ('L', 0.2960417, 0.645), ('L', 0.3145833, 0.645), ('L', 0.3145833, 0.7416667), ('Z',), ('M', 0.5185417, 0.7416667), ('L', 0.5185417, 0.79), ('L', 0.5741667, 0.79), ('L', 0.5741667, 0.7416667), ('L', 0.5927083, 0.7416667), ('L', 0.5927083, 0.6933333), ('L', 0.61125, 0.6933333), ('L', 0.61125, 0.7416667), ('L', 0.6297917, 0.7416667), ('L', 0.6297917, 0.79), ('L', 0.666875, 0.79), ('L', 0.666875, 0.7416667), ('L', 0.6854167, 0.7416667), ('L', 0.6854167, 0.645), ('L', 0.7039583, 0.645), ('L', 0.7039583, 0.4516667), ('L', 0.7225, 0.4516667), ('L', 0.7225, 0.2583333), ('L', 0.7039583, 0.2583333), ('L', 0.7039583, 0.21), ('L', 0.666875, 0.21), ('L', 0.666875, 0.2583333), ('L', 0.6483333, 0.2583333), ('L', 0.6483333, 0.5), ('L', 0.6297917, 0.5), ('L', 0.6297917, 0.4516667), ('L', 0.5927083, 0.4516667), ('L', 0.5927083, 0.5), ('L', 0.5741667, 0.5), ('L', 0.5741667, 0.5483333), ('L', 0.555625, 0.5483333), ('L', 0.555625, 0.4033333), ('L', 0.5741667, 0.4033333), ('L', 0.5741667, 0.2583333), ('L', 0.555625, 0.2583333), ('L', 0.555625, 0.21), ('L', 0.5, 0.21), ('L', 0.5, 0.2583333), ('L', 0.4814583, 0.2583333), ('L', 0.4814583, 0.5483333), ('L', 0.5, 0.5483333), ('L', 0.5, 0.7416667), ('Z',), ('M', 0.8152083, 0.7416667), ('L', 0.8152083, 0.79), ('L', 0.8708333, 0.79), ('L', 0.8708333, 0.7416667), ('L', 0.9079167, 0.7416667), ('L', 0.9079167, 0.6933333), ('L', 0.9264583, 0.6933333), ('L', 0.9264583, 0.5966667), ('L', 0.945, 0.5966667), ('L', 0.945, 0.355), ('L', 0.9264583, 0.355), ('L', 0.9264583, 0.2583333), ('L', 0.889375, 0.2583333), ('L', 0.889375, 0.21), ('L', 0.7966667, 0.21), ('L', 0.7966667, 0.2583333), ('L', 0.7595833, 0.2583333), ('L', 0.7595833, 0.355), ('L', 0.7410417, 0.355), ('L', 0.7410417, 0.5966667), ('L', 0.7595833, 0.5966667), ('L', 0.7595833, 0.6933333), ('L', 0.778125, 0.6933333), ('L', 0.778125, 0.7416667), ('Z',), ('M', 0.8522917, 0.645), ('L', 0.8152083, 0.645), ('L', 0.8152083, 0.5966667), ('L', 0.7966667, 0.5966667), ('L', 0.7966667, 0.5), ('L', 0.8152083, 0.5), ('L', 0.8152083, 0.4516667), ('L', 0.8522917, 0.4516667), ('L', 0.8522917, 0.5), ('L', 0.8708333, 0.5), ('L', 0.8708333, 0.5966667), ('L', 0.8522917, 0.5966667), ('Z',)], (180, 168, 59), gradient=gradient_1, stroke=(217, 206, 117), stroke_width=0.012)
        art.path([('M', 0.03, 0.18), ('L', 0.16, 0.82), ('L', 0.18, 0.82), ('L', 0.05, 0.18), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.22, 0.18), ('L', 0.35, 0.82), ('L', 0.37, 0.82), ('L', 0.24, 0.18), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.42, 0.18), ('L', 0.55, 0.82), ('L', 0.57, 0.82), ('L', 0.44, 0.18), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.62, 0.18), ('L', 0.75, 0.82), ('L', 0.77, 0.82), ('L', 0.64, 0.18), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.82, 0.18), ('L', 0.95, 0.82), ('L', 0.97, 0.82), ('L', 0.84, 0.18), ('Z',)], (255, 243, 187), 0.15)
        art.path([('M', 0.035, 0.75), ('Q', 0.025, 0.79, 0.06, 0.78), ('L', 0.08, 0.81), ('L', 0.1, 0.78), ('Q', 0.125, 0.81, 0.125, 0.75), ('L', 0.11, 0.74), ('L', 0.09, 0.71), ('L', 0.07, 0.74), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.004)
        art.path([('M', 0.06, 0.77), ('L', 0.1, 0.78)], (192, 197, 88), fill=False, stroke_width=0.006)
        art.path([('M', 0.185, 0.78), ('Q', 0.175, 0.82, 0.2, 0.81), ('L', 0.22, 0.84), ('L', 0.24, 0.81), ('Q', 0.255, 0.84, 0.255, 0.78), ('L', 0.25, 0.77), ('L', 0.23, 0.74), ('L', 0.21, 0.77), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.004)
        art.path([('M', 0.2, 0.8), ('L', 0.24, 0.81)], (192, 197, 88), fill=False, stroke_width=0.006)
        art.path([('M', 0.38, 0.74), ('Q', 0.37, 0.78, 0.4, 0.77), ('L', 0.42, 0.8), ('L', 0.44, 0.77), ('Q', 0.46, 0.8, 0.46, 0.74), ('L', 0.45, 0.73), ('L', 0.43, 0.7), ('L', 0.41, 0.73), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.004)
        art.path([('M', 0.4, 0.76), ('L', 0.44, 0.77)], (192, 197, 88), fill=False, stroke_width=0.006)
        art.path([('M', 0.56, 0.76), ('Q', 0.55, 0.8, 0.57, 0.79), ('L', 0.59, 0.82), ('L', 0.61, 0.79), ('Q', 0.62, 0.82, 0.62, 0.76), ('L', 0.62, 0.75), ('L', 0.6, 0.72), ('L', 0.58, 0.75), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.004)
        art.path([('M', 0.57, 0.78), ('L', 0.61, 0.79)], (192, 197, 88), fill=False, stroke_width=0.006)
        art.path([('M', 0.71, 0.78), ('Q', 0.7, 0.82, 0.73, 0.81), ('L', 0.75, 0.84), ('L', 0.77, 0.81), ('Q', 0.79, 0.84, 0.79, 0.78), ('L', 0.78, 0.77), ('L', 0.76, 0.74), ('L', 0.74, 0.77), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.004)
        art.path([('M', 0.73, 0.8), ('L', 0.77, 0.81)], (192, 197, 88), fill=False, stroke_width=0.006)
        art.path([('M', 0.855, 0.74), ('Q', 0.845, 0.78, 0.87, 0.77), ('L', 0.89, 0.8), ('L', 0.91, 0.77), ('Q', 0.925, 0.8, 0.925, 0.74), ('L', 0.92, 0.73), ('L', 0.9, 0.7), ('L', 0.88, 0.73), ('Z',)], (53, 95, 48), gradient=gradient_2, stroke=(69, 101, 45), stroke_width=0.004)
        art.path([('M', 0.87, 0.76), ('L', 0.91, 0.77)], (192, 197, 88), fill=False, stroke_width=0.006)
        art.path([('M', 0.16, 0.76), ('Q', 0.13, 0.87, 0.08, 0.91)], (66, 101, 49), fill=False, stroke_width=0.01)
        art.path([('M', 0.13, 0.83), ('Q', 0.05, 0.83, 0.07, 0.77), ('Q', 0.12, 0.76, 0.13, 0.83), ('Z',)], (119, 155, 61), stroke=(63, 99, 46), stroke_width=0.005)
        art.path([('M', 0.11, 0.87), ('Q', 0.14, 0.96, 0.08, 0.95), ('Q', 0.04, 0.93, 0.11, 0.87), ('Z',)], (145, 170, 66), stroke=(63, 99, 46), stroke_width=0.005)
        art.path([('M', 0.8, 0.76), ('Q', 0.83, 0.87, 0.88, 0.91)], (66, 101, 49), fill=False, stroke_width=0.01)
        art.path([('M', 0.83, 0.83), ('Q', 0.91, 0.83, 0.89, 0.77), ('Q', 0.84, 0.76, 0.83, 0.83), ('Z',)], (119, 155, 61), stroke=(63, 99, 46), stroke_width=0.005)
        art.path([('M', 0.85, 0.87), ('Q', 0.82, 0.96, 0.88, 0.95), ('Q', 0.92, 0.93, 0.85, 0.87), ('Z',)], (145, 170, 66), stroke=(63, 99, 46), stroke_width=0.005)
