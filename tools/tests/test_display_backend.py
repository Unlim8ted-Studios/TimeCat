"""GPU preference, accelerated window selection and software recovery."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from engine.render.display import set_mode,status
from engine.render.pixel_buffer import rgb_bytes
from engine.ui.title_screen import TitleMenu


class DisplayBackendTests(unittest.TestCase):
    def pygame(self):
        return SimpleNamespace(RESIZABLE=1,SCALED=2,error=RuntimeError,
                               display=SimpleNamespace(get_init=lambda:True,
                                   get_driver=lambda:'windows',set_mode=Mock(return_value='screen'),
                                   _get_renderer_info=lambda:('direct3d',10)))

    def test_enabled_uses_detected_acceleration(self):
        pg=self.pygame()
        self.assertEqual(set_mode(pg,(800,600),gpu=True),'screen')
        pg.display.set_mode.assert_called_once_with((800,600),3,vsync=0)
        self.assertTrue(status()['active'])

    def test_failed_gpu_creation_falls_back_to_software(self):
        pg=self.pygame();pg.display.set_mode.side_effect=[RuntimeError('Unavailable'),'software']
        self.assertEqual(set_mode(pg,(800,600),gpu=True),'software')
        self.assertFalse(status()['active'])
        self.assertEqual(pg.display.set_mode.call_args.args,((800,600),1))

    def test_disabled_does_not_attempt_gpu(self):
        pg=self.pygame();set_mode(pg,(800,600),gpu=False)
        pg.display.set_mode.assert_called_once_with((800,600),1)
        self.assertFalse(status()['active'])

    def test_title_setting_toggles_without_leaving_settings(self):
        menu=TitleMenu(profile={'settings':{},'saves':{}})
        menu.page='settings';menu.index=3;menu.key('enter')
        self.assertFalse(menu.settings['gpu'])
        self.assertEqual(menu.page,'settings')
        menu.index=4;menu.key('enter');self.assertEqual(menu.page,'title')

    def test_rgb_upload_preserves_pixels_and_vertical_order(self):
        canvas=SimpleNamespace(pixels=[[(1,2,3),(4,5,6)],[(7,8,9),(10,11,12)]])
        self.assertEqual(rgb_bytes(canvas),bytes([7,8,9,10,11,12,1,2,3,4,5,6]))


if __name__=='__main__':unittest.main()
