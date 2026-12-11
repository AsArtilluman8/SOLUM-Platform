"""Bounded exact-source positives and independent negative random-wrapper gates."""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_random_wrappers_contract as subject


class FormulaTests(unittest.TestCase):
    def test_selected_call_is_one_compile_alternative(self):
        for key,spawn,update in ((subject.FLOAT,(13,12),(4,5)),(subject.VECTOR,(5,8),(4,7)),
                                (subject.VECTOR2,(5,8),(4,7))):
            for override,index in zip((True,False),spawn):
                self.assertEqual(subject.select_call(key,override,"Spawn"),index)
            for usage in ("Update","Event","Simulation Stage","Default"):
                for override,index in zip((True,False),update):
                    self.assertEqual(subject.select_call(key,override,usage),index)
        with self.assertRaises(ValueError):subject.select_call(subject.FLOAT,1,"Spawn")
        with self.assertRaises(ValueError):subject.select_call(subject.FLOAT,True,"Unknown")

    def test_seed_loop_context_and_usage_cross_product(self):
        for usage in ("Spawn","Update","Event","Simulation Stage","Default"):
            for evaluation in ("Spawn Only","Every Frame"):
                for context in ("Particle","Emitter","System"):
                    for recalculate in (True,False):
                        for mode in ("Simulation Defaults","Determinisitic","Non-Deterministic"):
                            actual=subject.seed_reference(mode,usage,evaluation,context,recalculate,17,3,8)
                            base=0 if mode=="Non-Deterministic" else 17
                            delta=0
                            if usage!="Spawn" and evaluation=="Spawn Only" and recalculate:
                                delta={"Particle":0,"Emitter":3,"System":8}[context]
                            self.assertEqual(actual,base+delta)

    def test_quaternion_period_components_and_normalization(self):
        q=subject.quaternion_reference((.25,.25,.5))
        for actual,expected in zip(q,(math.sqrt(.75),0,0,-.5)):
            self.assertAlmostEqual(actual,expected)
        for u in ((0,0,0),(1,.3,.7),(.1,.9,.2),(.7,.4,.1)):
            self.assertAlmostEqual(sum(x*x for x in subject.quaternion_reference(u)),1)


ENV=("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_EDITOR_ARCHIVE","SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(k) for k in ENV),"pinned Stage2 inputs required")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=Path(os.environ[ENV[0]]);cls.raw=cls.path.read_bytes()
        cls.data=json.loads(cls.raw);cls.source=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)
        cls.before=cls.data['stage2_status_ready_v1']['proven_effect_links']
        cls.other={k:copy.deepcopy(v['control']['version_proofs']) for k,v in cls.data['stage2_active_dependency_worklist']['items'].items() if k not in subject.SPECS}
        cls.proof=subject.build_proof(cls.data,cls.graphs,cls.source)

    def test_positive_shared_versions_preserve_all_other_proofs_and_disk(self):
        items=self.proof['stage2_active_dependency_worklist']['items']
        for k in subject.SPECS:
            self.assertTrue(subject.version_rule_proven(items[k]['control']['version_proofs'][subject.VERSION]))
        for k,v in self.other.items():self.assertEqual(items[k]['control']['version_proofs'],v)
        self.assertEqual(self.path.read_bytes(),self.raw)
        self.assertGreaterEqual(self.proof['stage2_status_ready_v1']['proven_effect_links'],self.before)

    def changed_pin(self,key,index,name,field,value):
        graph=copy.deepcopy(self.graphs[key]);next(p for p in graph['nodes'][index]['pins'] if p['name']==name)[field]=value
        with self.assertRaisesRegex(ValueError,'GRAPH_SEMANTICS_CHANGED'):subject.verify_graph(key,graph)

    def test_wrong_stage_override_and_loop_wiring_rejected(self):
        for key,index,name,links in ((subject.FLOAT,3,'RandomFloat if true',['11:5']),
                                    (subject.FLOAT,14,'NiagaraFloat if Spawn',['4:7']),
                                    (subject.VECTOR,10,'Vector if true',['9:5']),
                                    (subject.VECTOR,13,'NiagaraInt32 if Particle',['17:2']),
                                    (subject.VECTOR,16,'NiagaraInt32 if Every Frame',['13:3'])):
            self.changed_pin(key,index,name,'linked_pin_keys',links)

    def test_quaternion_period_normalize_conversion_and_child_type_rejected(self):
        for index,name,value in ((2,'Period','6.283185'),(15,'Range Max','2.000000,1.000000,1.000000')):
            self.changed_pin(subject.QUATERNION,index,name,'default_value',value)
        self.changed_pin(subject.QUATERNION,0,'Quaternion','linked_pin_keys',['13:2'])
        for index,prop,value in ((10,'Connections','()'),(9,'OpName','Numeric::Abs'),
                                (14,'Input','(VarData=(0),Name="Seed",TypeDefHandle=(RegisteredTypeIndex=74))')):
            graph=copy.deepcopy(self.graphs[subject.QUATERNION])
            next(p for p in graph['nodes'][index]['native_properties']['properties'] if p['name']==prop)['value_ue_text']=value
            with self.assertRaisesRegex(ValueError,'GRAPH_SEMANTICS_CHANGED'):subject.verify_graph(subject.QUATERNION,graph)

    def test_child_version_and_propagation_not_just_name(self):
        for key,index in ((subject.FLOAT,4),(subject.VECTOR,5),(subject.QUATERNION,15)):
            for prop,value in (('SelectedScriptVersion','F'*32),('PropagatedStaticSwitchParameters','()')):
                graph=copy.deepcopy(self.graphs[key])
                next(p for p in graph['nodes'][index]['native_properties']['properties'] if p['name']==prop)['value_ue_text']=value
                with self.assertRaisesRegex(ValueError,'GRAPH_SEMANTICS_CHANGED'):subject.verify_graph(key,graph)

    def test_persistent_defaults_join_not_guessed(self):
        graph=copy.deepcopy(self.graphs[subject.FLOAT])
        next(p for p in graph['nodes'][2]['pins'] if p['name']=='None')['default_value']='12.000'
        with self.assertRaisesRegex(ValueError,'MAP_DEFAULT_CHANGED|CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH'):
            subject.contract(self.data,subject.FLOAT,graph)

    def test_vec2_specialization_defaults_loop_seed_and_propagation(self):
        rule, digest = subject.contract(self.data, subject.VECTOR2, self.graphs[subject.VECTOR2])
        self.assertEqual(rule['inputs'].split(',')[0], 'InputMap Minimum/Maximum float2')
        self.assertEqual(len(digest), 64)
        self.assertEqual(set(rule['child_static_propagation']), {'4', '5', '7', '8'})
        for index, name, field, value in ((10, 'Vector2D if true', 'linked_pin_keys', ['9:5']),
                                         (13, 'NiagaraInt32 if Particle', 'linked_pin_keys', ['17:2']),
                                         (16, 'NiagaraInt32 if Every Frame', 'linked_pin_keys', ['13:3']),
                                         (4, 'Evaluation Type', 'default_value', 'NewEnumerator1')):
            self.changed_pin(subject.VECTOR2, index, name, field, value)
        graph = copy.deepcopy(self.graphs[subject.VECTOR2])
        next(p for p in graph['nodes'][3]['pins'] if p['name'] == 'None')['default_value'] = 'X=2.000 Y=0.000'
        with self.assertRaisesRegex(ValueError, 'MAP_DEFAULT_CHANGED|CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH'):
            subject.contract(self.data, subject.VECTOR2, graph)
        graph = copy.deepcopy(self.graphs[subject.VECTOR2])
        graph['nodes'][4]['pins'][0]['type'] = {}
        with self.assertRaisesRegex(ValueError, 'GRAPH_SEMANTICS_CHANGED'):
            subject.verify_graph(subject.VECTOR2, graph)

    def test_child_proof_version_missing_and_dependency_changed_rejected(self):
        keys=set(subject.SPECS)|{subject.shared.V2_RANDOM_FLOAT,subject.shared.V2_RANDOM_GENERIC}
        small={'stage2_native_source_batch':{'ue_commit':subject.COMMIT},
               'stage2_active_dependency_worklist':{'items':{k:copy.deepcopy(self.data['stage2_active_dependency_worklist']['items'][k]) for k in keys}}}
        with mock.patch.object(subject,'verify_source'),mock.patch.object(subject,'publish_version_proof'),mock.patch.object(subject,'contract',return_value=({},None)):
            broken=copy.deepcopy(small)
            broken['stage2_active_dependency_worklist']['items'][subject.shared.V2_RANDOM_FLOAT]['control']['version_proofs'][subject.VERSION]['ue_rule']='UNASSESSED'
            with self.assertRaisesRegex(ValueError,'CHILD_NOT_PROVEN'):subject.build_proof(broken,self.graphs,self.source)
            broken=copy.deepcopy(small)
            broken['stage2_active_dependency_worklist']['items'][subject.FLOAT]['control']['outgoing_graph_edges']=[]
            with self.assertRaisesRegex(ValueError,'DEPENDENCY_CHANGED'):subject.build_proof(broken,self.graphs,self.source)

    def test_wrong_native_hash_and_graph_version_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError,FileNotFoundError)):subject.verify_source(Path(directory))
        graph=copy.deepcopy(self.graphs[subject.QUATERNION]);graph['requested_version']='0'*32
        with self.assertRaisesRegex(ValueError,'GRAPH_VERSION_CHANGED'):subject.verify_graph(subject.QUATERNION,graph)
        for field in ('engine_version','resolved_version'):
            graph=copy.deepcopy(self.graphs[subject.FLOAT]);graph[field]='wrong'
            with self.assertRaisesRegex(ValueError,'ENGINE_OR_RESOLVED_VERSION_CHANGED'):subject.verify_graph(subject.FLOAT,graph)


if __name__=='__main__':unittest.main()
