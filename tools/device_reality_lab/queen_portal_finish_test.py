import unittest
import numpy as np
from queen_portal_finish import camera,SURPRISE_END,ZOOM_END,head_camera_center,ready_motion


class PortalFinishTests(unittest.TestCase):
    def test_ready_moves_then_settles_before_flash(self):
        self.assertGreater(max(abs(ready_motion(t)) for t in np.linspace(15.4,16.2,20)),.004)
        for t in (15.,15.25,16.65,16.7,16.821769,17.):self.assertAlmostEqual(ready_motion(t),0.)
    def test_camera_uses_placed_head_not_raw_rig_height(self):
        placement=np.eye(4);placement[1,3]=-1.4708706367
        np.testing.assert_allclose(head_camera_center([0,2.86,-3.9],placement),[0,1.3191293633,-3.9])

    def test_surprise_camera_is_front_left_not_side(self):
        root=np.array([0.,1.45,-3.4])
        for at in (10.85,11.3):
            pose=camera(at,root)
            self.assertLess(pose[0],root[0]);self.assertLess(pose[2],root[2])
            self.assertGreater(abs(pose[2]-root[2]),abs(pose[0]-root[0]))
            self.assertGreater(pose[5],-10)

    def test_portal_orbit_fixed_distance(self):
        for at in np.linspace(ZOOM_END,14.8,30):
            pose=camera(at,[0,1.45,-3.4]);self.assertAlmostEqual(np.linalg.norm((pose[:3]-[0,1.7,-33.57])[[0,2]]),3.8)

    def test_no_early_portal_and_flash_timing_preserved(self):
        root=[0,1.45,-3.4]
        self.assertGreaterEqual(SURPRISE_END,12.)
        self.assertGreater(camera(12.,root)[5],-10)
        self.assertLess(camera(SURPRISE_END,root)[5],-30)
        import queen_promo_opening_revision as p
        self.assertEqual(p.FLASH,16.821769)

    def test_flash_camera_does_not_follow_exiting_character(self):
        a=camera(16.85,[0,1.45,-3.4]);b=camera(17.2,[0,1.45,-3.4])
        np.testing.assert_allclose(a,b,atol=1e-9)


if __name__=='__main__':unittest.main()
