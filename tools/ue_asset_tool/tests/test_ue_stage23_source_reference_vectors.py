"""Golden source boundaries, not runtime/pixel certification."""
import copy
import json
from pathlib import Path
import sys
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
sys.path.insert(0,str(SCRIPTS.parent/'src'))
import ue_stage23_source_reference_vectors as vectors
from ueassettool.effect_semantic_gap import source_transfer_contracts


class SourceReferenceVectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
        if not p.is_file():raise unittest.SkipTest('exact saved source required')
        cls.data=json.loads(p.read_bytes());cls.repo=SCRIPTS.parents[2]
        cls.packet=vectors.build(cls.data,cls.repo)

    def test_source_inputs_and_non_runtime_scope_explicit(self):
        self.assertEqual(len(self.packet['vectors']),69)
        self.assertEqual(self.packet['runtime_test'],'NOT_RUN')
        self.assertFalse(self.packet['complete_transfer_vectors'])
        self.assertEqual(self.packet['covered_families'],[
            'LIFECYCLE_SCHEDULER','MATERIAL_PROGRAM','NATIVE_DATA',
            'OWNER_WORLD','PARTICLE_PROGRAM','RENDERER_RESOURCES'])

    def test_native_curve_clamps_and_interpolates_source_lut(self):
        rows=[r for r in self.packet['vectors'] if r['reference'].endswith('.lut_reference') and r['inputs']['args'][1]==1]
        self.assertEqual([r['expected'] for r in rows[:6]],[[0.],[0.],[2.],[4.],[2.],[2.]])
        self.assertEqual([r['expected'] for r in rows[6:]],[[0.],[0.],[2.],[4.],[2.],[2.]])
        color=[r for r in self.packet['vectors'] if r['reference'].endswith('.color_lut_reference')]
        self.assertEqual([r['expected'] for r in color],[[1.,1.5,2.,.75],[1.,1.5,2.,.75]])

    def test_vector_field_wrap_and_clamp_do_not_change_fraction(self):
        rows=[r for r in self.packet['vectors'] if r['reference'].endswith('.sample_stencil')]
        self.assertEqual(rows[0]['expected'],[[0,0,0],[0,0,0],[.5,.5,.5]])
        self.assertEqual(rows[1]['expected'],[[3,3,3],[0,0,0],[.5,.5,.5]])

    def test_dynamic_masks_and_erosion_equality_are_not_guessed(self):
        dynamic=[r for r in self.packet['vectors'] if r['reference'].endswith('.dynamic_parameter')]
        self.assertEqual([r['expected'] for r in dynamic],[[.4,.2,.8,1.],[1.,1.,1.,1.],[1.,1.,1.,1.]])
        erosion=[r for r in self.packet['vectors'] if r['reference'].endswith('.material_if')]
        self.assertEqual([r['expected'] for r in erosion],[1.,0.,0.])

    def test_missing_native_binding_rejects_instead_of_using_adjacent_proof(self):
        data=copy.deepcopy(self.data)
        key='COMPILED_EXTERNAL_FUNCTION::SampleCurve'
        data['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][vectors.owner.VERSION]['writer']='other'
        with self.assertRaisesRegex(ValueError,'SOURCE_BINDING_MISSING:lut_reference'):
            vectors.build(data,self.repo)

    def test_timeline_equality_is_not_finished_and_terminal_update_precedes_finish(self):
        rows=[r for r in self.packet['vectors'] if r['reference'].endswith('.timeline_step_reference')]
        self.assertNotIn('FINISHED',rows[0]['expected']['callbacks'])
        self.assertEqual(rows[1]['expected']['callbacks'][-2:],['UPDATE','FINISHED'])
        self.assertFalse(rows[1]['expected']['playing'])

    def test_rejected_probability_still_consumes_fractional_credit(self):
        row=next(r for r in self.packet['vectors'] if r['inputs']['kwargs'].get('use_probability'))
        self.assertEqual(row['expected']['count'],0)
        self.assertEqual(row['expected']['local_spawn_count'],5)
        self.assertEqual(row['expected']['remainder'],.25)

    def test_source_revision_proof_missing_does_not_create_vectors(self):
        data=copy.deepcopy(self.data)
        data['stage2_active_dependency_worklist']['items'][vectors.spawn.ITEM]['control']['version_proofs'][vectors.owner.VERSION]['ue_rule']='UNASSESSED'
        with self.assertRaisesRegex(ValueError,'SOURCE_RULE_NOT_PROVEN'):vectors.build(data,self.repo)

    def test_json_roundtrip_retains_bounded_inputs_outputs_and_provenance(self):
        self.assertEqual(json.loads(json.dumps(self.packet)),self.packet)
        self.assertTrue(all(r['source_proofs'] for r in self.packet['vectors']))
        self.assertTrue(all(len(h)==64 for h in self.packet['helper_sha256'].values()))

    def test_scoped_transfer_accounts_for_all_warrior_source_links(self):
        packet=source_transfer_contracts(self.data,self.repo,self.packet,
            pack='Warrior',source_version=vectors.owner.VERSION)
        self.assertEqual(len(packet['contracts']),496)
        self.assertEqual(packet['mapped_links'],5419)
        self.assertEqual(len(packet['per_effect']),28)
        self.assertTrue(all(e['source_links']==e['transfer_links'] for e in packet['per_effect'].values()))
        self.assertEqual(packet['gate24'],'PASS_SCOPED_PREINTEGRATION_NOT_RUNTIME')
        self.assertEqual(packet['runtime_execution'],'NOT_RUN')
        self.assertFalse(packet['global_all50_closed'])
        self.assertTrue(all(len(c['transfer']['required_ports'])==13 for c in packet['contracts']))

    def test_edited_reference_output_does_not_certify_a_transfer(self):
        packet=copy.deepcopy(self.packet);packet['vectors'][0]['expected']['count']+=1
        with self.assertRaisesRegex(ValueError,'REFERENCE_VECTORS_CHANGED'):
            source_transfer_contracts(self.data,self.repo,packet,
                pack='Warrior',source_version=vectors.owner.VERSION)

    def test_portal_scope_cannot_borrow_warrior_certificate(self):
        with self.assertRaisesRegex(ValueError,'SCOPE_EMPTY'):
            source_transfer_contracts(self.data,self.repo,self.packet,
                pack='Portal',source_version=vectors.owner.VERSION)


if __name__=='__main__':unittest.main()
