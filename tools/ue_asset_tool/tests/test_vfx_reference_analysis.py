from pathlib import Path
import importlib.util
import unittest
import numpy as np

PATH=Path(__file__).resolve().parents[3]/'tools/device_reality_lab/analyze_vfx_showcase_reference.py'
spec=importlib.util.spec_from_file_location('reference_analysis',PATH)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class ReferenceAnalysisTests(unittest.TestCase):
    def test_static_identical_frame_is_unity_not_resampling_bias(self):
        rng=np.random.default_rng(7);frame=rng.random((80,64)).astype(np.float32)
        height,width=frame.shape;window=np.hanning(height)[:,None]*np.hanning(width)[None,:]
        scales=[.94,1,1.06];xx=np.arange(width)-(width-1)/2;yy=np.arange(height)-(height-1)/2
        maps=[(np.clip(np.round(yy*s+(height-1)/2).astype(int),0,height-1),
            np.clip(np.round(xx*s+(width-1)/2).astype(int),0,width-1)) for s in scales]
        score,scale,dx,dy=module.frame_similarity(frame,frame,window,maps,scales)
        self.assertAlmostEqual(score,1,places=5);self.assertEqual((scale,dx,dy),(1,0,0))

    def test_translation_does_not_become_zoom(self):
        rng=np.random.default_rng(3);frame=rng.random((80,64)).astype(np.float32)
        other=np.roll(frame,3,axis=1);height,width=frame.shape
        window=np.hanning(height)[:,None]*np.hanning(width)[None,:];scales=[.94,1,1.06]
        xx=np.arange(width)-(width-1)/2;yy=np.arange(height)-(height-1)/2
        maps=[(np.clip(np.round(yy*s+(height-1)/2).astype(int),0,height-1),
            np.clip(np.round(xx*s+(width-1)/2).astype(int),0,width-1)) for s in scales]
        score,scale,dx,dy=module.frame_similarity(frame,other,window,maps,scales)
        self.assertGreater(score,.98);self.assertEqual((scale,dx,dy),(1,-3,0))


if __name__=='__main__':unittest.main()
