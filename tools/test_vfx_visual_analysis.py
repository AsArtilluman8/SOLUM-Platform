import copy,json,tempfile,unittest
from pathlib import Path
from PIL import Image
from vfx_visual_input import prepare,sha,ObservationError
from vfx_visual_analysis import analyze,analyze_temporal
def fixture(root):
    a=root/'a.png';b=root/'b.png'
    Image.new('RGB',(16,16),(30,40,50)).save(a);Image.new('RGB',(16,16),(80,20,50)).save(b)
    response=dict(decision='ACCEPT',summary='fire smoke or mesh effect',effect_bbox=[0,0,1,1],
        observed=['expanding flame'],context_objects=['floor'],
        proposed_layers=[dict(role='body',representation='swept_surface',reason='proposal not recovered mesh')],unknowns=['depth','opacity','velocity'])
    package=root/'input';prepare(a,json.dumps(response),model='fixture',revision='a'*40,output=package)
    rows=[dict(path=a,sha256=sha(a.read_bytes()),time_s=1,shot='a'),dict(path=b,sha256=sha(b.read_bytes()),time_s=2,shot='a')]
    return package,rows
class AnalysisTests(unittest.TestCase):
    def test_temporal_provider_uses_same_consumer_without_world_velocity(self):
        with tempfile.TemporaryDirectory() as t:
            p,rows=fixture(Path(t))
            from test_vfx_visual_temporal import BASE
            d=analyze_temporal(p,samples=rows,video_sha256='b'*64,raw_temporal=json.dumps(BASE),model='fixture',revision='a'*40)
            self.assertTrue(d['phase_hypotheses']);self.assertFalse(d['construction_authorized'])
            self.assertEqual(d['phase_hypotheses'][0]['first_sample_s'],1)
            self.assertEqual(d['temporal_proposal']['motion_space'],'DISPLAY_ONLY_NO_WORLD_VELOCITY')
    def test_single_image_keeps_guesses_and_unknowns(self):
        with tempfile.TemporaryDirectory() as t:
            p,rows=fixture(Path(t));d=analyze(p)
            self.assertEqual(d['time_provenance'],'SINGLE_IMAGE_NO_TIME');self.assertEqual(d['intervals'],[])
            self.assertFalse(d['construction_authorized']);self.assertEqual(d['hidden_3d'],'UNAVAILABLE')
            self.assertIn('NOT_PIXEL',d['appearance_claims'][0]['authority']);self.assertEqual(d['opacity']['state'],'UNAVAILABLE')
    def test_same_shot_changes_not_velocity_or_source_spawn(self):
        with tempfile.TemporaryDirectory() as t:
            p,rows=fixture(Path(t));d=analyze(p,samples=rows,video_sha256='b'*64)
            interval=d['intervals'][0];self.assertGreater(interval['mean_absolute_display_change'],0)
            self.assertEqual(interval['particle_velocity'],'UNAVAILABLE');self.assertFalse(d['phase_hypotheses'])
    def test_cut_and_unknown_camera_withhold_temporal_measurements(self):
        with tempfile.TemporaryDirectory() as t:
            p,rows=fixture(Path(t))
            for shot in ('different',None):
                rows[1]['shot']=shot;d=analyze(p,samples=rows,video_sha256='b'*64)
                self.assertIsNone(d['intervals'][0]['mean_absolute_display_change'])
                self.assertTrue(d['intervals'][0]['state'].startswith('WITHHELD'))
    def test_hash_clock_source_and_budget_reject(self):
        with tempfile.TemporaryDirectory() as t:
            p,rows=fixture(Path(t))
            for field,value in [('time_s',float('nan')),('time_s',0),('time_s',True),('sha256','f'*64)]:
                bad=copy.deepcopy(rows);bad[1][field]=value
                with self.assertRaises(ObservationError):analyze(p,samples=bad,video_sha256='b'*64)
            with self.assertRaises(ObservationError):analyze(p,samples=rows[1:],video_sha256='b'*64)
            with self.assertRaises(ObservationError):analyze(p,samples=rows*9,video_sha256='b'*64)
if __name__=='__main__':unittest.main()
