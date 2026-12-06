"""Migration, executable graphs, editor transactions and release integrity."""
import ast
import copy
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engine.content.files import ROOT, read, write
from engine.content.examples import examples, graph, node, link
from engine.content.graph import compile_entity, compile_function, validate
from engine.content.ir import encode, decode


def callback(data,event="update"):
    namespace={}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[compile_function(data,"run",event)],type_ignores=[])),"<nodes>","exec"),namespace)
    return namespace["run"]


def world():
    from engine.entities import Entity
    player=Entity(10,0,5,8)
    game=SimpleNamespace(player=player,entities=[player],solids=[],terrain=[],on_sound=lambda name:None)
    scene=SimpleNamespace(active_data={"id":"test"},handlers={},game=game)
    puzzle=SimpleNamespace(scene=scene,game=game,level_objects={})
    scene.puzzles=puzzle;game.dungeon=scene
    def add(item):
        game.entities.append(item)
        if getattr(item,"solid",False):game.solids.append(item)
        return item
    game.add=add
    return game,scene,puzzle


class ContentTests(unittest.TestCase):
    def test_all_official_content_is_json_authoritative(self):
        self.assertNotIn('class ',(ROOT/'engine/entities.py').read_text())
        self.assertGreaterEqual(len(list((ROOT/'content/levels').glob("level*.timecat"))),38)
        definitions=read(ROOT/'content/entities/_index.timecat')["definitions"]
        self.assertTrue(definitions)
        self.assertTrue(all((ROOT/'content/entities'/relative).is_file() for relative in definitions))
        import engine.entities as entities,levels.level2,story_finale
        self.assertTrue(entities.Player.__module__=="engine.entities")
        self.assertTrue(levels.level2.__file__.endswith(".timecat"))
        self.assertTrue(story_finale.__file__.endswith(".timecat"))

    def test_lossless_control_flow_closures_and_artwork(self):
        source="""class Actor:
    def draw(self,canvas,color=(1,2,3)):
        points=[(x,x*x) for x in range(8)]
        def paint():canvas.polygon(points,color)
        if points:paint()
"""
        tree=ast.parse(source);self.assertEqual(ast.dump(tree),ast.dump(decode(encode(tree))))

    def test_typed_sockets_reject_wrong_connections(self):
        bad=graph([node("a","value.string",{"value":"hello"}),node("b","math.sin")],[link("a","value","b","value")])
        with self.assertRaisesRegex(ValueError,"Incompatible"):validate(bad)

    def test_single_wire_controls_existing_door(self):
        from engine.entities import Door
        game,scene,puzzle=world();puzzle.timeline="moss";puzzle.signal=lambda name:False
        door=Door(puzzle,30,0);plate=SimpleNamespace(pressed=True)
        puzzle.level_objects.update(plate=plate,door=door)
        operation=callback(graph([node("plate","entity.instance",entity="plate"),node("door","entity.instance",entity="door")],[link("plate","pressed","door","open")]))
        operation(scene,game,.1);door.evaluate(game);self.assertTrue(door.powered)
        plate.pressed=False;operation(scene,game,.1);door.evaluate(game);self.assertFalse(door.powered)

    def test_plate_wire_drives_piston_motion_in_configured_dates(self):
        from engine.entities import Piston
        game,scene,puzzle=world();puzzle.timeline="lab";puzzle.signal=lambda name:False
        game.player.grounded=False
        piston=Piston(puzzle,30,0,"unused",axis="horizontal")
        plate=SimpleNamespace(pressed=True)
        puzzle.level_objects.update(plate=plate,piston=piston)
        update=callback(graph([node("plate","entity.instance",entity="plate"),node("piston","entity.instance",entity="piston")],
                              [link("plate","pressed","piston","signal")]))
        update(scene,game,.25);piston.evaluate(game,.25)
        self.assertTrue(piston.powered);self.assertGreater(piston.x,30)
        plate.pressed=False;update(scene,game,.25);piston.evaluate(game,.25)
        self.assertFalse(piston.powered);self.assertAlmostEqual(piston.x,30)
        plate.pressed=True;puzzle.timeline="moss";update(scene,game,.25);piston.evaluate(game,.25)
        self.assertFalse(piston.powered);self.assertAlmostEqual(piston.x,30)

    def test_custom_entity_shared_definition_independent_state_and_drawing(self):
        game,scene,puzzle=world();namespace={}
        definition=examples()[0]
        definition["properties"]["inventory"]={"default":[],"type":"array"}
        exec(compile_entity(definition),namespace);cls=namespace["ExampleButton"]
        first,second=cls(puzzle,9,0),cls(puzzle,50,0)
        first.state["inventory"].append(1)
        self.assertEqual(second.state["inventory"],[])
        first.update(game,.1);second.update(game,.1)
        self.assertTrue(first.pressed);self.assertFalse(second.pressed)
        calls=[];canvas=SimpleNamespace(rectangle=lambda *args:calls.append(args))
        first.draw(game,canvas);self.assertEqual(calls[0][:4],(9,0,9,2))

    def test_health_drives_artwork_color_without_float_pixel_errors(self):
        from engine.render import Canvas
        game,scene,puzzle=world()
        data=graph([node("draw","event.draw"),node("health","variable.get",{"name":"health"}),
                    node("color","math.lerp",{"a":[0,0,0],"b":[255,0,0]}),node("circle","draw.circle",{"position":[3,3],"radius":2})],
                   [link("draw","exec","circle","exec"),link("health","value","color","factor"),link("color","value","circle","color")])
        data["variables"]={"health":1}
        draw=callback(data,"draw");canvas=Canvas(8,8,0,0,(0,0,0));draw(scene,game,0,canvas=canvas)
        self.assertIn((255,0,0),[pixel for row in canvas.pixels for pixel in row])
        scene._timecat_contexts["test"].variables["health"]=.5
        canvas=Canvas(8,8,0,0,(0,0,0));draw(scene,game,0,canvas=canvas)
        self.assertIn((128,0,0),[pixel for row in canvas.pixels for pixel in row])
        bytes(channel for row in canvas.pixels for pixel in row for channel in pixel)

    def test_delay_persists_between_initialize_and_update(self):
        game,scene,puzzle=world()
        data=graph([node("start","event.initialize"),node("tick","event.update"),node("delay","time.delay",{"seconds":.5}),node("set","variable.set",{"name":"ready","value":True})],
                   [link("start","exec","delay","exec"),link("delay","exec","set","exec")])
        # Both entries share the same context; a disconnected Update still advances timers.
        init,update=callback(data,"initialize"),callback(data)
        init(scene,game,0);update(scene,game,.4);update(scene,game,.11)
        self.assertTrue(scene._timecat_contexts["test"].variables["ready"])

    def test_previous_tick_breaks_feedback(self):
        game,scene,puzzle=world()
        data=graph([node("tick","event.update"),node("prev","time.previous",{"default":0}),node("sum","math.add",{"b":1}),node("save","variable.set",{"name":"value"})],
                   [link("prev","value","sum","a"),link("sum","value","prev","value"),link("tick","exec","save","exec"),link("sum","value","save","value")])
        update=callback(data)
        for _ in range(3):update(scene,game,.1)
        self.assertEqual(scene._timecat_contexts["test"].variables["value"],3)

    def test_loop_and_custom_function_parameters(self):
        game,scene,puzzle=world()
        function=graph([node("entry","event.function"),node("param","function.parameter",{"name":"value"}),node("twice","math.multiply",{"b":2}),node("return","function.return")],
                       [link("entry","exec","return","exec"),link("param","value","twice","a"),link("twice","value","return","value")])
        data=graph([node("tick","event.update"),node("loop","control.for",{"count":3}),node("call","function.call",{"name":"double","arguments":{"value":4}}),node("save","variable.set",{"name":"value"})],
                   [link("tick","exec","loop","exec"),link("loop","body","call","exec"),link("call","exec","save","exec"),link("call","value","save","value")])
        data["functions"]={"double":function};callback(data)(scene,game,.1)
        self.assertEqual(scene._timecat_contexts["test"].variables["value"],8)

    def test_unbounded_loop_is_stopped(self):
        game,scene,puzzle=world()
        data=graph([node("tick","event.update"),node("loop","control.while",{"condition":True})],[link("tick","exec","loop","exec")])
        with self.assertRaisesRegex(RuntimeError,"budget"):callback(data)(scene,game,.1)

    def test_editor_revision_guard_prevents_overwrite(self):
        from editor.project import Project
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"button.timecat";write(path,examples()[0]);project=Project(path)
            data=read(path);data["editor"]["external_change"]=True;write(path,data)
            project.save()
            self.assertTrue(read(path)['editor']['external_change'])
            project.data['editor']['external_change']='local'
            data=read(path);data['editor']['external_change']='external';write(path,data)
            with self.assertRaises(FileExistsError):project.save()

    def test_unique_box_keeps_engine_physics_registration_and_instance_properties(self):
        import engine.entities as entities
        from editor.project import clone_definition
        from editor.entity_catalog import create_actor
        from engine.mechanics import PuzzleWorld
        data=clone_definition(read(ROOT/'content/entities/puzzles/box.timecat'),"TestBoxCopy")
        namespace=dict(vars(entities))
        from compiler.blueprints import entity_tree
        exec(compile(ast.fix_missing_locations(ast.Module(body=entity_tree(data),type_ignores=[])),"<unique-box>","exec"),namespace)
        game,scene,_=world();scene.timeline="moss";puzzle=PuzzleWorld(scene,game);scene.puzzles=puzzle
        with patch.object(entities,"TestBoxCopy",namespace["TestBoxCopy"],create=True):
            first=create_actor(puzzle,{"id":"copy_1","type":"box","definition":"TestBoxCopy","entity_class":"TestBoxCopy","x":20,"y":0,"timebox":True,"timeline":"moss"})
            second=create_actor(puzzle,{"id":"copy_2","type":"box","definition":"TestBoxCopy","entity_class":"TestBoxCopy","x":30,"y":0,"timebox":False,"timeline":"moss"})
        self.assertIsInstance(first,entities.Box)
        self.assertIn(first,puzzle.boxes);self.assertIn(first,game.solids)
        self.assertTrue(first.timebox);self.assertFalse(second.timebox)
        first.positions["lab"]=(99,99)
        self.assertEqual(second.positions["lab"],(30,0))

    def test_editor_spatial_gizmo_updates_compiled_condition(self):
        from editor.project import Project
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"button.timecat";write(path,examples()[0]);project=Project(path)
            compare=project.add_node("logic.greater",(0,0),"update")
            project.set_spatial_threshold(compare,"x",22.25)
            self.assertEqual(compare["inputs"]["b"],22.25)
            project.undo();self.assertNotIn("b",project.graph("update")["nodes"][-1]["inputs"])

    def test_audio_authenticated_roundtrip_and_tamper(self):
        import wave
        from compiler.audio import pack,Archive
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with wave.open(str(root/"tone.wav"),"wb") as stream:
                stream.setnchannels(1);stream.setsampwidth(2);stream.setframerate(22050);stream.writeframes(b'\0\0'*2205)
            key=os.urandom(32);path=root/"audio.tcat";pack(root,path,key)
            archive=Archive(path,key);self.assertEqual(archive.read("tone.wav")[:4],b'OggS')
            raw=bytearray(path.read_bytes());raw[-1]^=1;path.write_bytes(raw)
            from cryptography.exceptions import InvalidTag
            with self.assertRaises(InvalidTag):archive.read("tone.wav")

    def test_obfuscation_keeps_behavior_and_public_parameters(self):
        from compiler.release import obfuscate
        namespace={};source=obfuscate('def compute(public_value):\n    temporary=public_value*2\n    return temporary+1\n')
        self.assertNotIn("temporary",source);exec(source,namespace)
        self.assertEqual(namespace["compute"](public_value=3),7)

    def test_default_grid_renderer_and_terminal_prompt_order(self):
        import main
        with patch("engine.render.render_pygame.run_preview") as run,patch("main.KeyboardInput") as keyboard:
            main.main([]);run.assert_called_once_with("forest",100,42,8,show_title=True);keyboard.assert_not_called()
        order=[]
        keyboard=SimpleNamespace(close=lambda:None)
        with patch("main.KeyboardInput",return_value=keyboard),patch("main.choose_viewport_size",side_effect=lambda key:order.append("size") or (80,36)),patch("engine.ui.title_screen.terminal_title",side_effect=lambda key:order.append("title")),patch("main.sys.stdout"):
            main.main(["--terminal"])
        self.assertEqual(order,["size","title"])


if __name__=="__main__":unittest.main()
