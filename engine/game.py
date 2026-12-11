from engine.render import Camera
from engine.collisions import horizontal_limit
from engine.ui.GUI import UI
from engine.entities import Earth, Terrain
from engine.entities import Player
from engine.entities import Particle
from engine.particles import ParticleSystem


class Game(UI):
    """Coordinate world entities, story stages, and environmental effects."""

    def __init__(self, keyboard, width=80, height=36, level_builder=None):
        self.keyboard = keyboard
        self.camera = Camera(width, height)
        self.particle_systems = []
        self.level_builder = level_builder
        self.reset()

    def reset(self):
        from engine.softlock import SoftlockWatch

        self.recovery = None
        self.cinematic_slow_remaining=0
        self.cinematic_slow_scale=.45
        if hasattr(self,"soundtrack"):self.soundtrack.audio.stop();del self.soundtrack
        self.node_globals = {}
        self.node_input_locked=False
        self.node_released_keys=set()
        self._node_held_keys=set()
        self.story_iteration = 1
        self.loop_message = None
        self.first_swallow_offset = None
        self.warning_seen = False
        self.rat_encounters = []
        self.finale_progress = {}
        self.softlock_watch = SoftlockWatch()
        self.entities = []
        self.terrain = []
        self.solids = []
        self.loaded_sections=None
        self._building_section=None
        self.water_volumes = []
        self.world_left, self.world_right = 0, 865
        for system in self.particle_systems:
            system.clear()
        self.particle_systems = []
        self._effect_groups = {}
        self.stage = "hike"
        self.cutscene = None
        self.timeline_ghost = None
        self.dungeon = None
        self.elapsed_time = self.stage_time = self.flash_time = self.storm_intensity = 0
        self.storm = False
        self._forest_gpu_visuals = False
        self.storm_factor = 0
        self.water_level = -100
        self.pressed_keys = set()
        self.player = self.add(Player(self))
        self.camera.reset()
        self.camera.zoom = 1
        if self.level_builder is None:
            from engine.content.files import ROOT
            document=None
            if (ROOT/'content/project.timecat').exists():
                from engine.content.campaign import project_document
                document=project_document()
            if document is not None:
                from engine.content.campaign import initialize_game
                initialize_game(self,document)
            else:
                from levels.level1 import initialize
                initialize(self)
        else:
            self.level_builder(self)

    def add(self, entity):
        owner=getattr(self,'_building_section',None) or getattr(self,'_updating_section',None)
        if owner and not hasattr(entity,'level_id'):entity.level_id=owner
        from engine.particles import ParticleSystem,is_particle_type
        if isinstance(entity, ParticleSystem) or (type(entity).__name__=='ParticleSystem' and type(entity).__module__==ParticleSystem.__module__):
            self.particle_systems.append(entity)
            return entity
        if is_particle_type(type(entity)):
            if entity.dead:
                return None
            system=ParticleSystem(particles=[entity])
            if owner:system.level_id=owner
            self.particle_systems.append(system)
            return entity
        self.entities.append(entity)
        self._resident_entities_cache=None
        if getattr(entity,"water_volume",False):self.water_volumes.append(entity)
        if hasattr(entity,"timecat_event"):entity._node_spawn_pending=True
        if getattr(entity, "solid", False):
            self.solids.append(entity)
        return entity

    def add_terrain(self, points, depth=100, roughness=3):
        self.terrain.append(self.add(Terrain(points, depth, roughness)))

    def surface(self, x):
        # Particles and swept contacts often query the same surface repeatedly.
        # Include actual vertices so in-place node/editor edits cannot go stale.
        stamp=(self.elapsed_time,tuple((id(t),t.x,t.width,t.bottom,getattr(t,'roughness',None),tuple(tuple(p) for p in t.points)) for t in self.terrain))
        cache=getattr(self,'_surface_query_cache',None)
        if cache is None or cache[0]!=stamp:
            cache=(stamp,{});self._surface_query_cache=cache
        if x in cache[1] and not getattr(self,'_timecat_debug_enabled',False):return cache[1][x]
        from engine.level_regions import resident
        result=max(
            (y for terrain in self.terrain if resident(self,terrain) and (y := terrain.surface(x)) is not None),
            default=None,
        )
        cache[1][x]=result
        return result

    def key_pressed(self, key):
        return key in self.pressed_keys

    @property
    def player_in_water(self):
        from engine.water import swimming_volume
        return swimming_volume(self,self.player) is not None

    @property
    def player_water_surface(self):
        from engine.water import swimming_volume
        volume=swimming_volume(self,self.player)
        return volume.y+volume.height if volume is not None else self.water_level

    def blocked(self, entity, delta_x):
        return abs(horizontal_limit(self, entity, delta_x) - delta_x) > 1e-5

    def climbable_wall(self, entity, delta_x):
        """A solid wall can block motion without providing a climbing grip."""
        if not self.blocked(entity, delta_x):
            return False
        from engine.collisions import nearby_solids
        for solid in nearby_solids(self, entity.x + min(0, delta_x), entity.width + abs(delta_x)):
            if (getattr(solid, 'slippery', False) and not solid.dead
                    and getattr(solid, 'enabled', True)
                    and entity.x + delta_x + entity.width > solid.x
                    and entity.x + delta_x < solid.x + solid.width
                    and entity.y + entity.height > solid.y + .01
                    and entity.y < solid.y + solid.height - .01):
                return False
        return True

    @property
    def controls_locked(self):
        return (
            self.node_input_locked
            or self.recovery is not None
            or self.cutscene is not None
            or self.stage == "awakening"
            or (
                self.dungeon is not None
                and (
                    self.dungeon.acquiring
                    or self.dungeon.popup
                    or self.dungeon.story_locked
                )
            )
        )

    def start_scene(self, name):
        from levels import start_scene
        start_scene(self, name)

    def enter_dungeon(self):
        from levels.level2 import enter
        enter(self)

    def enter_stage(self, stage):
        self.stage = stage
        self.stage_time = 0
        from levels import current_level
        handler = current_level(self)
        if hasattr(handler, "enter_stage"):
            handler.enter_stage(self, stage)

    def update_story(self, delta_time):
        self.stage_time += delta_time
        from levels import current_level
        current_level(self).update_game(self, delta_time)

    def set_effect_group(self, name, enabled, create_systems):
        """Create emitters once on activation; let their particles drain on stop."""
        if self._forest_gpu_visuals and name in ('storm','sunlit_dust'):
            for system in self._effect_groups.pop(name,[]):
                system.clear()
            return
        if enabled and name not in self._effect_groups:
            systems = list(create_systems())
            self._effect_groups[name] = systems
            self.particle_systems.extend(systems)
        elif not enabled:
            for system in self._effect_groups.pop(name, []):
                system.stop()

    def update(self, delta_time, pressed_keys=()):
        self.pressed_keys = set(pressed_keys)
        held=set(getattr(self.keyboard,'held_keys',()))
        self.node_released_keys=self._node_held_keys-held;self._node_held_keys=held
        if self.recovery is not None:
            sequence = self.recovery
            sequence.update(self, delta_time)
            if sequence.finished:
                self.recovery = None
            return
        chase = getattr(self.dungeon, "chase", None)
        if chase is not None and chase.frozen:
            chase.update(delta_time)
            return
        boss = getattr(self.dungeon, "boss", None)
        if boss is not None and boss.active and boss.hit_pause > 0:
            boss.hit_pause = max(0, boss.hit_pause - delta_time)
            return
        slow_remaining=max(0,getattr(self,'cinematic_slow_remaining',0))
        if slow_remaining>0:
            slowed=min(delta_time,slow_remaining)
            self.cinematic_slow_remaining=slow_remaining-slowed
            delta_time-=slowed*(1-max(.3,min(1,getattr(self,'cinematic_slow_scale',.45))))
        self.elapsed_time += delta_time
        self.flash_time = max(0, self.flash_time - delta_time)
        previous_scene = self.dungeon
        self.update_story(delta_time)
        if self.dungeon is not previous_scene:
            return
        if self.dungeon is not None and self.dungeon.chase.frozen:
            return
        from engine.level_regions import resident
        from engine.level_regions import resident_entities
        for entity in resident_entities(self):
            if not entity.dead and self.cutscene is None:
                if self._forest_gpu_visuals and type(entity).__name__ in ('Grass','Tree','Rock','LightBeam','Branch'):
                    continue
                if getattr(entity,"_node_spawn_pending",False):
                    entity._node_spawn_pending=False
                    entity.timecat_event("spawn",self,delta_time,{"entity":entity})
                    if self.dungeon is not None:
                        handler=self.dungeon.handlers.get(self.dungeon.active_data["id"])
                        callback=getattr(handler,"timecat_graph_spawn",None)
                        if callback:callback(self.dungeon,self,delta_time,payload={"entity":entity})
                self._updating_section=getattr(entity,'level_id',getattr(getattr(self,'dungeon',None),'active_data',{}).get('id'))
                try:entity.update(self, delta_time)
                finally:self._updating_section=None
                if getattr(entity,"_graph_collision",None) is not None and self.dungeon is not None:
                    from engine.helpers import overlaps
                    from engine.collisions import nearby_solids
                    candidates=[self.player]+list(nearby_solids(self,entity.x,entity.width))
                    touching={other for other in candidates if other is not entity and not other.dead and getattr(other,"enabled",True) and overlaps(entity,other)}
                    previous=getattr(entity,"_node_contacts",set())
                    for other in touching-previous:entity.timecat_event("collision",self,delta_time,{"other":other})
                    entity._node_contacts=touching
        if self.dungeon is not None and not self.controls_locked:
            self.dungeon.puzzles.sync_boxes()
            self.dungeon.puzzles.refresh()
        previous_camera_offset=getattr(self.camera,'_region_applied_offset',(0,0))
        self.camera.x-=previous_camera_offset[0];self.camera.y-=previous_camera_offset[1]
        self.camera._region_applied_offset=(0,0)
        self.camera.update(self, delta_time)
        from engine.camera_triggers import update as update_camera_regions
        update_camera_regions(self,delta_time)
        from levels import current_level
        handler = current_level(self)
        if hasattr(handler, "update_effects"):
            handler.update_effects(self, delta_time)
        for system in self.particle_systems[:]:
            if not resident(self,system):continue
            self._updating_section=getattr(system,'level_id',None)
            try:system.update(self, delta_time * getattr(self.cutscene, "simulation_speed", 1))
            finally:self._updating_section=None
        self.particle_systems = [
            system for system in self.particle_systems if not system.dead
        ]
        if self.dungeon is not None:
            for entity in self.entities[:]:
                if entity.dead and hasattr(entity, "timecat_event"):
                    entity.timecat_event("death", self)
        if any(entity.dead for entity in self.entities):
            self.entities = [entity for entity in self.entities if not entity.dead]
            self._resident_entities_cache=None
        self.water_volumes = [volume for volume in self.water_volumes if not volume.dead]
        self.softlock_watch.update(self, delta_time)
        if not hasattr(self,"soundtrack"):
            from engine.soundtrack import Soundtrack
            self.soundtrack=Soundtrack(self)
        self.soundtrack.update()
        if getattr(self,"preferences",{}).get("reduced_motion"):self.camera.shake_time=0
        if hasattr(self,"save_slot"):
            from engine.ui.title_screen import autosave_checkpoint
            autosave_checkpoint(self)

    def _draw_entities(self, canvas, include_particles=True):
        from engine.level_regions import resident_entities
        drawables = list(resident_entities(self))
        if include_particles:
            drawables.extend(
                particle
                for system in self.particle_systems
                for particle in system.visible_particles(canvas)
            )
        from engine.level_regions import resident
        for entity in sorted(drawables, key=lambda entity: (entity.layer,bool(getattr(entity,'timebox',False)))):
            if not resident(self,entity):continue
            from engine.collisions import date_active
            if not date_active(self,entity):continue
            if (
                entity.dead
                or (
                    not getattr(entity, "enabled", True)
                    and not getattr(entity, "draw_when_disabled", False)
                )
                or (
                    self.dungeon is not None
                    and hasattr(entity, "editor_timelines")
                    and self.dungeon.timeline not in entity.editor_timelines
                )
                or (isinstance(entity, Earth) and self.dungeon is None)
            ):
                continue
            from engine.render.culling import visible
            if visible(entity,canvas):
                from engine.render import draw_entity
                draw_entity(self, entity, canvas)
