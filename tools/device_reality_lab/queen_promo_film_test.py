import unittest
from unittest.mock import patch
from PIL import Image
from queen_promo_film import press_window,ui,shots,graphic,MOMENTS,TELEGRAM


class PromoFilmTests(unittest.TestCase):
    def test_original_first_press_anchor_is_preserved(self):
        self.assertEqual(press_window(24.0333333333),(23.92,24.0))

    def test_press_releases_before_each_cut(self):
        for cut in (24.0333333333,24.6333333,29.7333333,31.9333333):
            a,b=press_window(cut)
            self.assertLess(a,b);self.assertLess(b,cut)

    def test_arrows_removed(self):
        image=Image.new('RGB',(720,1280),(0,0,0))
        on=ui(image,23.95,[24.0333333333],'')
        off=ui(image,24.01,[24.0333333333],'')
        self.assertEqual(on.getpixel((650,640)),off.getpixel((650,640)))
        self.assertEqual(on.getpixel((650,640)),image.getpixel((650,640)))

    def test_full_plan_has_no_missing_time(self):
        # Timeline/selection mechanics only; does not claim captures exist.
        with patch('pathlib.Path.is_file',return_value=True):plan=shots()
        cursor=0
        for row in plan:
            self.assertAlmostEqual(row['start'],cursor,places=6)
            self.assertGreater(row['end'],row['start']);cursor=row['end']
        self.assertEqual(round(cursor*60),2546)
        self.assertGreaterEqual(len({r['source'] for r in plan if r['kind']=='vfx'}),8)

    def test_no_editor_overlay_in_city(self):
        image=Image.new('RGB',(720,1280),(10,20,30))
        self.assertIs(ui(image,5,[],''),image)

    def test_existing_six_windows_then_numbered_continuation_cover_master(self):
        cursor=0
        for start,end,name in MOMENTS:
            self.assertEqual(start,cursor);self.assertGreater(end,start);cursor=end
        self.assertEqual(cursor,2546);self.assertEqual(len(MOMENTS),17)
        self.assertEqual(MOMENTS[5],(900,1044,'REEL_06'))
        self.assertEqual(MOMENTS[6],(1044,1176,'REEL_07'))

    def test_reference_sprites_really_have_alpha(self):
        sprite=graphic('header',684)
        self.assertEqual(sprite.mode,'RGBA')
        lo,hi=sprite.getchannel('A').getextrema()
        self.assertEqual(lo,0);self.assertEqual(hi,255)

    def test_real_viewport_centre_is_not_baked_ui_scene(self):
        image=Image.new('RGB',(720,1280),(64,83,117))
        result=ui(image,25,[],TELEGRAM)
        self.assertEqual(result.getpixel((360,500)),image.getpixel((360,500)))

    def test_telegram_follows_title_shine(self):
        image=Image.new('RGB',(720,1280))
        before=ui(image,41.3,[],TELEGRAM)
        without=ui(image,41.3,[],'')
        self.assertEqual(before.tobytes(),without.tobytes())
        self.assertNotEqual(ui(image,41.8,[],TELEGRAM).tobytes(),ui(image,41.8,[],'').tobytes())
