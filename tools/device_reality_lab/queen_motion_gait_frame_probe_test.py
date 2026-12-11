import unittest
import numpy as np
from queen_motion_gait_frame_probe import rotate_x, temporal_fit, hypotheses


class GaitFrameTest(unittest.TestCase):
    def test_rotation_preserves_distances(self):
        p=np.random.default_rng(12).normal(size=(75,12,3))
        q=rotate_x(p,.37)
        np.testing.assert_allclose(np.linalg.norm(p[:,1]-p[:,0],axis=1),
                                   np.linalg.norm(q[:,1]-q[:,0],axis=1))

    def test_temporal_fit_preserves_linear_motion(self):
        p=np.arange(75)[:,None,None]*np.ones((75,12,3))
        np.testing.assert_allclose(temporal_fit(p),p,atol=1e-10)

    def test_torso_comparator_does_not_touch_legs(self):
        p=np.random.default_rng(13).normal(size=(75,12,3))
        _,whole,upper,_=hypotheses(p)
        np.testing.assert_array_equal(upper[:,6:],p[:,6:])
        np.testing.assert_array_equal(whole[:,:,0],p[:,:,0])


if __name__=='__main__':unittest.main()
