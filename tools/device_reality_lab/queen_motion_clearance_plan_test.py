import unittest
import numpy as np
from queen_motion_clearance_plan import required_shift


class ClearancePlanTest(unittest.TestCase):
    def test_overlap_margin(self):
        arm=np.array([[-.20,1.,0],[-.25,1.,0]])
        leg=np.array([[-.22,1.,0],[-.10,1.,0]])
        self.assertAlmostEqual(required_shift(arm,leg,True),.028)
    def test_mirror_symmetry(self):
        arm=np.array([[-.20,1.,0],[-.25,1.,0]])
        leg=np.array([[-.22,1.,0],[-.10,1.,0]])
        flip=np.array([-1.,1,1])
        self.assertAlmostEqual(required_shift(arm,leg,True),required_shift(arm*flip,leg*flip,False))
    def test_common_translation_does_not_change_clearance(self):
        arm=np.array([[-.20,1.,0],[-.25,1.,0]])
        leg=np.array([[-.22,1.,0],[-.10,1.,0]])
        offset=np.array([2.,3.,-4.])
        self.assertAlmostEqual(required_shift(arm,leg,True),required_shift(arm+offset,leg+offset,True))
    def test_distant_regions_not_pushed(self):
        arm=np.array([[-.20,1.,0],[-.25,1.,0]])
        leg=np.array([[-.22,2.,0],[-.10,2.,0]])
        self.assertEqual(required_shift(arm,leg,True),0)


if __name__=='__main__':unittest.main()
