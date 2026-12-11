import unittest
import numpy as np
from tools.vfx_billow_cook import frame, noise


class BillowCookTest(unittest.TestCase):
    def test_reproducibility_bounds_and_lifecycle(self):
        a=frame(32,.4,17,steps=8)
        self.assertTrue(np.array_equal(a,frame(32,.4,17,steps=8)))
        self.assertFalse(np.array_equal(a,frame(32,.4,18,steps=8)))
        self.assertGreater(int(a[:,:,3].max()),100)
        self.assertEqual(int(frame(32,1,17,steps=8)[:,:,3].max()),0)
        self.assertEqual(int(a[[0,-1],:,3].max()),0)
        self.assertEqual(int(a[:,[0,-1],3].max()),0)

    def test_continuity_and_bad_inputs(self):
        a=frame(32,.4,17,steps=8).astype(float)
        b=frame(32,.40001,17,steps=8).astype(float)
        self.assertLess(np.abs(a-b).mean(),.1)
        for t in (-1,float('nan'),2):
            with self.assertRaises(ValueError):frame(32,t,17,steps=8)
        with self.assertRaises(ValueError):frame(4096,.5,17)


if __name__=='__main__':unittest.main()
