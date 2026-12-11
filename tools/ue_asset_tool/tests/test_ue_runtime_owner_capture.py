"""Cheap fail-closed owner capture gates, NOT a UE runtime/parity claim."""
import base64
import copy
import gzip
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from ue_runtime_owner_capture import owner_manifest,source_scenario,validate_owner_result,compact_trace
from ue_runtime_capture_native_v1 import OWNER_CPP, OWNER_HEADER
from submit_ue_runtime_capture_v1 import bundle

BASE=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1')
DONORS=BASE.parents[1]


class OwnerCaptureContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest=owner_manifest(BASE,DONORS)
        cls.scenario=cls.manifest['scenarios'][0]

    def valid_result(self):
        source=[];tracks=[];traces={}
        for expected in self.scenario['components']:
            actual=dict(name=expected['name'],class_='/Script/Test.'+expected['class'])
            actual['class']=actual.pop('class_')
            actual['attach_parent_name']=expected['parent_name'] or 'None'
            actual['relative_pose']=copy.deepcopy(expected['relative_pose'])
            if expected['class']=='NiagaraComponent':
                actual['system']=expected['asset']
                identity='component_%04d'%len(tracks)
                tracks.append(dict(name=expected['name'],root_actor_component=True,
                    system=expected['asset'],instance_id=identity,active_observed=True,
                    particle_samples=50,native_cache_chunks=2))
                traces[identity]=dict(steps=self.scenario['frames'],issues=[])
            source.append(actual)
        return dict(actor_class=self.scenario['actor_class'],status='OWNER_STATE_CAPTURED_NOT_VISUAL_PARITY',
            source_components_before_beginplay=source,component_tracks=tracks,
            shared_steps=self.scenario['frames'],failures=[]),dict(pass_=True,shared_steps=30),traces

    def gate(self,result,early,traces):
        early=dict(early);early['pass']=early.pop('pass_')
        return validate_owner_result(self.scenario,result,early,traces)

    def test_saved_source_manifest_preserves_nine_instances_three_decals_and_all_roots(self):
        components=self.scenario['components']
        niagara=[row for row in components if row['class']=='NiagaraComponent']
        self.assertEqual(len(niagara),9)
        self.assertEqual(len(set(row['asset'] for row in niagara)),5)
        self.assertEqual(sum(row['class']=='DecalComponent' for row in components),3)
        self.assertEqual(len(self.manifest['original_roots']),50)
        self.assertEqual(next(row for row in niagara if row['name']=='PS_BarBar_Ultimate_Chain_Shield')['relative_pose']['translation_cm'],[0.,0.,400.])
        self.assertEqual(self.scenario['trigger'],'SOURCE_BEGINPLAY')
        self.assertEqual(self.scenario['input_file']['sha256'],self.scenario['source']['sha256'])

    def test_beginplay_name_without_selected_execution_route_is_rejected(self):
        plan=json.loads((DONORS/'translated/warrior/owner_components/BP_BarBar_Skill_Ultimate.actor_plan.json').read_text())
        binding=next(row for row in json.loads((DONORS/'translated/warrior/owner_execution_routes.json').read_text())['bindings'] if row['owner']==plan['source']['package'])
        binding=copy.deepcopy(binding);binding['routes']=[]
        with self.assertRaisesRegex(ValueError,'BEGINPLAY_TRIGGER'):
            source_scenario(plan,binding)

    def test_reference_bundle_uses_original_owner_and_distinct_receipt_scope(self):
        source,receipt=bundle(source_owner=True)
        compile(source,'owner_cloud_bundle','exec')
        self.assertEqual(receipt['slug'],'illuman8/solum-source-owner-synchronized-capture')
        self.assertNotIn('-nullrhi',source)
        self.assertIn('SOURCE_BLUEPRINT_HASH_MISMATCH_BEFORE_RUN',source)
        self.assertIn('STOP_BULK_AFTER_FAILED_OWNER_CANARY_KEEP_RECEIPTS',source)
        self.assertIn('unreal.load_class(None',source)
        self.assertIn('capture_owner_runtime',source)
        self.assertIn('CaptureOwnerRuntime',OWNER_HEADER)
        with self.assertRaisesRegex(ValueError,'CANNOT_RETRY'):
            bundle(diagnostic_limit=1,source_owner=True)

    def test_old_isolated_bundle_does_not_declare_unlinked_owner_function(self):
        source,_=bundle()
        self.assertNotIn('static FString CaptureOwnerRuntime',source)

    def test_one_world_tick_no_manual_source_activation_or_seed_override(self):
        self.assertEqual(OWNER_CPP.count('World->Tick(LEVELTICK_All,DeltaSeconds)'),1)
        self.assertIn('World->SpawnActor<AActor>(ActorClass,FTransform::Identity)',OWNER_CPP)
        self.assertNotIn('NewObject<UNiagaraComponent>',OWNER_CPP)
        for operation in ('->Activate(', '->Deactivate(', '->SetForceSolo(', '->SetRandomSeedOffset('):
            self.assertNotIn(operation,OWNER_CPP)
        self.assertIn('TWeakObjectPtr<UNiagaraComponent>',OWNER_CPP)
        self.assertIn('Discover(Step);',OWNER_CPP)
        self.assertLess(OWNER_CPP.index('Phase(TEXT("SOURCE_ACTOR_SPAWN"))'),OWNER_CPP.index('Phase(TEXT("WORLD_BEGIN_PLAY"))'))
        loop=OWNER_CPP.split('for (int32 Step=0;')[1]
        self.assertLess(loop.index('Capture->CaptureScene()'),loop.index('->FlushAndWait_GameThread()'))
        self.assertLess(loop.index('->FlushAndWait_GameThread()'),loop.index('SolumOwnerCapture::ReadFrame'))

    def test_gate_requires_same_components_not_just_positive_total_particles(self):
        result,early,traces=self.valid_result()
        self.assertEqual(self.gate(result,early,traces)['status'],'PASS_OWNER_RECORDING_NOT_VISUAL_PARITY')
        result['component_tracks']=result['component_tracks'][1:]
        self.assertEqual(self.gate(result,early,traces)['status'],'FAIL_OWNER_RECORDING')

    def test_gate_rejects_wrong_asset_hidden_by_matching_component_name(self):
        result,early,traces=self.valid_result()
        next(row for row in result['source_components_before_beginplay'] if 'system' in row)['system']='wrong'
        self.assertTrue(any(issue.startswith('SOURCE_COMPONENT_ASSET') for issue in self.gate(result,early,traces)['issues']))

    def test_gate_rejects_duplicate_instance_ids_and_unobserved_activation(self):
        result,early,traces=self.valid_result()
        result['component_tracks'][1]['instance_id']=result['component_tracks'][0]['instance_id']
        result['component_tracks'][0]['active_observed']=False
        issues=self.gate(result,early,traces)['issues']
        self.assertIn('DUPLICATE_CAPTURE_INSTANCE_ID',issues)
        self.assertTrue(any('ACTIVATION' in issue for issue in issues))

    def test_gate_rejects_missing_early_canary_and_partial_timeline(self):
        result,early,traces=self.valid_result()
        early['pass_']=False;result['shared_steps']=30
        self.assertIn('EARLY_OWNER_CANARY_FAILED_OR_MISSING',self.gate(result,early,traces)['issues'])
        self.assertIn('SHARED_TIMELINE_INCOMPLETE',self.gate(result,early,traces)['issues'])

    def test_gate_rejects_collapsed_hierarchy_and_origin_instead_of_shield_height(self):
        result,early,traces=self.valid_result()
        shield=next(row for row in result['source_components_before_beginplay'] if row['name']=='PS_BarBar_Ultimate_Chain_Shield')
        shield['attach_parent_name']='wrong';shield['relative_pose']['translation_cm']=[0.,0.,0.]
        issues=self.gate(result,early,traces)['issues']
        self.assertTrue(any('SOURCE_COMPONENT_PARENT' in issue for issue in issues))
        self.assertTrue(any('SOURCE_COMPONENT_INITIAL_POSE' in issue for issue in issues))

    def test_trace_roundtrip_and_typed_payload_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'frames.jsonl'
            attr=dict(name='Particles.Position',float_components=1,half_components=0,int_components=0,
                      float32_le_aos_base64=base64.b64encode(b'\x00'*4).decode(),
                      float16_le_aos_base64='',int32_le_aos_base64='',shape_valid=True)
            row=dict(step=0,emitters=[dict(emitter_index=0,instances=1,attributes=[attr])])
            path.write_text(json.dumps(row)+'\n')
            audit=compact_trace(path,1)
            self.assertFalse(path.exists());self.assertEqual(audit['issues'],[])
            self.assertEqual(json.loads(gzip.open(str(path)+'.gz','rt').read()),row)
            attr['float32_le_aos_base64']='';row['step']=2
            path.write_text(json.dumps(row)+'\n')
            audit=compact_trace(path,1)
            self.assertIn('TYPED_PAYLOAD_SIZE',audit['issues'])
            self.assertIn('NONCONTIGUOUS_SHARED_STEP',audit['issues'])

    def test_source_state_and_unknown_context_are_independent(self):
        result,early,traces=self.valid_result()
        gate=self.gate(result,early,traces)
        self.assertEqual(gate['visual_parity'],'NOT_TESTED')
        self.assertTrue(gate['external_context'])
        self.assertIn('BOUNDED_SOURCE_OWNER_WINDOW',OWNER_CPP)
        self.assertIn('same_source_tick_as_last_capture',OWNER_CPP)

    def test_late_spawned_component_retains_global_clock_not_a_new_time_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'frames.jsonl'
            path.write_text(json.dumps(dict(step=90,world_time=91/60,emitters=[]))+'\n')
            audit=compact_trace(path,1,1/60,start_step=90)
            self.assertEqual(audit['issues'],[])
            self.assertEqual(audit['first_step'],90)


if __name__=='__main__':unittest.main()
