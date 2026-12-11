import unittest
import numpy as np
from queen_walk_finish import monotone_keys,fold_frame,review_camera,reference_walk_clock,fold_gap,passing_direction,elbow_bend,symmetric_quaternions,walk_directions


class WalkFinishTests(unittest.TestCase):
    def test_back_arm_is_nearly_straight_and_bend_has_no_passing_cusp(self):
        self.assertLess(np.degrees(elbow_bend(-1)),20)
        self.assertGreater(np.degrees(elbow_bend(1)),85)
        e=1e-5
        self.assertLess(abs((elbow_bend(e)-elbow_bend(0))/e),.001)
        for side in ('l','r'):
            upper,lower=walk_directions(-1,side,[-.113,-.202,-.140],[.118,-.199,.141])
            self.assertAlmostEqual(float(np.degrees(np.arccos(upper@lower))),15.)
            self.assertGreater(upper[2],.2)

    def test_symmetric_smoothing_has_no_phase_delay(self):
        t=np.arange(401)/60;angle=.5*np.cos(2*np.pi*t/1.65)
        q=np.column_stack([np.sin(angle/2),np.zeros((len(t),2)),np.cos(angle/2)])
        out=symmetric_quaternions(q)
        raw=q[80:320,0];smooth=out[80:320,0]
        self.assertEqual(int(np.argmax(np.correlate(raw-raw.mean(),smooth-smooth.mean(),'full')))-len(raw)+1,0)
        self.assertGreater(np.ptp(smooth)/np.ptp(raw),.99)

    def test_feet_and_rear_camera_both_move_in_continuous_arcs(self):
        for start in (4.85,6.72):
            a=review_camera(start,[0,0,0]);b=review_camera(start+.4,[0,0,0]);c=review_camera(start+.8,[0,0,0])
            self.assertGreater(abs(a[0]-c[0]),.5)
            self.assertGreater(abs(b[1]-a[1]),.025)
            for at in np.linspace(start,start+1.5,40):
                self.assertLess(np.linalg.norm(review_camera(at+1e-5,[0,0,0])-review_camera(at,[0,0,0])),1e-3)

    def test_reference_clock_has_same_slow_stride_for_arms_and_legs(self):
        self.assertAlmostEqual(reference_walk_clock(3.05),3.51)
        self.assertAlmostEqual(reference_walk_clock(3.05+1.65)-reference_walk_clock(3.05),1.1)

    def test_sigh_press_does_not_penetrate_the_surface(self):
        self.assertLess(fold_gap(1.8),fold_gap(1.2))
        self.assertGreaterEqual(min(fold_gap(t) for t in np.linspace(0,3,180)),.001)

    def test_passing_limit_is_a_unit_direction_not_meters(self):
        a=passing_direction([-.1,-.26,0])
        b=passing_direction([-.2,-.52,0])
        np.testing.assert_allclose(a,b)
        self.assertLessEqual(abs(a[0]),np.sin(np.radians(8))+1e-10)

    def test_feet_shot_looks_down_instead_of_knee_level(self):
        pose=review_camera(5.2,[0,0,0])
        self.assertGreater(pose[1],1.)
        self.assertGreater((pose[1]-pose[4])/np.linalg.norm(pose[[0,2]]-pose[[3,5]]),.75)

    def test_camera_has_no_sideways_snap_at_turn_walk_boundary(self):
        np.testing.assert_allclose(review_camera(3-1e-6,[0,0,0]),review_camera(3,[0,0,0]),atol=1e-5)

    def test_camera_does_not_stop_at_every_interior_zoom_key(self):
        keys=[[0,4.6],[.35,3.8],[.8,2.9],[1.2,1.85],[1.6,1.55],[2.1,1.55],[2.65,2.0],[3,2.9]]
        e=1e-5
        left=(monotone_keys(.35,keys)-monotone_keys(.35-e,keys))/e
        right=(monotone_keys(.35+e,keys)-monotone_keys(.35,keys))/e
        self.assertLess(float(left[0]),-1)
        np.testing.assert_allclose(left,right,atol=.001)
        self.assertAlmostEqual(float(monotone_keys(1.8,keys)[0]),1.55)
        for at in np.linspace(0,3,200):self.assertGreaterEqual(float(monotone_keys(at,keys)[0]),1.55-1e-12)

    def test_fold_frame_has_inward_fingers_thumbs_up_and_body_facing_palm(self):
        for side in ('l','r'):
            f=fold_frame(side,np.eye(3))
            np.testing.assert_allclose(f.T@f,np.eye(3),atol=1e-10)
            self.assertAlmostEqual(float(np.linalg.det(f)),1)
            self.assertGreater(f[0,0]*(1 if side=='l' else -1),.97)
            self.assertGreater(f[1,0],0)
            self.assertLess(f[2,0],0)
            self.assertGreater(f[2,2]*(1 if side=='l' else -1),.97)
            self.assertGreater(f[1,1],.97)
