import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_curve_member_contract as subject


def fixture():
    """One scalar member fixture, retaining exact signature and reciprocal pin topology."""
    spec = subject.MEMBERS[1]
    def pin(key,name,direction,typ,links):
        category = "Class" if "NiagaraDataInterface" in typ else "Type"
        prefix = "/Script/CoreUObject.Class" if category == "Class" else "/Script/CoreUObject.ScriptStruct"
        return {"key":key,"name":name,"direction":direction,"linked_pin_keys":links,
            "type":{"properties":[{"name":"PinCategory","value_ue_text":category},
                {"name":"PinSubCategoryObject","value_ue_text":prefix+"'"+typ+"'"}]},"orphaned":False}
    nodes = [{"pins":[]} for _ in range(6)]
    nodes[2]["pins"] = [pin("2:1","Module.FloatCurve","OUTPUT","/Script/Niagara.NiagaraDataInterfaceCurve",["3:0"]),
        pin("2:2","Module.CurveIndex","OUTPUT","/Script/Niagara.NiagaraFloat",["3:1"])]
    props = {"FunctionScript":"None","Signature":subject.signature("SampleCurve"),
        "FunctionSpecifiers":"()","FunctionDisplayName":"SampleCurve"}
    nodes[3] = {"guid":spec[1],"class":"NiagaraNodeFunctionCall",
        "native_properties":{"properties":[{"name":k,"value_ue_text":v} for k,v in props.items()]},
        "pins":[pin("3:0","Curve","INPUT","/Script/Niagara.NiagaraDataInterfaceCurve",["2:1"]),
            pin("3:1","X","INPUT","/Script/Niagara.NiagaraFloat",["2:2"]),
            pin("3:2","Value","OUTPUT","/Script/Niagara.NiagaraFloat",["5:0"])]}
    nodes[5]["pins"] = [pin("5:0","A","INPUT","/Script/Niagara.NiagaraFloat",["3:2"])]
    return {"nodes":nodes}


class MemberContractTests(unittest.TestCase):
    def setUp(self):
        self.graph = fixture()
        self.spec = subject.MEMBERS[1]

    def mutate_property(self,graph,name,value):
        for prop in graph["nodes"][3]["native_properties"]["properties"]:
            if prop["name"] == name:prop["value_ue_text"] = value

    def test_exact_fixture(self):
        result = subject.verify_graph(self.graph,self.spec)
        self.assertEqual(result["receiver_alias"],"Module.FloatCurve")
        self.assertEqual(result["channels"],1)
        self.assertEqual(len(subject.MEMBERS),12)
        self.assertEqual(sum(s[-1] for s in subject.MEMBERS),184)

    def test_signature_mutations(self):
        signature = subject.signature("SampleCurve")
        for old,new in (("SampleCurve","SampleCurve001"),("RegisteredTypeIndex=37","RegisteredTypeIndex=62"),
                ('Name="Curve"','Name="X"'),("bMemberFunction=True","bMemberFunction=False"),
                ("bSupportsGPU=True","bSupportsGPU=False")):
            with self.subTest(old=old):
                graph = copy.deepcopy(self.graph)
                self.mutate_property(graph,"Signature",signature.replace(old,new))
                with self.assertRaises(ValueError):subject.verify_graph(graph,self.spec)
        for field,value in (("FunctionSpecifiers","((Name=Unknown))"),("FunctionScript","OtherScript")):
            graph = copy.deepcopy(self.graph);self.mutate_property(graph,field,value)
            with self.assertRaises(ValueError):subject.verify_graph(graph,self.spec)

    def test_pin_types_order_and_topology(self):
        mutations = (
            lambda g:g["nodes"][3]["pins"].reverse(),
            lambda g:g["nodes"][3]["pins"][0]["type"]["properties"][1].update(value_ue_text="/Script/CoreUObject.Class'/Script/Niagara.NiagaraDataInterfaceColorCurve'"),
            lambda g:g["nodes"][3]["pins"][1].update(linked_pin_keys=["2:1"]),
            lambda g:g["nodes"][5]["pins"][0].update(linked_pin_keys=[]),
            lambda g:g["nodes"][2]["pins"][0].update(name="User.Override"),
        )
        for mutation in mutations:
            graph = copy.deepcopy(self.graph);mutation(graph)
            with self.assertRaises(ValueError):subject.verify_graph(graph,self.spec)

    def test_source_hash_fail_closed(self):
        with patch.object(subject.native,"verify_source"), patch.object(Path,"read_bytes",return_value=b"changed pinned source"):
            with self.assertRaisesRegex(ValueError,"SOURCE_HASH_CHANGED"):
                subject.verify_sources(Path("unused"))

    def test_cache_admission_hash_fail_closed(self):
        data = {"stage2_active_dependency_worklist":{"items":{
            subject.GRAPH_KEYS[1]:{"source_graph":{"graph_sha256":"changed","node_count":11,
                "function_dependency_count":1,"custom_hlsl_nodes":[]}}}}}
        with self.assertRaisesRegex(ValueError,"WORKLIST_CHANGED"):
            subject.load_graphs(data,Path("unused"),{subject.GRAPH_KEYS[1]:subject.SPECS[subject.GRAPH_KEYS[1]]})

    def test_selected_cache_batch_and_version_preservation(self):
        required = ("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_RAW_GRAPH_CACHE","SOLUM_STAGE2_UE_SOURCE_ROOT")
        if not all(os.environ.get(n) for n in required):self.skipTest("Pinned batch inputs required")
        data = json.loads(Path(os.environ[required[0]]).read_bytes())
        before = copy.deepcopy(data)
        graphs = subject.load_graphs(data,Path(os.environ.get("SOLUM_STAGE2_ARCHIVE","unused-cached-archive")),subject.SPECS)
        result = subject.build(data,Path(os.environ[required[2]]),graphs)
        self.assertEqual(result["stage2_curve_member_contract_v1"]["rows"],12)
        self.assertEqual(result["stage2_curve_member_contract_v1"]["warrior_effect_links"],184)
        for spec in subject.MEMBERS:
            key = subject.member_key(spec)
            old = before["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"]
            new = result["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"]
            for version in old:
                if version != subject.VERSION:self.assertEqual(old[version],new[version])
            rule = new[subject.VERSION]["rule"]
            self.assertEqual(rule["per_node_default_binding"],"NOT_CERTIFIED")
            self.assertEqual(rule["compiled_activation"],"NOT_CERTIFIED")
            self.assertEqual(rule["saved_consumers"],[])
        self.assertEqual(before["stage2_curve_default_store_binding_v1"],result["stage2_curve_default_store_binding_v1"])


if __name__ == "__main__":unittest.main()
