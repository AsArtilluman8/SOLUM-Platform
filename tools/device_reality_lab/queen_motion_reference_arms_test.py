import unittest
import numpy as np
import queen_motion_reference_arms as arms


class ArmReferenceTests(unittest.TestCase):
    def test_zero_duration_rejected(self):
        with self.assertRaises(ValueError):arms.sample(np.array([0.,1.]),{},0,0,'l')

    def test_time_fit_preserves_both_source_endpoints(self):
        times=np.array([3.,4.,4.5])
        curve=np.arange(18,dtype=float).reshape(3,2,3)
        np.testing.assert_array_equal(arms.sample(times,{'l':curve},0,2.5,'l'),curve[0])
        np.testing.assert_array_equal(arms.sample(times,{'l':curve},2.5,2.5,'l'),curve[-1])


if __name__=='__main__':unittest.main()
