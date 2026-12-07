"""Accelerated visual effects remain one bounded update per displayed frame."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from engine.effects import advance_visuals

class TimelapseEffectsTests(unittest.TestCase):
    def test_particle_work_is_bounded_and_dead_systems_are_pruned(self):
        live=SimpleNamespace(dead=False,update=Mock())
        dead=SimpleNamespace(dead=True,update=Mock())
        game=SimpleNamespace(entities=[],particle_systems=[live,dead],loaded_sections=None)
        advance_visuals(game,5)
        live.update.assert_called_once_with(game,.1)
        self.assertEqual(game.particle_systems,[live])

    def test_dormant_effects_do_not_advance(self):
        system=SimpleNamespace(dead=False,update=Mock(),level_id='far')
        game=SimpleNamespace(entities=[],particle_systems=[system],loaded_sections={'here'})
        advance_visuals(game,5);system.update.assert_not_called()
