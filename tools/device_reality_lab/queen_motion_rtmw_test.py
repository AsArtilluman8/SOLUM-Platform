import unittest
import numpy as np
from queen_motion_rtmw import validate_outputs


class OutputTests(unittest.TestCase):
    def test_finite_133_joint_output(self):
        self.assertEqual(validate_outputs([np.zeros((1,133,3)),np.ones((1,133)),np.zeros((1,133,3)),np.zeros((1,133,2))]),133)

    def test_bad_values_or_shapes_rejected(self):
        for value in (np.full((1,133,3),np.nan),np.zeros((1,17,3))):
            with self.assertRaises(ValueError):validate_outputs([value,np.ones((1,133)),np.zeros((1,133,3)),np.zeros((1,133,2))])


if __name__=='__main__':unittest.main()
