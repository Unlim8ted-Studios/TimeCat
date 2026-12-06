"""Converted SVG sheets render through Canvas and follow the story animation states."""

import unittest
from engine.game import Game
from tools.tests.test_story import Keyboard
from engine.render import Canvas
from engine.render import draw_world, draw_screen
from engine.entities import Rat, Player
from engine.helpers import tunnel_profile as profile


class ArtTests(unittest.TestCase):
    def test_supplied_animation_frames_are_present_without_speech_bubble(self):
        counts = {**Rat.frame_counts, **Player.frame_counts}
        self.assertEqual(
            {
                name: counts[name]
                for name in ("sleep", "wake", "lever", "avatar", "player_avatar")
            },
            {"sleep": 2, "wake": 7, "lever": 4, "avatar": 1, "player_avatar": 1},
        )
        self.assertTrue(callable(Rat.draw))
        self.assertTrue(callable(Player.draw))

    def test_world_and_portrait_sprites_use_transparency_and_clip_safely(self):
        canvas = Canvas(100, 60, 0, -5, (9, 15, 20), 0.5)
        draw_world(canvas, "wake", 1, 20, 0, 17)
        self.assertGreater(
            sum(pixel != (9, 15, 20) for row in canvas.pixels for pixel in row), 100
        )
        self.assertEqual(canvas.pixels[-1][-1], (9, 15, 20))
        draw_screen(canvas, "avatar", 0, -5, -5, 16, 16)
        draw_world(canvas, "lever", 3, -1000, 0, 17)

    def test_rat_uses_sleep_wake_and_lever_sheets(self):
        game = Game(Keyboard())
        game.enter_dungeon()
        rat = game.dungeon.rat
        self.assertEqual(rat.animation(0), ("sleep", 0))
        self.assertEqual(rat.animation(0.7), ("sleep", 1))
        rat.sleeping = False
        rat.update(game, 0.3)
        self.assertEqual(rat.animation(0), ("wake", 2))
        rat.lever_time = 0.9
        self.assertEqual(rat.animation(0), ("lever", 3))

    def test_rough_tunnel_has_walkable_profile_and_headroom(self):
        previous = None
        floors = []
        ceilings = []
        for distance in range(0, 295, 2):
            floor, ceiling = profile(distance, 295)
            self.assertGreaterEqual(ceiling - floor, 7)
            if previous is not None:
                self.assertLess(abs(floor - previous), 0.65)
            previous = floor
            floors.append(floor)
            ceilings.append(ceiling)
        self.assertGreater(max(floors) - min(floors), 1)
        self.assertGreater(max(ceilings) - min(ceilings), 1)
        self.assertEqual(profile(0, 295), (0, 8))
        self.assertEqual(profile(295, 295), (0, 8))


if __name__ == "__main__":
    unittest.main()
