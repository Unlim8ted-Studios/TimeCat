"""Inspector text commits synchronously before its queued finish notification."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from editor.widgets import Widgets

class FieldCommitTests(unittest.TestCase):
    def setup_field(self,original,text):
        record={'x':original};entry=Mock();entry.get_text.return_value=text
        ui=Widgets.__new__(Widgets)
        project=SimpleNamespace(checkpoint=Mock())
        ui.editor=SimpleNamespace(project=project,game=SimpleNamespace(camera=SimpleNamespace(x=0,y=0,zoom=1)),rebuild=Mock(),timeline_panel=None,status='')
        ui.field_actions={entry:('x',original,record,None)};ui.boolean_fields=set();ui.timeline_fields={}
        return ui,entry,record,project

    def test_flush_commits_latest_text_without_finished_event(self):
        ui,entry,record,project=self.setup_field(1,'2.5')
        ui.flush_fields();self.assertEqual(record['x'],2.5)
        project.checkpoint.assert_called_once();ui.editor.rebuild.assert_called_once()
        ui.flush_fields();project.checkpoint.assert_called_once()
        ui.apply_field(SimpleNamespace(ui_element=entry,text='2.5'))
        project.checkpoint.assert_called_once()

    def test_rebuild_cannot_recursively_commit_same_field(self):
        ui,entry,record,project=self.setup_field(10,'15')
        ui.editor.rebuild.side_effect=ui.flush_fields
        ui.apply_field(SimpleNamespace(ui_element=entry,text='15'))
        self.assertEqual(record['x'],15)
        project.checkpoint.assert_called_once();ui.editor.rebuild.assert_called_once()
        ui.flush_fields();project.checkpoint.assert_called_once()

    def test_invalid_intermediate_number_never_overwrites_content(self):
        ui,entry,record,project=self.setup_field(1,'-')
        ui.flush_fields();self.assertEqual(record['x'],1);project.checkpoint.assert_not_called()
        with self.assertRaises(ValueError):ui.flush_fields(strict=True)
        entry.get_text.return_value='-2';ui.flush_fields(strict=True)
        self.assertEqual(record['x'],-2)

class FanOverlayTests(unittest.TestCase):
    def test_selected_fan_shows_width_and_bounded_particle_preview(self):
        from editor.fan_preview import draw
        pg=SimpleNamespace(draw=SimpleNamespace(lines=Mock(),aaline=Mock()),time=SimpleNamespace(get_ticks=lambda:1000))
        editor=SimpleNamespace(pg=pg,screen=Mock(),world_screen=lambda x,y:(x,y),game=SimpleNamespace(dungeon=None),label=Mock())
        record={'id':'fan','x':0,'y':0,'settings':{'wind_width':15,'wind_distance':40,'direction':0,'initially_on':True}}
        draw(editor,record)
        corners=pg.draw.lines.call_args.args[3]
        self.assertEqual(corners[2][1]-corners[1][1],15)
        self.assertEqual(pg.draw.aaline.call_count,35)
        pg.draw.aaline.reset_mock();record['settings']['initially_on']=False
        draw(editor,record);pg.draw.aaline.assert_not_called()

if __name__=='__main__':unittest.main()
