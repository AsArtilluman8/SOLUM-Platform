import unittest
import numpy as np
import queen_motion_library as library
from queen_motion_library import source_sample,rotation,anatomical_frame


class LibraryTests(unittest.TestCase):
    def test_hand_anatomical_rest_difference_is_not_finger_motion(self):
        helper=getattr(library,'retarget_local_pose',None);self.assertTrue(callable(helper))
        source=np.array([[0.,-1,0],[1,0,0],[0,0,1]])
        target=np.eye(3)
        np.testing.assert_allclose(helper(source,source,target,np.eye(3)),target,atol=1e-12)

    def test_hand_motion_angle_survives_joint_basis_transport(self):
        helper=getattr(library,'retarget_local_pose',None);self.assertTrue(callable(helper))
        turn=np.array([[0.,-1,0],[1,0,0],[0,0,1]])
        basis=np.array([[1.,0,0],[0,0,-1],[0,1,0]])
        actual=helper(turn,np.eye(3),np.eye(3),basis)
        self.assertAlmostEqual(float(np.trace(actual)),float(np.trace(turn)))
        np.testing.assert_allclose(actual,basis.T@turn@basis,atol=1e-12)

    def test_authoring_playback_clock_preserves_donor_phase_at_reference_tempo(self):
        helper=getattr(library,'playback_clock',None)
        self.assertTrue(callable(helper))
        self.assertAlmostEqual(helper(.5,0,4/3,3,4/3),2/3)
        self.assertAlmostEqual(helper(1.25,0,4/3,3,4/3),1/3)
        with self.assertRaises(ValueError):helper(.5,0,4/3,3,0)

    def test_walk_world_speed_comes_from_backward_stance_foot_not_magic_constant(self):
        helper=getattr(library,'walk_displacement',None)
        self.assertTrue(callable(helper),'source-derived world displacement missing')
        times=np.linspace(0,2,9);feet=np.zeros((9,2,3))
        feet[:,0,2]=times*.5;feet[:,1,2]=-times*.5;feet[:,1,1]=.1
        path,receipt=helper(feet,times,np.array([0.,0,-1.]))
        np.testing.assert_allclose(path[-1],[0,0,-1],atol=1e-12)
        self.assertAlmostEqual(receipt['speed_m_s'],.5)
        np.testing.assert_allclose(path[:,1],0)

    def test_standing_pose_cannot_get_invented_walk_speed(self):
        helper=getattr(library,'walk_displacement',None)
        self.assertTrue(callable(helper),'source-derived world displacement missing')
        with self.assertRaises(ValueError):helper(np.zeros((9,2,3)),np.linspace(0,2,9),[0,0,-1])

    def test_clavicle_source_rest_does_not_push_target_shoulder_backward(self):
        # Source clavicle has 45deg rest yaw; target neutral clavicle is lateral.
        # Copying the source's rest geometry would shift the shoulder backwards.
        s=2**-.5
        source=np.array([[s,0,s],[0,1,0],[-s,0,s]])
        helper=getattr(library,'rest_relative_offset',None)
        self.assertTrue(callable(helper),'rest-relative clavicle transfer missing')
        offset=helper(source,np.eye(3),np.eye(3))
        np.testing.assert_allclose(source@offset,np.eye(3),atol=1e-12)

    def test_clavicle_transfers_motion_instead_of_freezing_at_bind(self):
        helper=getattr(library,'rest_relative_offset',None)
        self.assertTrue(callable(helper),'rest-relative clavicle transfer missing')
        s=2**-.5;source=np.array([[s,0,s],[0,1,0],[-s,0,s]])
        lift=np.array([[0.,-1,0],[1,0,0],[0,0,1]])
        offset=helper(source,np.eye(3),np.eye(3))
        np.testing.assert_allclose((lift@source)@offset,lift,atol=1e-12)

    def test_rest_pose_difference_does_not_become_arm_motion(self):
        # Donor T-pose versus target A-pose: transfer the donor segment direction,
        # not the extra 45-degree target rest bend.
        source=np.array([1.,0.,0.]);target=np.array([1.,-1.,0.]);target/=np.linalg.norm(target)
        mapping=anatomical_frame(source,np.array([0.,0.,1.]))@anatomical_frame(target,np.array([0.,0.,1.])).T
        np.testing.assert_allclose(mapping@target,source,atol=1e-12)

    def test_cubic_tangents_scale_by_interval(self):
        track=(np.array([0.,2.]),np.array([[0.],[0.],[1.],[1.],[2.],[0.]]),'CUBICSPLINE')
        self.assertAlmostEqual(source_sample(track,1.)[0],1.)
        self.assertEqual(source_sample(track,2.)[0],2.)

    def test_step_uses_previous_key(self):
        t=(np.array([0.,1.]),np.array([[2.],[7.]]),'STEP')
        self.assertEqual(source_sample(t,.9)[0],2.)
        self.assertEqual(source_sample(t,1.)[0],7.)

    def test_rotation_drops_scale_not_handedness(self):
        np.testing.assert_allclose(rotation(np.diag([2.,3.,4.,1.])),np.eye(3))
        with self.assertRaises(ValueError):rotation(np.diag([-1.,1.,1.,1.]))

    def test_cubic_quaternion_normalized(self):
        values=np.array([[0,0,0,0],[0,0,0,1],[0,0,0,0],[0,0,0,0],[0,0,1,0],[0,0,0,0]],float)
        self.assertAlmostEqual(np.linalg.norm(source_sample((np.array([0.,1.]),values,'CUBICSPLINE'),.5,True)),1.)
