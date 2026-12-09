"""Betrayal presentation, playable puzzle handoff and authored graph integrity."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from engine.game import Game
from engine.render import Canvas
from engine.content.graph import validate
from engine.soundtrack import Soundtrack
from tools.tests.test_story import Keyboard


class BetrayalCompletionTests(unittest.TestCase):
    def setUp(self):
        self.game=Game(Keyboard(),100,44)
        self.game.start_scene('final_boss')
        self.sequence=self.game.dungeon.betrayal

    def test_victory_signal_starts_once_without_interacting_with_remains(self):
        scene=self.game.dungeon
        scene.puzzles.external_signals['final_spider_defeated']=True
        self.game.update(.05)
        self.assertEqual(self.sequence.state,'enter')
        self.assertTrue(self.game.controls_locked)
        for _ in range(10):self.game.update(.05)
        self.assertGreater(self.sequence.state_time,0)
        self.assertEqual(self.sequence.state,'enter')

    def test_handling_and_fragment_graphs_render_every_phase(self):
        sequence=self.sequence
        sequence.rat.x=sequence.anchors['timebox'].x-5
        sequence.rat.y=sequence.floor
        for state in ('investigate','laughter','grab_box','lift_box','smash','retrieve','adjust','swallow','silence','lunge'):
            for time in (.05,.2,.6,1.5):
                sequence.state=state;sequence.state_time=time
                sequence.box_broken=state in ('retrieve','adjust','swallow','silence','lunge')
                sequence.component_swallowed=state=='swallow' and time>=1.2
                canvas=Canvas(70,40,sequence.rat.x-25,sequence.floor-5,(0,0,0))
                sequence.draw_stage(canvas)
                self.assertTrue(any(any(pixel) for row in canvas.pixels for pixel in row),state)

    def test_hand_reaches_box_as_it_lifts(self):
        sequence=self.sequence
        sequence.state='lift_box';sequence.state_time=.6
        sequence.rat.x=sequence.anchors['timebox'].x-5;sequence.rat.y=sequence.floor
        canvas=Canvas(40,40,sequence.rat.x-5,sequence.floor-5,(0,0,0))
        sequence._graph_draw_hands(self.game.dungeon,self.game,0,owner=sequence,canvas=canvas,payload={'x':sequence.rat.x,'y':sequence.rat.y})
        # At 75% lift the fingers must be above the rat's shoulders.
        rows=[i for i,row in enumerate(canvas.pixels) if any(any(pixel) for pixel in row)]
        self.assertGreater(max(rows),round(sequence.rat.y+11-canvas.y))

    def test_music_waits_for_landing_and_leaves_a_true_silent_beat(self):
        sequence=self.sequence;scene=self.game.dungeon
        with patch('engine.soundtrack.SceneAudio') as audio:
            soundtrack=Soundtrack(self.game)
            sequence.state='enter';soundtrack.update()
            audio.return_value.music.assert_called_with('LabBossOutro.wav',.45,loops=0)
            sequence.state='chuckle';soundtrack.update()
            audio.return_value.stop_music.assert_called_once()
            count=audio.return_value.music.call_count
            for state in ('laughter','descend','grab_box','smash','adjust','swallow','silence','lunge'):
                sequence.state=state;soundtrack.update()
            self.assertEqual(audio.return_value.music.call_count,count)
            sequence.state='finished';soundtrack.update()
            audio.return_value.music.assert_called_with('rats.wav',.65)

    def test_all_cutscene_graphs_validate_and_live_in_the_level(self):
        document=json.loads(Path('content/levels/level14.timecat').read_text())
        definition=next(n for n in document['graph']['nodes'] if n['op']=='cutscene.definition')
        for graph in definition['implementation']['graphs'].values():validate(graph)
        self.assertEqual(definition['implementation']['blueprint']['authoring'],'manual')


if __name__=='__main__':unittest.main()
