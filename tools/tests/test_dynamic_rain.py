"""Sparse fluid depth, drainage, expiry and timeline isolation."""
import unittest
from tools.tests.test_fan_editor_pause import fan_world
from engine.entities import DynamicRain, TimelineBlock
from engine.dynamic_rain import state, volume_for
from engine.render import Canvas,draw_entity

class DynamicRainTests(unittest.TestCase):
    def setup_fluid(self,**settings):
        game,scene,world=fan_world()
        world.add(TimelineBlock(world,0,-2,20,2))
        rain=world.add(DynamicRain(world,0,10,width=20,**settings))
        return game,scene,world,rain

    def test_rain_collects_spreads_and_obeys_cell_budget(self):
        game,scene,world,rain=self.setup_fluid(rain_rate=8,layers=2,max_cells=200)
        for i in range(200):rain.update(game,.05)
        cells=state(game,rain)['cells']
        self.assertLessEqual(len(cells),200)
        self.assertTrue(any(y==0 for x,y in cells))
        self.assertTrue(all(mass<=1.00001 for mass,age in cells.values()))
        canvas=Canvas(50,30,-10,-5,(0,0,0));draw_entity(game,rain,canvas)
        self.assertTrue(any(tuple(c)!=(0,0,0) for row in canvas.pixels for c in row))

    def test_trapped_water_expires(self):
        game,scene,world,rain=self.setup_fluid(lifetime=1)
        for i in range(40):rain.update(game,.05)
        rain.rain_rate=0
        for i in range(30):rain.update(game,.05)
        self.assertEqual(state(game,rain)['cells'],{})

    def test_open_floor_drains_without_waiting_for_expiry(self):
        game,scene,world,rain=self.setup_fluid(rain_rate=0,lifetime=100)
        cells=state(game,rain)['cells'];cells[(5,0)]=[1,0]
        floor=world.blocks[0];floor.enabled=False
        for i in range(10):rain.update(game,.05)
        self.assertNotIn((5,0),cells)
        self.assertTrue(any(y<0 for x,y in cells))

    def test_past_and_present_water_are_independent(self):
        game,scene,world,rain=self.setup_fluid(rain_rate=0)
        state(game,rain)['cells'][(5,0)]=[1,0]
        scene.timeline='moss'
        self.assertEqual(state(game,rain)['cells'],{})
        scene.timeline='lab';self.assertIn((5,0),state(game,rain)['cells'])

    def test_deep_pool_activates_swimming_but_single_drop_does_not(self):
        game,scene,world,rain=self.setup_fluid(rain_rate=0,layers=5)
        game.player.x=4;game.player.y=0
        x=int(game.player.x+game.player.width/2)
        cells=state(game,rain)['cells'];cells[(x,2)]=[.3,0]
        self.assertFalse(game.player.swimming)
        for y in range(5):cells[(x,y)]=[1,0]
        self.assertTrue(game.player.swimming)

    def test_void_removes_falling_water(self):
        game,scene,world,rain=self.setup_fluid(rain_rate=0,lifetime=100)
        state(game,rain)['cells'][(30,-69)]=[.3,0]
        for i in range(100):rain.update(game,.05)
        self.assertEqual(state(game,rain)['cells'],{})

    def test_uncontained_water_can_cross_authored_room_edge(self):
        from engine.dynamic_rain import room
        game,scene,world,rain=self.setup_fluid(rain_rate=0)
        scene.active_data={'id':'test','left':0,'right':20,'floor':0,'objects':[]}
        rain.level_id='test';scene.layout=[scene.active_data,{'id':'next','left':20,'right':50,'floor':0,'objects':[]}]
        self.assertEqual(room(game,rain)[2],20)
        rain.room_contained=False
        self.assertGreater(room(game,rain)[2],50)
        state(game,rain)['cells'][(25,8)]=[.3,0]
        rain.update(game,.05)
        self.assertTrue(state(game,rain)['cells'])

    def test_free_fall_accelerates(self):
        game,scene,world,rain=self.setup_fluid(rain_rate=0)
        state(game,rain)['cells'][(25,10)]=[.3,0]
        rain.update(game,.05)
        self.assertGreater(max(v for v,p in state(game,rain)['motion'].values()),0)
        for i in range(5):rain.update(game,.05)
        self.assertGreater(max(v for v,p in state(game,rain)['motion'].values()),5)
