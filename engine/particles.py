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
        gravity=None,
        room_contained=False,
        room_bounds=None,
        collidable=None,
        stretch=1,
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
        if gravity is not None:self.particle_settings['gravity']=gravity
        if collidable is not None:self.particle_settings['collides']=bool(collidable)
        self.stretch=max(0,float(stretch))
        self.room_contained=bool(room_contained)
        self.room_bounds=tuple(room_bounds) if room_bounds is not None else None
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
            if self.stretch>1:
                particle.shape='streak';particle.trail_duration=.04*self.stretch
            if hasattr(self,'timelines'):particle.editor_timelines=self.timelines
            if self.outside_room(particle):particle.dead=True
            self.add(particle)

    def outside_room(self,particle):
        if not self.room_contained or self.room_bounds is None:return False
        left,bottom,right,top=self.room_bounds
        return not (left<=particle.x<=right and bottom<=particle.y<=top)

    def update(self, game, delta_time):
        delta_time = max(0, delta_time)
        if self.room_contained and self.room_bounds is None:
            level=getattr(getattr(game,'dungeon',None),'active_data',None)
            if level:
                from engine.helpers import section_bounds
                self.room_bounds=section_bounds(level)
        # New particles and impact-created systems start moving next step.
        for particle in self.particles[:]:
            previous=(particle.x,particle.y)
            particle.update(game, delta_time)
            if not particle.dead and getattr(particle,'collides',False):break_on_solids(game,particle,previous)
            if self.outside_room(particle):particle.dead=True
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


def break_on_solids(game,particle,previous):
    """Sweep droplets against walls/ceilings as well as the existing floor hit."""
    from engine.collisions import nearby_solids
    x,y=previous;dx=particle.x-x;dy=particle.y-y;nearest=None
    for solid in nearby_solids(game,min(x,particle.x),abs(dx)+.01):
        if solid.dead or not getattr(solid,'enabled',True) or getattr(solid,'carried',False):continue
        if getattr(solid,'polygon_points',None):
            from engine.polygon_solids import segment_hit
            hit=segment_hit(solid.polygon_points,previous,(particle.x,particle.y))
            if hit is not None and (nearest is None or hit<nearest):nearest=hit
            continue
        enter,leave=0.,1.
        for origin,delta,low,high in ((x,dx,solid.x,solid.x+solid.width),(y,dy,solid.y,solid.y+solid.height)):
            if abs(delta)<1e-10:
                if not low<=origin<=high:leave=-1;break
            else:
                a,b=(low-origin)/delta,(high-origin)/delta
                enter=max(enter,min(a,b));leave=min(leave,max(a,b))
        if enter<=leave and (nearest is None or enter<nearest):nearest=enter
    if nearest is not None:
        particle.x=x+dx*nearest;particle.y=y+dy*nearest
        particle.impact(game,particle.y)


def dripping_impact(game,particle,floor):
    game.add(ParticleSystem(position=(particle.x,floor+.05),burst=3,max_particles=3,
        particle_settings={'velocity_x':[-3,3],'velocity_y':[1,3],'gravity':18,
                           'lifetime':[.12,.25],'color':particle.color,'opacity':.5}))


def inspector_values(record):
    settings=record.get('particle_settings',{})
    return {**record,'gravity':record.get('gravity',settings.get('gravity',0)),
            'gravity_enabled':record.get('gravity_enabled',True),
            'collidable':record.get('collidable',settings.get('collides',False)),
            'stretch':record.get('stretch',1),'room_contained':record.get('room_contained',False),
            'particle_settings':{k:v for k,v in settings.items() if k not in ('gravity','collides')}}
