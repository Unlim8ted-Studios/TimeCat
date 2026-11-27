"""Forest, flood, island arrival, and their environment."""

import math
import random
from helpers import clamp
from entities import Branch, Earth, Grass, LightBeam, Rock, Starfish, Tree, Volcano
from effects import bubble_system, eruption_systems, storm_systems
import copy
from entities import Earth, Volcano
from helpers import clamp, mix
from entities import Particle
from particles import ParticleSystem
from render import Canvas


class OriginIntro:
    def build_forest(self):
        self.add_terrain(
            [
                (0, 0),
                (24, 0),
                (45, 3),
                (73, 0),
                (99, 2),
                (134, 6),
                (168, 7),
                (200, 10),
                (242, 9),
                (278, 13),
                (314, 12),
                (345, 17),
                (380, 19),
                (420, 21),
                (448, 24),
                (480, 12),
                (510, -12),
                (550, -22),
            ]
        )
        self.add(Branch(0, -9, 10, 180))
        random_generator = random.Random(42)
        for x in range(4, 480, 4):
            y = self.surface(x)
            self.add(Grass(x, y, x))
            if x % 12 == 4:
                self.add(Tree(x, y, random_generator.randrange(17, 30), x))
            if x % 20 == 4:
                self.add(Rock(x, y, random_generator.randrange(4, 9)))
            if x % 28 == 4:
                if x > 10:
                    self.add(LightBeam(x + 3, y, 32))

        self.add(Earth(559, 58))

    def build_island(self):
        self.add_terrain(
            [
                (570, -22),
                (600, -5),
                (630, 14),
                (660, 24),
                (700, 27),
                (760, 28),
                (810, 25),
                (850, 15),
                (880, -12),
            ]
        )
        self.add(Volcano(700, 24))
        for index, x in enumerate(range(642, 820, 5)):
            self.add(Starfish(x, self.surface(x) + 1, index))

    def update_origin(self, delta_time):
        player = self.player
        if self.stage == "hike" and player.x > 248:
            self.storm = True
            self.enter_stage("storm")
        elif self.stage == "storm":
            if self.storm_factor != 1:
                if self.storm_factor < 1:
                    self.storm_factor = min(1, self.storm_factor + 0.5 * delta_time)
                elif self.storm_factor > 1:
                    self.storm_factor = 1
            if player.x > 380:
                self.water_level = 0
                self.enter_stage("flood")
        elif self.stage == "flood":
            self.water_level = min(21, self.water_level + 5 * delta_time)
            if player.x > 630 and player.y >= self.water_level - 1:
                self.storm = False
                self.enter_stage("beach")
        elif self.stage == "beach" and player.x > 690:
            self.enter_stage("eruption")
            self.camera.shake_time = 1
            self.flash_time = 0.5

        return

    def update_atmosphere(self, delta_time):
        target = clamp((self.player.x - 248) / 195 + 0.2, 0, 1) if self.storm else 0
        self.storm_intensity += (target - self.storm_intensity) * min(
            1, delta_time * 1.8
        )
        if self.storm and random.random() < 1 - math.exp(-0.18 * max(0, delta_time)):
            self.flash_time = 0.18
        self.set_effect_group("storm", self.storm, storm_systems)
        self.set_effect_group(
            "underwater", self.water_level > -90, lambda: [bubble_system()]
        )
        self.set_effect_group(
            "eruption",
            self.stage == "eruption"
            and (self.cutscene is None or self.cutscene.time < 8.3),
            lambda: eruption_systems(
                entity
                for entity in self.entities
                if isinstance(entity, Volcano) and not entity.dead
            ),
        )

    def draw_landscape(
        self,
        canvas,
        include_backdrop=True,
        include_particles=False,
        background_origin=None,
    ):
        if include_backdrop:
            for entity in self.entities:
                if isinstance(entity, Earth) and not entity.dead:
                    entity.draw(self, canvas)
        for layer, color in (
            (0.2, (54, 84, 83)),
            (0.45, (39, 66, 65)),
            (0.7, (31, 53, 49)),
        ):
            origin_x, origin_y = background_origin or (canvas.x, canvas.y)
            points = [
                (
                    canvas.x + column * canvas.world_units_per_pixel,
                    origin_y
                    + 10
                    + math.sin(
                        (
                            origin_x * layer
                            + canvas.x
                            + column * canvas.world_units_per_pixel
                            - origin_x
                        )
                        / 19
                    )
                    * 7
                    + layer * 8,
                )
                for column in range(0, canvas.width + 4, 4)
            ]
            canvas.polygon(
                [(canvas.x, canvas.y)]
                + points
                + [(canvas.x + canvas.world_width, canvas.y)],
                color,
            )
        self._draw_entities(canvas, include_particles)
        if self.water_level > -90:
            if hasattr(canvas, "water"):
                canvas.water(self)
                return
            for screen_x in range(canvas.width):
                x, _ = canvas.world_position(screen_x, 0)
                y = self.water_level + math.sin(x * 0.3 + self.elapsed_time * 3) * 0.65
                canvas.rectangle(
                    x,
                    canvas.y,
                    canvas.world_units_per_pixel,
                    max(0, y - canvas.y),
                    (27, 105, 143),
                    0.42,
                )
                canvas.pixel(x, y, (133, 211, 222), 0.75)


def smoothstep(value):
    value = clamp(value, 0, 1)
    return value * value * (3 - 2 * value)


from vector import VectorCommands


class _SpriteCanvas(VectorCommands):
    """Scale a sprite around its center without changing the scene camera."""

    def __init__(self, canvas, x, y, scale):
        self.canvas, self.x, self.y, self.scale = canvas, x, y, scale

    def point(self, x, y):
        return self.x + (x - self.x) * self.scale, self.y + (y - self.y) * self.scale

    def polygon(self, points, color, alpha=1):
        self.canvas.polygon([self.point(x, y) for x, y in points], color, alpha)

    def pixel(self, x, y, color, alpha=1):
        self.canvas.pixel(*self.point(x, y), color, alpha)

    def line(self, x, y, end_x, end_y, color, alpha=1):
        self.canvas.line(*self.point(x, y), *self.point(end_x, end_y), color, alpha)


class EruptionSequence:
    DURATION = 18.5
    EXPLOSION_TIME = 8.3
    FLIGHT_TIME = 9.2

    def __init__(self, game):
        volcano = next(
            (entity for entity in game.entities if isinstance(entity, Volcano)), None
        )
        self.x = volcano.x + 51 if volcano else game.player.x + 30
        self.y = volcano.y + 50 if volcano else game.player.y + 30
        self.ground_y = self.y - 50
        self.planet_radius = 600
        self.planet_x, self.planet_y = self.x, self.ground_y - self.planet_radius
        self.destination_x = self.planet_x + 1300
        self.destination_y = self.planet_y + 650
        self.destination_radius = 180
        self.time = 0
        self.start_zoom = game.camera.zoom
        self.start_center = (
            game.camera.x + game.camera.visible_width / 2,
            game.camera.y + game.camera.visible_height / 2,
        )
        self.target_zoom = max(
            self.start_zoom,
            (self.planet_radius * 2 + 500) / game.camera.viewport_height,
        )
        self.far_center = (self.planet_x + 150, self.planet_y + 120)
        backdrop = next(
            (entity for entity in game.entities if isinstance(entity, Earth)), None
        )
        self.backdrop_start = (
            self.start_center[0]
            + ((backdrop.x if backdrop else 559) - self.start_center[0])
            * (backdrop.parallax if backdrop else 0.15),
            self.start_center[1]
            + ((backdrop.y if backdrop else 58) - self.start_center[1])
            * (backdrop.parallax if backdrop else 0.15),
        )
        self.backdrop_radius = backdrop.radius if backdrop else 14
        self.cat_start = (game.player.x + 2, game.player.y + 1)
        self.cat = copy.copy(game.player)
        self.cat.grounded = False
        self.cat.facing_direction = 1
        self.source = None
        self.explosion = None
        self.stars = [
            (
                random.Random(index * 91).uniform(-1500, 4500),
                random.Random(index * 37).uniform(-2200, 1800),
            )
            for index in range(180)
        ]

    def _capture_landscape(self, game):
        # Cache the existing level once, then bend these exact pixels onto the globe.
        # This avoids replacing the level with a different planet mid-zoom.
        self.source = Canvas(940, 220, -30, -110, (65, 112, 125))
        origin = (
            self.start_center[0] - game.camera.viewport_width * self.start_zoom / 2,
            self.start_center[1] - game.camera.viewport_height * self.start_zoom / 2,
        )
        OriginIntro.draw_landscape(game,
            self.source, include_backdrop=False, background_origin=origin
        )

    def cat_position(self):
        progress = smoothstep((self.time - self.FLIGHT_TIME) / 8.5)
        start_x, start_y = self.cat_start
        control_x = self.planet_x + 500
        control_y = (self.cat_start[1] + self.destination_y) / 2 + 30
        end_x, end_y = self.destination_x - 40, self.destination_y
        x = (
            (1 - progress) ** 2 * start_x
            + 2 * (1 - progress) * progress * control_x
            + progress**2 * end_x
        )
        y = (
            (1 - progress) ** 2 * start_y
            + 2 * (1 - progress) * progress * control_y
            + progress**2 * end_y
        )
        return x, y

    def update(self, game, delta_time):
        self.time += delta_time
        if self.time >= self.DURATION:
            game.enter_dungeon()
            return
        reveal = smoothstep(min(self.time, 8.0) / 8.0)
        zoom = math.exp(
            math.log(self.start_zoom)
            + (math.log(self.target_zoom) - math.log(self.start_zoom)) * reveal
        )
        center_x = (
            self.start_center[0] + (self.far_center[0] - self.start_center[0]) * reveal
        )
        near_y = self.y - game.camera.viewport_height * zoom * 0.12
        vertical_reveal = smoothstep((zoom / self.target_zoom - 0.3) / 0.7)
        center_y = near_y + (self.far_center[1] - near_y) * vertical_reveal
        center_y = self.start_center[1] + (
            center_y - self.start_center[1]
        ) * smoothstep(self.time / 1.4)
        if self.time >= self.FLIGHT_TIME:
            approach = smoothstep((self.time - self.FLIGHT_TIME) / 3.5)
            zoom = math.exp(math.log(self.target_zoom) * (1 - approach))
            cat_x, cat_y = self.cat_position()
            center_x = self.far_center[0] + (cat_x + 10 - self.far_center[0]) * approach
            center_y = self.far_center[1] + (cat_y + 2 - self.far_center[1]) * approach
        game.camera.zoom = zoom
        game.camera.x = center_x - game.camera.visible_width / 2
        game.camera.y = center_y - game.camera.visible_height / 2
        game.camera.shake_time = 0 if self.time > 10 else min(1.8, self.time * 0.15)
        if self.time >= self.EXPLOSION_TIME and self.explosion is None:
            random_generator = random.Random(120)
            particles = []
            for _ in range(350):
                angle = random_generator.uniform(0, math.tau)
                radius = self.planet_radius * random_generator.uniform(0.4, 1)
                speed = random_generator.uniform(100, 480)
                particles.append(
                    Particle(
                        self.planet_x + math.cos(angle) * radius,
                        self.planet_y + math.sin(angle) * radius,
                        velocity_x=math.cos(angle) * speed,
                        velocity_y=math.sin(angle) * speed,
                        lifetime=random_generator.uniform(3, 6),
                        color=random_generator.choice(
                            [
                                (126, 181, 151),
                                (109, 158, 206),
                                (255, 232, 183),
                                (241, 167, 92),
                            ]
                        ),
                    )
                )
            self.explosion = ParticleSystem(
                name="planet_explosion", particles=particles
            )
            game.particle_systems.append(self.explosion)

    def _landscape_color(self, world_x, world_y, bend):
        delta_x, delta_y = world_x - self.planet_x, world_y - self.planet_y
        angle = math.atan2(delta_x, delta_y)
        radius = math.hypot(delta_x, delta_y)
        curved_x = self.planet_x + angle * self.planet_radius
        curved_y = radius - self.planet_radius + self.ground_y
        x = world_x + (curved_x - world_x) * bend
        y = world_y + (curved_y - world_y) * bend
        column, row = math.floor(x - self.source.x), math.floor(y - self.source.y)
        if (
            abs(angle) < 1.7
            and 0 <= column < self.source.width
            and 0 <= row < self.source.height
        ):
            color = self.source.pixels[row][column]
            if color != (65, 112, 125):
                return color
        return None

    def purple_view(self, game, canvas):
        """Keep the whole distant planet, including its atmosphere, on screen."""
        unveil = (
            smoothstep(
                (min(game.camera.zoom, self.target_zoom) - 1)
                / max(1, self.target_zoom - 1)
            )
            if self.time < self.FLIGHT_TIME
            else 1
        )
        x = (
            self.backdrop_start[0]
            + (self.destination_x - self.backdrop_start[0]) * unveil
        )
        y = (
            self.backdrop_start[1]
            + (self.destination_y - self.backdrop_start[1]) * unveil
        )
        radius = (
            self.backdrop_radius
            + (self.destination_radius - self.backdrop_radius) * unveil
        )
        screen_x, screen_y = canvas.screen_position(x, y)
        screen_radius = min(
            radius / canvas.world_units_per_pixel,
            canvas.height * 0.30,
            canvas.width * 0.18,
        )
        margin = screen_radius + 2
        screen_x = clamp(screen_x, margin, canvas.width - margin)
        screen_y = clamp(screen_y, margin, canvas.height - margin)
        return screen_x, screen_y, screen_radius

    def flight_sprite(self, canvas, planet_view):
        progress = smoothstep((self.time - self.FLIGHT_TIME) / 8.5)
        planet_x, planet_y, _ = planet_view
        screen_x = -6 + (planet_x + 6) * progress
        screen_y = planet_y + math.sin(progress * math.pi) * 2
        scale = 1 - 0.95 * smoothstep((progress - 0.65) / 0.35)
        return (*canvas.world_position(screen_x, screen_y), scale)

    def draw(self, game, canvas):
        if hasattr(canvas, "eruption"):
            return canvas.eruption(self, game)
        if self.source is None:
            self._capture_landscape(game)
        bend = 1 if self.time >= 8 else smoothstep((game.camera.zoom - 1) / 8)
        darkness = 1 if self.time >= 8 else smoothstep((game.camera.zoom - 1) / 6)
        sky = mix((65, 112, 125), (5, 7, 18), darkness)
        destruction = smoothstep((self.time - self.EXPLOSION_TIME) / 1.7)
        canvas.pixels = [[sky] * canvas.width for _ in range(canvas.height)]
        if darkness:
            for index, (x, y) in enumerate(self.stars):
                canvas.pixel(x, y, (154, 170, 205), darkness * (0.3 + index % 4 * 0.15))
        planet_view = self.purple_view(game, canvas)
        purple_x, purple_y = canvas.world_position(*planet_view[:2])
        purple_radius = planet_view[2] * canvas.world_units_per_pixel
        Earth(purple_x, purple_y, parallax=1, radius=purple_radius, purple=True).draw(
            game, canvas
        )

        for screen_y in range(canvas.height):
            for screen_x in range(canvas.width):
                world_x, world_y = canvas.world_position(screen_x + 0.5, screen_y + 0.5)
                delta_x, delta_y = world_x - self.planet_x, world_y - self.planet_y
                distance = math.hypot(delta_x, delta_y)
                space_color = canvas.pixels[screen_y][screen_x]
                color = space_color
                if distance <= self.planet_radius:
                    normal_x, normal_y = (
                        delta_x / self.planet_radius,
                        delta_y / self.planet_radius,
                    )
                    normal_z = math.sqrt(max(0, 1 - normal_x**2 - normal_y**2))
                    color = Earth.surface_color(normal_x, normal_y, normal_z)
                elif distance < self.planet_radius + 15 and darkness:
                    color = mix(
                        sky,
                        (71, 139, 179),
                        (1 - (distance - self.planet_radius) / 15) * 0.25,
                    )
                landscape = self._landscape_color(world_x, world_y, bend)
                if landscape is not None:
                    color = landscape
                if destruction:
                    threshold = (
                        (screen_x * 73 + screen_y * 151 + screen_x * screen_y * 17)
                        % 257
                    ) / 256
                    if threshold <= destruction:
                        color = space_color
                    elif distance < self.planet_radius:
                        color = mix(color, (255, 197, 113), destruction * 0.65)
                canvas.pixels[screen_y][screen_x] = color

        if 2 < self.time < 9.3:
            expansion = smoothstep((self.time - 2) / 4)
            width = max(canvas.world_units_per_pixel, 2 + 10 * expansion)
            height = max(0, canvas.y + canvas.world_height - self.y)
            for multiplier, color, opacity in (
                (5, (79, 156, 241), 0.13),
                (2.5, (149, 225, 255), 0.35),
                (1, (255, 255, 247), 1),
            ):
                canvas.rectangle(
                    self.x - width * multiplier / 2,
                    self.y,
                    width * multiplier,
                    height,
                    color,
                    opacity,
                )
            canvas.circle(self.x, self.y, width * 1.5, (231, 250, 255), 0.45)
        if self.explosion is not None:
            for particle in self.explosion.visible_particles(canvas):
                particle.draw(game, canvas)
            explosion_age = self.time - self.EXPLOSION_TIME
            radius = self.planet_radius * (1 + explosion_age * 0.7)
            for index in range(72):
                first, second = index * math.tau / 72, (index + 1) * math.tau / 72
                canvas.line(
                    self.planet_x + math.cos(first) * radius,
                    self.planet_y + math.sin(first) * radius,
                    self.planet_x + math.cos(second) * radius,
                    self.planet_y + math.sin(second) * radius,
                    (241, 210, 168),
                    max(0, 0.7 - explosion_age * 0.18),
                )
            flash = max(0, 1 - abs(explosion_age - 0.3) / 0.2) * 0.9
            if flash:
                canvas.pixels = [
                    [mix(color, (255, 250, 230), flash) for color in row]
                    for row in canvas.pixels
                ]
        if self.time >= self.FLIGHT_TIME:
            cat_x, cat_y, sprite_scale = self.flight_sprite(canvas, planet_view)
            self.cat.x, self.cat.y = cat_x - 2, cat_y - 1
            self.cat.tilt = math.sin(self.time * 3) * 0.12 + 0.15
            sprite_canvas = _SpriteCanvas(canvas, cat_x, cat_y, sprite_scale)
            canvas.circle(
                cat_x, cat_y, 4 * sprite_scale, (176, 211, 247), 0.1 * sprite_scale
            )
            if sprite_scale > 0.07:
                self.cat.draw(game, sprite_canvas)
            if sprite_scale > 0.2:
                canvas.pixel(cat_x, cat_y, (255, 207, 149))
            for index in range(6):
                sprite_canvas.line(
                    cat_x - 2 - index,
                    cat_y + math.sin(index * 0.6 + self.time * 4),
                    cat_x - 3 - index,
                    cat_y + math.sin((index + 1) * 0.6 + self.time * 4),
                    game.player.color,
                )
            random_generator = random.Random(71)
            for index in range(18):
                screen_x = (
                    random_generator.uniform(0, canvas.width) - self.time * 12
                ) % canvas.width
                screen_y = random_generator.uniform(0, canvas.height)
                x, y = canvas.world_position(screen_x, screen_y)
                canvas.line(
                    x,
                    y,
                    x + canvas.world_units_per_pixel * (2 + index % 4),
                    y,
                    (137, 156, 200),
                    0.22,
                )
        landing = smoothstep((self.time - 17.6) / 0.9)
        if landing:
            canvas.pixels = [
                [mix(color, (2, 5, 3), landing) for color in row]
                for row in canvas.pixels
            ]

    def hint(self):
        return ""


def initialize(game):
    OriginIntro.build_forest(game)
    OriginIntro.build_island(game)


def start(game, name):
    if name == "eruption":
        game.player.x, game.player.y = 690, 28
        game.water_level = 21
        game.camera.x = game.player.x - game.camera.visible_width * 0.36
        game.camera.y = game.player.y - game.camera.visible_height * 0.35
        game.enter_stage("eruption")


def enter_stage(game, stage):
    if stage == "eruption":
        game.cutscene = EruptionSequence(game)


def update_game(game, delta_time):
    if game.cutscene is not None:
        game.cutscene.update(game, delta_time)
    else:
        OriginIntro.update_origin(game, delta_time)


def update_effects(game, delta_time):
    OriginIntro.update_atmosphere(game, delta_time)


def update_camera(game, camera, delta_time):
    if game.cutscene is None:
        from helpers import follow_camera
        follow_camera(game, camera, delta_time, zoom=camera.zoom)
    else:
        camera.shake_time = max(0, camera.shake_time - delta_time)
