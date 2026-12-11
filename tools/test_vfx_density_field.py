import copy,json,tempfile,unittest
from pathlib import Path
from unittest import mock
import numpy as np
from vfx_density_field import generate,validate,prepare,VERSION
from vfx_semantic_plan import admit,cook,PlanError
from test_vfx_semantic_plan import fixture,scope

def spec():
    return dict(schema=VERSION,size=[64,64],seed=71,rgb=[170,130,100],frequency=3,
        octaves=4,roughness=.55,envelope='radial',radius=.92,feather=.28,threshold=.12,contrast=1.1)

class DensityFieldTests(unittest.TestCase):
    def test_seeded_nonflat_straight_alpha_soft_support(self):
        s=spec();a=np.asarray(generate(s));b=np.asarray(generate(copy.deepcopy(s)))
        self.assertTrue(np.array_equal(a,b));self.assertTrue(np.all(a[:,:,:3]==s['rgb']))
        self.assertEqual(int(a[0,:,3].sum()+a[-1,:,3].sum()+a[:,0,3].sum()+a[:,-1,3].sum()),0)
        self.assertGreater(len(np.unique(a[:,:,3])),80)
        s['seed']+=1;self.assertFalse(np.array_equal(a,np.asarray(generate(s))))

    def test_ring_has_empty_center_and_coverage_is_not_a_square(self):
        s=spec();s.update(envelope='ring',radius=.6,feather=.12)
        a=np.asarray(generate(s))[:,:,3]
        self.assertEqual(int(a[32,32]),0);self.assertGreater(int(a.max()),30)
        self.assertEqual(int(a[0].sum()),0)

    def test_bounds_nonfinite_and_untrusted_fields_reject(self):
        for key,value in [('seed',True),('size',[4096,4096]),('octaves',7),('frequency',float('nan')),
                          ('roughness',float('inf')),('envelope','file'),('rgb',[1,2,999]),
                          ('threshold',1),('feather',0),('extra','/private')]:
            s=spec();s[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate(s)

    def test_empty_density_does_not_publish_a_silent_invisible_resource(self):
        s=spec();s.update(threshold=.95,contrast=8)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'empty.png'
            with self.assertRaisesRegex(ValueError,'DENSITY_FIELD_EMPTY_ALPHA'):prepare(s,path)
            self.assertFalse(path.exists())

    def test_job_uses_existing_atomic_cook_and_persists_source(self):
        p=fixture();s=spec();p['resource_jobs']=[dict(id='density',kind='DENSITY_FIELD',material='body',field=s)]
        plan=admit(json.dumps(p),analysis_sha256='a'*64)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'effect';result=cook(plan,root,lowerer=lambda _:({},{}),resource_scope=scope)
            saved=json.loads((root/'resource_jobs.json').read_text())[0]
            self.assertEqual(saved['preparation']['parameters'],s)
            self.assertEqual(saved['preparation']['alpha_mode'],'straight')
            self.assertEqual(result['program']['provenance']['resource_jobs'][0]['field'],s)
            with self.assertRaises(PlanError):cook(plan,root,lowerer=lambda _:({},{}),resource_scope=scope)
            other=Path(folder)/'failed'
            with mock.patch('vfx_density_field.prepare',side_effect=ValueError('CONTROLLED_GENERATOR_FAILURE')):
                with self.assertRaisesRegex(PlanError,'DENSITY_RESOURCE_GENERATION_FAILED'):
                    cook(plan,other,lowerer=lambda _:({},{}),resource_scope=scope)
            self.assertFalse(other.exists())

    def test_typed_authoring_selects_same_job_not_a_second_resource_truth(self):
        from test_vfx_design_intent import fixture as intent_fixture
        from vfx_design_intent import build
        raw=intent_fixture();raw['layers']=raw['layers'][:1]
        raw['layers'][0]['resource']=dict(kind='procedural_field',field=spec())
        job=build(json.dumps(raw),analysis_sha256='a'*64)['proposal']['resource_jobs'][0]
        self.assertEqual(job,dict(id='j0',kind='DENSITY_FIELD',material='m0',field=spec()))

if __name__=='__main__':
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromNames([
        '__main__.DensityFieldTests','test_vfx_semantic_plan','test_vfx_design_intent']))
    raise SystemExit(0 if unittest.TextTestRunner().run(suite).wasSuccessful() else 1)
