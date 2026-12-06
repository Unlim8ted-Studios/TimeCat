"""Emitter gravity and room containment use the authored room bounds."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from engine.particles import ParticleSystem
from engine.entities import Particle
from editor.level_data import load_level

class ParticleRoomOptions(unittest.TestCase):
    def test_gravity_is_applied_to_emitted_particles(self):
        game,_,_=fan_world()
        system=ParticleSystem(position=(5,5),burst=1,gravity=12,particle_settings={'lifetime':3})
        system.update(game,0);particle=system.particles[0]
        self.assertEqual(particle.gravity,12)
        system.update(game,.1);self.assertLess(particle.velocity_y,0)

    def test_contained_particles_are_removed_at_room_boundary(self):
        game,_,_=fan_world()
        particle=Particle(9,5,velocity_x=20,lifetime=4)
        system=ParticleSystem(particles=[particle],room_contained=True,room_bounds=(0,0,10,10))
        system.update(game,.2);self.assertEqual(system.particles,[])

    def test_uncontained_particles_can_leave_room(self):
        game,_,_=fan_world()
        particle=Particle(9,5,velocity_x=20,lifetime=4)
        system=ParticleSystem(particles=[particle],room_bounds=(0,0,10,10))
        system.update(game,.2);self.assertIn(particle,system.particles)

    def test_loader_uses_emitter_room_not_player_room(self):
        game,scene,world=fan_world()
        level={'id':'test','left':100,'right':140,'floor':0,'objects':[{'id':'spray','type':'particles','x':105,'y':4,'room_contained':True,'rate':2,'particle_settings':{'gravity':-5}}]}
        load_level(world,{'levels':[level]},'test');system=world.level_objects['spray']
        self.assertEqual(system.room_bounds[:3],(100,-12,140))
        self.assertEqual(system.particle_settings['gravity'],-5)
