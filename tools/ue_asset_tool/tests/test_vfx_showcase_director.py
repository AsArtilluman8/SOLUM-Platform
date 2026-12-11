import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[3]
SCRIPTS=ROOT/'tools/device_reality_lab'
sys.path.insert(0,str(SCRIPTS))
spec=importlib.util.spec_from_file_location('showcase',SCRIPTS/'build_vfx_showcase_montage.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class DirectorTests(unittest.TestCase):
    def setUp(self):
        self.plan=json.loads((SCRIPTS/'showcase/director.json').read_text())

    def test_reference_timed_duration_and_portrait(self):
        self.assertEqual(module.validate(self.plan),828)
        self.assertEqual(2*828/60,27.6)
        for shot in self.plan['shot_phrase']:
            self.assertLessEqual(shot['source_start']+shot['frames']/60,4.6)

    def test_camera_is_forward_back_not_random_orbit(self):
        for clip in self.plan['clips'].values():
            keys=module.camera(self.plan,clip)['keys']
            self.assertEqual(len(set(k[4] for k in keys)),1)
            self.assertEqual(len(set(k[5] for k in keys)),1)
            self.assertEqual(set(k[6] for k in keys),{clip['wide'],clip['close']})
            self.assertEqual(keys[0][0],0)
            self.assertTrue(all(a[0]<b[0] for a,b in zip(keys,keys[1:])))

    def test_reject_duration_and_missing_clip(self):
        bad=copy.deepcopy(self.plan);bad['shot_phrase'][0]['frames']+=1
        with self.assertRaisesRegex(ValueError,'LENGTH_MISMATCH'): module.validate(bad)
        bad=copy.deepcopy(self.plan);bad['shot_phrase'][0]['clip']='missing'
        with self.assertRaisesRegex(ValueError,'CLIP_MISSING'): module.validate(bad)

    def test_second_pass_is_explicit_edit_not_new_simulation(self):
        self.assertEqual(sorted(self.plan['second_phrase_order']),list(range(12)))
        self.assertIn('EDITING',self.plan['presentation_limits'])
        self.assertEqual(self.plan['audio']['speech_verdict'],'REQUIRES_LISTENING_REVIEW')
        for slot,index in enumerate(self.plan['second_phrase_order']):
            self.assertLessEqual(self.plan['shot_phrase'][index]['source_start']+
                self.plan['shot_phrase'][slot]['frames']/60,4.6)


if __name__=='__main__': unittest.main()
