"""Offline retarget pilot guards. A wrong arc/parent space must break these tests."""
import unittest
import numpy as np
import queen_motion_pilot as m
import queen_motion_refine as refine


class MotionTest(unittest.TestCase):
    def test_new_animation_node_converts_matrix_to_equivalent_trs(self):
        matrix=np.eye(4);matrix[:3,3]=[1,2,3]
        node={'name':'joint','matrix':matrix.reshape(-1,order='F').tolist()}
        bone={'name':'joint','local_bind_trs':{'translation_m':[1,2,3],'rotation_xyzw':[0,0,0,1],'scale':[1,1,1]}}
        self.assertTrue(m.animated_node_trs(node,bone));self.assertNotIn('matrix',node)
        self.assertEqual(node['translation'],[1,2,3]);self.assertFalse(m.animated_node_trs(node,bone))
        bad={'matrix':np.eye(4).reshape(-1,order='F').tolist()}
        with self.assertRaises(ValueError):m.animated_node_trs(bad,bone)

    def test_profile_projection_checks_complete_roles_and_keeps_helpers(self):
        from queen_motion_joint_profile import project_pose
        rig={'bones':[{'name':n,'local_bind_trs':{'rotation_xyzw':[0,0,0,1]}} for n in ['joint','helper']]}
        profile={'schema':'solum.offline-joint-limits/v2','coverage':{'unclassified':[]},
            'bone_roles':{'joint':'ANATOMICAL_JOINT','helper':'DEFORMATION_DEPENDENCY_NOT_INDEPENDENT_ANATOMICAL_JOINT'},
            'entries':[{'bone':'joint','axis_local':[0,1,0],'maximum_swing_degrees':35,'maximum_twist_degrees':10}]}
        q=np.array([[1.,0,0,0],[0.,0,0,1]])
        out,receipt=project_pose(rig,q,profile)
        np.testing.assert_array_equal(out[1],q[1]);self.assertTrue(receipt[0]['swing_limited'])
        self.assertAlmostEqual(receipt[0]['accepted_swing_degrees'],35)
        profile['bone_roles'].pop('helper')
        with self.assertRaises(ValueError):project_pose(rig,q,profile)

    def test_full_joint_projection_limits_swing_including_singular_half_turn(self):
        for angle in [120,180]:
            source=np.array([np.sin(np.radians(angle/2)),0.,0.,np.cos(np.radians(angle/2))])
            result,receipt=refine.bounded_rest_swing_twist(source,[0,0,0,1],[0,1,0],np.radians(35),np.radians(10))
            self.assertTrue(receipt['swing_limited'])
            self.assertAlmostEqual(receipt['accepted_swing_degrees'],35)
            self.assertTrue(np.isfinite(result).all())
            self.assertAlmostEqual(float((m.quat_matrix(result)@np.array([0.,1,0]))@np.array([0.,1,0])),np.cos(np.radians(35)))

    def test_rest_twist_limit_preserves_child_direction_and_quaternion_sign(self):
        axis=np.array([0.,1,0]);bind=m.matrix_quat(m.arc([0,1,0],[1,0,0]))
        swing=m.arc([0,1,0],[0,1,1])
        twist=np.array([0.,np.sin(np.radians(80)),0,np.cos(np.radians(80))])
        source=m.matrix_quat(m.quat_matrix(bind)@swing@m.quat_matrix(twist))
        bounded,r=refine.bounded_rest_twist(source,bind,axis,np.radians(35))
        other,_=refine.bounded_rest_twist(-source,bind,axis,np.radians(35))
        self.assertTrue(r['limited']);self.assertAlmostEqual(r['accepted_twist_degrees'],35)
        np.testing.assert_allclose(m.quat_matrix(bounded)@axis,m.quat_matrix(source)@axis,atol=1e-7)
        np.testing.assert_allclose(m.quat_matrix(other),m.quat_matrix(bounded),atol=1e-7)

    def test_planted_near_straight_chain_does_not_chase_noisy_knee_pole(self):
        normal=np.array([0.,0,1]);initial=normal.copy()
        for frame in range(60):
            target=np.array([1.999,0.,.0001*np.sin(frame)])
            axis=target/np.linalg.norm(target)
            pole=np.cross(axis,normal)
            noisy=np.array([1.,.001*(-1)**frame,.001*np.cos(frame)])
            knee,end,receipt=refine.two_bone_targets([0,0,0],noisy,[2,0,0],target,pole,
                maximum_plane_step=.1,previous_plane_normal=normal)
            normal=np.cross(knee,end-knee);normal/=np.linalg.norm(normal)
            self.assertGreater(float(normal@initial),.999)
            self.assertLess(receipt['target_residual'],1e-7)

    def test_temporal_metrics_report_large_joint_step_and_reject_invalid_quaternion(self):
        q=[0,0,np.sin(np.radians(70)),np.cos(np.radians(70))]
        result=refine.temporal_metrics({'thigh':[[0,0,0,1],q]},[[0,0,0],[0,0,0]],[0,1/30])
        self.assertAlmostEqual(result['joint_angular_velocity']['thigh']['max_step_degrees'],140)
        self.assertAlmostEqual(result['joint_angular_velocity']['thigh']['max_degrees_per_second'],4200)
        with self.assertRaises(ValueError):
            refine.temporal_metrics({'thigh':[[0,0,0,1],[0,0,0,0]]},[[0,0,0],[0,0,0]],[0,1])

    def test_ik_preserves_lengths_and_hits_reachable_target(self):
        b,c,receipt=refine.two_bone_targets([0,0,0],[1,0,0],[1,1,0],[1,0,1],[0,1,0])
        self.assertAlmostEqual(np.linalg.norm(b),1)
        self.assertAlmostEqual(np.linalg.norm(c-b),1)
        np.testing.assert_allclose(c,[1,0,1],atol=1e-8)
        self.assertFalse(receipt['limited'])

    def test_ik_unreachable_target_is_explicit_and_does_not_stretch(self):
        b,c,receipt=refine.two_bone_targets([0,0,0],[1,0,0],[1,1,0],[10,0,0],[0,1,0])
        self.assertTrue(receipt['limited'])
        self.assertGreater(receipt['target_residual'],8)
        self.assertAlmostEqual(np.linalg.norm(b),1)
        self.assertAlmostEqual(np.linalg.norm(c-b),1)

    def test_filter_keeps_fast_linear_motion_and_repairs_isolated_spike(self):
        points=np.array([[[0.,0,0]],[[1.,0,0]],[[2.,0,0]]])
        output,repairs=refine.repair_spikes(points,np.ones((3,1)),[0,1,2])
        np.testing.assert_array_equal(output,points);self.assertEqual(repairs,[])
        points[1,0,1]=100
        output,repairs=refine.repair_spikes(points,np.ones((3,1)),[0,1,2])
        np.testing.assert_allclose(output[1,0],[1,0,0]);self.assertEqual(len(repairs),1)

    def test_body_basis_is_proper_rotation(self):
        frame=refine.body_frame([1,1,0],[0,1,0])
        np.testing.assert_allclose(frame.T@frame,np.eye(3),atol=1e-8)
        self.assertAlmostEqual(np.linalg.det(frame),1)

    def test_surface_frame_keeps_forward_and_rejects_missing_twist(self):
        frame=refine.surface_frame([1,0,0],[0,1,0])
        np.testing.assert_allclose(frame[:,2],[1,0,0])
        np.testing.assert_allclose(frame.T@frame,np.eye(3),atol=1e-8)
        with self.assertRaises(ValueError):refine.surface_frame([1,0,0],[2,0,0])

    def test_floor_checks_skinned_surface_not_only_joint_height(self):
        # Bone is above floor, vertex on its shoe extends below it.
        positions=np.array([[0.,-.2,0,1]])
        joints=np.zeros((1,4),dtype=int);weights=np.array([[1.,0,0,0]])
        worlds=np.eye(4)[None,:,:];worlds[0,1,3]=.1
        surface=(positions,joints,weights,np.eye(4)[None,:,:])
        self.assertAlmostEqual(refine.skin_floor_clearance(surface,worlds,np.eye(4)),-.1)
        worlds[0,1,3]+=.1
        self.assertAlmostEqual(refine.skin_floor_clearance(surface,worlds,np.eye(4)),0)

    def test_temporal_metrics_do_not_treat_quaternion_sign_as_motion(self):
        receipt=refine.temporal_metrics({'root':[[0,0,0,1],[0,0,0,-1]]},[[0,0,0],[0,0,0]],[0,1])
        self.assertEqual(receipt['joint_angular_velocity']['root']['max_degrees_per_second'],0)
        self.assertEqual(receipt['root_translation_speed_max'],0)

    def test_symmetric_filter_has_no_lag_for_linear_motion(self):
        points=np.arange(21,dtype=float).reshape(7,1,3)
        result=refine.smooth_visible_track(points,np.ones((7,1)))
        np.testing.assert_allclose(result,points)

    def test_rotation_guard_caps_real_step_not_quaternion_sign(self):
        q,limited,angle=refine.bounded_quaternion_step([0,0,0,1],[0,1,0,0],np.pi/6)
        self.assertTrue(limited)
        self.assertAlmostEqual(2*np.arccos(q[3]),np.pi/6)
        q,limited,_=refine.bounded_quaternion_step([0,0,0,1],[0,0,0,-1],np.pi/6)
        self.assertFalse(limited)

    def test_ik_plane_guard_preserves_endpoint_and_lengths(self):
        b,c,receipt=refine.two_bone_targets([0,0,0],[1,0,0],[1,1,0],[1,1,0],[-1,1,0],maximum_plane_step=.1)
        self.assertTrue(receipt['plane_limited'])
        np.testing.assert_allclose(c,[1,1,0],atol=1e-8)
        self.assertAlmostEqual(np.linalg.norm(b),1)
        self.assertAlmostEqual(np.linalg.norm(c-b),1)

    def test_confidence_reacquisition_has_no_binary_toggle(self):
        a,b=refine.confidence_weight(.54),refine.confidence_weight(.57)
        self.assertTrue(0<a<b<1)
        self.assertLess(b-a,.11)
        self.assertEqual(refine.confidence_weight(.2),0)
        self.assertEqual(refine.confidence_weight(.9),1)

    def test_nearly_straight_chain_uses_saved_plane_not_unstable_joint_projection(self):
        b,c,receipt=refine.two_bone_targets([0,0,0],[1,.00001,0],[2,0,0],
            [1.99,.01,0],[1,0,1],maximum_plane_step=.1,previous_plane_normal=[0,0,1])
        self.assertTrue(receipt['plane_limited'])
        normal=np.cross(b,c-b);normal/=np.linalg.norm(normal)
        self.assertGreater(normal[2],.99)

    def test_contact_engages_and_releases_smoothly_without_permanent_lock(self):
        self.assertEqual(refine.contact_weight(.9,1,2,.2),0)
        self.assertAlmostEqual(refine.contact_weight(1.1,1,2,.2),.5)
        self.assertEqual(refine.contact_weight(1.5,1,2,.2),1)
        self.assertAlmostEqual(refine.contact_weight(2.1,1,2,.2),.5)
        self.assertEqual(refine.contact_weight(2.3,1,2,.2),0)

    def test_support_height_respects_real_reach_without_stretching(self):
        self.assertAlmostEqual(refine.support_height_drop([0,1,0],[0,0,0],.9),.1)
        self.assertEqual(refine.support_height_drop([0,.8,0],[0,0,0],.9),0)
        with self.assertRaises(ValueError):refine.support_height_drop([2,1,0],[0,0,0],.9)
    def test_memory_parser_uses_current_proc_evidence(self):
        self.assertEqual(m.proc_kib('Name: python\nVmRSS:\t25300 kB\nVmHWM:\t96724 kB\n', 'VmRSS'), 25300)
        with self.assertRaises(ValueError):
            m.proc_kib('Name: python\n', 'VmRSS')

    def test_camera_to_stage_keeps_depth_and_inverts_image_axes(self):
        np.testing.assert_array_equal(m.camera_to_stage([1, 2, 3]), [-1, -2, 3])

    def test_expanded_rotation_accessor_preserves_old_binary(self):
        d = {'bufferViews': [], 'accessors': []}
        b = bytearray(b'abcd')
        i = m.append_accessor(d, b, np.array([[0, 0, 0, 1], [0, 1, 0, 0.]]), 'VEC4')
        self.assertEqual(b[:4], b'abcd')
        self.assertEqual(d['accessors'][i]['count'], 2)
        self.assertEqual(d['bufferViews'][0]['byteOffset'], 4)
        np.testing.assert_array_equal(np.frombuffer(b[4:], '<f4'), [0, 0, 0, 1, 0, 1, 0, 0])

    def test_single_key_track_holds_without_out_of_range(self):
        self.assertEqual(m.track_at([[0, 1, 2]], 40), [0, 1, 2])

    def test_arc_really_points_the_bone_at_target(self):
        np.testing.assert_allclose(m.arc([1, 0, 0], [0, 1, 0]) @ [1, 0, 0], [0, 1, 0], atol=1e-7)

    def test_planted_heading_preserves_bind_sole_pitch(self):
        from queen_motion_refine import surface_frame
        # Flat authored sole can have a downward anatomical ankle->ball axis.
        bind_forward=np.array([.02,-.07,-.13])
        heading=bind_forward.copy();heading[1]=0
        calibrated=surface_frame(heading,[0,1,0])@surface_frame(heading,[0,1,0]).T
        np.testing.assert_allclose(calibrated,np.eye(3),atol=1e-7)
        wrong=surface_frame(heading,[0,1,0])@surface_frame(bind_forward,[0,1,0]).T
        self.assertGreater(np.linalg.norm(wrong@np.array([0.,1,0])-np.array([0.,1,0])),.3)

    def test_opposite_arc_is_finite_and_keeps_length(self):
        r = m.arc([1, 0, 0], [-1, 0, 0])
        np.testing.assert_allclose(r @ [2, 0, 0], [-2, 0, 0], atol=1e-7)
        self.assertAlmostEqual(np.linalg.det(r), 1)

    def test_quaternion_roundtrip_does_not_flip_axes(self):
        q = m.matrix_quat(np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.]]))
        np.testing.assert_allclose(m.quat_matrix(q) @ [1, 0, 0], [0, 1, 0], atol=1e-7)

    def test_zero_or_nonfinite_observations_are_rejected(self):
        for bad in ([0, 0, 0], [np.nan, 1, 0]):
            with self.assertRaises(ValueError):
                m.arc(bad, [0, 1, 0])

    def test_preview_rejects_count_mismatch_and_failed_source_restore(self):
        import queen_motion_render as preview
        native = {'CAPTURE_COMPLETE': 1, 'ACTUAL': 0}
        render = {'rendered_frames': 78, 'restore_changed_pixels': 0}
        preview.validate_receipts(native, render, 78)
        for broken in ({'rendered_frames': 77, 'restore_changed_pixels': 0},
                       {'rendered_frames': 78, 'restore_changed_pixels': 1}):
            with self.assertRaises(ValueError):
                preview.validate_receipts(native, broken, 78)


class ThermalPolicyTests(unittest.TestCase):
    def test_explicit_45_limit_permits_44_but_stops_at_45(self):
        from queen_motion_render import thermal_blocked
        self.assertFalse(thermal_blocked({'temperature_c':44.,'percentage':62},45.))
        self.assertTrue(thermal_blocked({'temperature_c':45.,'percentage':62},45.))

    def test_default_and_low_battery_protection_are_preserved(self):
        from queen_motion_render import thermal_blocked
        self.assertTrue(thermal_blocked({'temperature_c':43.,'percentage':62}))
        self.assertTrue(thermal_blocked({'temperature_c':40.,'percentage':19},45.))

    def test_limit_cannot_exceed_authorized_45(self):
        from queen_motion_render import thermal_blocked
        for limit in (45.1,float('nan')):
            with self.assertRaises(ValueError):
                thermal_blocked(None,limit)


if __name__ == '__main__':
    unittest.main()
