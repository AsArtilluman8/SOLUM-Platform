import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_color_curve_contract as subject
from ue_stage2_status_ready import version_rule_proven


class ColorCurveContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("SOLUM_STAGE2_LEDGER") or not os.environ.get("SOLUM_STAGE2_RAW_GRAPH_CACHE"):
            raise unittest.SkipTest("Pinned inputs required")
        cls.data=json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_bytes())
        cls.graph=subject.load_graphs(cls.data,Path("unused-cached-archive"),subject.SPECS)[subject.KEY]
        cls.result=subject.build(copy.deepcopy(cls.data),cls.graph)

    def test_graph_proven_but_native_sampler_not_promoted(self):
        items=self.result["stage2_active_dependency_worklist"]["items"]
        proof=items[subject.KEY]["control"]["version_proofs"][subject.VERSION]
        self.assertTrue(version_rule_proven(proof))
        self.assertIn("no scale multiplication",proof["rule"]["ordering"])
        for key in ("COMPILED_EXTERNAL_FUNCTION::SampleColorCurve","COMPILED_DI_CLASS::/Script/Niagara.NiagaraDataInterfaceColorCurve"):
            self.assertEqual(items[key],self.data["stage2_active_dependency_worklist"]["items"][key])
        self.assertEqual(self.result["stage2_status_ready_v1"]["required_effect_links"],11258)

    def test_output_and_usage_edges_cannot_change(self):
        for node,index in ((0,0),(5,0),(5,1),(5,2)):
            graph=copy.deepcopy(self.graph)
            graph["nodes"][node]["pins"][index]["linked_pin_keys"]=["9:0"]
            with self.assertRaises(ValueError):subject.verify_graph(self.data,graph)

    def test_native_signature_and_default_di_must_match(self):
        for node,field in ((3,"Signature"),(4,"DataInterface")):
            graph=copy.deepcopy(self.graph)
            for prop in graph["nodes"][node]["native_properties"]["properties"]:
                if prop["name"]==field:prop["value_ue_text"]="UNKNOWN"
            with self.assertRaises(ValueError):subject.verify_graph(self.data,graph)

    def test_curve_index_default_mutation_rejected(self):
        graph=copy.deepcopy(self.graph)
        graph["nodes"][2]["pins"][5]["default_value"]="1.000"
        with self.assertRaisesRegex(ValueError,"TYPED_DEFAULTS_CHANGED|CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH"):
            subject.verify_graph(self.data,graph)


if __name__=="__main__":unittest.main()
