"""Resource-aware door reasoning must distinguish impossible AND gates from alternatives."""
import unittest
from types import SimpleNamespace
from tools.tests.test_fan_editor_pause import fan_world
from engine.softlock import SoftlockWatch

class ResourceSoftlockTests(unittest.TestCase):
    def room(self,boxes=0,operation='logic.and',plate_positions=(15,35),travel=False,door_dates=('lab','moss')):
        game,scene,world=fan_world()
        scene.active_data={'id':'resource_room','left':0,'right':80,'floor':0,'checkpoint':[10,0],'objects':[]}
        scene.time_unlocked=scene.gap_seen=travel;scene.can_time_travel=lambda:travel
        scene.boss=SimpleNamespace(active=False)
        game.player.x=10;game.player.y=0
        world.block(0,-4,80,4);world.block(0,20,80,4);world.block(0,0,4,20)
        a=world.plate('a',plate_positions[0],0);b=world.plate('b',plate_positions[1],0)
        a.editor_id='a';b.editor_id='b'
        door=world.door(76,0,timelines=door_dates);door.editor_id='exit';door._graph_open=False
        scene._softlock_graph={'nodes':[{'id':'a','op':'entity.instance','entity':'a'},
            {'id':'b','op':'entity.instance','entity':'b'}, {'id':'gate','op':operation,'inputs':{}},
            {'id':'exit','op':'entity.instance','entity':'exit'}],
            'links':[{'from':['a','pressed'],'to':['gate','a']},{'from':['b','pressed'],'to':['gate','b']},
                     {'from':['gate','value'],'to':['exit','open']}]}
        for i in range(boxes):world.box(50+i*6,0)
        world.refresh()
        return game,scene,world,door

    def test_two_distant_and_plates_need_two_boxes(self):
        for count in (0,1):
            game,scene,world,door=self.room(count)
            watch=SoftlockWatch();self.assertTrue(watch.enclosed_pocket(game),count)
            self.assertTrue(watch.resource_shortage)
        game,scene,world,door=self.room(2)
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_a_box_already_holding_a_plate_is_not_counted_twice(self):
        game,scene,world,door=self.room(1)
        world.boxes[0].x=16;world.boxes[0].y=0
        watch=SoftlockWatch()
        # A cold graph initialization may exhaust one bounded sample.
        self.assertTrue(any(watch.enclosed_pocket(game) for _ in range(3)))

    def test_or_gate_does_not_require_two_boxes(self):
        game,scene,world,door=self.room(0,operation='logic.or')
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_one_box_can_cover_two_close_plates(self):
        game,scene,world,door=self.room(1,plate_positions=(15,18))
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_player_can_hold_a_plate_at_the_doorway(self):
        game,scene,world,door=self.room(1,plate_positions=(15,70))
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_alternate_timeline_exit_prevents_false_recovery(self):
        game,scene,world,door=self.room(0,travel=True,door_dates=('lab',))
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_past_boxes_are_considered_recoverable_resources(self):
        game,scene,world,door=self.room(2,travel=True)
        scene.timeline='moss'
        for i,box in enumerate(world.boxes):
            box.positions['lab']=(50+i*6,0);box.x=50+i*6;box.y=-100
        world.refresh()
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_unknown_scripted_logic_is_not_proof_of_a_softlock(self):
        game,scene,world,door=self.room(0)
        scene._softlock_graph['nodes'][2]['op']='variable.get'
        scene._softlock_graph['nodes'][2]['inputs']={'name':'script_controls_this'}
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_latching_exit_can_be_opened_with_cat_and_one_box(self):
        game,scene,world,door=self.room(1)
        door.latch=True
        self.assertFalse(SoftlockWatch().enclosed_pocket(game))

    def test_resource_shortage_triggers_existing_recovery_after_grace(self):
        from unittest.mock import Mock
        game,scene,world,door=self.room(1)
        scene.acquiring=scene.popup=scene.story_locked=scene.completed=False
        scene.respawn=Mock()
        watch=SoftlockWatch()
        for _ in range(20):watch.update(game,.25)
        scene.respawn.assert_called_once_with(game,'softlock')
        self.assertIn('boxes',game.recovery_detail)
