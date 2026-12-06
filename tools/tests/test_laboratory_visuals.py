"""Timeline aging, editable artwork resources and pixel-rendering regressions."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from engine.content.files import ROOT,read,write
from engine.render import Canvas
from engine.render.laboratory import draw_decay,weathering


class LaboratoryVisualTests(unittest.TestCase):
    def room(self):
        return {'left':0,'right':100,'floor':0,
                'visuals':{'decay':1,'vegetation':1,'seed':123},
                'objects':[{'id':'floor','type':'block','x':0,'y':-4,'width':100,'height':4},
                           {'id':'roof','type':'block','x':0,'y':30,'width':100,'height':4}]}

    def test_aging_is_deterministic_and_keeps_collision_records_unchanged(self):
        room=self.room();original=copy.deepcopy(room)
        scene=SimpleNamespace(timeline='moss',restored=False,layout=[room])
        canvases=[Canvas(100,40,0,-4,(0,0,0)) for _ in range(2)]
        for canvas in canvases:
            draw_decay(scene,None,canvas,layer='vegetation');draw_decay(scene,None,canvas)
        self.assertEqual(canvases[0].pixels,canvases[1].pixels)
        self.assertTrue(any(p!=(0,0,0) for row in canvases[0].pixels for p in row))
        self.assertEqual(room,original)

    def test_past_restored_and_removed_surfaces_have_no_aging(self):
        room=self.room()
        for timeline,restored in [('lab',False),('moss',True)]:
            scene=SimpleNamespace(timeline=timeline,restored=restored,layout=[room])
            canvas=Canvas(100,40,0,-4,(0,0,0));original=copy.deepcopy(canvas.pixels)
            draw_decay(scene,None,canvas);draw_decay(scene,None,canvas,layer='vegetation')
            self.assertEqual(canvas.pixels,original)
        objects={record['id']:SimpleNamespace(dead=False,enabled=False) for record in room['objects']}
        scene=SimpleNamespace(timeline='moss',restored=False,layout=[room],puzzles=SimpleNamespace(level_objects=objects))
        canvas=Canvas(100,40,0,-4,(0,0,0));draw_decay(scene,None,canvas)
        self.assertTrue(all(p==(0,0,0) for row in canvas.pixels for p in row))

    def test_campaign_aging_increases_and_replayed_rooms_match(self):
        levels=[read(path)['level'] for path in sorted((ROOT/'content/levels').glob('level*.timecat'),key=lambda p:int(p.stem[5:]))]
        previous=0;by_id={room['id']:room for room in levels}
        for room in levels:
            if room['id'].startswith('loop_'):
                self.assertEqual(room['visuals'],by_id[room['id'][5:]]['visuals']);continue
            if 'visuals' not in room:continue
            self.assertGreaterEqual(room['visuals']['decay'],previous)
            previous=room['visuals']['decay']
        self.assertEqual(previous,1)

    def test_deeper_aging_has_more_visible_detail(self):
        surfaces=((0,0,300,False),(0,30,300,True))
        early=weathering(surfaces,.16,.1,123)
        late=weathering(surfaces,1,1,123)
        self.assertGreater(len(late),len(early)*3)
        self.assertEqual({layer for layer,_,_ in late},{'vegetation','damage'})

    def test_artwork_clock_updates_once_per_tick(self):
        from engine.entities import ArtworkEntity
        from engine.content.graph import emit_event
        scene=SimpleNamespace(active_data={'id':'test'},handlers={})
        actor=ArtworkEntity(0,0);game=SimpleNamespace(dungeon=scene,entities=[actor])
        actor.update(game,.125);emit_event(scene,game,'update',.125)
        self.assertEqual(actor.animation_time,.125)

    def test_cache_write_failure_does_not_prevent_execution(self):
        from engine.content.cache import compiled
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache') as directory:
            source=Path(directory)/'input';source.write_text('source')
            with patch('engine.content.cache.cache_directory',return_value=Path(directory)/'cache'),patch('engine.content.cache.tempfile.mkstemp',side_effect=OSError('disk full')):
                code=compiled([source],lambda:ast.parse('answer=42'),source)
            namespace={};exec(code,namespace);self.assertEqual(namespace['answer'],42)

    def test_new_artwork_saves_as_resources_and_graphs(self):
        from editor.vector_resources import save,replace_imported
        from compiler.blueprints import entity_tree
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache') as directory:
            root=Path(directory);(root/'content/entities').mkdir(parents=True)
            write(root/'content/entities/_index.timecat',{'format':'timecat','version':1,'kind':'entity_index','definitions':[]})
            call={'operation':'rectangle','arguments':[0,0,1,1,[40,80,120]],'options':{}}
            save({'ExampleArt':{'vector_calls':[call],'aspect':2}},root)
            definition=read(root/'content/entities/artwork/exampleart.timecat')
            self.assertNotIn('logic',definition)
            compile(ast.fix_missing_locations(ast.Module(body=entity_tree(definition,root),type_ignores=[])),'<art>','exec')
            self.assertTrue(replace_imported({'x':{'replace_class':'ExampleArt','timeline':'moss','vector_calls':[call]}},root))
            resource=read(root/'content/entities/artwork/exampleart.timecat')['artwork']['resources']['drawing']
            self.assertEqual(resource['variants']['moss']['frames'],[[call]])


if __name__=='__main__':unittest.main()
