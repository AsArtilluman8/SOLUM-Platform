"""Bounded linear RGB LUT data, not a black-body/temperature simulation."""
import unittest
from vfx_color_ramp import color_ramp


class ColorRampTests(unittest.TestCase):
    def test_linear_keys_orientation_and_exact_alpha(self):
        image=color_ramp([[0,0,0,0],[.5,1,0,0],[1,1,1,1]])
        self.assertEqual(image.size,(16,256))
        self.assertEqual(image.getpixel((0,0)),(0,0,0,255))
        self.assertEqual(image.getpixel((15,255)),(255,255,255,255))
        self.assertEqual(image.getpixel((8,128)),(255,1,1,255))
        self.assertEqual(image.tobytes(),color_ramp([[0,0,0,0],[.5,1,0,0],[1,1,1,1]]).tobytes())
        self.assertFalse(image.info)

    def test_bad_keys_rejected_before_allocating_image(self):
        for keys in ([],[[0,0,0,0]],[[.1,0,0,0],[1,1,1,1]],
                     [[0,0,0,0],[0,1,1,1],[1,1,1,1]],[[0,-1,0,0],[1,1,1,1]],
                     [[0,False,0,0],[1,1,1,1]],[[0,0,0,0],[1,float('nan'),1,1]],
                     [[0,0,0,0]]*17):
            with self.subTest(keys=keys):
                with self.assertRaisesRegex(ValueError,'COLOR_RAMP_'):color_ramp(keys)


if __name__=='__main__':unittest.main()
