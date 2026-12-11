"""Exact-source branch/default checks; formula fixtures are not runtime traces."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_force_siblings_contract as subject


class FormulaTests(unittest.TestCase):
    def test_old_drag_rotational_false_preserves_and_true_scales_only_contribution(self):
        self.assertEqual(subject.drag_reference(4,300,2,5,False,False),(4,300))
        self.assertEqual(subject.drag_reference(4,300,2,5,True,True),(6,800))
        self.assertEqual(subject.drag_reference(-4,-300,-2,-5,True,True),(-6,-800))
        self.assertEqual(subject.drag_reference(4,300,2,5,False,True),(4,800))

    def test_radius_squared_and_rotation_vector_not_quaternion(self):
        self.assertEqual(subject.rotation_scale_reference(100,(1,2,3)),(1,2,3))
        self.assertEqual(subject.rotation_scale_reference(200,(1,2,3)),(4,8,12))
        self.assertEqual(subject.rotation_scale_reference(0,(1,2,3)),(0,0,0))
        self.assertEqual(subject.rotation_scale_reference(-200,(-1,2,-3)),(-4,8,-12))


ENV = ("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_EDITOR_ARCHIVE","SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(x) for x in ENV),"pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        raw = cls.path.read_bytes()
        cls.digest = hashlib.sha256(raw).hexdigest()
        cls.data = json.loads(raw)
        cls.source = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        items = cls.data["stage2_active_dependency_worklist"]["items"]
        cls.other_digest = cls.unrelated_digest(items)
        cls.original5 = {k:copy.deepcopy(items[k]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"])
                         for k in subject.SPECS}
        cls.proof = subject.build_proof(cls.data,cls.graphs,cls.source)

    @staticmethod
    def unrelated_digest(items):
        return hashlib.sha256(json.dumps({k:r["control"]["version_proofs"] for k,r in items.items()
                                          if k not in subject.SPECS},sort_keys=True).encode()).hexdigest()

    def mutated_pin(self,key,index,name,field,value):
        graph = copy.deepcopy(self.graphs[key])
        next(p for p in graph["nodes"][index]["pins"] if p["name"]==name)[field]=value
        return graph

    def test_positive_scope_no_ue50_promotion_no_disk_writes(self):
        items = self.proof["stage2_active_dependency_worklist"]["items"]
        for key in subject.SPECS:
            proof = items[key]["control"]["version_proofs"][subject.VERSION]
            self.assertTrue(subject.version_rule_proven(proof))
            self.assertIn("PersistentGuid",proof["rule"]["defaults_overrides"])
            self.assertEqual(items[key]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"],self.original5[key])
        self.assertEqual(self.unrelated_digest(items),self.other_digest)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),self.digest)
        self.assertGreaterEqual(self.proof["stage2_status_ready_v1"]["proven_effect_links"],self.before)

    def test_drag_false_branch_order_scaling_and_input_types_fail_closed(self):
        for index,name,links in ((6,"NiagaraFloat if false",["14:2"]),(8,"Source",["13:1"]),
                                 (9,"B",["14:2"]),(5,"NiagaraFloat if false",["4:2"])):
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.DRAG,self.mutated_pin(subject.DRAG,index,name,"linked_pin_keys",links))
        with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
            subject.verify_graph(subject.DRAG,self.mutated_pin(subject.DRAG,14,"B","default_value","1.000000"))

    def test_rotation_radius_squared_map_order_bool_and_branches_fail_closed(self):
        for index,name,links in ((8,"B",[]),(18,"A",["10:2"]),(21,"Source",["7:1"]),
                                 (14,"Vector if Mesh",["12:5"]),(14,"Vector if World",["17:5"])):
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.ROTATION,self.mutated_pin(subject.ROTATION,index,name,"linked_pin_keys",links))
        with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
            subject.verify_graph(subject.ROTATION,self.mutated_pin(subject.ROTATION,21,"Particles.RotationalVelocityEnabled","default_value","false"))

    def test_space_scale_and_child_versions_fail_closed(self):
        for index,name,value in ((12,"Apply Scale","true"),(15,"Source Space","Local"),
                                 (17,"Destination Space","World")):
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.ROTATION,self.mutated_pin(subject.ROTATION,index,name,"default_value",value))
        graph=copy.deepcopy(self.graphs[subject.ROTATION])
        next(p for p in graph["nodes"][11]["native_properties"]["properties"] if p["name"]=="SelectedScriptVersion")["value_ue_text"]="OTHER"
        with self.assertRaisesRegex(ValueError,"CHILD_VERSION_CHANGED"):subject.verify_graph(subject.ROTATION,graph)

    def test_persistent_guid_defaults_not_adjacent_pin_guess(self):
        rule,_ = subject.contract(self.data,subject.ROTATION,self.graphs[subject.ROTATION])
        self.assertIn("Rotation0,MeshOrientation(0,0,0,1)",rule["defaults_overrides"])
        graph=copy.deepcopy(self.graphs[subject.ROTATION])
        next(p for p in graph["nodes"][2]["native_properties"]["properties"] if p["name"]=="PinOutputToPinDefaultPersistentId")["value_ue_text"]="()"
        with self.assertRaisesRegex(ValueError,"DEFAULT_ASSOCIATION_MISSING"):
            subject.contract(self.data,subject.ROTATION,graph)

    def test_operator_switch_type_and_graph_identity_fail_closed(self):
        graph=copy.deepcopy(self.graphs[subject.DRAG])
        next(p for p in graph["nodes"][5]["native_properties"]["properties"] if p["name"]=="InputParameterName")["value_ue_text"]="Other"
        with self.assertRaisesRegex(ValueError,"SWITCH_CHANGED"):subject.verify_graph(subject.DRAG,graph)
        graph=copy.deepcopy(self.graphs[subject.ROTATION])
        pin=next(p for p in graph["nodes"][2]["pins"] if p["name"]=="Module.Rotation")
        next(p for p in pin["type"]["properties"] if p["name"]=="PinSubCategoryObject")["value_ue_text"]="Quat4f"
        with self.assertRaisesRegex(ValueError,"PIN_TYPE_CHANGED"):subject.verify_graph(subject.ROTATION,graph)
        graph=copy.deepcopy(self.graphs[subject.DRAG]);graph["requested_version"]="OTHER"
        with self.assertRaisesRegex(ValueError,"GRAPH_VERSION_CHANGED"):subject.verify_graph(subject.DRAG,graph)

    def test_missing_exact_source_or_child_proof_rejects(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError,FileNotFoundError)):subject.force.verify_source(Path(directory))
        # A tiny dependency fixture, never deepcopy the whole ledger for negatives.
        items=self.data["stage2_active_dependency_worklist"]["items"]
        small={"stage2_native_source_batch":{"ue_commit":subject.COMMIT},
               "stage2_active_dependency_worklist":{"items":{k:copy.deepcopy(items[k]) for k in subject.CHILDREN}}}
        small["stage2_active_dependency_worklist"]["items"][subject.QUAT]["control"]["version_proofs"][subject.VERSION]["ue_rule"]="UNASSESSED"
        with mock.patch.object(subject.force,"verify_source"):
            with self.assertRaisesRegex(ValueError,"CHILD_NOT_PROVEN"):
                subject.build_proof(small,self.graphs,self.source)


if __name__=="__main__":
    unittest.main()
