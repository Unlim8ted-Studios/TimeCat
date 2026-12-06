"""Authored force regions and usable particle emitter editing."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from editor.inspector_fields import fields
from editor.world_tools import resize_object,bounds
from engine.particles import emitter_position,ParticleSystem

class EffectEditingTests(unittest.TestCase):
    def test_effector_is_non_solid_and_applies_custom_force_only_in_region(self):
        from tools.tests.test_fan_editor_pause import fan_world
        from engine.entities import Effector,Particle
        game,scene,world=fan_world();field=Effector(world,100,10,width=20,height=15,force_x=30,force_y=-10)
        game.add(field);game.player.x=110;game.player.y=12
        particle=Particle(110,12,gravity=0);game.add(particle)
        field.update(game,.1)
        self.assertEqual(game.player.velocity_x,3);self.assertEqual(game.player.velocity_y,-1)
        self.assertEqual(particle.velocity_x,3);self.assertNotIn(field,game.solids)
        game.player.x=150;field.update(game,.1);self.assertEqual(game.player.velocity_x,3)
        field.signal=True;field.update(game,.1);self.assertEqual(particle.velocity_x,6)
        scene.timeline='moss';field.timelines=['lab'];field.signal=False;field.update(game,.1)
        self.assertEqual(particle.velocity_x,6)

    def test_resized_particle_emitter_samples_new_area(self):
        record={'type':'particles','x':10,'y':20}
        resize_object(record,15,8);self.assertEqual(bounds(record),(10,20,15,8))
        sample=emitter_position(record);positions=[sample(None) for _ in range(100)]
        self.assertTrue(all(10<=x<=25 and 20<=y<=28 for x,y in positions))
        self.assertGreater(max(x for x,y in positions)-min(x for x,y in positions),10)
        self.assertIsInstance(ParticleSystem._sample([-1,1],None),float)
        self.assertEqual(ParticleSystem._sample([10,20,30],None),[10,20,30])

    def test_colors_are_single_picker_fields_and_effector_resizes_properties(self):
        self.assertEqual(list(fields({'particle_settings':{'color':[10,20,30]}})),[(('particle_settings','color'),[10,20,30])])
        record={'type':'actor','entity_class':'Effector','x':0,'y':0,'settings':{'width':20,'height':15}}
        resize_object(record,30,8)
        self.assertEqual(record['settings'],{'width':30,'height':8});self.assertNotIn('scale_x',record)

    def test_authored_emitter_previews_with_json_ranges_and_timeline_filter(self):
        from tools.tests.test_fan_editor_pause import fan_world
        from editor.level_data import load_level
        from editor.preview_effects import advance
        game,scene,world=fan_world()
        record={'id':'emitter','type':'particles','x':10,'y':20,'width':15,'height':8,'timelines':['lab'],'rate':20,'particle_settings':{'velocity_x':[-1,1],'velocity_y':[1,4],'lifetime':[1,3],'color':[12,34,56]}}
        document={'levels':[{'id':'effects','objects':[record]}]}
        load_level(world,document,'effects')
        for _ in range(5):advance(game,.1,'lab')
        particles=[p for system in game.particle_systems for p in system.particles]
        self.assertTrue(particles)
        self.assertTrue(all(p.editor_timelines==('lab',) for p in particles))
        self.assertTrue(all(isinstance(p.velocity_x,(int,float)) for p in particles))
        self.assertTrue(all(tuple(p.color)==(12,34,56) for p in particles))

    def test_idle_particles_animate_in_either_visible_pane(self):
        from editor.preview_effects import animated
        from engine.particles import ParticleSystem
        scene=SimpleNamespace(timeline='lab');game=SimpleNamespace(dungeon=scene,particle_systems=[])
        emitter=ParticleSystem(rate=10,enabled=lambda game:game.dungeon.timeline=='moss')
        game.particle_systems.append(emitter)
        self.assertFalse(animated(game,('lab',)))
        self.assertTrue(animated(game,('lab','moss')))
        self.assertEqual(scene.timeline,'lab')

if __name__=='__main__':unittest.main()
