import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_subuv_old_integer_contract as subject


class SubUVEquationTests(unittest.TestCase):
    def test_linear_loop_endpoint_wrap_not_hold(self):
        self.assertEqual(subject.subuv_reference('linear',2,62,index=.5),32.)
        self.assertEqual(subject.subuv_reference('linear',2,62,index=1.),2.)
        self.assertEqual(subject.subuv_reference('linear',2,62,index=.25,loops=2.),32.)

    def test_negative_modulo_not_python_percent(self):
        self.assertEqual(subject.subuv_reference('linear',0,60,index=-.25),-15.)

    def test_curve_raw_then_loop_and_lerp(self):
        self.assertEqual(subject.subuv_reference('curve',2,62,curve_value=1.25,loops=2.),32.)
        with self.assertRaisesRegex(ValueError,'CURVE_RESULT'):
            subject.subuv_reference('curve',2,62)

    def test_infinite_caller_time_offset_rate_order(self):
        self.assertEqual(subject.subuv_reference('infinite',0,64,rate=2.,time=.25,offset=.125),48.)
        self.assertEqual(subject.subuv_reference('infinite',0,64),0.)

    def test_random_supplied_integer_conversion_not_inferred_rng(self):
        self.assertEqual(subject.subuv_reference('random',0,63,random_result=63),63.)
        with self.assertRaisesRegex(ValueError,'RANDOM_RESULT'):
            subject.subuv_reference('random',0,63)

    def test_source_rng_template_correct_integer_extent(self):
        rule=subject.random_rule()
        self.assertIn('extent=Max-Min then node17 Add1',rule['ordering'])
        self.assertIn('rand(x-1,seeds)',rule['ordering'])
        self.assertIn('compiles both producers',rule['branch'])


ENV=('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.getenv(n) for n in ENV),'exact inputs not selected')
class SubUVSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ[ENV[0]]).read_text());cls.root=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)

    def test_exact_ready_bundle_no_newer_ue50_credit(self):
        result=subject.build(copy.deepcopy(self.data),self.graphs,self.root)
        before=self.data['stage2_active_dependency_worklist']['items'];after=result['stage2_active_dependency_worklist']['items']
        for key in before:
            if key not in subject.SPECS:
                self.assertEqual(before[key]['control']['version_proofs'],after[key]['control']['version_proofs'])
            else:
                self.assertEqual(after[key]['control']['version_proofs'][subject.VERSION]['ue_rule'],'PROVEN')
                for version,proof in before[key]['control']['version_proofs'].items():
                    if version!=subject.VERSION:self.assertEqual(proof,after[key]['control']['version_proofs'][version])
        expected=sum(len(r['effect_refs']) for b in self.data['stage2_status_ready_v1']['batch_coverage_plan']['bundles']
          for r in b['consumer_checklist'] if r['item_key'] in subject.SPECS
          and r['source_version']==subject.VERSION and not r['local_rule_proven'])
        self.assertEqual(result['stage2_status_ready_v1']['proven_effect_links']-self.data['stage2_status_ready_v1']['proven_effect_links'],expected)

    def test_graph_version_operator_rng_field_clock_and_topology_negatives(self):
        for key in subject.SPECS:
            for mode in ('version','literal','edge','type','convert'):
                graph=copy.deepcopy(self.graphs[key])
                if mode=='version':graph['resolved_version']='wrong'
                elif mode=='literal':graph['nodes'][17 if key==subject.RANDOM else 20]['pins'][1]['default_value']='0'
                elif mode=='edge':graph['nodes'][0]['pins'][0]['linked_pin_keys']=[]
                elif mode=='type':graph['nodes'][0]['pins'][0]['type']={}
                else:
                    index=13 if key==subject.RANDOM else 31
                    entry=next(p for p in graph['nodes'][index]['native_properties']['properties'] if p['name']=='Connections')
                    entry['value_ue_text']='wrong'
                with self.assertRaisesRegex(ValueError,'SUBUV_RNG_'):
                    subject.verify_graph(self.data,key,graph)

    def test_defaults_and_enum_reject(self):
        defaults=copy.deepcopy(subject.DEFAULTS);defaults['Module.End Frame']=('64',[])
        with mock.patch.object(subject.shared,'parameter_map_defaults',return_value=(defaults,'a'*64)):
            with self.assertRaisesRegex(ValueError,'DEFAULT_JOIN'):
                subject.verify_graph(self.data,subject.SUBUV,self.graphs[subject.SUBUV])
        data=copy.deepcopy(self.data)
        data['stage2_selection_batch']['enum_display_maps'][subject.ENUM]['NewEnumerator3']='Linear'
        with self.assertRaisesRegex(ValueError,'ENUM_MAPPING'):
            subject.verify_graph(data,subject.SUBUV,self.graphs[subject.SUBUV])

    def test_matching_dependency_and_join_reject(self):
        for mode in ('child','join','commit'):
            data=copy.deepcopy(self.data)
            if mode=='commit':data['stage2_native_source_batch']['ue_commit']='wrong'
            elif mode=='join':data['stage2_active_dependency_worklist']['items'][subject.SUBUV]['control']['outgoing_graph_edges']=[]
            else:data['stage2_active_dependency_worklist']['items'][subject.shared.RANDOM_INFO]['control']['version_proofs'][subject.VERSION]['ue_rule']='UNASSESSED'
            with self.assertRaisesRegex(ValueError,'SUBUV_'):
                subject.build(data,self.graphs,self.root)

    def test_source_hash_reject(self):
        with mock.patch.object(subject.shared,'sha_file',return_value='wrong'):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):subject.verify_source(self.root)


if __name__=='__main__':unittest.main()
