import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_renderer_policy_contract as subject
from ue_stage2_status_ready import derive, version_rule_proven


class ComponentMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("SOLUM_STAGE2_LEDGER") or not os.environ.get("SOLUM_STAGE2_SOURCE_CACHE_ROOT"):
            raise unittest.SkipTest("Pinned inputs required")
        cls.data=json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_bytes())
        cls.cache=Path(os.environ["SOLUM_STAGE2_SOURCE_CACHE_ROOT"])
        cls.result=copy.deepcopy(cls.data)
        cls.receipt=subject.publish_component_motion_bundle(cls.result,cls.cache)
        cls.result=derive(cls.result)

    def test_exact_constructor_policy_not_precise_mesh_layout(self):
        self.assertEqual(self.receipt["renderers"],4)
        self.assertEqual(self.receipt["effects"],3)
        p=self.result["stage2_active_dependency_worklist"]["items"][self.receipt["item_key"]]["control"]["version_proofs"][subject.VERSION]
        self.assertTrue(version_rule_proven(p))
        self.assertIn("!=Disable",p["rule"]["branch"])
        self.assertIn("NOT sprite/mesh Num_Max",p["rule"]["resource_binding"])
        self.assertEqual(self.result["stage2_status_ready_v1"]["required_effect_links"],11258)

    def test_invalid_enum_rejected_without_rebuilding_fixture(self):
        effect=next(e for e in self.data["effects"] if e["saved_engine"]==subject.VERSION and
            any(r["class"]=="/Script/Niagara.NiagaraComponentRendererProperties" for m in e["emitters"] if m["enabled"] for r in m["renderers"]))
        changed=copy.deepcopy(effect)
        for m in changed["emitters"]:
            for r in m["renderers"]:
                if r["class"]=="/Script/Niagara.NiagaraComponentRendererProperties":r["source_properties"]["MotionVectorSetting"]="UNKNOWN"
        data={**self.data,"effects":[changed if e is effect else e for e in self.data["effects"]]}
        with self.assertRaisesRegex(ValueError,"MOTION_ENUM_UNKNOWN"):
            subject.component_gate_consumers(data,"MotionVectorSetting")

    def test_original_ue50_proof_not_changed(self):
        key=self.receipt["item_key"]
        before=self.data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"]
        after=self.result["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"]
        for version,proof in before.items():
            if version!=subject.VERSION:self.assertEqual(proof,after[version])


if __name__=="__main__":unittest.main()
