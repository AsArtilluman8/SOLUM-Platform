import unittest
import numpy as np
import queen_motion_arm_overlay as overlay


class OverlayTests(unittest.TestCase):
    def test_clock_preserves_real_reference_tempo(self):
        np.testing.assert_allclose(overlay.reference_clock([0,.5,1.4],3,4.4667),[3,3.5,4.4])

    def test_unknown_tail_is_not_looped_or_stretched(self):
        with self.assertRaises(ValueError):overlay.reference_clock([0,2],3,4.4667)

    def test_only_explicit_arm_rotations_can_change(self):
        q=np.zeros((2,5,4));r=q.copy();r[:,[1,3],0]=.4
        overlay.check_scope(q,r,[1,3])
        r[:,4,1]=.1
        with self.assertRaises(ValueError):overlay.check_scope(q,r,[1,3])

    def test_clearance_preserves_observed_height_and_uses_nearest_outside(self):
        elbow=np.array([.06,.7,-.1]);hand=np.array([.06,.3,-.1])
        delta=overlay.forearm_clearance(elbow,hand,[0,0,0],[0,1,0],.23,[0,0,-1])
        self.assertAlmostEqual(delta[1],0)
        self.assertLess(np.linalg.norm(delta),.12)
        self.assertGreaterEqual(np.linalg.norm((hand+delta)[[0,2]]),.23-1e-8)

    def test_clear_forearm_not_needlessly_shifted(self):
        delta=overlay.forearm_clearance([.4,.7,-.2],[.4,.3,-.2],[0,0,0],[0,1,0],.23,[0,0,-1])
        np.testing.assert_array_equal(delta,[0,0,0])

    def test_explicit_style_cycle_is_continuous_and_not_time_stretch(self):
        times=np.linspace(3,4.5,46);values=np.zeros((46,2,3));values[:,1,1]=np.sin(2*np.pi*(times-3))
        model,error=overlay.fit_cycle(times,values,1.)
        self.assertLess(error,1e-10)
        np.testing.assert_allclose(overlay.cycle_sample(model,.25,1.)[1,1],1.,atol=1e-10)
        np.testing.assert_allclose(overlay.cycle_sample(model,0,1.),overlay.cycle_sample(model,2,1.),atol=1e-10)
