import copy,json,unittest
from vfx_visual_temporal import admit
from vfx_visual_observation import ObservationError
FRAMES=[dict(sha256='a'*64,time_s=.3),dict(sha256='b'*64,time_s=1.8)]
BASE=dict(camera=dict(assessment='UNKNOWN',reason='sparse frames'),layers=[dict(role='smoke',representation='particles',appearance='cloud',frames=[0,1],phases=[dict(label='expansion',first_frame=0,last_frame=1)])],motion=[dict(frames=[0,1],description='cloud changes',confounds=['camera','sparse timing'])],unknowns=['depth'])
def run(value,frames=FRAMES):return admit(json.dumps(value),frames=frames,video_sha256='c'*64,model='fixture',revision='d'*40)
class TemporalTests(unittest.TestCase):
    def test_proposals_not_recovered_state(self):
        d=run(BASE);self.assertFalse(d['construction_authorized']);self.assertIn('NO_WORLD',d['motion_space'])
    def test_missing_confounds_are_unknown_not_camera_clearance(self):
        value=copy.deepcopy(BASE);del value['motion'][0]['confounds']
        d=run(value);self.assertEqual(len(d['admission_warnings']),1)
        self.assertIn('NOT_VERIFIED',d['proposals']['motion'][0]['confounds'][0])
    def test_invalid_phase_and_unknown_code_fields_reject(self):
        for field,value in [('last_frame',2),('last_frame',True),('first_frame',-1)]:
            bad=copy.deepcopy(BASE);bad['layers'][0]['phases'][0][field]=value
            with self.assertRaises(ObservationError):run(bad)
        bad=copy.deepcopy(BASE);bad['code']='execute'
        with self.assertRaises(ObservationError):run(bad)
    def test_invalid_clock_and_duplicate_frames_reject(self):
        for time in (float('nan'),.3,True):
            frames=copy.deepcopy(FRAMES);frames[1]['time_s']=time
            with self.assertRaises(ObservationError):run(BASE,frames)
        bad=copy.deepcopy(BASE);bad['layers'][0]['frames']=[0,0]
        with self.assertRaises(ObservationError):run(bad)
if __name__=='__main__':unittest.main()
