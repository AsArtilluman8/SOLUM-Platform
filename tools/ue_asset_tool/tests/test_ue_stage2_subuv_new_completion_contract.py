import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_subuv_new_completion_contract as subject


class SourceAlgebraTests(unittest.TestCase):
    def test_positive_endpoint_hold_and_negative_reverse(self):
        for q,expected in ((0.,0.),(1.,1.),(2.,1.),(-1.,0.),(-1.25,.75)):
            self.assertEqual(subject.endpoint_phase(q),expected)
        self.assertEqual(subject.linear_reference(2.,5.,1.,use_start=True),5.)
        self.assertEqual(subject.linear_reference(5.,2.,.25,use_end=True),4.25)

    def test_unbounded_linear_source_compensation_not_fract(self):
        self.assertEqual(subject.linear_reference(0.,63.,2.),127.)
        self.assertEqual(subject.linear_reference(0.,63.,-1.),-64.)
        self.assertEqual(subject.linear_reference(0.,0.,.5),0.)

    def test_infinite_no_wrap_state_and_offset_once(self):
        self.assertEqual(subject.loop_state_reference(16384.,True,999.,1.,2.,1./63.,'loops'),16386.)
        self.assertEqual(subject.loop_state_reference(0.,False,3.,.5,8.,.25,'frames'),4.)
        self.assertEqual(subject.loop_state_reference(4.,True,3.,.5,8.,.25,'frames',.5),4.5)
        self.assertEqual(subject.infinite_reference(0.,63.,2.),126.)

    def test_infinite_clamp_blend_epsilon_and_start_end_distinct(self):
        self.assertEqual(subject.infinite_reference(0.,63.,2.,clamp=True),63.)
        self.assertAlmostEqual(subject.infinite_reference(0.,63.,2.,clamp=True,blend=True),63.*.999990)
        self.assertAlmostEqual(subject.infinite_reference(2.,5.,10.,clamp=True,blend=True,use_end=True),4.999970)
        # Negative boundary is offset by its absolute magnitude*fractional.
        self.assertEqual(subject.infinite_reference(0.,4.,-10.,clamp=True,boundary=(-1.,1.)), -5.)

    def test_timer_pre_restart_state_and_external_time(self):
        self.assertEqual(subject.random_timer_reference(.1,.5,0.,7.,9.),(.1,7.))
        self.assertEqual(subject.random_timer_reference(.1,.5,.1,7.,9.),(.5,9.))
        self.assertEqual(subject.random_timer_reference(0.,.5,0.,7.,9.),(.5,9.))
        self.assertAlmostEqual(subject.random_timer_reference(.1,.5,-.2,7.,9.)[0],.3)

    def test_xy_non_square_height_stride_negative_y_and_floor(self):
        self.assertEqual(subject.xy_reference(1.,1.,(8.,4.)),5.)
        self.assertEqual(subject.xy_reference(-1.,-1.,(8.,4.)),3.)
        self.assertEqual(subject.xy_reference(8.,4.,(8.,4.)),0.)
        self.assertEqual(subject.xy_reference(1.,1.75,(8.,4.)),8.)
        self.assertEqual(subject.xy_reference(1.,1.75,(8.,4.),True),5.)
        self.assertEqual(subject.xy_reference(-8.,0.,(8.,4.)),0.)

    def test_invalid_fixture_domain_rejected_not_repaired(self):
        for args in ((1.,0.),(float('nan'),1.),(1.,float('inf'))):
            with self.assertRaisesRegex(ValueError,'DOMAIN_UNSUPPORTED'):subject.modulo(*args)
        with self.assertRaisesRegex(ValueError,'MODE_UNSUPPORTED'):
            subject.loop_state_reference(0.,False,0.,1.,1.,1.,'synthetic')

    def test_rule_contract_covers_source_layers_without_binding_claim(self):
        rule=subject.rule('a'*64,{})
        for field in ('setup','random_start','linear_curve','infinite_loop','random','direct_xy'):
            self.assertTrue(rule[field])
        self.assertIn('StackContext.Module.SubImageIndex',rule['outputs'])
        self.assertIn('StackContext.SubImageIndex',rule['random'])
        self.assertIn('System literal0',rule['linear_curve'])
        self.assertIn('height NOT width',rule['direct_xy'])
        self.assertIn('NOT returned/stored',rule['infinite_loop'])
        self.assertIn('NOT authoritative after propagation',rule['random'])
        self.assertIn('absent matching caller is empty',rule['random'])
        self.assertEqual(rule['execution'],'NOT_TESTED')
        self.assertEqual(rule['compiled_activation'],'NOT_CERTIFIED')


ENV=('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.getenv(n) for n in ENV),'exact saved inputs not selected')
class SavedSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=json.loads(Path(os.environ[ENV[0]]).read_text())
        cls.root=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.original,Path(os.environ[ENV[1]]),subject.SPECS)
        # Ready member candidate is an in-memory prerequisite, never ledger I/O.
        cls.ready=subject.info.build(copy.deepcopy(cls.original),cls.graphs,cls.root)

    def test_parent_only_credit_no_other_version_promotion(self):
        before=self.ready['stage2_active_dependency_worklist']['items']
        result=subject.build(copy.deepcopy(self.ready),self.graphs,self.root)
        after=result['stage2_active_dependency_worklist']['items']
        for key in before:
            if key != subject.GRAPH:
                self.assertEqual(before[key]['control']['version_proofs'],after[key]['control']['version_proofs'])
            else:
                self.assertEqual(after[key]['control']['version_proofs'][subject.VERSION]['ue_rule'],'PROVEN')
                for version,proof in before[key]['control']['version_proofs'].items():
                    if version != subject.VERSION:self.assertEqual(proof,after[key]['control']['version_proofs'][version])
        expected=sum(len(r['effect_refs']) for b in self.ready['stage2_status_ready_v1']['batch_coverage_plan']['bundles']
          for r in b['consumer_checklist'] if r['item_key']==subject.GRAPH and r['source_version']==subject.VERSION and not r['local_rule_proven'])
        self.assertEqual(result['stage2_status_ready_v1']['proven_effect_links']-self.ready['stage2_status_ready_v1']['proven_effect_links'],expected)

    def test_graph_typed_semantics_mutations_fail_closed(self):
        for mode in ('version','timer','state','xy','mode','manual','alternate','sourceclock','disconnected','propagation'):
            graph=copy.deepcopy(self.graphs[subject.GRAPH])
            if mode=='version':graph['resolved_version']='6248CE9B43640068B1BD0984D4598179'
            elif mode=='propagation':
                prop=next(p for p in graph['nodes'][104]['native_properties']['properties'] if p['name']=='PropagatedStaticSwitchParameters')
                prop['value_ue_text']=''
            else:
                pin={ 'timer':(37,2),'state':(72,3),'xy':(249,1),'mode':(107,4),
                      'manual':(270,1),'alternate':(81,0),'sourceclock':(52,0),'disconnected':(246,2)}[mode]
                graph['nodes'][pin[0]]['pins'][pin[1]]['linked_pin_keys']=['1:0']
            with self.subTest(mode=mode),self.assertRaisesRegex(ValueError,'SUBUV_INFO_GRAPH_'):
                subject.verify_graph(self.ready,graph)

    def test_persistent_guid_defaults_not_adjacent_pin_guesses(self):
        actual=subject.shared.parameter_map_defaults
        def altered(data,graph,indices):
            values,digest=actual(data,graph,indices)
            if indices==(38,):values['Module.Random Change Interval Time']=('0.016667',[])
            return values,digest
        with mock.patch.object(subject.shared,'parameter_map_defaults',side_effect=altered):
            with self.assertRaisesRegex(ValueError,'PERSISTENT_DEFAULTS_CHANGED'):
                subject.verify_graph(self.ready,self.graphs[subject.GRAPH])

    def test_every_enum_saved_value_and_label_guarded(self):
        analysis_path=Path(self.ready['stage2_editor_supplement']['archive_path']).parent/'analysis.json'
        original=json.loads(analysis_path.read_text())
        subject.verify_enums(self.ready,original)
        for path in subject.ENUMS:
            analysis=dict(original,enum_tables=dict(original['enum_tables']))
            analysis['enum_tables'][path]=copy.deepcopy(original['enum_tables'][path])
            analysis['enum_tables'][path][0]['value']=9
            with self.subTest(path=path),self.assertRaisesRegex(ValueError,'ENUM_MAPPING_CHANGED'):
                subject.verify_enums(self.ready,analysis)

    def test_each_child_required_at_matching_version(self):
        original_items=self.ready['stage2_active_dependency_worklist']['items']
        for child in subject.DEPENDENCIES:
            data=dict(self.ready)
            data['stage2_active_dependency_worklist']=dict(self.ready['stage2_active_dependency_worklist'])
            items=dict(original_items);data['stage2_active_dependency_worklist']['items']=items
            items[child]=copy.deepcopy(original_items[child]);proof=items[child]['control']['version_proofs'][subject.VERSION]
            proof['ue_rule']='UNASSESSED'
            with self.subTest(child=child),self.assertRaisesRegex(ValueError,'MATCHING_CHILD_UNPROVEN'):
                subject.build(data,self.graphs,self.root)

    def test_source_commit_scope_and_hash_guarded(self):
        with mock.patch.object(subject.shared,'sha_file',return_value='wrong'):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):subject.verify_source(self.root)
        data=dict(self.ready,stage2_native_source_batch=dict(self.ready['stage2_native_source_batch'],ue_commit='wrong'))
        with self.assertRaisesRegex(ValueError,'SOURCE_SCOPE_CHANGED'):subject.build(data,self.graphs,self.root)
        with self.assertRaisesRegex(ValueError,'SOURCE_SCOPE_CHANGED'):subject.build(self.ready,{},self.root)


if __name__=='__main__':unittest.main()
