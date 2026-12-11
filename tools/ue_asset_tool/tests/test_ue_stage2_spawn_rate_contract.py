import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_spawn_rate_contract as subject


class SpawnRateEquationTests(unittest.TestCase):
    def test_fractional_remainder_floor_and_interp_uses_old_remainder(self):
        result=subject.reference(5,1,1,.1,.75,0)
        self.assertEqual(result['count'],1)
        self.assertEqual(result['remainder'],.25)
        self.assertEqual(result['interp_start_dt'],.05)
        self.assertEqual(result['interval_dt'],.2)

    def test_remainder_accumulates_and_no_ceil(self):
        remainder=0
        counts=[]
        for _ in range(4):
            result=subject.reference(2,1,1,.125,remainder,0)
            counts.append(result['count']);remainder=result['remainder']
        self.assertEqual(counts,[0,0,0,1])
        self.assertEqual(remainder,0)

    def test_probability_batch_reject_still_consumes_integer_spawn_credit(self):
        result=subject.reference(5,1,1,1,.25,0,True,.5,.6)
        self.assertEqual(result['count'],0)
        self.assertEqual(result['local_spawn_count'],5)
        self.assertEqual(result['remainder'],.25)
        self.assertFalse(result['has_spawned'])
        self.assertTrue(result['can_ever_spawn'])

    def test_probability_equality_and_disabled_branch_needs_no_rng(self):
        self.assertEqual(subject.reference(5,1,1,1,0,0,True,.5,.5)['count'],5)
        self.assertEqual(subject.reference(5,1,1,1,0,0,False,-1,None)['count'],5)

    def test_negative_looped_age_gates_dt_only_preserves_incoming_credit(self):
        r=subject.reference(20,1,1,1,1.25,-.01)
        self.assertEqual(r['count'],1)
        self.assertEqual(r['remainder'],.25)

    def test_scale_product_and_unclamped_probability(self):
        self.assertEqual(subject.reference(5,.5,2,1,0,0)['count'],5)
        self.assertEqual(subject.reference(5,1,1,1,0,0,True,2,.5)['count'],5)
        self.assertEqual(subject.reference(5,1,1,1,0,0,True,-1,.5)['count'],0)

    def test_zero_rate_and_unknown_rng_not_fake_fallback(self):
        with self.assertRaisesRegex(ValueError,'RECIPROCAL_DOMAIN'):
            subject.reference(5,1,0,1,0,0)
        with self.assertRaisesRegex(ValueError,'REQUIRED_RNG'):
            subject.reference(5,1,1,1,0,0,True)
        with self.assertRaisesRegex(ValueError,'TYPED_INPUT'):
            subject.reference(5,1,1,1,0,0,'false')


ENV=('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.getenv(k) for k in ENV),'exact inputs not selected')
class SpawnRateSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ[ENV[0]]).read_text());cls.root=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)

    def test_exact_rule_and_default_joins(self):
        subject.verify_source(self.root)
        self.assertEqual(len(subject.verify_graph(self.data,self.graphs[subject.ITEM])),64)
        defaults,_=subject.shared.parameter_map_defaults(self.data,self.graphs[subject.ITEM],(2,13,15))
        self.assertEqual(defaults['Engine.Emitter.SpawnCountScale'],('0.000000',[]))
        self.assertEqual(defaults['Transient.ScalabilityEmitterSpawnCountScale'],('1.000000',[]))

    def test_only_matching_version_promotion(self):
        updated=subject.build(copy.deepcopy(self.data),self.graphs,self.root)
        before=self.data['stage2_active_dependency_worklist']['items'][subject.ITEM]['control']['version_proofs']
        after=updated['stage2_active_dependency_worklist']['items'][subject.ITEM]['control']['version_proofs']
        self.assertEqual(after[subject.VERSION]['ue_rule'],'PROVEN')
        for version in before:
            if version!=subject.VERSION:self.assertEqual(before[version],after[version])
        expected=sum(len(row['effect_refs']) for b in self.data['stage2_status_ready_v1']['batch_coverage_plan']['bundles'] for row in b['consumer_checklist']
                     if row['item_key']==subject.ITEM and row['source_version']==subject.VERSION and not row['local_rule_proven'])
        self.assertEqual(updated['stage2_status_ready_v1']['proven_effect_links']-self.data['stage2_status_ready_v1']['proven_effect_links'],expected)

    def test_semantic_mutations_rejected(self):
        for mode in ('floor','probability','dt','field','type','version','mapids','madd_add','madd_mul'):
            g=copy.deepcopy(self.graphs[subject.ITEM])
            if mode=='version':g['resolved_version']='wrong'
            elif mode in ('floor','mapids'):
                node=g['nodes'][4 if mode=='floor' else 2]
                row=next(p for p in node['native_properties']['properties'] if p['name']==('OpName' if mode=='floor' else 'PinOutputToPinDefaultPersistentId'))
                row['value_ue_text']='Numeric::Ceil' if mode=='floor' else ''
            elif mode.startswith('madd_'):
                row=next(p for p in g['nodes'][6]['native_properties']['properties'] if p['name']=='OpName')
                row['value_ue_text']='Numeric::Add' if mode=='madd_add' else 'Numeric::Mul'
            elif mode=='probability':g['nodes'][27]['pins'][1]['linked_pin_keys']=[]
            elif mode=='dt':g['nodes'][6]['pins'][1]['linked_pin_keys']=['13:7']
            elif mode=='field':
                row=next(p for p in g['nodes'][21]['native_properties']['properties'] if p['name']=='Connections')
                row['value_ue_text']=row['value_ue_text'].replace('InterpStartDt','IntervalDt')
            else:g['nodes'][16]['pins'][2]['type']={}
            with self.assertRaisesRegex(ValueError,'SPAWN_RATE_GRAPH_'):
                subject.verify_graph(self.data,g)

    def test_unjoined_fresh_map_defaults_rejected(self):
        defaults=copy.deepcopy(subject.DEFAULTS);defaults['Engine.Emitter.SpawnCountScale']=('1.000000',[])
        with mock.patch.object(subject.shared,'parameter_map_defaults',return_value=(defaults,'0'*64)):
            with self.assertRaisesRegex(ValueError,'PERSISTENT_GUID_DEFAULTS_CHANGED'):
                subject.verify_graph(self.data,self.graphs[subject.ITEM])

    def test_child_gap_join_and_commit_rejected(self):
        for mode in ('child','join','commit'):
            d=dict(self.data)
            if mode=='commit':d['stage2_native_source_batch']=dict(d['stage2_native_source_batch'],ue_commit='wrong')
            else:
                d['stage2_active_dependency_worklist']=dict(d['stage2_active_dependency_worklist'])
                items=d['stage2_active_dependency_worklist']['items']=dict(d['stage2_active_dependency_worklist']['items'])
                key=subject.CHILD if mode=='child' else subject.ITEM
                items[key]=copy.deepcopy(items[key])
                if mode=='child':items[key]['control']['version_proofs'][subject.VERSION]['ue_rule']='UNASSESSED'
                else:items[key]['control']['outgoing_graph_edges']=[]
            with self.assertRaisesRegex(ValueError,'SPAWN_RATE_'):
                subject.build(d,self.graphs,self.root)


if __name__=='__main__':unittest.main()
