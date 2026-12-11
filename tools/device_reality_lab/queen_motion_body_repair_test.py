import unittest
import numpy as np
from queen_motion_body_repair import closest,stable_chain


class BodyGeometryTest(unittest.TestCase):
    def check(self,a,b,c,d,distance):
        a,b,c,d=[np.array(v,dtype=float) for v in (a,b,c,d)]
        p,q=closest(a,b,c,d)
        self.assertAlmostEqual(np.linalg.norm(p-q),distance,places=10)
        rp,rq=closest(c,d,a,b)
        self.assertAlmostEqual(np.linalg.norm(rp-rq),distance,places=10)

    def test_crossing(self):self.check([-1,0,0],[1,0,0],[0,-1,0],[0,1,0],0)
    def test_parallel(self):self.check([0,0,0],[1,0,0],[0,2,0],[1,2,0],2)
    def test_endpoints(self):self.check([0,0,0],[1,0,0],[2,1,0],[2,2,0],2**.5)
    def test_point_segment(self):self.check([0,0,0],[0,0,0],[-1,2,0],[1,2,0],2)
    def test_points(self):self.check([0,0,0],[0,0,0],[0,3,4],[0,3,4],5)
    def test_skew(self):self.check([-1,0,0],[1,0,0],[0,-1,2],[0,1,2],2)

    def test_ik_plane_does_not_flip_on_pole_reversal(self):
        rig={'skin':{'mesh_node_ancestors':[]},'bones':[
            {'parent_joint_index':None,'local_bind_trs':{'scale':[1,1,1]}},
            {'parent_joint_index':0,'local_bind_trs':{'scale':[1,1,1]}},
            {'parent_joint_index':1,'local_bind_trs':{'scale':[1,1,1]}}]}
        t=np.array([[0.,0,0],[0,-.45,.03],[0,-.45,-.03]])
        state={};last=None
        for sign in [1,-1,1,-1,1]:
            q=np.tile([0.,0,0,1],(3,1))
            w,r=stable_chain(rig,t.copy(),q,[0,1,2],np.array([0,-.87,0]),np.array([0,-.4,sign*.2]),state)
            normal=state[(0,1,2)]
            if last is not None:
                self.assertLessEqual(np.degrees(np.arccos(np.clip(last@normal,-1,1))),4.00001)
            last=normal.copy()

    def test_first_pose_uses_requested_bend_side_not_old_pose(self):
        rig={'skin':{'mesh_node_ancestors':[]},'bones':[
            {'parent_joint_index':None,'local_bind_trs':{'scale':[1,1,1]}},
            {'parent_joint_index':0,'local_bind_trs':{'scale':[1,1,1]}},
            {'parent_joint_index':1,'local_bind_trs':{'scale':[1,1,1]}}]}
        t=np.array([[0.,0,0],[0,-.45,.03],[0,-.45,-.03]])
        q=np.tile([0.,0,0,1],(3,1))
        w,r=stable_chain(rig,t,q,[0,1,2],np.array([0,-.87,0]),np.array([0,-.4,-.2]),{})
        self.assertLess(w[1,2,3],0)


if __name__=='__main__':unittest.main()
