"""Protection gameplay, the silent truth, deliberate sacrifice and credits."""
import unittest
import importlib.util
import os
from unittest.mock import patch

from engine.collisions import support_height
from editor.level_data import read_document
from engine.game import Game
from engine.helpers import PRESENT
from tools.tests.test_story import Keyboard


class FinaleTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(Keyboard(), 100, 44)
        self.start("interference")
        self.events = []
        self.game.on_sound = self.events.append

    def start(self, name):
        self.game.start_scene(name)
        self.scene = self.game.dungeon
        self.story = self.scene.finale
        self.game.update(.05)

    def tick(self, seconds, render=False):
        for _ in range(round(seconds / .05)):
            self.game.update(.05)
            if render:
                self.game.render_frame()

    def finish_dialogue(self):
        while self.scene.dialogue is not None:
            self.game.update(.25, {"enter"})

    def disable_machine(self, index):
        marker = self.story.fight.machines[index]
        self.game.player.x, self.game.player.y = marker.x, marker.y
        self.game.update(.05, {"e"})
        self.finish_dialogue()

    def watch_recording(self):
        self.start("truth")
        self.game.player.x = self.story.anchor("terminal").x
        self.game.update(.05, {"e"})
        self.assertEqual(self.story.state, "recording")
        self.tick(24)
        self.assertEqual(self.story.state, "room_free")

    def send_button(self):
        self.watch_recording()
        self.game.update(.05, {"g"})
        self.tick(1.6)
        self.game.player.x = self.story.button_pos[0]
        self.game.update(.05, {"e"})
        self.game.player.x = self.story.anchor("timebox").x
        self.game.update(.05, {"e"})
        self.game.update(.05, {"e"})

    def test_interference_dialogue_and_spider_survive(self):
        self.assertIn(("Cat", "No! Stop! I'm trying to help you!"), self.scene.dialogue.lines)
        self.finish_dialogue()
        fight = self.story.fight
        health = fight.spider_health
        self.game.update(.05, {"j"})
        self.assertEqual(fight.spider_health, health)
        lines = []
        for index in range(3):
            marker = fight.machines[index]
            self.game.player.x, self.game.player.y = marker.x, marker.y
            self.game.update(.05, {"e"})
            if self.scene.dialogue:
                lines.extend(self.scene.dialogue.lines)
            self.finish_dialogue()
        self.assertEqual(self.story.state, "spider_escape")
        self.tick(2.6)
        self.assertEqual(self.story.state, "aftermath")
        self.assertGreater(fight.spider_health, 0)
        self.assertFalse(fight.spider.dead)
        self.assertFalse(self.scene.puzzles.level_objects["interference_exit_wall"].enabled)
        self.assertIn(("Rat", "It put that there. It's tricking you!"), lines)
        self.assertIn(("Rat", "Look at what it's doing to you!"), lines)
        self.assertIn(("Rat", "I'm trying to help you!"), lines)
        self.assertFalse(self.scene.rat_hostile)

    def test_spider_attacks_and_leaving_machines_powered_can_fail(self):
        self.finish_dialogue()
        fight = self.story.fight
        fight.target = self.game.player.x + 2
        fight.attack_clock = 1.49
        self.game.update(.1)
        self.assertEqual(fight.health, 4)
        fight.spider_health = 1
        fight.danger = 7.99
        self.game.update(.1)
        self.assertIsNotNone(self.game.recovery)
        self.game.update(2.5)
        self.game.update(.05)
        self.finish_dialogue()
        self.assertEqual(self.story.fight.spider_health, 6)
        self.assertEqual(self.story.fight.progress, 0)

    def test_editor_signal_can_disable_a_machine(self):
        self.finish_dialogue()
        self.scene.puzzles.external_signals["interference_stop_1"] = True
        self.game.update(.05)
        self.assertIn(1, self.story.fight.disabled)
        self.assertEqual(self.story.fight.progress, 1)

    def test_central_floor_rotates_carries_cat_and_retry_restores_floor(self):
        self.start("temporal_core")
        self.finish_dialogue()
        for index in range(3): self.disable_machine(index)
        fight = self.story.fight
        self.assertTrue(all(island.enabled for island in fight.islands))
        self.assertFalse(self.scene.puzzles.level_objects["temporal_core_floor"].enabled)
        island = fight.islands[0]
        self.game.player.x = island.cx - 2
        self.game.player.y = island.surface_height(island.cx)
        self.game.player.grounded = True
        self.tick(.2)
        self.assertNotEqual(island.angle, 0)
        height = support_height(self.game, island.cx - 2, 4, island.cy + 10)
        self.assertIsNotNone(height)
        self.assertGreater(self.game.player.y, island.y)
        fight.health = 0
        self.game.update(.05)
        self.game.update(2.5)
        self.game.update(.05)
        self.assertTrue(self.scene.puzzles.level_objects["temporal_core_floor"].enabled)
        self.assertFalse(any(i.enabled for i in self.story.fight.islands))

    def test_central_escape_lands_in_safe_room(self):
        self.start("temporal_core")
        self.finish_dialogue()
        for index in (0, 1, 2, 0, 1, 2): self.disable_machine(index)
        self.assertEqual(self.story.state, "core_escape")
        self.assertFalse(self.game.controls_locked)
        room = self.story.rooms["temporal_core"]
        self.game.player.x, self.game.player.y = room["right"] - 25, room["floor"]
        self.game.update(.05, {"space"})
        self.assertEqual(self.story.state, "core_jump")
        self.tick(3)
        self.assertEqual(self.scene.active_data["id"], "surveillance")
        self.assertEqual(self.story.state, "room_free")
        self.assertEqual(self.game.camera.shake_time, 0)
        self.assertEqual(self.scene.timeline, PRESENT)

    def test_recording_is_silent_dialogue_free_and_replayable(self):
        self.start("truth")
        self.game.player.x = self.story.anchor("terminal").x
        self.game.update(.05, {"e"})
        for _ in range(112):
            self.game.update(.2)
            self.game.render_frame()
            self.assertIsNone(self.scene.dialogue)
        self.tick(2)
        self.assertTrue(self.story.recording_seen)
        self.assertEqual(self.story.button_state, "inside")
        self.assertTrue(self.scene.time_unlocked)
        self.assertIn("alarm", self.events)
        self.assertIn("explosion", self.events)
        self.game.update(.05, {"e"})
        self.assertEqual(self.story.state, "recording")

    def test_final_puzzle_requires_each_deliberate_action_and_removes_power(self):
        self.watch_recording()
        self.tick(3)
        self.assertEqual(self.story.button_state, "inside")
        self.game.update(.05, {"g"})
        self.tick(1.6)
        self.assertEqual(self.story.button_state, "floor")
        self.assertFalse(self.scene.button_eaten)
        self.assertFalse(self.scene.time_unlocked)
        self.assertNotIn("[F]", self.game.render_frame()[1])
        date = self.scene.timeline
        self.game.update(.05, {"f"})
        self.assertEqual(self.scene.timeline, date)
        self.assertFalse(self.scene.can_time_travel())
        self.game.player.x = self.story.button_pos[0]
        self.game.update(.05, {"e"})
        self.assertEqual(self.story.button_state, "held")
        self.game.player.x = self.story.anchor("timebox").x
        self.game.update(.05, {"e"})
        self.assertEqual(self.story.button_state, "boxed")
        self.assertEqual(self.story.state, "room_free")
        self.game.update(.05, {"e"})
        self.assertEqual(self.story.button_state, "sent")
        self.assertEqual(self.story.state, "return_button")

    def test_repaired_room_stays_playable_without_softlock_recovery(self):
        self.send_button()
        self.tick(11)
        self.assertTrue(self.story.restored)
        self.assertTrue(self.scene.restored)
        self.assertEqual(self.story.state, "trapped")
        self.assertFalse(self.game.controls_locked)
        self.assertEqual(self.game.render_frame()[1], "")
        self.tick(6)
        self.assertIsNone(self.game.recovery)
        self.assertEqual(self.story.state, "trapped")
        self.assertFalse(self.scene.can_time_travel())
        self.assertEqual(self.story.button_state, "sent")
        self.assertTrue(all(not decoration.enabled for decoration in self.scene.decorations
                            if decoration.kind in ("plant", "roots", "web")))

    def test_monitors_curl_pullback_and_credits(self):
        self.start("ending")
        self.game.player.x = self.story.anchor("terminal").x
        self.tick(6)
        self.assertEqual(self.story.state, "ending")
        zoom = self.game.camera.zoom
        self.tick(9)
        self.assertGreater(self.game.player.curl_amount, .9)
        self.assertGreaterEqual(self.game.camera.zoom, zoom)
        self.game.render_frame()
        self.tick(10)
        self.assertEqual(self.story.state, "credits")
        self.game.render_frame()
        self.tick(19)
        self.assertEqual(self.story.state, "done")
        self.assertIn("music:BeachDance-full-sad.wav", self.events)

    def test_remaining_traversal_rooms_are_empty_editor_shells(self):
        document = read_document()
        previous = next(room for room in document["levels"] if room["id"] == "interference")
        for index in range(1, 6):
            room = next(room for room in document["levels"] if room["id"] == "experimental_lab_" + str(index))
            self.assertEqual(room["left"], previous["right"])
            self.assertTrue(all(obj["type"] == "block" for obj in room["objects"]))
            previous = room
        self.assertEqual(previous["right"], next(room for room in document["levels"] if room["id"] == "temporal_core")["left"])

    def test_camera_shows_returned_button_then_closing_breach(self):
        self.send_button()
        self.tick(3)
        monitor = self.story.anchor("monitor")
        self.assertLess(self.game.camera.x, monitor.x + 5)
        self.assertGreater(self.game.camera.x + self.game.camera.visible_width, monitor.x + 20)
        self.tick(6)
        self.assertEqual(self.story.state, "repair")
        room = self.story.rooms["surveillance"]
        self.assertLess(self.game.camera.x, room["left"] + 6)
        self.assertGreater(self.game.camera.x + self.game.camera.visible_width, self.game.player.x)

    def test_cold_save_resume_keeps_expulsed_button_and_date(self):
        from engine.ui.title_screen import configure_game
        game = Game(Keyboard(), 100, 44)
        configure_game(game, {"slot": "1", "settings": {}, "saved": {
            "section": "surveillance", "timeline": PRESENT, "iteration": 2,
            "warning_seen": True, "finale_progress": {
                "recording_seen": True, "button_state": "floor", "button_pos": [8530, -211.6],
            },
        }})
        del game.save_slot  # This is a read-only save-load check.
        game.update(.05)
        self.assertEqual(game.dungeon.timeline, PRESENT)
        self.assertFalse(game.dungeon.time_unlocked)
        self.assertEqual(game.dungeon.finale.button_state, "floor")
        self.assertTrue(game.dungeon.finale.recording_seen)


@unittest.skipUnless(importlib.util.find_spec("pygame"), "Optional Pygame renderer")
class NativeFinaleTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame
        from tools.maintenance.pygame_full import ArtworkCache
        self.pg = pygame
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((1, 1))
        self.artwork = ArtworkCache(pygame)

    def tearDown(self):
        self.pg.quit()

    def render(self, game):
        from tools.maintenance.pygame_full import NativeCanvas
        surface = self.pg.Surface((640, 360))
        game.render_frame(NativeCanvas(self.pg, surface, game.camera, self.artwork))
        self.assertNotEqual(surface.get_at((320, 180))[:3], (0, 0, 0))

    def test_recording_and_ending_use_native_vector_renderer(self):
        game = Game(Keyboard(), 100, 56.25)
        game.on_sound = lambda event: None
        game.start_scene("truth")
        game.update(.05)
        story = game.dungeon.finale
        for time in (0, 3.5, 8.8, 11.5, 17.5):
            story.state, story.state_time = "recording", time
            self.render(game)
        game.start_scene("ending")
        game.update(.05)
        self.render(game)

    def test_rotating_floor_renders_natively(self):
        game = Game(Keyboard(), 100, 56.25)
        game.on_sound = lambda event: None
        game.start_scene("temporal_core")
        game.update(.05)
        while game.dungeon.dialogue: game.update(.25, {"enter"})
        story = game.dungeon.finale
        for marker in story.fight.machines:
            game.player.x, game.player.y = marker.x, marker.y
            game.update(.05, {"e"})
            while game.dungeon.dialogue: game.update(.25, {"enter"})
        game.update(.2)
        self.render(game)

    def test_scene_music_and_freeze_use_dummy_audio_device(self):
        from engine.scene_audio import SceneAudio
        game = Game(Keyboard(), 100, 44)
        audio = SceneAudio(game)
        audio.play("vent_break")
        self.assertIn("vent_break", audio.cache)
        audio.music("LabBossLoop.wav")
        SceneAudio.freeze_world()
        SceneAudio.release_world()
        self.assertFalse(self.pg.mixer.music.get_busy())

    def test_standalone_music_fallback_stops_between_scenes(self):
        from engine.scene_audio import SceneAudio
        audio = SceneAudio(Game(Keyboard(), 100, 44))
        with patch("pathlib.Path.is_file", return_value=False):
            audio.music("BeachDanceIntro-full-mysterious.wav")
        channel = SceneAudio._music_channel
        self.assertIsNotNone(channel)
        self.assertTrue(channel.get_busy())
        SceneAudio.stop_music()
        self.assertFalse(channel.get_busy())
        self.assertIsNone(SceneAudio._music_channel)


if __name__ == "__main__":
    unittest.main()
