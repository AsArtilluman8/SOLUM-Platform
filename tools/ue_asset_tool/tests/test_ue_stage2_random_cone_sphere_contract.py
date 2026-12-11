"""Pinned cone geometry, typed defaults, source branches and fail-closed checks."""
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
import ue_stage2_random_cone_sphere_contract as subject


class FormulaTests(unittest.TestCase):
    def test_selected_angle_units_are_caller_input_not_saved_pin_assumption(self):
        self.assertAlmostEqual(subject.angle_to_radians_reference(180,"Degrees"),math.pi)
        self.assertAlmostEqual(subject.angle_to_radians_reference(0.5,"Normalized Angle (0-1)"),math.pi)
        self.assertEqual(subject.angle_to_radians_reference(2,"Radians"),2)
        with self.assertRaisesRegex(ValueError,"BINDING_REQUIRED"):
            subject.angle_to_radians_reference(14,None)

    def test_radius_source_exponent_native_pow_lower_clamp_and_branch(self):
        self.assertEqual(subject.radius_reference(-2,False,0.2),0)
        self.assertEqual(subject.radius_reference(1,True,0.2),1)
        self.assertEqual(subject.radius_reference(2,False,0.2),2)
        self.assertEqual(subject.radius_reference(0,True,-1),0)
        self.assertAlmostEqual(subject.radius_reference(0.1,True,0.125),0.125**0.333333)
        self.assertNotEqual(subject.radius_reference(0.1,True,0.125),0.5)

    def test_geometry_flatten_no_added_domain_repair(self):
        v=subject.local_direction_reference(0.5,math.pi/2,False)
        self.assertAlmostEqual(sum(x*x for x in v),1)
        self.assertAlmostEqual(v[2],0.5)
        flat=subject.local_direction_reference(0.5,math.pi/2,True)
        self.assertAlmostEqual(flat[2],1)
        self.assertAlmostEqual(flat[1],v[1]/v[2])
        with self.assertRaises(ValueError):subject.local_direction_reference(2,0,False)


ENV=("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_EDITOR_ARCHIVE","SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(x) for x in ENV),"pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=Path(os.environ[ENV[0]]);raw=cls.path.read_bytes();cls.digest=hashlib.sha256(raw).hexdigest()
        cls.data=json.loads(raw);cls.source=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS);cls.graph=cls.graphs[subject.KEY]
        items=cls.data["stage2_active_dependency_worklist"]["items"]
        cls.other_digest=cls.unrelated(items)
        cls.old5=copy.deepcopy(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"])
        cls.proof=subject.build_proof(cls.data,cls.graphs,cls.source)

    @staticmethod
    def unrelated(items):
        return hashlib.sha256(json.dumps({k:r["control"]["version_proofs"] for k,r in items.items()
                                          if k!=subject.KEY},sort_keys=True).encode()).hexdigest()

    def changed_pin(self,index,name,field,value):
        graph=copy.deepcopy(self.graph)
        next(p for p in graph["nodes"][index]["pins"] if p["name"]==name)[field]=value
        return graph

    def test_positive_scope_oldversion_unrelated_and_disk_preserved(self):
        items=self.proof["stage2_active_dependency_worklist"]["items"]
        self.assertTrue(subject.version_rule_proven(items[subject.KEY]["control"]["version_proofs"][subject.VERSION]))
        self.assertEqual(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"],self.old5)
        self.assertEqual(self.unrelated(items),self.other_digest)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),self.digest)
        rule=subject.contract(self.graph)
        self.assertIn("DIRECTLY as acos",rule["branch"])
        self.assertIn("pow(max(0,sample10),.333333)",rule["ordering"])
        self.assertIn("SERIALIZE normalizedturns→radians",rule["defaults_overrides"])
        self.assertIn("missing match does NOT prove retained serializeddefault",rule["defaults_overrides"])
        self.assertIn("selectedTypedCallerAngleInput",rule["ordering"])
        self.assertEqual(set(rule["child_static_propagation"]),{"10","22","36","38","40","61"})
        self.assertEqual(rule["child_static_propagation"]["61"],"")

    def test_range_units_emptydefaults_and_false_branch_fail_closed(self):
        for index,name,field,value in ((22,"Angle Input","default_value","NewEnumerator0"),
                                     (61,"Angle Input","default_value","NewEnumerator1"),
                                     (24,"Min","default_value","1.000000"),
                                     (57,"NiagaraFloat if false","linked_pin_keys",["37:1"]),
                                     (10,"Float Min","linked_pin_keys",[]),
                                     (8,"B","default_value","0.333333333333")):
            with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.changed_pin(index,name,field,value))

    def test_flatten_tangent_axis_and_outputscale_topology_fail_closed(self):
        for index,name,links in ((16,"A",["18:2"]),(17,"B",["18:2"]),
                                 (28,"B",["55:1"]),(12,"Vector3f if false",["2:2"]),
                                 (15,"A",["3:2"])):
            with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.changed_pin(index,name,"linked_pin_keys",links))

    def test_operator_inputtypes_defaults_and_childversion_reject(self):
        for index,name,value in ((8,"OpName","Numeric::Sqrt"),
                                 (2,"SelectedScriptVersion","OTHER"),
                                 (38,"PropagatedStaticSwitchParameters","()"),
                                 (22,"PropagatedStaticSwitchParameters","()"),
                                 (36,"PropagatedStaticSwitchParameters","()"),
                                 (61,"PropagatedStaticSwitchParameters",'(Name="Angle Input")'),
                                 (1,"Input",'(Name="Cone Axis")')):
            graph=copy.deepcopy(self.graph)
            next(p for p in graph["nodes"][index]["native_properties"]["properties"] if p["name"]==name)["value_ue_text"]=value
            with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):subject.verify_graph(graph)
        graph=copy.deepcopy(self.graph)
        pin=graph["nodes"][24]["pins"][1]
        next(p for p in pin["type"]["properties"] if p["name"]=="PinSubCategoryObject")["value_ue_text"]="NiagaraNumeric"
        with self.assertRaisesRegex(ValueError,"GRAPH_SEMANTICS_CHANGED"):subject.verify_graph(graph)

    def test_exactmetadata_native_source_and_child_proof_reject(self):
        for field,value in (("engine_version","5.0"),("resolved_version","OTHER"),("requested_version","OTHER")):
            graph=copy.deepcopy(self.graph);graph[field]=value
            with self.assertRaisesRegex(ValueError,"VERSION_CHANGED"):subject.verify_graph(graph)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError,FileNotFoundError)):subject.verify_source(Path(directory))
        with self.assertRaisesRegex(ValueError,"SOURCE_IDENTITY_CHANGED"):
            subject.build_proof({"stage2_native_source_batch":{"ue_commit":"OTHER"}},self.graphs,self.source)
        items=self.data["stage2_active_dependency_worklist"]["items"]
        small={"stage2_native_source_batch":{"ue_commit":subject.COMMIT},
               "stage2_selection_batch":{"enum_display_maps":{subject.shared.ANGLE_ENUM:dict(subject.ANGLE_MAP)}},
               "stage2_active_dependency_worklist":{"items":{k:copy.deepcopy(items[k]) for k in (*subject.CHILDREN,subject.KEY)}}}
        with mock.patch.object(subject,"verify_source"):
            small["stage2_selection_batch"]["enum_display_maps"][subject.shared.ANGLE_ENUM]["NewEnumerator1"]="Degrees"
            with self.assertRaisesRegex(ValueError,"ANGLE_ENUM_CHANGED"):subject.build_proof(small,self.graphs,self.source)
            small["stage2_selection_batch"]["enum_display_maps"][subject.shared.ANGLE_ENUM]=dict(subject.ANGLE_MAP)
            child=small["stage2_active_dependency_worklist"]["items"][subject.CHILDREN[0]]
            child["control"]["version_proofs"][subject.VERSION]["ue_rule"]="UNASSESSED"
            with self.assertRaisesRegex(ValueError,"CHILD_NOT_PROVEN"):subject.build_proof(small,self.graphs,self.source)


if __name__=="__main__":unittest.main()
