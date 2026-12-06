import unittest
from unittest.mock import Mock

from engine.effects import bubble_system, dust_system, ember_system, rain_impact, rain_system
from engine.entities import Volcano
from engine.game import Game
from engine.entities import Bubble, Particle
from engine.particles import ParticleSystem


class Keyboard:
    shift_held = False

    def down(self, key):
        return False


class ParticleSystemTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(Keyboard(), level_builder=lambda game: None)

    def test_rates_are_independent_of_update_frequency(self):
        for steps in (1, 10, 120):
            with self.subTest(steps=steps):
                system = ParticleSystem(rate=23, particle_settings={"lifetime": 10})
                for _ in range(steps):
                    system.update(self.game, 1 / steps)
                self.assertEqual(len(system.particles), 23)

    def test_settings_support_constants_ranges_and_callbacks(self):
        system = ParticleSystem(
            position=lambda game: (game.player.x, 20),
            burst=8,
            particle_settings={
                "color": (10, 20, 30),
                "velocity_x": (-3, 5),
                "velocity_y": lambda game: game.water_level,
                "lifetime": 3,
            },
        )
        system.update(self.game, 0)
        self.assertEqual(len(system.particles), 8)
        for particle in system.particles:
            self.assertEqual(particle.color, (10, 20, 30))
            self.assertEqual(particle.x, self.game.player.x)
            self.assertEqual(particle.y, 20)
            self.assertTrue(-3 <= particle.velocity_x <= 5)
            self.assertEqual(particle.velocity_y, self.game.water_level)

    def test_burst_emits_once_and_system_finishes(self):
        system = dust_system(5, 10, count=5)
        system.update(self.game, 0)
        self.assertEqual(len(system.particles), 5)
        self.assertFalse(system.emitting)
        self.assertFalse(system.dead)
        system.update(self.game, 1)
        self.assertTrue(system.dead)

    def test_stop_drains_particles_without_freezing_them(self):
        system = ParticleSystem(
            rate=10,
            particle_settings={"lifetime": 2, "velocity_x": 5},
        )
        system.update(self.game, 0.1)
        particle = system.particles[0]
        system.stop()
        system.update(self.game, 0.1)
        self.assertEqual(len(system.particles), 1)
        self.assertAlmostEqual(particle.x, 0.5)
        self.assertFalse(system.dead)
        system.update(self.game, 2)
        self.assertTrue(system.dead)

    def test_finite_duration_only_emits_for_its_active_interval(self):
        system = ParticleSystem(
            rate=10, duration=0.25, particle_settings={"lifetime": 5}
        )
        system.update(self.game, 0.2)
        system.update(self.game, 0.2)
        self.assertEqual(len(system.particles), 2)
        self.assertFalse(system.emitting)
        system.update(self.game, 0.5)
        self.assertEqual(len(system.particles), 2)

    def test_disabled_emitter_resets_credit_but_updates_particles(self):
        system = ParticleSystem(
            rate=10, particle_settings={"lifetime": 10, "velocity_x": 2}
        )
        system.update(self.game, 0.15)
        particle = system.particles[0]
        system.enabled = False
        system.update(self.game, 0.1)
        self.assertAlmostEqual(particle.x, 0.2)
        system.enabled = True
        system.update(self.game, 0.05)
        self.assertEqual(len(system.particles), 1)

    def test_capacity_drops_excess_without_a_later_burst(self):
        system = ParticleSystem(rate=100, max_particles=2)
        system.update(self.game, 1)
        self.assertEqual(len(system.particles), 2)
        system.rate = 0
        system.update(self.game, 1)
        self.assertFalse(system.particles)

    def test_expired_particle_does_not_invoke_impact(self):
        callback = Mock()
        particle = Particle(560, -1, lifetime=0.01, collides=True, on_impact=callback)
        self.game.water_level = 10
        particle.update(self.game, 0.02)
        self.assertTrue(particle.dead)
        callback.assert_not_called()
        self.assertEqual(Particle(0, 0, lifetime=0).opacity, 0)

    def test_impact_creates_an_independent_splash_system_once(self):
        self.game.water_level = 10
        particle = Particle(560, 9, collides=True, on_impact=rain_impact)
        self.game.add(particle)
        source = self.game.particle_systems[0]
        source.update(self.game, 0)
        self.assertTrue(particle.dead)
        splash = self.game.particle_systems[1]
        self.assertEqual(splash.name, "splash")
        self.assertFalse(splash.particles)
        particle.impact(self.game, 10)
        self.assertEqual(len(self.game.particle_systems), 2)
        splash.update(self.game, 0)
        self.assertEqual(len(splash.particles), 1)
        self.assertEqual(splash.particles[0].age, 0)

    def test_rain_uses_base_particles_with_streak_drawing(self):
        system = rain_system()
        self.game.camera.zoom = 3
        self.game.storm_intensity = 1
        system.update(self.game, 1)
        self.assertEqual(len(system.particles), 231)
        particle = system.particles[0]
        self.assertIs(type(particle), Particle)
        self.assertEqual(particle.shape, "streak")
        self.assertEqual(
            particle.y, self.game.camera.y + self.game.camera.visible_height + 3
        )
        canvas = Mock()
        particle.draw(self.game, canvas)
        canvas.line.assert_called_once()

    def test_bubbles_use_custom_art_and_pop_at_the_water_surface(self):
        self.game.water_level = 10
        system = bubble_system(bottom=0)
        system.update(self.game, 0.25)
        bubble = system.particles[0]
        self.assertIsInstance(bubble, Bubble)
        self.assertTrue(1 <= bubble.radius <= 2)
        canvas = Mock()
        bubble.draw(self.game, canvas)
        canvas.circle.assert_called_once()
        bubble.y = 11
        bubble.update(self.game, 0)
        self.assertTrue(bubble.dead)

    def test_ember_emitter_follows_its_volcano(self):
        volcano = Volcano(100, 20)
        system = ember_system(volcano)
        system.update(self.game, 1)
        volcano.x, volcano.y = 200, 40
        system.update(self.game, 1)
        self.assertEqual((system.particles[-1].x, system.particles[-1].y), (251, 90))
        self.assertIs(type(system.particles[-1]), Particle)
        volcano.dead = True
        system.update(self.game, 3)
        self.assertFalse(system.particles)

    def test_effect_groups_start_once_stop_drain_and_can_restart(self):
        self.game.storm = True
        for _ in range(10):
            __import__("levels.level1", fromlist=["update_effects"]).update_effects(self.game, 0)
        self.assertEqual(len(self.game.particle_systems), 3)
        original = self.game.particle_systems[:]
        for system in original:
            system.update(self.game, 1)
        self.game.storm = False
        __import__("levels.level1", fromlist=["update_effects"]).update_effects(self.game, 0)
        self.assertTrue(all(not system.emitting for system in original))
        self.assertTrue(any(system.particles for system in original))
        self.game.storm = True
        __import__("levels.level1", fromlist=["update_effects"]).update_effects(self.game, 0)
        self.assertEqual(len(self.game.particle_systems), 6)
        self.assertTrue(
            all(system.emitting for system in self.game.particle_systems[3:])
        )

    def test_game_removes_finished_systems_and_resets_everything(self):
        self.game.add(ParticleSystem(burst=1, particle_settings={"lifetime": 0.01}))
        self.game.update(0)
        self.assertEqual(len(self.game.particle_systems), 1)
        self.game.update(0.02)
        self.assertFalse(self.game.particle_systems)
        self.game.particle_systems.append(rain_system())
        original = self.game.particle_systems[0]
        self.game.reset()
        self.assertFalse(self.game.particle_systems)
        self.assertTrue(original.dead)


if __name__ == "__main__":
    unittest.main()


class ParticleReloadTests(unittest.TestCase):
    def test_existing_emitter_accepts_previous_generation_particle_class(self):
        from unittest.mock import patch
        from engine.entities import Particle
        from engine.particles import ParticleSystem
        old_type=Particle
        reloaded=type('Particle',(old_type,),{'__module__':old_type.__module__})
        system=ParticleSystem(particle_type=old_type,burst=2,particle_settings={'lifetime':1})
        with patch('engine.particles.Particle',reloaded):
            system.update(None,.1)
            self.assertEqual(len(system.particles),2)
            system.add(old_type(0,0))
            self.assertEqual(len(system.particles),3)
            with self.assertRaises(TypeError):system.add(object())
