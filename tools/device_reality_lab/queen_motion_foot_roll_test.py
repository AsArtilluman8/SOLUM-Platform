import unittest
import numpy as np
from queen_motion_foot_roll import phase,rotation,ankle_offset,align_heading


class FootRollTest(unittest.TestCase):
    def test_pivot_stays_fixed(self):
        for angle in np.radians([-12,0,8]):
            pivot=np.array([.01,-.08,-.18]);anchor=np.array([.03,1.55,-.8])
            ankle=anchor+ankle_offset(angle,pivot)
            np.testing.assert_allclose(ankle+rotation(angle)@pivot,anchor+pivot)
    def test_phase_continuity(self):
        swings=[[.2,.6,.01,-.4],[1.2,1.6,.01,-.8]]
        for boundary in [.2,.6,1.2,1.6]:
            a=phase(boundary-1e-7,swings)[0];b=phase(boundary+1e-7,swings)[0]
            self.assertLess(abs(a-b),1e-6)
    def test_stance_has_flat_middle(self):
        angle,_,on=phase(.9,[[.2,.6,0,0],[1.2,1.6,0,0]])
        self.assertTrue(on);self.assertAlmostEqual(angle,0)
    def test_heading_calibration_preserves_up(self):
        axis=np.array([-.1,-.02,-.2]);frame=align_heading(np.eye(3),axis,-4)
        out=frame@axis
        self.assertAlmostEqual(np.degrees(np.arctan2(out[0],-out[2])),-4)
        np.testing.assert_allclose(frame@[0,1,0],[0,1,0])


if __name__=='__main__':unittest.main()
