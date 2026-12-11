import json
import unittest
from vfx_public_bundle import preview_profile, PublicBundleError

class PreviewOriginTests(unittest.TestCase):
    def fixture(self):
        return dict(schema='solum.vfx.preview-profile/v1',backend='VULKAN',width=512,height=512,
            bloom=False,ambient_lux=3500,receiver_lit=True,view_profile='FILAMENT_DEFAULT',
            clock_profile='ISOLATED_FIXED_035S_WORLD_RESET_ON_REPLACE_NOT_GAME_WORLD_TIME')
    def test_old_profile_does_not_gain_implicit_origin(self):
        self.assertNotIn('origin',preview_profile(json.dumps(self.fixture()).encode()))
    def test_explicit_ground_anchor_preserved(self):
        p=self.fixture();p['origin']=[0,.03,0]
        self.assertEqual(preview_profile(json.dumps(p).encode())['origin'],[0,.03,0])
    def test_invalid_origins_reject(self):
        for origin in ([0,0],[0,True,0],[0,float('nan'),0],[0,10001,0],'0,0,0'):
            p=self.fixture();p['origin']=origin
            with self.subTest(origin=origin),self.assertRaises(PublicBundleError):preview_profile(json.dumps(p).encode())

    def test_camera_profile_is_explicit_and_validated(self):
        p=self.fixture();p['camera']=[3.5,3.5,5,0,.9,0,0,1,0]
        self.assertEqual(preview_profile(json.dumps(p).encode())['camera'],p['camera'])
        for camera in ([0]*9,[0,1,0,0,0,0,0,1,0],[1]*8,[True]*9):
            p['camera']=camera
            with self.subTest(camera=camera),self.assertRaises(PublicBundleError):preview_profile(json.dumps(p).encode())

if __name__=='__main__':unittest.main()
