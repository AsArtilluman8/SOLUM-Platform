import unittest
import numpy as np
import queen_motion_continuation as c


class ContinuationTests(unittest.TestCase):
    def test_cut_keys_remain_strictly_ordered_in_native_float32(self):
        from queen_motion_continuation_audit import shot_times
        times=np.r_[shot_times(0,3.65,True),shot_times(3.65,4.45,True),shot_times(4.45,5.65)]
        self.assertTrue(np.all(np.diff(times.astype(np.float32))>0))

    def test_shared_pelvis_keeps_both_targets_reachable(self):
        hips=np.array([[-.1,.9,0],[.1,.9,0]])
        targets=np.array([[-.1,0,-.5],[.1,0,.3]])
        correction=c.reachable_pelvis(hips,targets,[1,1])
        self.assertTrue(np.all(np.linalg.norm(targets-hips-correction,axis=1)<=.995+1e-8))

    def test_stance_cannot_blend_before_liftoff(self):
        self.assertEqual(c.phase_offset(.15,(.16,.5)),1)
        self.assertEqual(c.phase_offset(.51,(.16,.5)),0)
        self.assertAlmostEqual(c.phase_offset(.33,(.16,.5)),.5)

    def test_clock_starts_at_rest_and_is_c1(self):
        e=1e-6
        self.assertLess(c.clock(e)/e,1e-4)
        self.assertAlmostEqual((c.clock(.45+e)-c.clock(.45-e))/(2*e),1,places=5)
        self.assertAlmostEqual(c.clock(1),.775)

    def test_bad_intervals_rejected(self):
        with self.assertRaises(ValueError):c.phase_offset(0,(1,1))


if __name__=='__main__':unittest.main()
