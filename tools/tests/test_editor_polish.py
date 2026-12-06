"""Real SVG rendering, readable native docs, editor navigation and blueprints."""
import io
import os
import unittest
from unittest.mock import patch
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')


class EditorPolishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pygame
        from engine.content.files import ROOT
        from editor.native import Editor
        cls.pg=pygame;cls.app=Editor(pygame,ROOT/'content/levels/level2.timecat',size=(1920,1080))

    def test_default_is_schematic_and_static_artwork_is_cached(self):
        app=self.app
        self.assertFalse(app.game_view)
        from editor.scene_view import draw_scene
        app._scene_images={}
        with patch('editor.scene_view.draw_scene',wraps=draw_scene) as draw:
            app.draw();app.draw()
            self.assertEqual(draw.call_count,2)
            app.project.checkpoint();app.draw()
            self.assertEqual(draw.call_count,4)
        app.project.dirty=False

    def test_drag_reuses_room_background_and_redraws_only_selected_objects(self):
        import copy
        from editor.scene_view import draw_scene
        app=self.app;app.game_view=False;app.playing=False
        record=app.project.level['objects'][0];original=copy.deepcopy(record)
        app.spatial.drag=('objects',{record['id']:original},(record['x'],record['y']),True)
        app._drag_backgrounds={}
        try:
            with patch('editor.scene_view.draw_scene',wraps=draw_scene) as draw:
                record['x']+=1;app.draw()
                record['x']+=1;app.draw()
                backgrounds=[call for call in draw.call_args_list if 'exclude' in call.kwargs]
                foregrounds=[call for call in draw.call_args_list if 'only' in call.kwargs]
                self.assertEqual(len(backgrounds),2)
                self.assertEqual(len(foregrounds),4)
                self.assertTrue(all(call.kwargs['only']=={record['id']} for call in foregrounds))
        finally:
            record.clear();record.update(original);app.spatial.drag=None
            app._scene_images={};app._drag_backgrounds={}

    def test_main_menu_cancel_preserves_unsaved_work(self):
        app=self.app;app.running=True;app.project.dirty=True
        app.main_menu()
        self.assertTrue(app.running)
        self.assertTrue(app.exit_to_menu)
        app.ui.update(.016)
        self.assertEqual(app.ui.modal.close_window_button.text,'X')
        app.ui.cancel_exit()
        self.assertFalse(app.exit_to_menu)
        self.assertTrue(app.project.dirty)
        app.project.dirty=False
        app.main_menu();self.assertFalse(app.running);self.assertTrue(app.exit_to_menu)
        app.running=True;app.exit_to_menu=False

    def test_svg_viewbox_text_clipping_and_multiline_docs(self):
        from editor.svg_renderer import surface
        from editor.documentation import engine.render as render
        source='''<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="100 100 200 100">
<rect x="100" y="100" width="200" height="100" fill="black"/>
<clipPath id="clip"><rect x="200" y="120" width="40" height="40"/></clipPath>
<rect x="190" y="110" width="100" height="70" fill="red" clip-path="url(#clip)"/>
<text x="110" y="150" fill="white" font-size="25">Cat</text></svg>'''
        image=surface(self.pg,source,400)
        self.assertEqual(image.get_size(),(400,200))
        self.assertEqual(tuple(image.get_at((210,50)))[:3],(255,0,0))
        self.assertEqual(tuple(image.get_at((180,50)))[:3],(0,0,0))
        self.assertTrue(any(image.get_at((x,y))[0]>150 for x in range(20,95) for y in range(55,100)))
        markup=render('# Readable heading\n\n'+source,native=True)
        self.assertIn('pixel_size="24"',markup);self.assertIn('<img',markup)
        self.assertNotIn('&lt;rect',markup)

    def test_guide_is_scrollable_and_svg_fits_the_text_column(self):
        app=self.app;app.ui.open_docs();viewer=app.ui.docs
        viewer.open('01-getting-started.md')
        self.assertEqual(len(viewer.sections),1)
        self.assertIn('<svg',viewer.sections[0])
        self.assertLess(max(100,viewer.body.rect.w-120),viewer.body.rect.w)
        app.ui.update(.016);self.assertEqual(viewer.window.close_window_button.text,'X')
        viewer.close()

    def test_unique_manual_door_preserves_engine_type(self):
        import ast
        from compiler.blueprints import entity_tree
        from editor.project import clone_definition
        from engine.content.files import ROOT,read
        from engine.entities import Door
        data=clone_definition(read(ROOT/'content/entities/puzzles/door.timecat'),'UniqueManualDoor')
        namespace={};exec(compile(ast.fix_missing_locations(ast.Module(body=entity_tree(data),type_ignores=[])),'<unique-door>','exec'),namespace)
        door=namespace['UniqueManualDoor'](self.app.game.dungeon.puzzles,100,100)
        self.assertIsInstance(door,Door)
        door.evaluate(self.app.game)
        self.assertFalse(door.powered)

    def test_puzzle_blueprints_have_no_generated_implementation(self):
        from engine.content.files import ROOT,read
        from engine.entities import PressurePlate,Door
        for filename in ('door','pressure_plate'):
            data=read(ROOT/'content/entities/puzzles'/(filename+'.timecat'))
            self.assertNotIn('logic',data)
            self.assertEqual(data['blueprint']['authoring'],'manual')
        app=self.app;world=app.game.dungeon.puzzles
        plate=PressurePlate(world,'manual_test',100,100)
        app.game.player.x=102;app.game.player.y=100
        self.assertTrue(plate.weighs(app.game.player))
        plate.sample(app.game);self.assertTrue(plate.pressed)

    def test_timeline_fields_use_named_choices(self):
        app=self.app
        record=next(r for r in app.project.level['objects'] if 'timelines' in r)
        original=list(record['timelines'])
        try:
            app.spatial.select(record);app.ui.refresh_inspector()
            entry=next(widget for widget,action in app.ui.field_actions.items() if action[0]=='timelines')
            self.assertIn(entry,app.ui.timeline_fields)
            event=app.pg.event.Event(app.ui.gui.UI_DROP_DOWN_MENU_CHANGED,ui_element=entry,text='Both timelines')
            app.ui.process(event)
            self.assertEqual(record['timelines'],['lab','moss'])
            button=next(button for button,(panel,era) in app.ui.timeline_buttons.items() if era=='moss' and app.ui.field_actions[panel][0]=='timelines')
            app.ui.process(app.pg.event.Event(app.ui.gui.UI_BUTTON_PRESSED,ui_element=button))
            self.assertEqual(record['timelines'],['lab'])
        finally:
            record['timelines']=original;app.spatial.select(None);app.project.dirty=False;app.rebuild()

    def test_vent_is_searchable_placeable_and_has_two_cover_states(self):
        from editor.entity_catalog import catalog,create_actor
        from editor.object_factory import make_object
        from editor.search import matches
        from engine.render import Canvas
        entry=next(e for e in catalog() if e.get('entity_class')=='Vent')
        self.assertIn('Vent',entry['label'])
        record=make_object(entry,100,100,'lab',self.app.project.level)
        world=self.app.game.dungeon.puzzles
        vent=create_actor(world,record)
        frames=[]
        for opened in (False,True):
            vent.opened=opened;canvas=Canvas(12,12,97,97,(0,0,0));vent.draw(self.app.game,canvas);frames.append(canvas.pixels)
        self.assertNotEqual(*frames)
        vent.dead=True

    def test_click_selection_does_not_snapshot_or_rebuild(self):
        app=self.app;spatial=app.spatial
        record={'id':'selection_regression','type':'color_block','x':100,'y':10,'width':10,'height':10,'layer':999,'timelines':['lab','moss']}
        app.project.level['objects'].append(record)
        app.spatial.select(None)
        history=len(app.project.history);dirty=app.project.dirty
        try:
            pos=app.world_screen(105,15)
            event=app.pg.event.Event(app.pg.MOUSEBUTTONDOWN,button=1,pos=pos,clicks=1)
            with patch.object(app,'rebuild') as rebuild:
                spatial.pointer_down(event,105,15)
                spatial.process(app.pg.event.Event(app.pg.MOUSEBUTTONUP,button=1,pos=pos))
                rebuild.assert_not_called()
            self.assertEqual(len(app.project.history),history)
            self.assertEqual(app.project.dirty,dirty)
            self.assertEqual(app.object_id,record['id'])
        finally:
            app.project.level['objects'].remove(record);spatial.select(None)

    def test_single_timeline_field_uses_names_and_wire_route_is_visual(self):
        app=self.app
        record={'id':'route_regression','type':'wire','x':10,'y':0,'timeline':'lab','timelines':['lab','moss'],'route':[[10,0],[15,-3],[20,0]]}
        app.project.level['objects'].append(record)
        try:
            app.spatial.select(record);app.ui.refresh_inspector()
            self.assertFalse(any(action[0]=='route' for action in app.ui.field_actions.values()))
            field=next(widget for widget,action in app.ui.field_actions.items() if action[0]=='timeline')
            self.assertEqual(app.ui.timeline_fields[field]['Past (November 11)'],'lab')
            self.assertTrue(any('Edit route' in widget.text for widget in app.ui.inspector_actions))
        finally:
            app.project.level['objects'].remove(record);app.spatial.select(None)

    def test_preview_visibility_refreshes_plants_and_wire_endpoints(self):
        from editor.visibility import visible,apply_preview
        from types import SimpleNamespace
        plant=SimpleNamespace(timelines=('lab',),enabled=True,collected=False)
        records=[{'id':'source','type':'plate','name':'signal','timelines':['lab']},
                 {'id':'target','type':'door','timelines':['lab','moss']},
                 {'id':'wire','type':'wire','source':'signal','target':'target','timelines':['lab','moss']},
                 {'id':'plant','type':'decoration','timelines':['lab']}]
        level={'objects':records}
        self.assertTrue(visible(records[2],'lab',level));self.assertFalse(visible(records[2],'moss',level))
        wire=SimpleNamespace(timelines=('lab','moss'),enabled=True)
        scene=SimpleNamespace(layout=[level],puzzles=SimpleNamespace(level_objects={'plant':plant,'wire':wire}))
        game=SimpleNamespace(dungeon=scene,entities=[plant,wire])
        apply_preview(game,'moss');self.assertFalse(plant.enabled);self.assertNotIn('moss',wire.editor_timelines)
        apply_preview(game,'lab');self.assertTrue(plant.enabled);self.assertEqual(wire.editor_timelines,('lab',))


if __name__=='__main__':unittest.main()
