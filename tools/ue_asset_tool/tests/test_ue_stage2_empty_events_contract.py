"""Empty arrays require typed original property evidence, not missing/default values."""
import copy,json,os
from pathlib import Path
import sys,unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_empty_events_contract as subject
from ue_stage2_status_ready import version_rule_proven


class EmptyEventTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names=("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_UE_SOURCE","SOLUM_STAGE2_EXPORT_CACHE")
        if not all(os.environ.get(n) for n in names):raise unittest.SkipTest("Pinned inputs required")
        cls.path,cls.root,cache=(Path(os.environ[n]) for n in names)
        cls.raw=cls.path.read_bytes();cls.data=json.loads(cls.raw)
        cls.old=copy.deepcopy(cls.data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"])
        cls.systems=subject.load_typed_systems(cls.data,cache)
        cls.result=subject.build_proof(cls.data,cls.root,cls.systems)

    def small(self):
        effect=next(e for e in self.data["effects"] if e["saved_engine"]==subject.VERSION)
        path=effect["asset_path"]
        row=copy.deepcopy(self.result["stage2_active_dependency_worklist"]["items"][subject.KEY])
        row["effect_refs"]=[path]
        return {"effects":[copy.deepcopy(effect)],"stage2_native_source_batch":{"ue_commit":subject.COMMIT},
                "stage2_active_dependency_worklist":{"items":{subject.KEY:row}}}, {path:copy.deepcopy(self.systems[path])}

    def test_positive_only_handlers_and_source_version_not_whole_event_system(self):
        proofs=self.result["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"]
        self.assertTrue(version_rule_proven(proofs[subject.VERSION]))
        self.assertEqual(len(proofs[subject.VERSION]["rule"]["saved_consumers"]),172)
        self.assertIn("does NOT imply EventInstanceData absent",proofs[subject.VERSION]["rule"]["state"])
        for v,p in self.old.items():
            if v!=subject.VERSION:self.assertEqual(proofs[v],p)
        self.assertEqual(self.result["stage2_status_ready_v1"]["required_effect_links"],11258)
        self.assertEqual(self.path.read_bytes(),self.raw)

    def test_missing_empty_none_not_accepted(self):
        for value in (None,"()","(Script=None)"):
            data,systems=self.small();emitter=data["effects"][0]["emitters"][0]
            emitter["simulation_properties"]["EventHandlerScriptProps"]=value
            with self.assertRaisesRegex(ValueError,"ARRAY_NOT_PROVEN"):
                subject.consumers(data,systems)

    def test_wrong_native_type_or_owner_rejected(self):
        for field,value in (("type","FString"),("owner_type","UNKNOWN"),("array_index",1)):
            data,systems=self.small();path=data["effects"][0]["asset_path"]
            prop=next(p for p in systems[path]["emitters"][0]["selected_data"]["properties"] if p["name"]=="EventHandlerScriptProps")
            prop[field]=value
            with self.assertRaisesRegex(ValueError,"ARRAY_NOT_PROVEN"):
                subject.consumers(data,systems)

    def test_nonempty_native_array_or_stale_version_rejected(self):
        data,systems=self.small();path=data["effects"][0]["asset_path"]
        systems[path]["emitters"][0]["selected_version"]="UNKNOWN"
        with self.assertRaisesRegex(ValueError,"OWNER_CHANGED"):
            subject.consumers(data,systems)
        data,systems=self.small();path=data["effects"][0]["asset_path"]
        prop=next(p for p in systems[path]["emitters"][0]["selected_data"]["properties"] if p["name"]=="EventHandlerScriptProps")
        prop["value_ue_text"]="(Script=None)"
        with self.assertRaisesRegex(ValueError,"ARRAY_NOT_PROVEN"):
            subject.consumers(data,systems)

    def test_selected_event_stage_and_handler_requests_rejected(self):
        for field in ("stages","event_source_requirements"):
            data,systems=self.small();effect=data["effects"][0]
            effect[field].append({"usage":"ParticleEventScript"} if field=="stages" else {"handler":"unknown"})
            with self.assertRaisesRegex(ValueError,"CONSUMER_EXISTS"):
                subject.consumers(data,systems)


if __name__=="__main__":unittest.main()
