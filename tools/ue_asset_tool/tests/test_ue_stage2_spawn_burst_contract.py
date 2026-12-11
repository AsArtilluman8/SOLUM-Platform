"""Timing/count source boundaries and negative graph/version guards."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_spawn_burst_contract as subject


class TimingTests(unittest.TestCase):
    def test_legacy_float_count_cast_and_time_probability_boundaries(self):
        args=dict(count=10,scale=.25,engine_scale=1,time=.5,age=.6,dt=.1,
                  probability=.4,use_probability=True,random_value=.4,group=7)
        self.assertEqual(subject.legacy_burst_reference(**args),
                         dict(Count=2,InterpStartDt=.5-(.6-.1),IntervalDt=0.,SpawnGroup=7,HasSpawnedThisFrame=True))
        for changes, expected in (({'count':0},0),({'count':-10},1),({'scale':0},1),
                                  ({'time':.6},0),({'dt':0},0),({'random_value':.40001},0)):
            result=subject.legacy_burst_reference(**(args|changes))
            self.assertEqual(result['Count'],expected)
            self.assertEqual(result['HasSpawnedThisFrame'],expected>0)
    def fixture(self,**kw):
        args=dict(count=10,scale=1,engine_scale=1,time=.5,age=.6,dt=.1,probability=1,use_probability=False,random_value=.4,loop=0,limit=1,use_limit=False,group=9)
        args.update(kw);return subject.burst_reference(**args)

    def test_interval_lower_inclusive_upper_exclusive(self):
        self.assertEqual(self.fixture(time=.5)['Count'],10)
        self.assertEqual(self.fixture(time=.6)['Count'],0)
        self.assertEqual(self.fixture(time=.499)['Count'],0)
        self.assertEqual(self.fixture(dt=0)['Count'],0)
        self.assertEqual(self.fixture(time=.55)['InterpStartDt'],.55-(.6-.1))

    def test_scaling_truncation_clamp_and_original_zero(self):
        self.assertEqual(self.fixture(scale=.25)['Count'],2)
        self.assertEqual(self.fixture(scale=0)['Count'],1)
        self.assertEqual(self.fixture(count=0)['Count'],0)
        self.assertEqual(self.fixture(count=-10)['Count'],1)
        self.assertEqual(self.fixture()['IntervalDt'],0)
        self.assertEqual(self.fixture()['SpawnGroup'],9)

    def test_probability_and_loop_strictness(self):
        self.assertEqual(self.fixture(use_probability=True,probability=.4)['Count'],10)
        self.assertEqual(self.fixture(use_probability=True,probability=.399)['Count'],0)
        self.assertEqual(self.fixture(use_limit=True,loop=1)['Count'],0)
        self.assertEqual(self.fixture(use_limit=False,loop=100)['Count'],10)


ENV=('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.environ.get(k) for k in ENV),'pinned inputs required')
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=Path(os.environ[ENV[0]]);cls.raw=cls.path.read_bytes();cls.data=json.loads(cls.raw)
        cls.source=Path(os.environ[ENV[2]]);cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)
        cls.graph=cls.graphs[subject.KEY];cls.proof=subject.build_proof(cls.data,cls.graphs,cls.source)

    def test_source_proof_exact_version_disk_untouched(self):
        row=self.proof['stage2_active_dependency_worklist']['items'][subject.KEY]
        self.assertTrue(subject.version_rule_proven(row['control']['version_proofs'][subject.VERSION]))
        self.assertEqual(self.raw,self.path.read_bytes())
        self.assertIn('strictly excluded',row['control']['version_proofs'][subject.VERSION]['rule']['time'])

    def test_legacy_defaults_and_different_count_cast_stage(self):
        graph=self.graphs[subject.LEGACY]
        rule,digest=subject.contract(self.data,graph,subject.LEGACY)
        self.assertEqual(rule['parameter_map_defaults']['2']['Module.Age'],('0.000',['12:1']))
        self.assertEqual(rule['parameter_map_defaults']['11']['Module.Spawn Count'],('0',[]))
        self.assertEqual(rule['parameter_map_defaults']['12']['Emitter.LoopedAge'],('0.000',[]))
        self.assertEqual(rule['parameter_map_defaults']['13']['Emitter.LoopedAge'],('0.000000',[]))
        self.assertIn('If33 assignment',rule['ordering'])
        self.assertIn('NO output connection',rule['state'])
        self.assertEqual(len(digest),64)
        proof=self.proof['stage2_active_dependency_worklist']['items'][subject.LEGACY]['control']['version_proofs'][subject.VERSION]
        self.assertTrue(subject.version_rule_proven(proof))

    def test_legacy_probability_count_interval_and_authored_only_edges_rejected(self):
        for index,name,field,value in ((31,'A','linked_pin_keys',['9:2']),
                                       (10,'Interval Dt','default_value','0.01'),
                                       (33,'int32 if True','linked_pin_keys',['18:2']),
                                       (35,'Evaluation Type','default_value','NewEnumerator0'),
                                       (14,'Dest','linked_pin_keys',['0:0'])):
            graph=copy.deepcopy(self.graphs[subject.LEGACY])
            next(p for p in graph['nodes'][index]['pins'] if p['name']==name)[field]=value
            with self.assertRaisesRegex(ValueError,'GRAPH_SEMANTICS_CHANGED'):
                subject.verify_graph(graph,subject.LEGACY)
        graph=copy.deepcopy(self.graphs[subject.LEGACY])
        next(p for p in graph['nodes'][11]['pins'] if p['name']=='None')['default_value']='1'
        with self.assertRaisesRegex(ValueError,'LEGACY_DEFAULT_CHANGED|CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH'):
            subject.contract(self.data,graph,subject.LEGACY)

    def test_timing_count_probability_and_output_wiring_rejected(self):
        for i,name,value in ((18,'A',['17:2']),(24,'A',['21:2']),(7,'NiagaraInt32 if False',['14:1']),
                              (6,'A',['35:1']),(23,'B',['15:1']),(8,'Interp Start Dt',[])):
            g=copy.deepcopy(self.graph);next(p for p in g['nodes'][i]['pins'] if p['name']==name)['linked_pin_keys']=value
            with self.assertRaisesRegex(ValueError,'GRAPH_SEMANTICS_CHANGED'):subject.verify_graph(g)

    def test_comparisons_rng_defaults_and_conversion_rejected(self):
        for i,name,value in ((24,'OpName','Numeric::CmpLE'),(8,'Connections','()'),(25,'SelectedScriptVersion','F'*32)):
            g=copy.deepcopy(self.graph);next(p for p in g['nodes'][i]['native_properties']['properties'] if p['name']==name)['value_ue_text']=value
            with self.assertRaisesRegex(ValueError,'GRAPH_SEMANTICS_CHANGED'):subject.verify_graph(g)
        g=copy.deepcopy(self.graph);next(p for p in g['nodes'][25]['pins'] if p['name']=='Evaluation Type')['default_value']='NewEnumerator0'
        with self.assertRaisesRegex(ValueError,'GRAPH_SEMANTICS_CHANGED'):subject.verify_graph(g)

    def test_map_default_join_and_version_fail_closed(self):
        g=copy.deepcopy(self.graph);next(p for p in g['nodes'][9]['pins'] if p['name']=='None')['default_value']='2'
        with self.assertRaisesRegex(ValueError,'MAP_DEFAULT_CHANGED|CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH'):subject.contract(self.data,g)
        g=copy.deepcopy(self.graph);g['requested_version']='D8B333154794FC8529C2719150426501'
        with self.assertRaisesRegex(ValueError,'GRAPH_VERSION_CHANGED'):subject.verify_graph(g)
        for field in ('engine_version','resolved_version'):
            g=copy.deepcopy(self.graph);g[field]='wrong'
            with self.assertRaisesRegex(ValueError,'ENGINE_OR_RESOLVED_VERSION_CHANGED'):subject.verify_graph(g)

    def test_source_hash_missing_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError,FileNotFoundError)):subject.verify_source(Path(directory))


if __name__=='__main__':unittest.main()
