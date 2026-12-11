"""Bounded positive and fail-closed source checks for GravityForce/Drag."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_force_accumulation_contract as subject


class FormulaTests(unittest.TestCase):
    def test_drag_false_branch_is_still_scaled_and_negative_inputs_preserved(self):
        self.assertEqual(subject.drag_reference(4,300,2,5,False,False),(4,3))
        self.assertEqual(subject.drag_reference(4,300,2,5,True,True),(6,8))
        self.assertEqual(subject.drag_reference(-4,-300,-2,-5,True,True),(-6,-8))
        self.assertEqual(subject.drag_reference(4,300,2,5,False,True),(4,8))
        self.assertEqual(subject.drag_reference(4,300,2,5,True,False),(6,3))


ENV = ("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_EDITOR_ARCHIVE","SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(key) for key in ENV),"pinned Stage2 inputs not selected")
class SourceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        cls.original_hash = hashlib.sha256(cls.path.read_bytes()).hexdigest()
        cls.data = json.loads(cls.path.read_bytes())
        cls.source = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.old_other_proofs = {
            key:copy.deepcopy(value["control"]["version_proofs"])
            for key,value in cls.data["stage2_active_dependency_worklist"]["items"].items()
            if key not in subject.SPECS}
        cls.proof = subject.build_proof(cls.data,cls.graphs,cls.source)

    def mutated_pin(self, key, index, name, field, value):
        graph = copy.deepcopy(self.graphs[key])
        next(p for p in graph["nodes"][index]["pins"] if p["name"]==name)[field]=value
        return graph

    def test_shared_positive_exact_versions_other_proofs_preserved_no_disk_write(self):
        items = self.proof["stage2_active_dependency_worklist"]["items"]
        for key in subject.SPECS:
            proof = items[key]["control"]["version_proofs"][subject.VERSION]
            self.assertTrue(subject.version_rule_proven(proof))
            self.assertIn("PersistentGuid",proof["rule"]["defaults_overrides"])
            self.assertIn("NOT",self.proof["stage2_status_ready_v1"]["batch_coverage_plan"]["status"])
        for key,proofs in self.old_other_proofs.items():
            self.assertEqual(items[key]["control"]["version_proofs"],proofs)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),self.original_hash)
        self.assertGreaterEqual(self.proof["stage2_status_ready_v1"]["proven_effect_links"],self.before)

    def test_gravity_mass_input_and_accumulator_order_fail_closed(self):
        for index,name,links in ((7,"B",["9:1"]),(4,"A",["7:2"]),
                                 (8,"Vector if World",["7:2"]),(3,"Source",["1:0"])):
            graph = self.mutated_pin(subject.GRAVITY,index,name,"linked_pin_keys",links)
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.GRAVITY,graph)

    def test_gravity_space_scale_and_child_version_fail_closed(self):
        for name,value in (("Apply Scale","true"),("Destination Space","World")):
            graph = self.mutated_pin(subject.GRAVITY,5,name,"default_value",value)
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.GRAVITY,graph)
        graph = copy.deepcopy(self.graphs[subject.GRAVITY])
        next(p for p in graph["nodes"][5]["native_properties"]["properties"]
             if p["name"]=="SelectedScriptVersion")["value_ue_text"]="619C0DB24584BC92F4A1AA8AE28E6DAC"
        with self.assertRaisesRegex(ValueError,"TRANSFORM_VERSION_CHANGED"):
            subject.verify_graph(subject.GRAVITY,graph)

    def test_drag_rotational_false_branch_and_scale_order_fail_closed(self):
        for index,name,links in ((6,"NiagaraFloat if false",["14:2"]),(15,"A",["9:2"]),
                                 (9,"B",["14:2"]),(17,"Source",["3:1"])):
            graph = self.mutated_pin(subject.DRAG,index,name,"linked_pin_keys",links)
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.DRAG,graph)
        graph = self.mutated_pin(subject.DRAG,15,"B","default_value","1.000000")
        with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
            subject.verify_graph(subject.DRAG,graph)

    def test_operator_switch_and_bool_type_fail_closed(self):
        for property_name,value,expected in (("OpName","Numeric::Mul","OPERATOR_CHANGED"),):
            graph = copy.deepcopy(self.graphs[subject.DRAG])
            next(p for p in graph["nodes"][4]["native_properties"]["properties"]
                 if p["name"]==property_name)["value_ue_text"]=value
            with self.assertRaisesRegex(ValueError,expected):subject.verify_graph(subject.DRAG,graph)
        graph = copy.deepcopy(self.graphs[subject.DRAG])
        next(p for p in graph["nodes"][5]["native_properties"]["properties"]
             if p["name"]=="InputParameterName")["value_ue_text"]="Other Switch"
        with self.assertRaisesRegex(ValueError,"SWITCH_CHANGED"):subject.verify_graph(subject.DRAG,graph)
        graph = copy.deepcopy(self.graphs[subject.DRAG])
        typed = next(p for p in graph["nodes"][19]["pins"] if p["name"]=="Module.Ignore Mass")
        next(p for p in typed["type"]["properties"] if p["name"]=="PinSubCategoryObject")["value_ue_text"]="NiagaraFloat"
        with self.assertRaisesRegex(ValueError,"PIN_TYPE_CHANGED"):subject.verify_graph(subject.DRAG,graph)

    def test_persistent_guid_association_and_default_values_fail_closed(self):
        graph = self.mutated_pin(subject.GRAVITY,2,"None","default_value","0.000,0.000,980.000000")
        with self.assertRaisesRegex(ValueError,"MAP_DEFAULT_CHANGED|CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH"):
            subject.contract(self.data,subject.GRAVITY,graph)
        graph = copy.deepcopy(self.graphs[subject.DRAG])
        next(p for p in graph["nodes"][2]["native_properties"]["properties"]
             if p["name"]=="PinOutputToPinDefaultPersistentId")["value_ue_text"]="()"
        with self.assertRaisesRegex(ValueError,"DEFAULT_ASSOCIATION_MISSING"):
            subject.contract(self.data,subject.DRAG,graph)

    def test_changed_native_source_and_missing_child_proof_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError,FileNotFoundError)):
                subject.verify_source(Path(directory))
        item = self.data["stage2_active_dependency_worklist"]["items"][subject.shared.TRANSFORM_VECTOR]
        small = {"stage2_native_source_batch":{"ue_commit":subject.COMMIT},
                 "stage2_active_dependency_worklist":{"items":{
                     subject.shared.TRANSFORM_VECTOR:copy.deepcopy(item)}}}
        small["stage2_active_dependency_worklist"]["items"][subject.shared.TRANSFORM_VECTOR]["control"]["version_proofs"][subject.VERSION]["ue_rule"]="UNASSESSED"
        with mock.patch.object(subject,"derive",side_effect=lambda value:value),mock.patch.object(subject,"verify_source"):
            with self.assertRaisesRegex(ValueError,"CHILD_NOT_PROVEN"):
                subject.build_proof(small,self.graphs,self.source)


if __name__ == "__main__":
    unittest.main()
