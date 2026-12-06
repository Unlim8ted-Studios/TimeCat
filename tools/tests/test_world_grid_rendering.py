"""Pygame zoom reveals world-grid pixels; terminal retains fixed grid size."""
import unittest
from engine.render import Camera

class WorldGridRenderingTests(unittest.TestCase):
    def test_zoom_out_adds_pixels_instead_of_coarsening_world_grid(self):
        camera=Camera(80,36)
        normal=camera.create_canvas((0,0,0),world_grid=True,output_size=(1280,720))
        camera.zoom=2
        wide=camera.create_canvas((0,0,0),world_grid=True,output_size=(1280,720))
        self.assertEqual((normal.width,normal.height),(80,36))
        self.assertEqual((wide.width,wide.height),(160,72))
        self.assertEqual(wide.world_units_per_pixel,1)
        terminal=camera.create_canvas((0,0,0))
        self.assertEqual((terminal.width,terminal.height),(80,36))
        self.assertEqual(terminal.world_units_per_pixel,2)

    def test_extreme_zoom_never_rasterizes_beyond_window_resolution(self):
        camera=Camera(200,100);camera.zoom=12
        canvas=camera.create_canvas((0,0,0),world_grid=True,output_size=(800,400))
        self.assertEqual((canvas.width,canvas.height),(800,400))
        self.assertEqual(canvas.world_width,camera.visible_width)

class ScopedTracingTests(unittest.TestCase):
    def test_visible_graph_scope_and_breakpoint_override(self):
        from engine.content.graph import debug_enabled
        from types import SimpleNamespace
        owner=object();other=object()
        game=SimpleNamespace(_timecat_debug_enabled=True,_timecat_debug_owner_ids={id(owner)})
        self.assertTrue(debug_enabled(game,owner));self.assertTrue(debug_enabled(game,None))
        self.assertFalse(debug_enabled(game,other))
        game._timecat_debug_owner_ids=None
        self.assertTrue(debug_enabled(game,other))

if __name__=='__main__':unittest.main()
