"""Golden house, forest storm, and the cinematic sinkhole into the laboratory."""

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
                (480, 25),
                (520, 25),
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
        self.player.eating_time = max(0, getattr(self.player,"eating_time",0)-delta_time)
        nearby=[prop for prop in getattr(self,"house_props",[]) if not prop.dead and math.dist((prop.x+1,prop.y+1),(self.player.x+2,self.player.y+2)) < 7]
        if self.key_pressed("e"):
            food=sorted((prop for prop in nearby if prop.edible),key=lambda prop:math.dist((prop.x,prop.y),(self.player.x,self.player.y)))
            if food:food[0].eat(self)
        if self.key_pressed("j"):
            for prop in nearby:
                if prop.breakable:prop.smash(self)
                else:
                    prop.touched=True
                    prop.velocity_x=self.player.facing_direction*16
                    prop.velocity_y=10
        if self.stage == "hike" and self.player.x > getattr(self,"origin_x",0)+248:
            self.storm = True
            self.player.rain_exposure = 0
            self.player.sludge_washing = False
            self.enter_stage("storm")
        if self.stage == "storm":
            previous_exposure = self.player.rain_exposure
            self.player.rain_exposure += delta_time
            if self.player.rain_exposure >= 2.2:
                if not self.player.sludge_washing:
                    from effects import sludge_wash_system
                    self.add(sludge_wash_system(self.player))
                    self.player.sludge_washing = True
                wash_time = self.player.rain_exposure-max(2.2,previous_exposure)
                self.player.set_black_coating(self.player.black_coating-wash_time/1.6)
            self.storm_factor=min(1,self.storm_factor+delta_time*.5)
            if self.player.x > getattr(self,"origin_x",0)+432:
                self.enter_stage("collapse")

    def update_atmosphere(self, delta_time):
        target = clamp((self.player.x - getattr(self,"origin_x",0) - 248) / 195 + 0.2, 0, 1) if self.storm else 0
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
    renders_scene = True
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


class HouseWake:
    def __init__(self,game):
        self.time=0
        game.player.sleep_amount=1
        game.camera.zoom=.72
        game.camera.x=max(game.world_left,game.player.x-game.camera.visible_width*.35)
        game.camera.y=game.player.y-min(5,game.camera.visible_height*.2)

    def update(self,game,delta_time):
        self.time+=delta_time
        awake=smoothstep((self.time-.5)/1.4)
        game.player.sleep_amount=1-awake
        game.player.tilt=math.sin(self.time*2)*.035*(1-awake)
        if self.time>=2.2:
            game.player.sleep_amount=0
            game.player.tilt=0
            game.cutscene=None
            game.enter_stage("hike")

    def draw(self,game,canvas):
        if self.time<.85:canvas.tint((39,25,16),1-self.time/.85)


class GroundCollapse:
    DURATION=5.4
    simulation_speed=.3

    def __init__(self,game):
        from entities import FallingEarth, FallingSoil
        self.time=0
        self.x=game.player.x+2
        self.floor=game.surface(self.x) or game.player.y
        self.player_y=game.player.y
        self.start_zoom=game.camera.zoom
        self.start_camera=(game.camera.x,game.camera.y)
        self.left,self.right=self.x-19,self.x+23
        self.soil=game.add(FallingSoil(self.left,self.right,lambda x:game.surface(x) if game.surface(x) is not None else self.floor))
        self.slabs=[game.add(FallingEarth(self.left+i*6,game.surface(self.left+i*6+3) or self.floor,6,330+i)) for i in range(7)]
        for slab in self.slabs:
            slab.layer=5
            slab.crumbled=True
        self.scenery=[entity for entity in game.entities if isinstance(entity,(Tree,Rock)) and self.left<=entity.x<self.right]
        self.scenery_offsets=[]
        for entity in self.scenery:
            slab=min(self.slabs,key=lambda slab:abs(slab.x+slab.width/2-entity.x))
            self.scenery_offsets.append((entity,slab,entity.x-slab.x,entity.y-slab.y))
            entity.layer=6
        self.turf=[entity for entity in game.entities if isinstance(entity,Grass) and self.left<=entity.x+2<self.right]
        for grass in self.turf:
            slab=min(self.slabs,key=lambda slab:abs(slab.x+slab.width/2-grass.x-2))
            grass.attach_to_soil(slab)
        from entities import Tail
        self.tail=next((entity for entity in game.entities if isinstance(entity,Tail)),None)
        game.player.velocity_x=game.player.velocity_y=0
        game.player.grounded=False
        game.camera.shake_time=.65
        game.flash_time=.4
        # Remove actual ground under the player; leave both intact cliff edges.
        for terrain in game.terrain[:]:
            if terrain.x <= self.x <= terrain.x+terrain.width:
                before=[point for point in terrain.points if point[0]<self.left]+[(self.left,terrain.surface(self.left) or self.floor)]
                after=[(self.right,terrain.surface(self.right) or self.floor)]+[point for point in terrain.points if point[0]>self.right]
                terrain.dead=True
                game.terrain.remove(terrain)
                if len(before)>1:game.add_terrain(before,roughness=3)
                if len(after)>1:game.add_terrain(after,roughness=3)
        game.add(ParticleSystem(name="falling_soil",position=(self.x,self.floor+1),burst=45,particle_settings={"velocity_x":(-13,13),"velocity_y":(-12,9),"gravity":24,"lifetime":(2,5),"color":(153,119,77),"layer":8}))

    def update(self,game,delta_time):
        self.time+=delta_time
        slow=min(self.time,2.5)*.28+max(0,self.time-2.5)
        self.soil.age=slow
        self.simulation_speed=.28 if self.time<2.5 else 1
        game.player.x=self.x-2+math.sin(self.time*2)*.45
        game.player.y=self.player_y-2*slow-13*slow*slow
        game.player.tilt=slow*4.5+math.sin(self.time*3)*.12
        if self.tail is not None:self.tail.update(game,delta_time*self.simulation_speed)
        for slab in self.slabs:
            slab.age=slow
            slab.y=slab.initial_y+slab.velocity_y*slow-20*slow*slow
            slab.angle=slab.spin*slow
        for grass in self.turf:grass.follow_soil()
        for entity,slab,offset_x,offset_y in self.scenery_offsets:
            entity.x,entity.y=slab.x+offset_x,slab.y+offset_y
            entity.art_rotation=math.degrees(slab.angle)
            entity.art_rotation_pivot=(slab.x+slab.width/2,slab.y)
        zoom=smoothstep(self.time/1.8)
        game.camera.zoom=self.start_zoom+(max(.43,6/game.camera.viewport_height)-self.start_zoom)*zoom
        focus_x=game.player.x+2-game.camera.visible_width*.5
        focus_y=game.player.y+2.5-game.camera.visible_height*.48
        game.camera.x=self.start_camera[0]+(focus_x-self.start_camera[0])*smoothstep(self.time/1.4)
        game.camera.y=self.start_camera[1]+(focus_y-self.start_camera[1])*smoothstep(self.time/1.8)
        if self.time>=self.DURATION:
            from levels.level2 import enter
            enter(game,arrival_delay=2.2)

    def draw(self,game,canvas):
        # Exposed roots frame the fall; debris uses the same world projection as the cat.
        depth=min(self.floor,canvas.y+canvas.world_height)-canvas.y
        if depth>0:
            for side,outer in ((self.left,min(canvas.x-5,self.left-8)),(self.right,max(canvas.x+canvas.world_width+5,self.right+8))):
                edge=[(self.wall_edge(side,y),y) for y in range(math.floor(canvas.y/2)*2-4,math.ceil(self.floor/2)*2+1,2)]
                canvas.polygon([(outer,edge[0][1])]+edge+[(outer,edge[-1][1])],(48,35,27))
            for side,sign in ((self.left,-1),(self.right,1)):
                for i in range(6):
                    y=self.floor-2-i*7
                    canvas.line(self.wall_edge(side,y),y,side-sign*(3+i%3),y-3,(106,81,50))
        # Deterministic forked lightning stays in the sky behind the collapsing ground.
        if self.time<.26 or 1.25<self.time<1.48 or 2.2<self.time<2.35:
            for offset in (-24,29):
                points=[(self.x+offset+math.sin(i*2.1)*4,self.floor+70-i*7) for i in range(10)]
                for first,last in zip(points,points[1:]):canvas.line(*first,*last,(223,229,255))
            canvas.tint((215,225,255),.18)
        canvas.tint((3,4,7),smoothstep((self.time-3.7)/1.1))

    def wall_edge(self,side,y):
        fade=clamp((self.floor-y)/5,0,1)
        return side+round(3*fade*(.65*math.sin(y*.35+side)+.35*math.sin(y*.8)))


def initialize(game, document=None):
    from scene_audio import SceneAudio
    SceneAudio(game).music("BeachDanceIntro-full-mysterious.wav", .35)
    from types import SimpleNamespace
    from entities import HouseProp
    from mechanics import PuzzleWorld
    from editor.level_data import read_document, load_level
    data=next(section for section in (read_document() if document is None else document)["levels"] if section["id"]=="origin")
    game.origin_data=data
    game.origin_x,game.origin_y=data.get("origin_x",0),data.get("origin_y",0)
    game.world_left,game.world_right=data["left"],data["right"]
    scene=SimpleNamespace(timeline="moss",game=game)
    world=PuzzleWorld(scene,game)
    load_level(world,{"levels":[data]},"origin")
    game.house_props=[entity for entity in game.entities if isinstance(entity,HouseProp)]
    game.add(ParticleSystem(name="sunlit_dust",rate=4,enabled=lambda current:current.player.x<current.origin_x,
        position=lambda current:(random.uniform(current.origin_x-116,current.origin_x-94),random.uniform(current.origin_y+3,current.origin_y+28)),
        max_particles=40,particle_settings={"velocity_x":(.1,.5),"velocity_y":(-.3,.2),"lifetime":(3,7),"color":(255,217,133),"opacity":.35,"layer":4}))
    game.player.set_black_coating(1)
    game.player.x,game.player.y=data["checkpoint"]
    game.player.grounded=True
    game.stage="waking"
    game.cutscene=HouseWake(game)


def start(game, name):
    if name == "collapse":
        game.player.set_black_coating(0)
        game.cutscene=None
        game.player.sleep_amount=0
        game.player.x,game.player.y=game.origin_x+434,game.origin_y+24
        game.storm=True
        game.storm_intensity=.9
        game.camera.zoom=.85
        game.camera.x=game.player.x-game.camera.visible_width*.36
        game.camera.y=game.player.y-game.camera.visible_height*.35
        game.enter_stage("collapse")
    elif name == "eruption":
        game.player.set_black_coating(0)
        # Retain the old sequence solely as an explicit legacy preview.
        OriginIntro.build_island(game)
        game.player.x, game.player.y = 690, 28
        game.water_level = 21
        game.camera.x = game.player.x - game.camera.visible_width * 0.36
        game.camera.y = game.player.y - game.camera.visible_height * 0.35
        game.enter_stage("eruption")


def enter_stage(game, stage):
    if stage == "eruption":
        game.player.sleep_amount=0
        game.cutscene = EruptionSequence(game)
    elif stage == "collapse":
        game.cutscene = GroundCollapse(game)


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
        target=.82 if game.player.x<getattr(game,"origin_x",0)+5 else 1
        follow_camera(game, camera, delta_time, zoom=target)
        if game.player.x<getattr(game,"origin_x",0):
            camera.x=max(game.world_left,camera.x)
            camera.y+=(game.origin_y-min(5,camera.visible_height*.2)-camera.y)*min(1,delta_time*5)
    else:
        camera.shake_time = max(0, camera.shake_time - delta_time)


def hint(game):
    if game.player.x<getattr(game,"origin_x",0)+5:return "A/D move | SPACE jump | E eat | J swat / break | X exit"
    return "A/D move | SHIFT sprint | SPACE jump | X exit"


def build_origin(level):
    level.configure(
        id='origin',
        name='Level 1 / House and forest',
        scene='origin',
        left=-368,
        right=284,
        floor=-43,
        checkpoint=[-346, -43],
        origin_x=-236,
        origin_y=-43,
        refs={},
    )
    level.actor(
        'origin_000',
        entity_class='WoodFloor',
        x=-376,
        y=-47,
        width=140,
        height=4,
        settings={},
        scale_x=1.0285714285714285,
        scale_y=0.75,
    )
    level.actor(
        'origin_001',
        x=-232,
        y=-143,
        entity_class='Terrain',
        settings={'points': [[-232, -43],
                             [-212, -43],
                             [-191, -40],
                             [-163, -43],
                             [-137, -41],
                             [-102, -37],
                             [-68, -36],
                             [-36, -33],
                             [6, -34],
                             [42, -30],
                             [78, -31],
                             [109, -26],
                             [144, -24],
                             [184, -22],
                             [212, -19],
                             [244, -18],
                             [284, -18]],
                  'depth': 143,
                  'roughness': 3},
        width=516,
        height=125,
    )
    level.actor(
        'origin_002',
        x=176,
        y=-72,
        entity_class='Branch',
        settings={'length': 10, 'angle': 0},
        layer=0,
    )
    level.actor('origin_003', x=-232, y=-43, entity_class='Grass', settings={'seed': 4})
    level.actor(
        'origin_004',
        x=-232,
        y=-43,
        entity_class='Tree',
        settings={'seed': 4, 'layer': -2, 'size': 27},
        width=27,
        height=27,
        layer=-3,
    )
    level.actor(
        'origin_005',
        x=-232,
        y=-43,
        entity_class='Rock',
        settings={'layer': -2, 'size': 4},
        width=4,
        height=4,
    )
    level.actor('origin_006', x=-228, y=-43, entity_class='Grass', settings={'seed': 8})
    level.actor('origin_007', x=-224, y=-43, entity_class='Grass', settings={'seed': 12})
    level.actor('origin_008', x=-220, y=-43, entity_class='Grass', settings={'seed': 16})
    level.actor(
        'origin_009',
        x=-220,
        y=-43,
        entity_class='Tree',
        settings={'seed': 16, 'layer': -2, 'size': 17},
        width=17,
        height=17,
    )
    level.actor('origin_010', x=-216, y=-43, entity_class='Grass', settings={'seed': 20})
    level.actor('origin_011', x=-212, y=-43, entity_class='Grass', settings={'seed': 24})
    level.actor(
        'origin_012',
        x=-212,
        y=-43,
        entity_class='Rock',
        settings={'layer': -2, 'size': 6},
        width=6,
        height=6,
    )
    level.actor('origin_013', x=-208, y=-42.42857142857143, entity_class='Grass', settings={'seed': 28})
    level.actor(
        'origin_014',
        x=-208,
        y=-42.42857142857143,
        entity_class='Tree',
        settings={'seed': 28, 'layer': -2, 'size': 20},
        width=20,
        height=20,
    )
    level.actor('origin_015', x=-204, y=-41.85714285714286, entity_class='Grass', settings={'seed': 32})
    level.actor(
        'origin_016',
        x=-201,
        y=-41.85714285714286,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_017', x=-200, y=-41.285714285714285, entity_class='Grass', settings={'seed': 36})
    level.actor('origin_018', x=-196, y=-40.714285714285715, entity_class='Grass', settings={'seed': 40})
    level.actor(
        'origin_019',
        x=-196,
        y=-40.714285714285715,
        entity_class='Tree',
        settings={'seed': 40, 'layer': -2, 'size': 20},
        width=20,
        height=20,
    )
    level.actor('origin_020', x=-192, y=-40.14285714285714, entity_class='Grass', settings={'seed': 44})
    level.actor(
        'origin_021',
        x=-192,
        y=-40.14285714285714,
        entity_class='Rock',
        settings={'layer': -2, 'size': 5},
        width=5,
        height=5,
    )
    level.actor('origin_022', x=-188, y=-40.32142857142857, entity_class='Grass', settings={'seed': 48})
    level.actor('origin_023', x=-184, y=-40.75, entity_class='Grass', settings={'seed': 52})
    level.actor(
        'origin_024',
        x=-184,
        y=-40.75,
        entity_class='Tree',
        settings={'seed': 52, 'layer': -2, 'size': 28},
        width=28,
        height=28,
    )
    level.actor('origin_025', x=-180, y=-41.17857142857143, entity_class='Grass', settings={'seed': 56})
    level.actor('origin_026', x=-176, y=-41.60714285714286, entity_class='Grass', settings={'seed': 60})
    level.actor(
        'origin_027',
        x=-173,
        y=-41.60714285714286,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_028', x=-172, y=-42.035714285714285, entity_class='Grass', settings={'seed': 64})
    level.actor(
        'origin_029',
        x=-172,
        y=-42.035714285714285,
        entity_class='Tree',
        settings={'seed': 64, 'layer': -2, 'size': 18},
        width=18,
        height=18,
    )
    level.actor(
        'origin_030',
        x=-172,
        y=-42.035714285714285,
        entity_class='Rock',
        settings={'layer': -2, 'size': 8},
        width=8,
        height=8,
    )
    level.actor('origin_031', x=-168, y=-42.464285714285715, entity_class='Grass', settings={'seed': 68})
    level.actor('origin_032', x=-164, y=-42.89285714285714, entity_class='Grass', settings={'seed': 72})
    level.actor('origin_033', x=-160, y=-42.769230769230774, entity_class='Grass', settings={'seed': 76})
    level.actor(
        'origin_034',
        x=-160,
        y=-42.769230769230774,
        entity_class='Tree',
        settings={'seed': 76, 'layer': -2, 'size': 18},
        width=18,
        height=18,
    )
    level.actor('origin_035', x=-156, y=-42.46153846153846, entity_class='Grass', settings={'seed': 80})
    level.actor('origin_036', x=-152, y=-42.15384615384615, entity_class='Grass', settings={'seed': 84})
    level.actor(
        'origin_037',
        x=-152,
        y=-42.15384615384615,
        entity_class='Rock',
        settings={'layer': -2, 'size': 8},
        width=8,
        height=8,
    )
    level.actor('origin_038', x=-148, y=-41.84615384615385, entity_class='Grass', settings={'seed': 88})
    level.actor(
        'origin_039',
        x=-148,
        y=-41.84615384615385,
        entity_class='Tree',
        settings={'seed': 88, 'layer': -2, 'size': 23},
        width=23,
        height=23,
    )
    level.actor(
        'origin_040',
        x=-145,
        y=-41.84615384615385,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_041', x=-144, y=-41.53846153846154, entity_class='Grass', settings={'seed': 92})
    level.actor('origin_042', x=-140, y=-41.230769230769226, entity_class='Grass', settings={'seed': 96})
    level.actor('origin_043', x=-136, y=-40.885714285714286, entity_class='Grass', settings={'seed': 100})
    level.actor(
        'origin_044',
        x=-136,
        y=-40.885714285714286,
        entity_class='Tree',
        settings={'seed': 100, 'layer': -2, 'size': 17},
        width=17,
        height=17,
    )
    level.actor('origin_045', x=-132, y=-40.42857142857143, entity_class='Grass', settings={'seed': 104})
    level.actor(
        'origin_046',
        x=-132,
        y=-40.42857142857143,
        entity_class='Rock',
        settings={'layer': -2, 'size': 4},
        width=4,
        height=4,
    )
    level.actor('origin_047', x=-128, y=-39.971428571428575, entity_class='Grass', settings={'seed': 108})
    level.actor('origin_048', x=-124, y=-39.51428571428571, entity_class='Grass', settings={'seed': 112})
    level.actor(
        'origin_049',
        x=-124,
        y=-39.51428571428571,
        entity_class='Tree',
        settings={'seed': 112, 'layer': -2, 'size': 18},
        width=18,
        height=18,
    )
    level.actor('origin_050', x=-120, y=-39.05714285714286, entity_class='Grass', settings={'seed': 116})
    level.actor(
        'origin_051',
        x=-117,
        y=-39.05714285714286,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_052', x=-116, y=-38.6, entity_class='Grass', settings={'seed': 120})
    level.actor('origin_053', x=-112, y=-38.14285714285714, entity_class='Grass', settings={'seed': 124})
    level.actor(
        'origin_054',
        x=-112,
        y=-38.14285714285714,
        entity_class='Tree',
        settings={'seed': 124, 'layer': -2, 'size': 20},
        width=20,
        height=20,
    )
    level.actor(
        'origin_055',
        x=-112,
        y=-38.14285714285714,
        entity_class='Rock',
        settings={'layer': -2, 'size': 5},
        width=5,
        height=5,
    )
    level.actor('origin_056', x=-108, y=-37.68571428571428, entity_class='Grass', settings={'seed': 128})
    level.actor('origin_057', x=-104, y=-37.22857142857143, entity_class='Grass', settings={'seed': 132})
    level.actor('origin_058', x=-100, y=-36.94117647058823, entity_class='Grass', settings={'seed': 136})
    level.actor(
        'origin_059',
        x=-100,
        y=-36.94117647058823,
        entity_class='Tree',
        settings={'seed': 136, 'layer': -2, 'size': 25},
        width=25,
        height=25,
    )
    level.actor('origin_060', x=-96, y=-36.82352941176471, entity_class='Grass', settings={'seed': 140})
    level.actor('origin_061', x=-92, y=-36.705882352941174, entity_class='Grass', settings={'seed': 144})
    level.actor(
        'origin_062',
        x=-92,
        y=-36.705882352941174,
        entity_class='Rock',
        settings={'layer': -2, 'size': 8},
        width=8,
        height=8,
    )
    level.actor(
        'origin_063',
        x=-89,
        y=-36.705882352941174,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_064', x=-88, y=-36.588235294117645, entity_class='Grass', settings={'seed': 148})
    level.actor(
        'origin_065',
        x=-88,
        y=-36.588235294117645,
        entity_class='Tree',
        settings={'seed': 148, 'layer': -2, 'size': 17},
        width=17,
        height=17,
    )
    level.actor('origin_066', x=-84, y=-36.470588235294116, entity_class='Grass', settings={'seed': 152})
    level.actor('origin_067', x=-80, y=-36.35294117647059, entity_class='Grass', settings={'seed': 156})
    level.actor('origin_068', x=-76, y=-36.23529411764706, entity_class='Grass', settings={'seed': 160})
    level.actor(
        'origin_069',
        x=-76,
        y=-36.23529411764706,
        entity_class='Tree',
        settings={'seed': 160, 'layer': -2, 'size': 25},
        width=25,
        height=25,
    )
    level.actor('origin_070', x=-72, y=-36.11764705882353, entity_class='Grass', settings={'seed': 164})
    level.actor(
        'origin_071',
        x=-72,
        y=-36.11764705882353,
        entity_class='Rock',
        settings={'layer': -2, 'size': 5},
        width=5,
        height=5,
    )
    level.actor('origin_072', x=-68, y=-36, entity_class='Grass', settings={'seed': 168})
    level.actor('origin_073', x=-64, y=-35.625, entity_class='Grass', settings={'seed': 172})
    level.actor(
        'origin_074',
        x=-64,
        y=-35.625,
        entity_class='Tree',
        settings={'seed': 172, 'layer': -2, 'size': 28},
        width=28,
        height=28,
    )
    level.actor(
        'origin_075',
        x=-61,
        y=-35.625,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_076', x=-60, y=-35.25, entity_class='Grass', settings={'seed': 176})
    level.actor('origin_077', x=-56, y=-34.875, entity_class='Grass', settings={'seed': 180})
    level.actor('origin_078', x=-52, y=-34.5, entity_class='Grass', settings={'seed': 184})
    level.actor(
        'origin_079',
        x=-52,
        y=-34.5,
        entity_class='Tree',
        settings={'seed': 184, 'layer': -2, 'size': 27},
        width=27,
        height=27,
    )
    level.actor(
        'origin_080',
        x=-52,
        y=-34.5,
        entity_class='Rock',
        settings={'layer': -2, 'size': 8},
        width=8,
        height=8,
    )
    level.actor('origin_081', x=-48, y=-34.125, entity_class='Grass', settings={'seed': 188})
    level.actor('origin_082', x=-44, y=-33.75, entity_class='Grass', settings={'seed': 192})
    level.actor('origin_083', x=-40, y=-33.375, entity_class='Grass', settings={'seed': 196})
    level.actor(
        'origin_084',
        x=-40,
        y=-33.375,
        entity_class='Tree',
        settings={'seed': 196, 'layer': -2, 'size': 23},
        width=23,
        height=23,
    )
    level.actor('origin_085', x=-36, y=-33, entity_class='Grass', settings={'seed': 200})
    level.actor(
        'origin_086',
        x=-33,
        y=-33,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_087', x=-32, y=-33.095238095238095, entity_class='Grass', settings={'seed': 204})
    level.actor(
        'origin_088',
        x=-32,
        y=-33.095238095238095,
        entity_class='Rock',
        settings={'layer': -2, 'size': 5},
        width=5,
        height=5,
    )
    level.actor('origin_089', x=-28, y=-33.19047619047619, entity_class='Grass', settings={'seed': 208})
    level.actor(
        'origin_090',
        x=-28,
        y=-33.19047619047619,
        entity_class='Tree',
        settings={'seed': 208, 'layer': -2, 'size': 24},
        width=24,
        height=24,
    )
    level.actor('origin_091', x=-24, y=-33.285714285714285, entity_class='Grass', settings={'seed': 212})
    level.actor('origin_092', x=-20, y=-33.38095238095238, entity_class='Grass', settings={'seed': 216})
    level.actor('origin_093', x=-16, y=-33.476190476190474, entity_class='Grass', settings={'seed': 220})
    level.actor(
        'origin_094',
        x=-16,
        y=-33.476190476190474,
        entity_class='Tree',
        settings={'seed': 220, 'layer': -2, 'size': 26},
        width=26,
        height=26,
    )
    level.actor('origin_095', x=-12, y=-33.57142857142857, entity_class='Grass', settings={'seed': 224})
    level.actor(
        'origin_096',
        x=-12,
        y=-33.57142857142857,
        entity_class='Rock',
        settings={'layer': -2, 'size': 6},
        width=6,
        height=6,
    )
    level.actor('origin_097', x=-8, y=-33.666666666666664, entity_class='Grass', settings={'seed': 228})
    level.actor(
        'origin_098',
        x=-5,
        y=-33.666666666666664,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_099', x=-4, y=-33.76190476190476, entity_class='Grass', settings={'seed': 232})
    level.actor(
        'origin_100',
        x=-4,
        y=-33.76190476190476,
        entity_class='Tree',
        settings={'seed': 232, 'layer': -2, 'size': 29},
        width=29,
        height=29,
    )
    level.actor('origin_101', x=0, y=-33.85714285714286, entity_class='Grass', settings={'seed': 236})
    level.actor('origin_102', x=4, y=-33.95238095238095, entity_class='Grass', settings={'seed': 240})
    level.actor('origin_103', x=8, y=-33.77777777777778, entity_class='Grass', settings={'seed': 244})
    level.actor(
        'origin_104',
        x=8,
        y=-33.77777777777778,
        entity_class='Tree',
        settings={'seed': 244, 'layer': -2, 'size': 17},
        width=17,
        height=17,
    )
    level.actor(
        'origin_105',
        x=8,
        y=-33.77777777777778,
        entity_class='Rock',
        settings={'layer': -2, 'size': 5},
        width=5,
        height=5,
    )
    level.actor('origin_106', x=12, y=-33.333333333333336, entity_class='Grass', settings={'seed': 248})
    level.actor('origin_107', x=16, y=-32.888888888888886, entity_class='Grass', settings={'seed': 252})
    level.actor('origin_108', x=20, y=-32.44444444444444, entity_class='Grass', settings={'seed': 256})
    level.actor(
        'origin_109',
        x=20,
        y=-32.44444444444444,
        entity_class='Tree',
        settings={'seed': 256, 'layer': -2, 'size': 28},
        width=28,
        height=28,
    )
    level.actor(
        'origin_110',
        x=23,
        y=-32.44444444444444,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_111', x=24, y=-32, entity_class='Grass', settings={'seed': 260})
    level.actor('origin_112', x=28, y=-31.555555555555557, entity_class='Grass', settings={'seed': 264})
    level.actor(
        'origin_113',
        x=28,
        y=-31.555555555555557,
        entity_class='Rock',
        settings={'layer': -2, 'size': 7},
        width=7,
        height=7,
    )
    level.actor('origin_114', x=32, y=-31.11111111111111, entity_class='Grass', settings={'seed': 268})
    level.actor(
        'origin_115',
        x=32,
        y=-31.11111111111111,
        entity_class='Tree',
        settings={'seed': 268, 'layer': -2, 'size': 22},
        width=22,
        height=22,
    )
    level.actor('origin_116', x=36, y=-30.666666666666664, entity_class='Grass', settings={'seed': 272})
    level.actor('origin_117', x=40, y=-30.22222222222222, entity_class='Grass', settings={'seed': 276})
    level.actor('origin_118', x=44, y=-30.055555555555557, entity_class='Grass', settings={'seed': 280})
    level.actor(
        'origin_119',
        x=44,
        y=-30.055555555555557,
        entity_class='Tree',
        settings={'seed': 280, 'layer': -2, 'size': 21},
        width=21,
        height=21,
    )
    level.actor('origin_120', x=48, y=-30.166666666666664, entity_class='Grass', settings={'seed': 284})
    level.actor(
        'origin_121',
        x=48,
        y=-30.166666666666664,
        entity_class='Rock',
        settings={'layer': -2, 'size': 5},
        width=5,
        height=5,
    )
    level.actor(
        'origin_122',
        x=51,
        y=-30.166666666666664,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_123', x=52, y=-30.27777777777778, entity_class='Grass', settings={'seed': 288})
    level.actor('origin_124', x=56, y=-30.38888888888889, entity_class='Grass', settings={'seed': 292})
    level.actor(
        'origin_125',
        x=56,
        y=-30.38888888888889,
        entity_class='Tree',
        settings={'seed': 292, 'layer': -2, 'size': 20},
        width=20,
        height=20,
    )
    level.actor('origin_126', x=60, y=-30.5, entity_class='Grass', settings={'seed': 296})
    level.actor('origin_127', x=64, y=-30.61111111111111, entity_class='Grass', settings={'seed': 300})
    level.actor('origin_128', x=68, y=-30.72222222222222, entity_class='Grass', settings={'seed': 304})
    level.actor(
        'origin_129',
        x=68,
        y=-30.72222222222222,
        entity_class='Tree',
        settings={'seed': 304, 'layer': -2, 'size': 29},
        width=29,
        height=29,
    )
    level.actor(
        'origin_130',
        x=68,
        y=-30.72222222222222,
        entity_class='Rock',
        settings={'layer': -2, 'size': 6},
        width=6,
        height=6,
    )
    level.actor('origin_131', x=72, y=-30.833333333333336, entity_class='Grass', settings={'seed': 308})
    level.actor('origin_132', x=76, y=-30.944444444444443, entity_class='Grass', settings={'seed': 312})
    level.actor(
        'origin_133',
        x=79,
        y=-30.944444444444443,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_134', x=80, y=-30.67741935483871, entity_class='Grass', settings={'seed': 316})
    level.actor(
        'origin_135',
        x=80,
        y=-30.67741935483871,
        entity_class='Tree',
        settings={'seed': 316, 'layer': -2, 'size': 18},
        width=18,
        height=18,
    )
    level.actor('origin_136', x=84, y=-30.032258064516128, entity_class='Grass', settings={'seed': 320})
    level.actor('origin_137', x=88, y=-29.387096774193548, entity_class='Grass', settings={'seed': 324})
    level.actor(
        'origin_138',
        x=88,
        y=-29.387096774193548,
        entity_class='Rock',
        settings={'layer': -2, 'size': 4},
        width=4,
        height=4,
    )
    level.actor('origin_139', x=92, y=-28.741935483870968, entity_class='Grass', settings={'seed': 328})
    level.actor(
        'origin_140',
        x=92,
        y=-28.741935483870968,
        entity_class='Tree',
        settings={'seed': 328, 'layer': -2, 'size': 23},
        width=23,
        height=23,
    )
    level.actor('origin_141', x=96, y=-28.096774193548388, entity_class='Grass', settings={'seed': 332})
    level.actor('origin_142', x=100, y=-27.451612903225808, entity_class='Grass', settings={'seed': 336})
    level.actor('origin_143', x=104, y=-26.806451612903224, entity_class='Grass', settings={'seed': 340})
    level.actor(
        'origin_144',
        x=104,
        y=-26.806451612903224,
        entity_class='Tree',
        settings={'seed': 340, 'layer': -2, 'size': 18},
        width=18,
        height=18,
    )
    level.actor(
        'origin_145',
        x=107,
        y=-26.806451612903224,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_146', x=108, y=-26.161290322580644, entity_class='Grass', settings={'seed': 344})
    level.actor(
        'origin_147',
        x=108,
        y=-26.161290322580644,
        entity_class='Rock',
        settings={'layer': -2, 'size': 6},
        width=6,
        height=6,
    )
    level.actor('origin_148', x=112, y=-25.82857142857143, entity_class='Grass', settings={'seed': 348})
    level.actor('origin_149', x=116, y=-25.6, entity_class='Grass', settings={'seed': 352})
    level.actor(
        'origin_150',
        x=116,
        y=-25.6,
        entity_class='Tree',
        settings={'seed': 352, 'layer': -2, 'size': 22},
        width=22,
        height=22,
    )
    level.actor('origin_151', x=120, y=-25.37142857142857, entity_class='Grass', settings={'seed': 356})
    level.actor('origin_152', x=124, y=-25.142857142857142, entity_class='Grass', settings={'seed': 360})
    level.actor('origin_153', x=128, y=-24.914285714285715, entity_class='Grass', settings={'seed': 364})
    level.actor(
        'origin_154',
        x=128,
        y=-24.914285714285715,
        entity_class='Tree',
        settings={'seed': 364, 'layer': -2, 'size': 26},
        width=26,
        height=26,
    )
    level.actor(
        'origin_155',
        x=128,
        y=-24.914285714285715,
        entity_class='Rock',
        settings={'layer': -2, 'size': 6},
        width=6,
        height=6,
    )
    level.actor('origin_156', x=132, y=-24.685714285714287, entity_class='Grass', settings={'seed': 368})
    level.actor(
        'origin_157',
        x=135,
        y=-24.685714285714287,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_158', x=136, y=-24.457142857142856, entity_class='Grass', settings={'seed': 372})
    level.actor('origin_159', x=140, y=-24.228571428571428, entity_class='Grass', settings={'seed': 376})
    level.actor(
        'origin_160',
        x=140,
        y=-24.228571428571428,
        entity_class='Tree',
        settings={'seed': 376, 'layer': -2, 'size': 29},
        width=29,
        height=29,
    )
    level.actor('origin_161', x=144, y=-24, entity_class='Grass', settings={'seed': 380})
    level.actor('origin_162', x=148, y=-23.8, entity_class='Grass', settings={'seed': 384})
    level.actor(
        'origin_163',
        x=148,
        y=-23.8,
        entity_class='Rock',
        settings={'layer': -2, 'size': 4},
        width=4,
        height=4,
    )
    level.actor('origin_164', x=152, y=-23.6, entity_class='Grass', settings={'seed': 388})
    level.actor(
        'origin_165',
        x=152,
        y=-23.6,
        entity_class='Tree',
        settings={'seed': 388, 'layer': -2, 'size': 28},
        width=28,
        height=28,
    )
    level.actor('origin_166', x=156, y=-23.4, entity_class='Grass', settings={'seed': 392})
    level.actor('origin_167', x=160, y=-23.2, entity_class='Grass', settings={'seed': 396})
    level.actor(
        'origin_168',
        x=163,
        y=-23.2,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_169', x=164, y=-23, entity_class='Grass', settings={'seed': 400})
    level.actor(
        'origin_170',
        x=164,
        y=-23,
        entity_class='Tree',
        settings={'seed': 400, 'layer': -2, 'size': 24},
        width=24,
        height=24,
    )
    level.actor('origin_171', x=168, y=-22.8, entity_class='Grass', settings={'seed': 404})
    level.actor(
        'origin_172',
        x=168,
        y=-22.8,
        entity_class='Rock',
        settings={'layer': -2, 'size': 8},
        width=8,
        height=8,
    )
    level.actor('origin_173', x=172, y=-22.6, entity_class='Grass', settings={'seed': 408})
    level.actor('origin_174', x=176, y=-22.4, entity_class='Grass', settings={'seed': 412})
    level.actor(
        'origin_175',
        x=176,
        y=-22.4,
        entity_class='Tree',
        settings={'seed': 412, 'layer': -2, 'size': 18},
        width=18,
        height=18,
    )
    level.actor('origin_176', x=180, y=-22.2, entity_class='Grass', settings={'seed': 416})
    level.actor('origin_177', x=184, y=-22, entity_class='Grass', settings={'seed': 420})
    level.actor('origin_178', x=188, y=-21.571428571428573, entity_class='Grass', settings={'seed': 424})
    level.actor(
        'origin_179',
        x=188,
        y=-21.571428571428573,
        entity_class='Tree',
        settings={'seed': 424, 'layer': -2, 'size': 23},
        width=23,
        height=23,
    )
    level.actor(
        'origin_180',
        x=188,
        y=-21.571428571428573,
        entity_class='Rock',
        settings={'layer': -2, 'size': 4},
        width=4,
        height=4,
    )
    level.actor(
        'origin_181',
        x=191,
        y=-21.571428571428573,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_182', x=192, y=-21.142857142857142, entity_class='Grass', settings={'seed': 428})
    level.actor('origin_183', x=196, y=-20.714285714285715, entity_class='Grass', settings={'seed': 432})
    level.actor('origin_184', x=200, y=-20.285714285714285, entity_class='Grass', settings={'seed': 436})
    level.actor(
        'origin_185',
        x=200,
        y=-20.285714285714285,
        entity_class='Tree',
        settings={'seed': 436, 'layer': -2, 'size': 25},
        width=25,
        height=25,
    )
    level.actor('origin_186', x=204, y=-19.857142857142858, entity_class='Grass', settings={'seed': 440})
    level.actor('origin_187', x=208, y=-19.428571428571427, entity_class='Grass', settings={'seed': 444})
    level.actor(
        'origin_188',
        x=208,
        y=-19.428571428571427,
        entity_class='Rock',
        settings={'layer': -2, 'size': 6},
        width=6,
        height=6,
    )
    level.actor('origin_189', x=212, y=-19, entity_class='Grass', settings={'seed': 448})
    level.actor(
        'origin_190',
        x=212,
        y=-19,
        entity_class='Tree',
        settings={'seed': 448, 'layer': -2, 'size': 27},
        width=27,
        height=27,
    )
    level.actor('origin_191', x=216, y=-18.875, entity_class='Grass', settings={'seed': 452})
    level.actor(
        'origin_192',
        x=219,
        y=-18.875,
        entity_class='LightBeam',
        settings={'layer': -2, 'size': 32},
        width=32,
        height=32,
    )
    level.actor('origin_193', x=220, y=-18.75, entity_class='Grass', settings={'seed': 456})
    level.actor('origin_194', x=224, y=-18.625, entity_class='Grass', settings={'seed': 460})
    level.actor(
        'origin_195',
        x=224,
        y=-18.625,
        entity_class='Tree',
        settings={'seed': 460, 'layer': -2, 'size': 26},
        width=26,
        height=26,
    )
    level.actor('origin_196', x=228, y=-18.5, entity_class='Grass', settings={'seed': 464})
    level.actor(
        'origin_197',
        x=228,
        y=-18.5,
        entity_class='Rock',
        settings={'layer': -2, 'size': 6},
        width=6,
        height=6,
    )
    level.actor('origin_198', x=232, y=-18.375, entity_class='Grass', settings={'seed': 468})
    level.actor('origin_199', x=236, y=-18.25, entity_class='Grass', settings={'seed': 472})
    level.actor(
        'origin_200',
        x=236,
        y=-18.25,
        entity_class='Tree',
        settings={'seed': 472, 'layer': -2, 'size': 26},
        width=26,
        height=26,
    )
    level.actor('origin_201', x=240, y=-18.125, entity_class='Grass', settings={'seed': 476})
    level.actor(
        'origin_202',
        x=-368,
        y=-51,
        entity_class='WarmHouse',
        settings={},
        artwork='draw_edited_5d311896a7b5',
        art_width=140,
        art_height=65,
    )
    level.actor(
        'origin_204',
        x=-330,
        y=-37.5,
        entity_class='HouseFurniture',
        settings={'width': 14, 'shelf': False, 'floor': -43},
    )
    level.actor('origin_205', x=-329, y=-36.65, entity_class='HouseProp', settings={'kind': 'pot', 'seed': 0})
    level.actor(
        'origin_206',
        x=-325.5,
        y=-36.65,
        entity_class='HouseProp',
        settings={'kind': 'apple', 'seed': 1},
    )
    level.actor(
        'origin_207',
        x=-322,
        y=-36.65,
        entity_class='HouseProp',
        settings={'kind': 'book', 'seed': 2},
    )
    level.actor(
        'origin_208',
        x=-312,
        y=-32,
        entity_class='HouseFurniture',
        settings={'width': 14, 'shelf': True, 'floor': -43},
    )
    level.actor(
        'origin_209',
        x=-311,
        y=-31.15,
        entity_class='HouseProp',
        settings={'kind': 'bottle', 'seed': 3},
    )
    level.actor(
        'origin_210',
        x=-307.5,
        y=-31.15,
        entity_class='HouseProp',
        settings={'kind': 'bread', 'seed': 4},
    )
    level.actor(
        'origin_211',
        x=-304,
        y=-31.15,
        entity_class='HouseProp',
        settings={'kind': 'cup', 'seed': 5},
    )
    level.actor(
        'origin_212',
        x=-306,
        y=-37.5,
        entity_class='HouseFurniture',
        settings={'width': 11, 'shelf': False, 'floor': -43},
    )
    level.actor(
        'origin_213',
        x=-305,
        y=-36.65,
        entity_class='HouseProp',
        settings={'kind': 'fish', 'seed': 6},
    )
    level.actor('origin_214', x=-301.5, y=-36.65, entity_class='HouseProp', settings={'kind': 'pot', 'seed': 7})
    level.actor(
        'origin_215',
        x=-298,
        y=-36.65,
        entity_class='HouseProp',
        settings={'kind': 'apple', 'seed': 8},
    )
    level.actor(
        'origin_216',
        x=-290,
        y=-26,
        entity_class='HouseFurniture',
        settings={'width': 16, 'shelf': True, 'floor': -43},
    )
    level.actor(
        'origin_217',
        x=-289,
        y=-25.15,
        entity_class='HouseProp',
        settings={'kind': 'book', 'seed': 9},
    )
    level.actor(
        'origin_218',
        x=-285.5,
        y=-25.15,
        entity_class='HouseProp',
        settings={'kind': 'bottle', 'seed': 10},
    )
    level.actor(
        'origin_219',
        x=-282,
        y=-25.15,
        entity_class='HouseProp',
        settings={'kind': 'bread', 'seed': 11},
    )
    level.actor(
        'origin_220',
        x=-279,
        y=-37.5,
        entity_class='HouseFurniture',
        settings={'width': 14, 'shelf': False, 'floor': -43},
    )
    level.actor(
        'origin_221',
        x=-278,
        y=-36.65,
        entity_class='HouseProp',
        settings={'kind': 'cup', 'seed': 12},
    )
    level.actor(
        'origin_222',
        x=-274.5,
        y=-36.65,
        entity_class='HouseProp',
        settings={'kind': 'fish', 'seed': 13},
    )
    level.actor(
        'origin_223',
        x=-271,
        y=-36.65,
        entity_class='HouseProp',
        settings={'kind': 'pot', 'seed': 14},
    )
    level.actor(
        'origin_224',
        x=-260,
        y=-32,
        entity_class='HouseFurniture',
        settings={'width': 15, 'shelf': True, 'floor': -43},
    )
    level.actor(
        'origin_225',
        x=-259,
        y=-31.15,
        entity_class='HouseProp',
        settings={'kind': 'apple', 'seed': 15},
    )
    level.actor(
        'origin_226',
        x=-255.5,
        y=-31.15,
        entity_class='HouseProp',
        settings={'kind': 'book', 'seed': 16},
    )
    level.actor(
        'origin_227',
        x=-252,
        y=-31.15,
        entity_class='HouseProp',
        settings={'kind': 'bottle', 'seed': 17},
    )
    level.actor('origin_228', x=-339, y=-42.9, entity_class='HouseProp', settings={'kind': 'apple', 'seed': 0})
    level.actor('origin_229', x=-320, y=-42.9, entity_class='HouseProp', settings={'kind': 'bread', 'seed': 0})
    level.actor('origin_230', x=-272, y=-42.9, entity_class='HouseProp', settings={'kind': 'fish', 'seed': 0})
    level.actor('origin_231', x=-248, y=-43, entity_class='HouseProp', settings={'kind': 'pot', 'seed': 0})
    level.actor(
        'house_lamp_0',
        entity_class='HangingLamp',
        x=-327,
        y=-31,
        width=16,
        height=36,
        settings={'length': 31, 'seed': 0},
    )
    level.actor(
        'house_lamp_1',
        entity_class='HangingLamp',
        x=-281,
        y=-32,
        width=16,
        height=37,
        settings={'length': 32, 'seed': 2},
    )
    level.collision('collision_ad286a98', x=-239, y=-24, width=3, height=29, timelines=['moss'])
    level.collision('collision_fbba0585', x=-368, y=5, width=132, height=2, timelines=['moss'])
    level.terrain(
        'terrain_6ab9cc94',
        x=-373,
        y=-72,
        points=[[-373, -45], [-226, -44]],
        bottom=-72,
        roughness=0,
        width=147,
        height=28,
        timelines=['moss'],
        layer=1,
    )
    level.color_block(
        'color_block_84682850',
        x=-239,
        y=-43,
        width=3,
        height=20,
        color=[91, 53, 32],
        opacity=1,
        layer=8,
        timelines=['moss'],
    )
    level.collision('collision_bb29942a', x=-244, y=-47, width=12, height=4, timelines=['moss'])
    level.collision('collision_7fcd2eaf', x=-256, y=-46.5, width=12, height=3, timelines=['moss'])
    level.collision('collision_383f9821', x=-241, y=-44.5, width=14, height=2, timelines=['moss'])
