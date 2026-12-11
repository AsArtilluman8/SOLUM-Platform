"""Mechanics only; not a visual quality acceptance test."""
import unittest
import numpy as np
from queen_motion_keyframe_probe import hermite, fixed_chains, CHAINS, coordinated


class KeyframeProbeTest(unittest.TestCase):
    def test_hermite_keeps_keys(self):
        t=np.array([0.,.3,1.]);p=np.arange(3*12*3,dtype=float).reshape(3,12,3)
        np.testing.assert_allclose(hermite(t,p,t),p)

    def test_constant_chain_lengths(self):
        p=np.random.default_rng(7).normal(size=(30,12,3))
        lengths={(a,b):.4 for chain in CHAINS for a,b in zip(chain[:-1],chain[1:])}
        q=fixed_chains(p,lengths)
        for (a,b),length in lengths.items():
            np.testing.assert_allclose(np.linalg.norm(q[:,a]-q[:,b],axis=1),length,atol=1e-12)

    def test_no_support_does_not_invent_root(self):
        p=np.random.default_rng(8).normal(size=(10,12,3))
        lengths={(a,b):.4 for chain in CHAINS for a,b in zip(chain[:-1],chain[1:])}
        q,root,residual=coordinated(p,lengths,[])
        np.testing.assert_allclose(root,0);self.assertEqual(residual,0)
        np.testing.assert_allclose(q,fixed_chains(p,lengths))

    def test_time_order_rejected(self):
        with self.assertRaises(ValueError):hermite(np.array([1.,0.]),np.zeros((2,12,3)),[.5])


if __name__=='__main__':unittest.main()
