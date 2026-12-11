"""Contact/continuation tests for the offline authoring layer, not visual acceptance."""
import unittest
import numpy as np
import queen_motion_walk as w


class WalkTests(unittest.TestCase):
    def test_capture_interval_includes_last_source_step_before_frame_cap(self):
        from queen_motion_render import capture_interval
        # Source timestamps start at 1/60, not zero; the native end is exclusive.
        self.assertGreater(capture_interval(180),float(np.float32(180/60)))
        self.assertGreater(capture_interval(78),78/60)

    def test_torso_delta_ignores_camera_heading_and_keeps_source_roll(self):
        hips=np.array([[1.,0,0],[-1.,0,0]])
        shoulders=np.array([[1.,1,0],[-1.,1,0]])
        identity=w.observed_torso(hips[0]-hips[1],shoulders[0]-shoulders[1],shoulders.mean(axis=0)-hips.mean(axis=0))
        np.testing.assert_allclose(identity,np.eye(3),atol=1e-7)
        rot=w.m.arc([0,1,0],[.1,1,0])
        tilted=(rot@shoulders.T).T
        expected=w.observed_torso(hips[0]-hips[1],tilted[0]-tilted[1],tilted.mean(axis=0))
        yaw=w.m.arc([0,0,1],[1,0,0])
        actual=w.observed_torso(yaw@(hips[0]-hips[1]),yaw@(tilted[0]-tilted[1]),yaw@tilted.mean(axis=0))
        np.testing.assert_allclose(actual,expected,atol=1e-7)
        self.assertGreater(np.linalg.norm(expected-np.eye(3)),.05)

    def test_exported_seam_keeps_accepted_glb_channels(self):
        import json,struct,os
        from pathlib import Path
        root=Path('/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL')
        old=root/'MOTION_PILOT_20261014/candidate_stable_support_v2/queen_pilot.glb'
        requested=os.environ.get('QUEEN_WALK_TEST_CANDIDATE')
        new=Path(requested) if requested else root/'TURN_TO_WALK_20261015/candidate_v5/queen_walk.glb'
        if not new.exists():
            if requested:self.fail('Explicit candidate missing: '+str(new))
            self.skipTest('Device fixture not generated')
        def read(path,at):
            result={}
            with path.open('rb') as f:
                f.read(12);n,_=struct.unpack('<II',f.read(8));d=json.loads(f.read(n));f.read(8);base=f.tell()
                # glTF node TRS is the value when no channel overrides it.
                for node in d['nodes']:
                    if 'matrix' not in node:
                        for prop,default in [('rotation',[0,0,0,1]),('translation',[0,0,0]),('scale',[1,1,1])]:
                            result[(node.get('name'),prop)]=np.array(node.get(prop,default))
                def accessor(index):
                    a=d['accessors'][index];v=d['bufferViews'][a['bufferView']]
                    f.seek(base+v.get('byteOffset',0)+a.get('byteOffset',0))
                    width={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]
                    return np.frombuffer(f.read(a['count']*width*4),'<f4').reshape(a['count'],width)
                for c in d['animations'][0]['channels']:
                    s=d['animations'][0]['samplers'][c['sampler']];ts=accessor(s['input'])[:,0];vs=accessor(s['output'])
                    j=int(np.clip(np.searchsorted(ts,at),0,len(ts)-1))
                    if j==0 or len(ts)==1:value=vs[j]
                    else:
                        u=float(np.clip((at-ts[j-1])/(ts[j]-ts[j-1]),0,1))
                        value=w.slerp(vs[j-1],vs[j],u) if c['target']['path']=='rotation' else vs[j-1]*(1-u)+vs[j]*u
                    result[(d['nodes'][c['target']['node']]['name'],c['target']['path'])]=value
            return result
        before=read(old,2.9666666984558105);after=read(new,3.)
        for key,value in before.items():
            if key[1]=='scale':continue
            self.assertTrue(key in after,str(key))
            if key[1]=='rotation':self.assertGreater(abs(float(value@after[key])),1-1e-6,key)
            else:np.testing.assert_allclose(value,after[key],atol=1e-6,err_msg=str(key))

    def test_initial_contact_and_next_landing_have_different_owners(self):
        self.assertEqual(w.stance_epoch(.2,.55,1.1,.44),0)
        self.assertIsNone(w.stance_epoch(.7,.55,1.1,.44))
        self.assertEqual(w.stance_epoch(1.0,.55,1.1,.44),1)
        self.assertEqual(w.stance_epoch(1.2,.55,1.1,.44),1)

    def test_opening_keeps_original_tracks_not_overridden_by_capture(self):
        rig={'bones':[{'name':'pelvis','local_bind_trs':{'translation_m':[0,0,0],'rotation_xyzw':[0,0,0,1]}}]}
        clip={'times':[0.,1.],'tracks':[{'bone':'pelvis','rotation':[[0,0,0,1],[0,1,0,0]],'translation':[[0,0,0]]}]}
        layer={'times':[0.,1.],'bone_local_rotation_xyzw':{}}
        t,q=w.compose_opening_pose(rig,clip,layer,.5)
        np.testing.assert_allclose(np.abs(q[0]),[0,2**-.5,0,2**-.5],atol=1e-7)

    def test_unchanged_target_preserves_existing_axial_pose(self):
        q=np.tile([0.,0,0,1.],(3,1));t=np.array([[0.,0,0],[1.,0,0],[0.,1,0]])
        rig={'skin':{'mesh_node_ancestors':[]},'bones':[{'parent_joint_index':p,'local_bind_trs':{'scale':[1,1,1]}} for p in (None,0,1)]}
        worlds,receipt=w.chain_swing(rig,t,q,(0,1,2),[1,1,0],[1,0,0])
        np.testing.assert_allclose(q,np.tile([0,0,0,1.],(3,1)),atol=1e-7)
        self.assertLess(receipt['actual_endpoint_error_m'],1e-7)

    def test_stance_is_world_fixed_not_dragged_with_root(self):
        a=np.array([.05,.08,.3])
        f=np.array([0,0,-1.])
        x,c=w.foot_target(.6,0,a,f,.4,1.1,.44,.05)
        y,d=w.foot_target(.9,0,a,f,.4,1.1,.44,.05)
        np.testing.assert_allclose(x,y,atol=1e-12)
        self.assertTrue(c and d)

    def test_first_pose_and_liftoff_do_not_teleport(self):
        a=np.array([.05,.08,.3]);f=np.array([0,0,-1.])
        x,_=w.foot_target(0,0,a,f,.4,1.1,.44,.05)
        np.testing.assert_array_equal(x,a)
        x,_=w.foot_target(.44-1e-6,0,a,f,.4,1.1,.44,.05)
        y,_=w.foot_target(.44+1e-6,0,a,f,.4,1.1,.44,.05)
        self.assertLess(np.linalg.norm(x-y),1e-5)

    def test_forward_path_starts_at_rest_and_is_monotonic(self):
        self.assertEqual(w.distance(0,.4),0)
        self.assertLess(w.distance(1e-4,.4)/1e-4,.001)
        values=[w.distance(t,.4) for t in np.linspace(0,6,100)]
        self.assertTrue(np.all(np.diff(values)>=0))

    def test_blend_preserves_endpoint_orientations(self):
        a=np.array([0,0,0,1.]);b=np.array([0,1.,0,0])
        np.testing.assert_allclose(w.slerp(a,b,0),a)
        self.assertAlmostEqual(abs(w.slerp(a,b,1)@b),1)


if __name__=='__main__':unittest.main()
