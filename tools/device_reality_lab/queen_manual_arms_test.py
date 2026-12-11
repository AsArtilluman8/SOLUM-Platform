import unittest
import numpy as np
from queen_manual_arms import manual_swing,preview_source_clock
from queen_promo_opening_revision import gait_plan,PERIOD


class ManualArmsTests(unittest.TestCase):
    def test_slow_preview_uses_one_body_and_arm_clock(self):
        self.assertEqual(preview_source_clock(3.,.8),3.)
        self.assertAlmostEqual(preview_source_clock(6.,.8),5.4)
        self.assertEqual(preview_source_clock(2.,.8),2.)
        source_landing=3+.51
        output_landing=3+.51/.8
        self.assertAlmostEqual(preview_source_clock(output_landing,.8),source_landing)
        self.assertAlmostEqual(manual_swing(preview_source_clock(output_landing,.8),'l'),1.)

    def test_opposite_arm_forward_at_heel_plant(self):
        plan=gait_plan()
        for leg,arm in [('r','l'),('l','r')]:
            for row in plan['swings'][leg]:
                self.assertAlmostEqual(manual_swing(3+row[1],arm),1.,places=8)

    def test_alternating_and_same_stride_period(self):
        for at in np.linspace(3,9.4,100):
            self.assertAlmostEqual(manual_swing(at,'l'),-manual_swing(at,'r'),places=10)
            self.assertAlmostEqual(manual_swing(at,'l'),manual_swing(at+PERIOD,'l'),places=10)


if __name__=='__main__':unittest.main()
