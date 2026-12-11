"""Saved-source unit-vector alternatives/types/propagation and fail-closed checks."""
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
import ue_stage2_random_unit_vector_contract as subject


class FormulaTests(unittest.TestCase):
    def test_source_alternatives_not_eight_draws(self):
        for usage in ("Spawn","Update","Event","Simulation Stage","Default"):
            spawn=usage=="Spawn"
            self.assertEqual(subject.select_call(3,True,usage),21 if spawn else 20)
            self.assertEqual(subject.select_call(3,False,usage),24 if spawn else 23)
            self.assertEqual(subject.select_call(2,True,usage),34 if spawn else 30)
            self.assertEqual(subject.select_call(2,False,usage),33 if spawn else 31)
        for dimension,override,usage in ((4,False,"Spawn"),(2,0,"Spawn"),(True,False,"Spawn"),(3,True,"Unknown")):
            with self.assertRaises(ValueError):subject.select_call(dimension,override,usage)

    def test_formula_poles_equator_radians_and_no_hidden_repair(self):
        self.assertEqual(subject.sphere_reference(0,1),(0,0,1))
        self.assertEqual(subject.sphere_reference(0,-1),(0,0,-1))
        self.assertEqual(subject.sphere_reference(0,0),(1,0,0))
        for phi,z in ((0.3,-0.7),(6.283185,0.2),(math.pi,0)):
            result=subject.sphere_reference(phi,z)
            self.assertAlmostEqual(sum(x*x for x in result),1)
            self.assertAlmostEqual(result[2],z)
            self.assertAlmostEqual(sum(x*x for x in subject.circle_reference(phi)),1)
        with self.assertRaises(ValueError):subject.sphere_reference(0,1.1)


ENV=("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_EDITOR_ARCHIVE","SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(x) for x in ENV),"pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=Path(os.environ[ENV[0]]);raw=cls.path.read_bytes();cls.hash=hashlib.sha256(raw).hexdigest()
        cls.data=json.loads(raw);cls.source=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)
        cls.graph=cls.graphs[subject.KEY]
        items=cls.data["stage2_active_dependency_worklist"]["items"]
        cls.other_hash=cls.unrelated(items)
        cls.ue50=copy.deepcopy(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"])
        cls.proof=subject.build_proof(cls.data,cls.graphs,cls.source)

    @staticmethod
    def unrelated(items):
        return hashlib.sha256(json.dumps({k:r["control"]["version_proofs"] for k,r in items.items()
                                          if k!=subject.KEY},sort_keys=True).encode()).hexdigest()

    def changed_pin(self,index,name,field,value):
        graph=copy.deepcopy(self.graph)
        next(p for p in graph["nodes"][index]["pins"] if p["name"]==name)[field]=value
        return graph

    def test_positive_exact_source_only_unrelated_and_ue50_preserved(self):
        items=self.proof["stage2_active_dependency_worklist"]["items"]
        self.assertTrue(subject.version_rule_proven(items[subject.KEY]["control"]["version_proofs"][subject.VERSION]))
        self.assertEqual(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"],self.ue50)
        self.assertEqual(self.unrelated(items),self.other_hash)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),self.hash)
        rule=subject.contract(self.graph)
        self.assertEqual(set(rule["child_static_propagation"]),{str(i) for i in subject.CALLS})
        self.assertIn("global RNG invocation order remain external",rule["rng"])

    def test_topology_bounds_and_radians_fail_closed(self):
        for index,name,field,value in ((27,"Y","default_value","0.000000"),
                                     (28,"X","default_value","360.000000"),
                                     (30,"Float Max","default_value","6.283185307"),
                                     (26,"Vector2D if false","linked_pin_keys",["22:5"]),
                                     (8,"Z","linked_pin_keys",["12:1"])):
            with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.changed_pin(index,name,field,value))

    def test_per_child_propagation_and_child_version_fail_closed(self):
        for index,name,value in ((24,"PropagatedStaticSwitchParameters","()"),
                                 (21,"SelectedScriptVersion","OTHER"),
                                 (34,"FunctionScript","WRONG")):
            graph=copy.deepcopy(self.graph)
            next(p for p in graph["nodes"][index]["native_properties"]["properties"] if p["name"]==name)["value_ue_text"]=value
            with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):subject.verify_graph(graph)

    def test_conversion_path_type_operator_and_normalization_fail_closed(self):
        graph=copy.deepcopy(self.graph)
        pin=graph["nodes"][0]["pins"][0]
        next(p for p in pin["type"]["properties"] if p["name"]=="PinSubCategoryObject")["value_ue_text"]="NiagaraPosition"
        with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):subject.verify_graph(graph)
        for index,name,value in ((1,"OpName","Numeric::Cosine"),(5,"OpName","Numeric::Normalize"),(8,"Connections","()")):
            graph=copy.deepcopy(self.graph)
            next(p for p in graph["nodes"][index]["native_properties"]["properties"] if p["name"]==name)["value_ue_text"]=value
            with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):subject.verify_graph(graph)

    def test_metadata_source_and_missing_child_reject(self):
        for field,value in (("engine_version","5.0"),("resolved_version","OTHER"),("requested_version","OTHER")):
            graph=copy.deepcopy(self.graph);graph[field]=value
            with self.assertRaisesRegex(ValueError,"VERSION_CHANGED"):subject.verify_graph(graph)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError,FileNotFoundError)):subject.verify_source(Path(directory))
        items=self.data["stage2_active_dependency_worklist"]["items"]
        small={"stage2_native_source_batch":{"ue_commit":subject.COMMIT},
               "stage2_active_dependency_worklist":{"items":{k:copy.deepcopy(items[k]) for k in subject.CHILDREN}}}
        small["stage2_active_dependency_worklist"]["items"][subject.CHILDREN[1]]["control"]["version_proofs"][subject.VERSION]["ue_rule"]="UNASSESSED"
        with mock.patch.object(subject,"verify_source"):
            with self.assertRaisesRegex(ValueError,"CHILD_NOT_PROVEN"):subject.build_proof(small,self.graphs,self.source)

    def test_exact_commit_child_join_and_graph_summary_reject(self):
        with self.assertRaisesRegex(ValueError,"SOURCE_IDENTITY_CHANGED"):
            subject.build_proof({"stage2_native_source_batch":{"ue_commit":"OTHER"}},self.graphs,self.source)
        items=self.data["stage2_active_dependency_worklist"]["items"]
        small={"stage2_native_source_batch":{"ue_commit":subject.COMMIT},
               "stage2_active_dependency_worklist":{"items":{k:copy.deepcopy(items[k]) for k in (*subject.CHILDREN,subject.KEY)}}}
        target=small["stage2_active_dependency_worklist"]["items"][subject.KEY]
        edges=target["control"]["outgoing_graph_edges"]
        target["control"]["outgoing_graph_edges"]=edges[:1]
        with mock.patch.object(subject,"verify_source"):
            with self.assertRaisesRegex(ValueError,"DEPENDENCY_CHANGED"):subject.build_proof(small,self.graphs,self.source)
            target["control"]["outgoing_graph_edges"]=edges
            target["source_graph"]["graph_sha256"]="OTHER"
            with self.assertRaisesRegex(ValueError,"GRAPH_IDENTITY_CHANGED"):subject.build_proof(small,self.graphs,self.source)


if __name__=="__main__":unittest.main()
