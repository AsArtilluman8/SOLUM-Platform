import unittest
import numpy as np
from queen_promo_opening_revision import gait_plan,foot_motion,root_distance,camera_pose,hand_orientation,walk_arm_angles,WALK_END,PERIOD


class OpeningRevisionTests(unittest.TestCase):
    def test_turn_to_walk_has_no_instant_toe_off_pitch_jump(self):
        p=gait_plan()
        for side in ('l','r'):
            before=foot_motion(3-1e-7,side,p)
            after=foot_motion(3,side,p)
            self.assertAlmostEqual(before[1],after[1],places=5)
            np.testing.assert_allclose(before[0],after[0],atol=1e-5)

    def test_walk_elbow_opens_at_passing_then_flexes_at_endpoint(self):
        forward,flex=walk_arm_angles(3.25,'l')
        passing,open_flex=walk_arm_angles(3.25+PERIOD/4,'l')
        self.assertGreater(forward,np.radians(40))
        self.assertGreater(flex,np.radians(70))
        self.assertAlmostEqual(passing,0,places=10)
        self.assertLess(open_flex,np.radians(10))

    def test_walk_arm_pair_alternates(self):
        for at in np.linspace(3.3,8.7,80):
            left,_=walk_arm_angles(at,'l');right,_=walk_arm_angles(at,'r')
            self.assertLessEqual(left*right,1e-12)

    def test_portal_not_zoomed_before_reaction(self):
        a=camera_pose(10.9,-4.3);b=camera_pose(11.6,-4.3)
        self.assertGreater(a[5],-10);self.assertGreater(b[5],-10)
        self.assertLess(camera_pose(12.5,-4.3)[5],-30)

    def test_portal_orbit_keeps_same_radius(self):
        center=np.array([0,1.7,-33.57]);values=[]
        for at in np.linspace(12.4,14.8,25):
            eye=camera_pose(at,-4.3)[:3];values.append(np.linalg.norm((eye-center)[[0,2]]))
        np.testing.assert_allclose(values,3.8,atol=1e-8)

    def test_full_sign_fits_portrait_view_mid_orbit(self):
        pose=camera_pose(13.625,-4.3)
        width=2*3.8*np.tan(np.radians(pose[-1])/2)*720/1280
        self.assertGreater(width,2.6)

    def test_no_approach_or_jump_after_walk(self):
        p=gait_plan()
        np.testing.assert_allclose([root_distance(t,p) for t in [WALK_END,12,14,16]],root_distance(WALK_END,p))
        for t in np.linspace(10,15,30):
            for s in ('l','r'):
                g,angle,yaw,on,role=foot_motion(t,s,p)
                self.assertEqual(g[1],0);self.assertTrue(on)

    def test_heel_contact_then_pitch_down(self):
        p=gait_plan();end=p['swings']['r'][0][1]
        a=foot_motion(3+end,'r',p);b=foot_motion(3+end+.15,'r',p)
        self.assertTrue(a[3]);self.assertEqual(a[4],'HEEL');self.assertGreater(a[1],.1)
        self.assertAlmostEqual(b[1],0,places=7)

    def test_stance_does_not_drag_sole(self):
        p=gait_plan()
        a=foot_motion(3.6,'r',p);b=foot_motion(3.8,'r',p)
        np.testing.assert_array_equal(a[0],b[0]);self.assertTrue(a[3] and b[3])

    def test_turn_does_not_start_with_crossed_anatomical_sides(self):
        p=gait_plan()
        self.assertGreater(foot_motion(0,'l',p)[0][0],0)
        self.assertLess(foot_motion(0,'r',p)[0][0],0)
        self.assertLess(foot_motion(1,'l',p)[0][0],0)

    def test_camera_cannot_follow_flash_teleport(self):
        z=-root_distance(WALK_END,gait_plan())
        np.testing.assert_allclose(camera_pose(16.83,z)[3:6],camera_pose(17.2,z)[3:6],atol=.01)

    def test_hand_to_mouth_has_no180degree_wrist_branch_flip(self):
        frames=[hand_orientation(t,'r',np.eye(3),np.eye(3),np.eye(3)) for t in np.arange(10.2,11.2,1/60)]
        steps=[np.degrees(np.arccos(np.clip((np.trace(b@a.T)-1)/2,-1,1))) for a,b in zip(frames[:-1],frames[1:])]
        self.assertLess(max(steps),10.)


if __name__=='__main__':unittest.main()
