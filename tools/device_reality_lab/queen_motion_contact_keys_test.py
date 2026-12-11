import unittest
import numpy as np
from queen_motion_contact_keys import goal,ease,validate_plan


class ContactKeysTest(unittest.TestCase):
    def setUp(self):
        self.plan={'initial':{'l':[-.02,0],'r':[.02,-.2]},
                   'swings':{'l':[[.2,.6,.01,-.4]],'r':[]},
                   'lateral_pass':.1,'swing_height':.05}
    def test_stance_is_world_fixed(self):
        a,on=goal(.1,'l',self.plan);b,other=goal(.19,'l',self.plan)
        self.assertTrue(on and other);np.testing.assert_array_equal(a,b)
    def test_landing_is_continuous(self):
        a,_=goal(.6-1e-8,'l',self.plan);b,on=goal(.6,'l',self.plan)
        self.assertTrue(on);np.testing.assert_allclose(a,b,atol=1e-7)
    def test_swing_clears_support_side(self):
        p,on=goal(.4,'l',self.plan);self.assertFalse(on)
        self.assertGreater(p[1],.049);self.assertLess(p[0],-.09)
    def test_contact_keys_not_a_repeating_sine(self):
        p,on=goal(2.,'l',self.plan);self.assertTrue(on)
        np.testing.assert_array_equal(p,[.01,0,-.4])
    def test_ease_endpoint_velocity(self):
        h=1e-5;self.assertLess(abs((ease(h)-ease(0))/h),1e-6)
        self.assertLess(abs((ease(1)-ease(1-h))/h),1e-6)
    def test_overlapping_phases_rejected(self):
        p=dict(self.plan,schema='solum.offline-source-guided-footsteps/v1',
               speed=.4,duration=2.4,swing_height=.05)
        p['swings']={'l':[[.2,.6,0,0],[.5,.9,0,0]],'r':[]}
        with self.assertRaisesRegex(ValueError,'FOOT_PHASE_ORDER'):validate_plan(p)
    def test_unknown_arm_mode_rejected(self):
        p=dict(self.plan,schema='solum.offline-source-guided-footsteps/v1',
               speed=.4,duration=2.4,swing_height=.05,arm_mode='GUESS')
        with self.assertRaisesRegex(ValueError,'UNSUPPORTED_ARM_MODE'):validate_plan(p)


if __name__=='__main__':unittest.main()
