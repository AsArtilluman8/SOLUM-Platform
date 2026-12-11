import unittest
import numpy as np
from PIL import Image
import queen_editor_finish as editor
import queen_promo_film as film


class EditorFinishTests(unittest.TestCase):
    def test_projection_uses_camera_not_raw_world_xy(self):
        np.testing.assert_allclose(editor.project([0,1,0],[0,1,-3,0,1,0,0,1,0,40]),[360,640])
        self.assertLess(editor.project([.2,1,0],[0,1,-3,0,1,0,0,1,0,40])[0],360)

    def test_bell_click_is_inside_new_editor_clip(self):
        self.assertLess(editor.START,film.BELL_TIME);self.assertLess(film.BELL_TIME,editor.START+editor.FRAMES/60)

    def test_button_whole_then_breaks_then_clears(self):
        def layer(at):
            result=Image.new('RGBA',(720,1280));film.docs_fragments(result,at,(-70,-8),(-70,-8),(-800,-100));return result
        self.assertNotEqual(layer(19.42).tobytes(),layer(19.55).tobytes())
        self.assertIsNone(layer(20.09).getbbox())

    def test_shards_are_deterministic(self):
        a=Image.new('RGBA',(720,1280));b=a.copy();film.docs_fragments(a,19.7);film.docs_fragments(b,19.7);self.assertEqual(a.tobytes(),b.tobytes())

    def test_interface_is_above_reveal_not_washed_out(self):
        base=Image.new('RGB',(720,1280),(20,30,40));a=film.ui(base,film.BELL_TIME+.03,[],film.TELEGRAM)
        self.assertEqual(a.getpixel((360,80)),film.ui(base,20.5,[],film.TELEGRAM).getpixel((360,80)))

    def test_no_ui_arrows_in_later_effects(self):
        base=Image.new('RGB',(720,1280),(20,30,40));a=film.ui(base,30.,[30.1],film.TELEGRAM)
        self.assertEqual(a.getpixel((650,640)),base.getpixel((650,640)))


if __name__=='__main__':unittest.main()
