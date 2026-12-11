"""Contract tests for evaluated-source motion without renderer or Blender."""
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
import queen_motion_library as library


class EvaluatedTests(unittest.TestCase):
    def test_playback_tail_keeps_last_pose_beyond_exact_native_end_time(self):
        helper=getattr(library,'playback_tail_guard',None)
        self.assertTrue(callable(helper),'exact-end glTF repeat guard missing')
        t=np.array([[[0.,0,0]],[[2.,0,0]]]);q=np.array([[[0.,0,0,1]],[[0.,0,1,0]]])
        tt,qq,times=helper(t,q,np.array([0.,3.]))
        np.testing.assert_array_equal(tt[:2],t)
        np.testing.assert_array_equal(qq[:2],q)
        np.testing.assert_array_equal(tt[-1],[[2.,0,0]])
        np.testing.assert_array_equal(qq[-1],[[0.,0,1,0]])
        self.assertGreater(times[-1],3.)

    def fixture(self, root, times=(0.,1.)):
        rest=np.eye(4)[None,:,:]
        frames=np.repeat(rest[None,:,:,:],2,axis=0)
        frames[1,0,:3,:3]=[[0.,-1,0],[1,0,0],[0,0,1]]
        frames[1,0,:3,3]=[2,0,0]
        path=root/'sample.npz'
        np.savez(path,times=times,rest=rest,world=frames)
        path.with_suffix('.json').write_text(json.dumps(dict(bones=[dict(name='hip',parent=None)],
            canonical_aliases={'pelvis':'hip'},clip='Probe',provenance={'license':'AUTHOR_CUSTOM_NOT_CC0'})))
        return path

    def test_evaluated_source_interpolates_rigid_pose_not_matrix_lerp(self):
        cls=getattr(library,'EvaluatedLibrary',None)
        self.assertIsNotNone(cls,'evaluated-source adapter missing')
        with tempfile.TemporaryDirectory() as t:
            src=cls(self.fixture(Path(t)))
            self.assertEqual(src.time_range('Probe'),(0.,1.))
            actual=src.sample_world('Probe',.5)[src.names['pelvis']]
            s=2**-.5
            np.testing.assert_allclose(actual[:3,:3],[[s,-s,0],[s,s,0],[0,0,1]],atol=1e-7)
            np.testing.assert_allclose(actual[:3,3],[1,0,0])
            self.assertEqual(src.provenance['license'],'AUTHOR_CUSTOM_NOT_CC0')

    def test_evaluated_source_rejects_duplicate_time(self):
        cls=getattr(library,'EvaluatedLibrary',None)
        self.assertIsNotNone(cls,'evaluated-source adapter missing')
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ValueError,'TIME'):
                cls(self.fixture(Path(t),times=(0.,0.)))

    def test_evaluated_source_rejects_out_of_range_not_freeze_last_pose(self):
        cls=getattr(library,'EvaluatedLibrary',None)
        self.assertIsNotNone(cls,'evaluated-source adapter missing')
        with tempfile.TemporaryDirectory() as t:
            src=cls(self.fixture(Path(t)))
            with self.assertRaisesRegex(ValueError,'RANGE'):src.sample_world('Probe',2.)


if __name__=='__main__':unittest.main()
