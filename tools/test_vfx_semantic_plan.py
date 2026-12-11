import copy,json,tempfile,unittest
from contextlib import contextmanager
from pathlib import Path
from PIL import Image
from vfx_semantic_plan import admit,cook,PlanError,digest

def fixture():
    program=dict(schema='solum.vfx.construction/v1',revision=0,
        scene=dict(schema='vfx.recipe/v0',seed=71,aspect=1.5,duration=3,
            camera=dict(position=[4,-7,3],target=[0,0,1]),lights=[],
            materials=dict(body=dict(surface_model='unlit',emission=1,
                sprite=dict(fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),over_life={},blend='alpha')))),
        anchors=[dict(id='root',position=[0,0,1])],
        phases=[dict(id='active',start=0,end=3,provenance='UNIT_TEST_DESIGN_NOT_SOURCE_RECOVERY')],
        layers=[dict(id='body',role='arbitrary_user_role',anchor='root',phase='active',provenance='UNIT_TEST',
            node=dict(op='scatter',shape='sprite',count=3,materials=['body'],distribution='box',
                spread=[.1,.1,.1],size=.7,motion=dict(birth=[0,.2],life=.8,velocity=[0,0,.2])))],
        provenance=dict(planner='UNIT_TEST'))
    job=dict(id='shape',kind='MASK_STACK',material='body',size=[32,32],rgb=[80,190,230],
        stack=dict(schema='solum.vfx.mask-stack/v2',layers=[dict(path=dict(points=[[.2,.2],[.8,.2],[.8,.8],[.2,.8]],closed=True),feather=1)]))
    return dict(program=program,resource_jobs=[job],assumptions=['chosen world scale'],unknowns=['source depth unavailable'])
@contextmanager
def scope(root,resources):yield
class SemanticPlanTests(unittest.TestCase):
    def test_trusted_path_producer_lineage_is_saved_not_only_import_evidence(self):
        plan=admit(json.dumps(fixture()),analysis_sha256='a'*64)
        metadata=dict(generator='solum.parallel-transport-path/v1',coefficients_source_sha256='b'*64)
        def lower(_):
            return dict(provenance=dict(construction=dict(input_provenance={}))),dict(path_preparation=metadata)
        with tempfile.TemporaryDirectory() as folder:
            result=cook(plan,Path(folder)/'out',lowerer=lower,resource_scope=scope)
            self.assertEqual(result['program']['provenance']['path_preparation'],metadata)
            self.assertEqual(result['recipe']['provenance']['construction']['input_provenance']['path_preparation'],metadata)
            self.assertNotIn('path_preparation',plan['proposal']['program']['provenance'])
    def test_model_cannot_erase_inherited_unknowns_or_turn_floor_into_effect(self):
        evidence=json.dumps(dict(schema='solum.vfx.visual-analysis/v1',construction_authorized=False,
            state='PROPOSAL_EVIDENCE_ONLY',unknowns=['depth unknown'],opacity=dict(state='UNAVAILABLE'),
            temporal_proposal=dict(proposals=dict(unknowns=['late phase unknown']),unclaimed_frames=[3])))
        p=fixture();p['unknowns']=[]
        plan=admit(json.dumps(p),analysis_json=evidence,analysis_sha256=digest(evidence.encode()))
        self.assertIn('depth unknown',plan['source_unknowns']);self.assertIn('late phase unknown',plan['source_unknowns'])
        with self.assertRaises(PlanError):admit(json.dumps(p),analysis_json=evidence,analysis_sha256='a'*64)
        p['program']['scene']['ground']={'material':'body'}
        with self.assertRaises(PlanError):admit(json.dumps(p),analysis_sha256='a'*64)
    def test_existing_generators_bound_and_atomic_publish(self):
        raw=fixture();original=copy.deepcopy(raw);plan=admit(json.dumps(raw),analysis_sha256='a'*64)
        def lower(source):
            self.assertIn('resource_jobs',source['provenance'])
            return dict(schema='test_recipe'),dict(status='TEST_LOWERER_NOT_NATIVE')
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'result';result=cook(plan,out,lowerer=lower,resource_scope=scope)
            tex=result['program']['scene']['materials']['body']['sprite']['resource']
            with Image.open(out/tex['path']) as im:
                self.assertEqual(im.getpixel((16,16)),(80,190,230,255));self.assertEqual(im.getpixel((0,0))[3],0)
            self.assertEqual(raw,original);self.assertTrue((out/'program.json').is_file())
            with self.assertRaises(PlanError):cook(plan,out,lowerer=lower,resource_scope=scope)
    def test_native_rejection_never_publishes_and_keeps_cause(self):
        plan=admit(json.dumps(fixture()),analysis_sha256='a'*64)
        def reject(_):raise ValueError('SOURCE_PHASE_INVALID')
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'result'
            with self.assertRaises(PlanError) as error:cook(plan,out,lowerer=reject,resource_scope=scope)
            self.assertFalse(out.exists());self.assertIn('SOURCE_PHASE_INVALID',error.exception.receipt['ACTUAL'])
    def test_complex_ml_resource_not_replaced_with_polygon(self):
        p=fixture();p['resource_jobs']=[dict(id='detail',kind='COHERENT_RGBA_ML',material='body',description='coherent detailed smoke',temporal=True)]
        plan=admit(json.dumps(p),analysis_sha256='a'*64)
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'result'
            with self.assertRaisesRegex(PlanError,'COHERENT_RGBA_PROVIDER_NOT_CONNECTED'):cook(plan,out,lowerer=lambda _:self.fail(),resource_scope=scope)
            self.assertFalse(out.exists())
    def test_paths_code_unbound_jobs_and_oversized_reject(self):
        variants=[]
        p=fixture();p['program']['scene']['materials']['body']['sprite']['resource']={'path':'/private'};variants.append(p)
        p=fixture();p['resource_jobs'][0]['stack']['layers']=[dict(file='../external.png')];variants.append(p)
        p=fixture();p['resource_jobs'][0]['size']=[True,32];variants.append(p)
        p=fixture();p['resource_jobs']=[];variants.append(p)
        p=fixture();p['code']='run';variants.append(p)
        p=fixture();p['resource_jobs']*=2;variants.append(p)
        for p in variants:
            with self.assertRaises(PlanError):admit(json.dumps(p),analysis_sha256='a'*64)
    def test_mutated_admitted_plan_rechecked(self):
        plan=admit(json.dumps(fixture()),analysis_sha256='a'*64)
        plan['proposal']['resource_jobs'][0]['stack']['layers']=[dict(file='/secret')]
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(PlanError):cook(plan,Path(t)/'out',lowerer=lambda _:self.fail(),resource_scope=scope)
    def test_overflow_number_and_escaped_invalid_unicode_reject_before_cook(self):
        raw=json.dumps(fixture()).replace('"duration": 3','"duration": 1e309')
        with self.assertRaises(PlanError):admit(raw,analysis_sha256='a'*64)
        p=fixture();p['assumptions']=['\ud800']
        with self.assertRaises(PlanError):admit(json.dumps(p),analysis_sha256='a'*64)
    def test_malformed_native_derived_packets_never_publish(self):
        plan=admit(json.dumps(fixture()),analysis_sha256='a'*64)
        variants=[[],[dict(layer='body',material='body',particles=3,packet_hex='00',base_mesh_hex='00',
            position_space='SOLUM_Y_UP_METRES_FROM_AUTHORED_Z_UP',packet_kind='PARTICLE_BIRTHS')]]
        for batches in variants:
            report=dict(generator='solum.pcg32-plane-sprite/v1',prepared_batches=batches)
            before=copy.deepcopy(report)
            with tempfile.TemporaryDirectory() as t:
                out=Path(t)/'out'
                with self.assertRaises(PlanError):
                    cook(plan,out,lowerer=lambda _:({},report),resource_scope=scope)
                self.assertFalse(out.exists());self.assertEqual(report,before)
if __name__=='__main__':unittest.main()
