"""The house-to-forest route and the storm collapse into the dungeon."""

import unittest

from engine.entities import HouseFurniture, HouseProp, WarmHouse, FallingEarth
from engine.game import Game
from levels.level1 import GroundCollapse
from tools.tests.test_story import Keyboard


class HouseIntroTests(unittest.TestCase):
    def setUp(self):
        self.keyboard = Keyboard()
        self.game = Game(self.keyboard)

    def advance(self, duration):
        for _ in range(round(duration * 120)):
            self.game.update(1 / 120)

    def test_wood_floor_large_trees_and_long_swinging_pendants(self):
        from engine.entities import WoodFloor, Tree, HangingLamp
        self.assertEqual(sum(isinstance(item, WoodFloor) for item in self.game.entities), 1)
        trees = [item for item in self.game.entities if isinstance(item, Tree)]
        self.assertTrue(all(17 <= tree.width <= 29 for tree in trees))
        lamps = [item for item in self.game.entities if isinstance(item, HangingLamp)]
        self.assertEqual(len(lamps), 2)
        self.assertGreaterEqual(lamps[0].length, 31)
        before = lamps[0].position(self.game)
        self.advance(1)
        after = lamps[0].position(self.game)
        self.assertAlmostEqual(after[1], 48)
        self.assertNotEqual(before[2], after[2])

    def test_starts_asleep_at_window_and_then_allows_exploration(self):
        self.assertEqual(self.game.stage, "waking")
        self.assertTrue(-117 < self.game.player.x < -95)
        self.assertTrue(self.game.controls_locked)
        self.assertTrue(any(isinstance(item, WarmHouse) for item in self.game.entities))
        self.assertEqual(sum(isinstance(item, HouseFurniture) for item in self.game.entities), 6)
        self.assertGreaterEqual(len(self.game.house_props), 20)
        self.advance(2.3)
        self.assertFalse(self.game.controls_locked)
        self.assertEqual(self.game.player.sleep_amount, 0)
        self.assertEqual(self.game.stage, "hike")

    def test_black_coat_washes_off_quickly_when_the_rain_starts(self):
        self.assertEqual(self.game.player.black_coating, 1)
        self.assertLess(max(self.game.player.color), 25)
        self.advance(2.3)
        self.assertEqual(self.game.player.black_coating, 1)
        self.game.player.x, self.game.player.y = 260, self.game.surface(260)
        self.game.update(1 / 120)
        self.advance(2)
        self.assertEqual(self.game.player.black_coating, 1)
        self.assertFalse(any(system.name == "rain_washed_sludge" for system in self.game.particle_systems))
        self.advance(.3)
        washes = [system for system in self.game.particle_systems if system.name == "rain_washed_sludge"]
        self.assertEqual(len(washes), 1)
        self.assertTrue(washes[0].particles)
        self.advance(.7)
        self.assertTrue(0 < self.game.player.black_coating < 1)
        self.advance(1.1)
        self.assertEqual(self.game.player.black_coating, 0)
        self.assertEqual(self.game.player.color, self.game.player.base_color)
        self.assertEqual(sum(system.name == "rain_washed_sludge" for system in self.game.particle_systems), 1)

    def test_nearby_food_is_eaten_and_pottery_breaks_after_a_fall(self):
        self.advance(2.3)
        self.game.player.x = -104
        food = next(prop for prop in self.game.house_props if prop.kind == "apple" and prop.x == -103)
        self.game.update(1 / 120, {"e"})
        self.assertTrue(food.dead)
        self.assertGreater(self.game.player.eating_time, 0)
        self.assertTrue(any(system.name == "crumbs" for system in self.game.particle_systems))
        pot = self.game.add(HouseProp(-125, 8, "pot"))
        pot.touched = True
        self.advance(1)
        self.assertTrue(pot.dead)
        self.assertTrue(any(system.name == "pottery_shards" for system in self.game.particle_systems))

    def test_loose_books_can_be_pushed_without_becoming_static(self):
        self.advance(2.3)
        self.game.player.x = -123
        book = self.game.add(HouseProp(-120, 0, "book"))
        self.keyboard.held = {"d"}
        self.advance(.5)
        self.assertGreater(book.x, -120)
        self.assertFalse(book.dead)
        self.assertTrue(book.touched)

    def test_storm_triggers_physical_collapse_without_flooding(self):
        self.advance(2.3)
        self.game.player.x, self.game.player.y = 260, self.game.surface(260)
        self.game.update(.01)
        self.assertEqual(self.game.stage, "storm")
        self.assertEqual(self.game.water_level, -100)
        self.game.player.x, self.game.player.y = 434, self.game.surface(434)
        self.game.update(.01)
        sequence = self.game.cutscene
        self.assertIsInstance(sequence, GroundCollapse)
        self.assertIsNone(self.game.surface(434))
        self.assertEqual(len(sequence.slabs), 7)
        zoom, y = self.game.camera.zoom, self.game.player.y
        self.advance(1)
        self.assertLess(self.game.camera.zoom, zoom)
        self.assertLess(self.game.player.y, y)
        self.assertTrue(self.game.controls_locked)
        self.assertEqual(self.game.water_level, -100)


    def test_collapse_tumbles_cat_and_draws_debris_once_before_lighting(self):
        from unittest.mock import patch
        self.game.start_scene("collapse")
        sequence = self.game.cutscene
        before = self.game.player.tilt
        self.advance(1)
        self.assertGreater(abs(self.game.player.tilt-before), 1)
        slab = sequence.slabs[3]
        self.assertIn(slab, self.game.entities)
        self.assertLess(slab.layer, self.game.player.layer)
        with patch.object(slab, "draw", wraps=slab.draw) as draw:
            self.game.render_frame()
            draw.assert_called_once()

    def test_sludge_beads_cover_body_and_have_negligible_sideways_velocity(self):
        from engine.effects import sludge_wash_system
        system = sludge_wash_system(self.game.player)
        points = [system.position(self.game) for _ in range(16)]
        self.assertGreater(max(x for x,y in points)-min(x for x,y in points), 3)
        self.assertGreater(max(y for x,y in points)-min(y for x,y in points), 3)
        system.update(self.game, .05)
        self.assertTrue(system.particles)
        self.assertTrue(all(abs(particle.velocity_x) <= .25 for particle in system.particles))

    def test_collapse_takes_grass_with_soil_and_leaves_outside_grass(self):
        from engine.entities import Grass
        self.game.start_scene("collapse")
        sequence = self.game.cutscene
        self.assertTrue(sequence.turf)
        roots = {grass: grass.y for grass in sequence.turf}
        outside = next(item for item in self.game.entities if isinstance(item, Grass) and item.x < sequence.left-8)
        outside_y = outside.y
        self.advance(1)
        for grass, y in roots.items():
            self.assertLess(grass.y, y)
            self.assertIsNotNone(grass.soil_slab)
            self.assertAlmostEqual(grass.y-grass.soil_slab.y, grass.soil_offset[1])
        self.assertEqual(outside.y, outside_y)

    def test_collapse_takes_trees_and_rocks_with_ground(self):
        from engine.entities import Tree, Rock
        self.game.player.x=434
        floor=self.game.surface(436)
        tree=self.game.add(Tree(436,floor,22))
        rock=self.game.add(Rock(440,floor,5))
        outside=self.game.add(Tree(390,self.game.surface(390),22))
        original={item:item.y for item in (tree,rock,outside)}
        self.game.start_scene("collapse")
        sequence=self.game.cutscene
        self.advance(1)
        for item in (tree,rock):
            self.assertIn(item,sequence.scenery)
            self.assertLess(item.y,original[item])
            self.assertNotEqual(item.art_rotation,0)
        self.assertEqual(outside.y,original[outside])

    def test_collapse_retains_soil_as_grains_and_has_stable_jagged_walls(self):
        from engine.entities import FallingSoil
        self.game.player.x=434
        self.game.start_scene("collapse")
        sequence=self.game.cutscene
        self.assertIsInstance(sequence.soil,FallingSoil)
        self.assertGreater(len(sequence.soil.grains),1000)
        self.assertLess(len(sequence.soil.grains),3000)
        grain=min(sequence.soil.grains,key=lambda grain:grain[4])
        self.assertEqual(sequence.soil.grain_position(grain),(grain[0],grain[1]))
        self.advance(1)
        self.assertLess(sequence.soil.grain_position(grain)[1],grain[1])
        self.assertTrue(all(slab.crumbled for slab in sequence.slabs))
        for side in (sequence.left,sequence.right):
            edges=[sequence.wall_edge(side,sequence.floor-depth) for depth in range(5,65,2)]
            self.assertGreater(len(set(edges)),3)
            self.assertEqual(edges,[sequence.wall_edge(side,sequence.floor-depth) for depth in range(5,65,2)])

    def test_sludge_impact_leaves_persistent_merged_black_ground_stains(self):
        from engine.entities import SludgeDrop, SludgeStain
        x=270
        floor=self.game.surface(x)
        drop=SludgeDrop(x,floor+1,gravity=22,lifetime=2,collides=True)
        drop.update(self.game,.4)
        stains=[entity for entity in self.game.entities if isinstance(entity,SludgeStain)]
        self.assertTrue(drop.dead)
        self.assertEqual(len(stains),1)
        second=SludgeDrop(x+.3,floor,lifetime=2,collides=True)
        second.impact(self.game,floor)
        self.assertGreater(stains[0].width,2.6)
        self.assertEqual(sum(isinstance(entity,SludgeStain) for entity in self.game.entities),1)
        stains[0].update(self.game,100)
        self.assertFalse(stains[0].dead)
        from engine.render import Canvas
        brown = (99, 74, 47)
        canvas = Canvas(40, 40, x-5, floor-7, brown, .25)
        stains[0].draw(self.game, canvas)
        pixel_x, pixel_y = canvas.screen_position(stains[0].x, floor-2)
        self.assertEqual(canvas.pixels[int(pixel_y)][int(pixel_x)], (5, 8, 10))
        self.assertEqual(canvas.pixels[0][0], brown)

    def test_dungeon_waits_empty_before_cat_and_debris_crash_in(self):
        self.game.start_scene("collapse")
        self.advance(GroundCollapse.DURATION + .05)
        scene = self.game.dungeon
        self.assertIsNotNone(scene)
        self.assertEqual(self.game.stage, "awakening")
        self.assertEqual(scene.arrival.delay, 2.2)
        start = self.game.player.y
        self.advance(1.8)
        self.assertEqual(self.game.player.y, start)
        self.assertFalse(scene.arrival.debris_spawned)
        self.advance(.6)
        self.assertLess(self.game.player.y, start)
        self.assertTrue(scene.arrival.debris_spawned)
        self.assertTrue(any(isinstance(item, FallingEarth) for item in self.game.entities))
        self.advance(1.7)
        self.assertEqual(self.game.stage, "dungeon")
        self.assertAlmostEqual(self.game.player.y, scene.layout[0]["floor"])
        self.assertFalse(self.game.controls_locked)


if __name__ == "__main__":
    unittest.main()
