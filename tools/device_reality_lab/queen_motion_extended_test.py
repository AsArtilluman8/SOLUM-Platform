import unittest
import numpy as np
from queen_motion_contact_keys import periodic_samples
from queen_motion_continuation_capture import windows
from queen_motion_opening_polish import gesture_weight,settle_step


class ExtendedTests(unittest.TestCase):
    def test_arm_plane_frame_preserves_axis_and_roll_at_reversal(self):
        from queen_motion_dance import plane_frame
        for axis in ([1.,0,0],[-1.,0,0],[.1,.9,.2]):
            frame=plane_frame(np.array(axis),np.array([0.,0.,1.]))
            np.testing.assert_allclose(frame.T@frame,np.eye(3),atol=1e-12)
            self.assertAlmostEqual(np.linalg.det(frame),1.)
            np.testing.assert_allclose(frame[:,0],np.array(axis)/np.linalg.norm(axis))

    def test_dance_source_phase_reverses_smoothly(self):
        from queen_motion_dance import pingpong
        self.assertAlmostEqual(pingpong(0,1.1),0)
        self.assertAlmostEqual(pingpong(1.1,1.1),1)
        self.assertAlmostEqual(pingpong(2.2,1.1),0)
        self.assertLess(abs(pingpong(1e-5,1.1)-pingpong(0,1.1))/1e-5,.001)

    def test_settling_foot_is_lifted_and_stays_fixed_after_landing(self):
        self.assertEqual(settle_step(1.05,'r')[1]>0,True)
        np.testing.assert_allclose(settle_step(1.3,'r'),settle_step(2.5,'r'))
        self.assertEqual(settle_step(.8,'r')[0],0)

    def test_frame_windows_are_continuous_and_bounded(self):
        for count in (339,568,541):
            rows=windows(count)
            self.assertEqual(sum(r['frames'] for r in rows),count)
            offset=0
            for row in rows:
                self.assertEqual(row['start'],offset/60)
                self.assertTrue(2<=row['frames']<=180);offset+=row['frames']

    def test_periodic_constant_body_is_unchanged(self):
        value=np.ones((67,3,4))
        np.testing.assert_allclose(periodic_samples(value),value,atol=1e-10)

    def test_chest_raise_has_smooth_entry_and_release(self):
        self.assertEqual(gesture_weight(.7),0)
        self.assertEqual(gesture_weight(2.7),0)
        self.assertAlmostEqual(gesture_weight(1.5),1)


if __name__=='__main__':unittest.main()
