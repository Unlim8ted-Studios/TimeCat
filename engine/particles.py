"""Configurable particle emitters. Particle entities live in entities.py."""

import math
import random
from engine.entities import Particle
from engine.helpers import clamp


def is_particle_type(kind):
    """Recognize the particle family across editor entity-class reloads."""
    return isinstance(kind,type) and any(base.__name__=='Particle' and base.__module__==Particle.__module__ for base in kind.__mro__)


class ParticleSystem:
    """One emitter and its particles, independent of every other emitter.

    position: (x, y) or callable(game) returning a spawn position.
    rate: particles per second or callable(game) returning a rate.
    burst: particles emitted on the first update; rate=0 makes a one-shot.
    duration: optional emission duration, followed by draining.
    enabled: bool or callable(game); pauses emission, not particle movement.
    on_impact: optional callback(game, particle, floor).

    stop() stops emission; clear() also removes particles. dead becomes True
    only when emission has ended and all particles have finished.
    """

    def __init__(
        self,
        *,
        position=(0, 0),
        rate=0,
        burst=0,
        duration=None,
        particle_type=Particle,
        particle_settings=None,
        enabled=True,
        on_impact=None,
        max_particles=1000,
        particles=(),
        name=None,
    ):
        if not is_particle_type(particle_type):
            raise TypeError("particle_type must inherit from Particle.")
        if not callable(rate) and (not math.isfinite(rate) or rate < 0):
            raise ValueError("Emission rate must be finite and nonnegative.")
        if duration is not None and (not math.isfinite(duration) or duration < 0):
            raise ValueError("Emission duration must be finite and nonnegative.")
        if max_particles < 0 or int(max_particles) != max_particles:
            raise ValueError("max_particles must be a nonnegative integer.")
        if burst < 0 or int(burst) != burst:
            raise ValueError("burst must be a nonnegative integer.")
        self.name = name
        self.position = position
        self.rate = rate
        self.duration = duration
        self.particle_type = particle_type
        self.particle_settings = dict(particle_settings or {})
        self.enabled = enabled
        self.on_impact = on_impact
        self.max_particles = int(max_particles)
        self.particles = []
        self.age = 0
        self.emitting = callable(rate) or rate > 0
        self._pending_burst = int(burst)
        self._emission_credit = 0
        for particle in particles:
            self.add(particle)

    @property
    def dead(self):
        return not self.emitting and self._pending_burst == 0 and not self.particles

    def add(self, particle):
        if not is_particle_type(type(particle)):
            raise TypeError("Particle systems can only contain particles.")
        if particle.dead or len(self.particles) >= self.max_particles:
            return None
        self.particles.append(particle)
        return particle

    def stop(self):
        self.emitting = False
        self._pending_burst = 0
        self._emission_credit = 0

    def clear(self):
        self.stop()
        self.particles.clear()

    @staticmethod
    def _sample(value, game):
        if callable(value):
            return value(game)
        if (
            isinstance(value, (tuple,list))
            and len(value) == 2
            and all(isinstance(item, (int, float)) for item in value)
        ):
            return random.uniform(*value)
        return value

    def _emit(self, game, count):
        count = min(count, max(0, self.max_particles - len(self.particles)))
        for _ in range(count):
            x, y = self.position(game) if callable(self.position) else self.position
            settings = {
                key: self._sample(value, game)
                for key, value in self.particle_settings.items()
            }
            if self.on_impact is not None:
                settings["on_impact"] = self.on_impact
            particle=self.particle_type(x,y,**settings)
            if hasattr(self,'timelines'):particle.editor_timelines=self.timelines
            self.add(particle)

    def update(self, game, delta_time):
        delta_time = max(0, delta_time)
        # New particles and impact-created systems start moving next step.
        for particle in self.particles[:]:
            particle.update(game, delta_time)
        self.particles = [particle for particle in self.particles if not particle.dead]
        emission_time = delta_time
        if self.duration is not None:
            emission_time = min(delta_time, max(0, self.duration - self.age))
        active = self.enabled(game) if callable(self.enabled) else self.enabled
        if active:
            if self._pending_burst:
                self._emit(game, self._pending_burst)
                self._pending_burst = 0
            if self.emitting:
                rate = self.rate(game) if callable(self.rate) else self.rate
                if not math.isfinite(rate) or rate < 0:
                    raise ValueError("Emission rate must be finite and nonnegative.")
                credit = self._emission_credit + rate * emission_time
                count = math.floor(credit + 1e-9)
                self._emission_credit = max(0, credit - count)
                self._emit(game, count)
        else:
            self._emission_credit = 0
        self.age += delta_time
        if self.duration is not None and self.age >= self.duration:
            self.stop()

    def visible_particles(self, canvas):
        for particle in self.particles:
            if particle.dead:continue
            padding=max(4,particle.width,particle.height)
            if getattr(particle,'shape',None)=='streak':
                duration=getattr(particle,'trail_duration',.13)
                padding=max(padding,abs(particle.velocity_x)*duration,abs(particle.velocity_y)*duration)
            if (canvas.x-padding<=particle.x<=canvas.x+canvas.world_width+padding
                    and canvas.y-padding<=particle.y<=canvas.y+canvas.world_height+padding):
                yield particle


def emitter_position(record):
    """Sample the authored emitter rectangle; legacy emitters remain points."""
    def sample(game):
        x=record['x'];y=record['y']
        width=record.get('width',0)*record.get('scale_x',1)
        height=record.get('height',0)*record.get('scale_y',1)
        px=random.uniform(-width/2,width/2);py=random.uniform(-height/2,height/2)
        angle=math.radians(record.get('rotation',0));c=math.cos(angle);s=math.sin(angle)
        return x+width/2+px*c-py*s,y+height/2+px*s+py*c
    return sample
