"""The recovery visibly ages its world while the cat tries to escape."""

import unittest

from engine.entities import Decoration
from engine.game import Game
from tools.tests.test_story import Keyboard


class TimelapseTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(Keyboard(), 100, 44)
        self.game.start_scene("restoration")
        self.scene = self.game.dungeon
        self.game.player.x, self.game.player.y = 745, 100
        self.scene.puzzles.block(738, 96, 32, 4)
        self.scene.puzzles.block(738, 124, 32, 4)
        self.scene.puzzles.block(738, 100, 4, 24)
        self.scene.puzzles.block(766, 100, 4, 24)
        self.plant = self.game.add(Decoration(self.scene.puzzles, 751, 100, "plant"))
        self.scene.respawn(self.game, "softlock")

    def test_search_scratching_sleep_aging_and_checkpoint_restore(self):
        sequence = self.game.recovery
        behaviors = set()
        positions = set()
        for _ in range(175):
            self.game.update(.05)
            behaviors.add(sequence.timelapse.behavior)
            positions.add(round(self.game.player.x, 1))
            self.game.render_frame()
        self.assertGreater(len(positions), 10)
        self.assertIn("search", behaviors)
        self.assertIn("scratch", behaviors)
        self.assertIn("sleep", behaviors)
        self.assertGreater(self.game.player.sleep_amount, .9)
        self.assertGreater(self.plant.timelapse_age, .9)
        self.assertGreater(self.game.elapsed_time, 200)
        self.assertTrue(sequence.timelapse.marks)
        self.assertFalse(sequence.restored)
        self.game.update(.3)
        self.assertTrue(sequence.restored)
        self.assertEqual(self.plant.timelapse_age, 0)
        self.assertEqual(self.game.player.sleep_amount, 0)
        self.game.update(1.2)
        self.assertIsNone(self.game.recovery)


if __name__ == "__main__":
    unittest.main()
