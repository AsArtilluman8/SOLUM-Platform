import unittest,json
from vfx_visual_observation import admit_response,ObservationError
def sample():return dict(decision='ACCEPT',summary='luminous form',effect_bbox=[.1,.2,.8,.9],context_objects=['floor'],
    observed=['orange glow'],proposed_layers=[dict(role='primary',representation='particles',reason='visible dispersed luminous elements')],unknowns=['depth'])
def admit(d):return admit_response(json.dumps(d),input_sha256='a'*64,model='test/model',revision='b'*40)
class ObservationTests(unittest.TestCase):
    def test_accept_is_proposal_not_execution(self):
        d=admit(sample());self.assertEqual(d['state'],'PROPOSAL_ONLY');self.assertTrue(d['construction_candidates'])
        self.assertEqual(d['temporal_evidence'],'NOT_AVAILABLE_SINGLE_IMAGE')
    def test_uncertain_background_cannot_create_decal(self):
        d=sample();d['decision']='NEEDS_REGION';d['proposed_layers'][0]['representation']='decal'
        r=admit(d);self.assertFalse(r['construction_candidates']);self.assertTrue(r['withheld_candidates']);self.assertEqual(r['state'],'WAIT_FOR_REGION')
    def test_unknown_fields_code_and_capabilities_reject(self):
        for key,value in (('code','exec()'),('rights','REDISTRIBUTABLE'),('url','https://invalid')):
            d=sample();d[key]=value
            with self.assertRaises(ObservationError):admit(d)
        d=sample();d['proposed_layers'][0]['representation']='arbitrary_shader'
        with self.assertRaisesRegex(ObservationError,'LAYER_CAPABILITY'):admit(d)
    def test_bounds_and_reject_consistency(self):
        for box in ([.9,0,.1,1],[0,0,float('nan'),1],[True,0,1,1]):
            d=sample();d['effect_bbox']=box
            with self.assertRaises(ObservationError):admit(d)
        d=sample();d['decision']='REJECT_HIGH_CONFIDENCE'
        with self.assertRaisesRegex(ObservationError,'REJECT_CONTRADICTION'):admit(d)
    def test_duplicates_fences_and_identity_reject(self):
        for raw in ('{"decision":1,"decision":2}','```json\n{}\n```'):
            with self.assertRaises(ObservationError):admit_response(raw,input_sha256='a'*64,model='test/model',revision='b'*40)
        with self.assertRaisesRegex(ObservationError,'INPUT_HASH'):admit_response('{}',input_sha256='bad',model='test/model',revision='b'*40)
    def test_untrusted_types_and_unicode_fail_with_owner_receipt(self):
        d=sample();d['proposed_layers'][0]['representation']=[]
        with self.assertRaisesRegex(ObservationError,'LAYER_CAPABILITY'):admit(d)
        d=sample();d['summary']='\ud800'
        with self.assertRaisesRegex(ObservationError,'TEXT_BUDGET'):admit(d)
        with self.assertRaisesRegex(ObservationError,'INVALID_UNICODE'):
            admit_response('\ud800',input_sha256='a'*64,model='test/model',revision='b'*40)
if __name__=='__main__':unittest.main()
