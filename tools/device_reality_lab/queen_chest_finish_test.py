import unittest
import numpy as np
from queen_chest_finish import hold,inhale,chest_frame,front_walk_camera


class ChestTests(unittest.TestCase):
    def test_front_camera_arc_is_subject_relative_not_static_follow(self):
        pose=np.array([0,1.6,-2.4,0,1.35,0,0,1,0,40.])
        a=front_walk_camera(3.,pose);b=front_walk_camera(3.95,pose);c=front_walk_camera(4.8,pose)
        angles=[np.arctan2(v[0]-v[3],v[5]-v[2]) for v in (a,b,c)]
        self.assertGreater(max(angles)-min(angles),.5)
        self.assertLess(np.linalg.norm(b[:3]-b[3:6]),np.linalg.norm(c[:3]-c[3:6]))

    def test_camera_does_not_change_feet_rear_or_turn(self):
        pose=np.arange(10,dtype=float)
        for at in (0.,2.9,4.834,5.5,6.7,8.5):np.testing.assert_array_equal(front_walk_camera(at,pose),pose)

    def test_single_breath_not_repeated_shrug(self):
        a=np.array([inhale(t) for t in np.linspace(0,3,181)])
        self.assertEqual(a[0],0);self.assertEqual(a[-1],0)
        self.assertAlmostEqual(a.max(),1.)
        self.assertTrue(np.all(np.diff(a[:100])>=-1e-9))
        self.assertTrue(np.all(np.diff(a[100:])<=1e-9))

    def test_contact_releases_before_walk(self):
        self.assertAlmostEqual(hold(1.5),1.)
        self.assertEqual(hold(2.6),0.)

    def test_palm_frames_are_proper_rotations(self):
        for s in ('l','r'):
            r=chest_frame(s,np.eye(3))
            np.testing.assert_allclose(r.T@r,np.eye(3),atol=1e-10)
            self.assertAlmostEqual(np.linalg.det(r),1.)


if __name__=='__main__':unittest.main()
