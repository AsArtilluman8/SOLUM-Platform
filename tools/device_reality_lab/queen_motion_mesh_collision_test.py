import unittest
import numpy as np
from queen_motion_mesh_collision import crossings,count_pairs


class TriangleCollisionTest(unittest.TestCase):
    def test_crossing_triangles(self):
        a=np.array([[[-1.,-1,0],[1,-1,0],[0,1,0]]])
        b=np.array([[[0.,-.5,-1],[0,-.5,1],[0,.5,1]]])
        self.assertTrue(crossings(a,b)[0])
        self.assertTrue(crossings(b,a)[0])

    def test_parallel_not_intersecting(self):
        a=np.array([[[-1.,-1,0],[1,-1,0],[0,1,0]]])
        self.assertFalse(crossings(a,a+[0,0,1])[0])

    def test_broadphase_does_not_drop_crossing(self):
        vertices=np.array([[-1.,-1,0],[1,-1,0],[0,1,0],[0,-.5,-1],[0,-.5,1],[0,.5,1],
                           [10,10,10],[11,10,10],[10,11,10]])
        count,_=count_pairs(vertices,np.array([[0,1,2]]),np.array([[3,4,5],[6,7,8]]))
        self.assertEqual(count,1)

    def test_touching_edge_excluded(self):
        a=np.array([[[0.,0,0],[1,0,0],[0,1,0]]])
        self.assertFalse(crossings(a,a)[0])


if __name__=='__main__':unittest.main()
