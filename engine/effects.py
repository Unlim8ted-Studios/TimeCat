"""Effect presets are configurations, not particle subclasses.

Example: game.particle_systems.append(rain_system())
Or: ParticleSystem(position=(x, y), rate=10,
    particle_settings={"velocity_y": (2, 8), "lifetime": (1, 3)})
"""

import math
import random

from engine.entities import Bubble, FlyingBranch, FlyingLeaf
from engine.particles import ParticleSystem


def dust_system(x, y, count=5):
    return ParticleSystem(
        name="dust",
        position=(x, y),
        burst=count,
        particle_settings={
            "velocity_x": (-12, 12),
            "velocity_y": (2, 18),
            "color": (155, 145, 120),
            "lifetime": (0.2, 0.8),
            "gravity": 25,
        },
    )


def splash_system(x, y, count=1):
    return ParticleSystem(
        name="splash",
        position=(x, y),
        burst=count,
        particle_settings={
            "velocity_x": (-3, 3),
            "velocity_y": 5,
            "color": (124, 156, 166),
            "lifetime": 0.18,
            "gravity": 25,
        },
    )


def rain_impact(game, particle, floor):
    game.particle_systems.append(splash_system(particle.x, floor))


def rain_system():
    return ParticleSystem(
        name="rain",
        rate=lambda game: 36 + 195 * game.storm_intensity,
        position=lambda game: (
            random.uniform(
                game.camera.x - 8,
                game.camera.x + game.camera.visible_width + game.camera.visible_height * 2.5,
            ),
            game.camera.y + game.camera.visible_height + 3,
        ),
        on_impact=rain_impact,
        particle_settings={
            "velocity_x": (-110, -75),
            "velocity_y": (-60, -42),
            "color": (150, 184, 199),
            "opacity": 0.34,
            "lifetime": (0.8, 2.5),
            "layer": 8,
            "collides": True,
            "shape": "streak",
        },
    )


def wind_system(particle_type, *, name, rate, color):
    return ParticleSystem(
        name=name,
        rate=rate,
        particle_type=particle_type,
        position=lambda game: (
            game.camera.x + game.camera.visible_width + 5,
            random.uniform(game.camera.y, game.camera.y + game.camera.visible_height),
        ),
        particle_settings={
            "velocity_x": (-100, -65),
            "velocity_y": (-8, 5),
            "lifetime": (0.8, 2.5),
            "color": color,
            "layer": 8,
            "collides": True,
            "angle": (0, math.tau),
            "rotation_speed": 8,
        },
    )


def storm_systems():
    return [
        rain_system(),
        wind_system(FlyingLeaf, name="leaves", rate=12, color=(139, 133, 61)),
        wind_system(FlyingBranch, name="branches", rate=1.4, color=(111, 83, 57)),
    ]


def bubble_system(left=550, right=570, bottom=-100, rate=4):
    return ParticleSystem(
        name="bubbles",
        rate=rate,
        particle_type=Bubble,
        position=lambda game: (random.uniform(left, right), bottom),
        particle_settings={
            "velocity_x": (-1, 1),
            "velocity_y": (4, 8),
            "color": (89, 145, 143),
            "lifetime": (3, 8),
            "gravity": -15,
            "layer": 7,
            "opacity": (0.5, 1),
            "radius": (1, 2),
        },
    )


def ash_system():
    return ParticleSystem(
        name="ash",
        rate=65,
        position=lambda game: (
            random.uniform(game.camera.x, game.camera.x + game.camera.visible_width),
            game.camera.y + game.camera.visible_height + 2,
        ),
        particle_settings={
            "velocity_x": (-8, 8),
            "velocity_y": (-12, -4),
            "color": lambda game: random.choice(
                [(135, 125, 126), (220, 157, 108), (91, 82, 92)]
            ),
            "lifetime": (2, 5),
            "layer": 8,
        },
    )


def ember_system(volcano):
    return ParticleSystem(
        name="embers",
        rate=3,
        enabled=lambda game: not volcano.dead,
        position=lambda game: (volcano.x + 51, volcano.y + 50),
        particle_settings={
            "velocity_x": (-12, 12),
            "velocity_y": (10, 30),
            "color": (255, 130, 45),
            "lifetime": 2,
            "gravity": 12,
            "layer": 7,
        },
    )


def eruption_systems(volcanoes):
    return [ash_system(), *(ember_system(volcano) for volcano in volcanoes)]


def web_break_system(x, y):
    return ParticleSystem(
        position=(x, y),
        burst=6,
        name="torn_web",
        particle_settings={
            "velocity_x": (-4, 4),
            "velocity_y": (-2, 3),
            "lifetime": (0.25, 0.8),
            "color": (172, 188, 179),
            "gravity": 7,
        },
    )


def spider_impact_system(x, y, sparks=False):
    return ParticleSystem(
        position=(x, y),
        burst=22 if not sparks else 10,
        name="spider_sparks" if sparks else "spider_debris",
        particle_settings={
            "velocity_x": (-22, 22),
            "velocity_y": (3, 25),
            "lifetime": (0.25, 1.2),
            "gravity": 30,
            "color": (255, 192, 92) if sparks else (116, 131, 117),
        },
    )


def sludge_wash_system(player):
    from engine.entities import SludgeDrop
    emission_index = 0
    def position(game):
        nonlocal emission_index
        index = emission_index % 8
        emission_index += 1
        if index == 7:
            if player.tail_nodes:
                node=player.tail_nodes[1+emission_index%(len(player.tail_nodes)-1)]
                return node[0],node[1]
        anchors=((-1.7,1.6),(-.5,.6),(.8,1.5),(2.2,2.3),(1.4,3.5),(-1.4,-.5),(1.5,-.5),(0,2))
        x,y=anchors[index]
        return player.transform_point(x+random.uniform(-.35,.35),y+random.uniform(-.3,.3))
    return ParticleSystem(
        name="rain_washed_sludge", particle_type=SludgeDrop, position=position,
        rate=48, burst=16, duration=1.7, max_particles=90,
        particle_settings={"player":player,"velocity_x":(-.25,.25),
                           "velocity_y":(-1.5,-.5),"gravity":22,"lifetime":(.6,1),
                           "color":(5,9,12),"layer":8,"fade":False,"collides":True})


def advance_visuals(game,delta_time):
    """Advance accelerated cinematic scenery once per displayed update.

    World animation uses the cinematic clock; particle lifetimes use bounded
    steps so accelerating a scene cannot multiply graph work without limit.
    """
    from engine.level_regions import resident
    dt=max(0,min(.1,float(delta_time)))
    for entity in tuple(game.entities):
        if type(entity).__name__=='Decoration' and not entity.dead and resident(game,entity):entity.update(game,dt)
    previous=getattr(game,'_updating_section',None)
    try:
        for system in tuple(game.particle_systems):
            if not resident(game,system):continue
            game._updating_section=getattr(system,'level_id',None)
            system.update(game,dt)
    finally:game._updating_section=previous
    game.particle_systems[:]=[system for system in game.particle_systems if not system.dead]
