"""Source scheduler guards and actual saved enabled owner joins."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_emitter_stage_contract as subject


class SavedSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_UE_SOURCE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned ledger/source inputs required")
        cls.path, cls.root = (Path(os.environ[name]) for name in names)
        cls.raw = cls.path.read_bytes()
        cls.saved = json.loads(cls.raw)
        cls.old = {u: copy.deepcopy(cls.saved["stage2_active_dependency_worklist"]["items"]["STAGE_USAGE::"+u]["control"]["version_proofs"])
                   for u in subject.USAGES}
        cls.old_targets = {t:copy.deepcopy(cls.saved["stage2_active_dependency_worklist"]["items"]["SIM_TARGET::"+t]["control"]["version_proofs"])
                           for t in subject.TARGETS}
        cls.result = subject.build_proof(cls.saved, cls.root)
        cls.texts = {p: (cls.root/p).read_text() for p in subject.SOURCES}

    def small(self):
        return {"effects": list(self.result["effects"]),
                "stage2_native_source_batch": {"ue_commit":subject.COMMIT},
                "stage2_active_dependency_worklist": {"items": {
                    "STAGE_USAGE::"+u:copy.deepcopy(self.result["stage2_active_dependency_worklist"]["items"]["STAGE_USAGE::"+u])
                    for u in subject.USAGES+subject.system.USAGES}}}

    @staticmethod
    def selected(data):
        index = next(i for i,e in enumerate(data["effects"]) if e["saved_engine"] == subject.VERSION)
        effect = copy.deepcopy(data["effects"][index])
        data["effects"][index] = effect
        return effect, next(s for s in effect["stages"] if s["usage"] == subject.USAGES[0])

    def test_positive_not_standalone_shader_and_no_ue50_promotion(self):
        rows = subject.consumers(self.saved)
        self.assertEqual([len(rows[u]) for u in subject.USAGES], [172,172])
        for usage in subject.USAGES:
            proofs = self.result["stage2_active_dependency_worklist"]["items"]["STAGE_USAGE::"+usage]["control"]["version_proofs"]
            self.assertTrue(subject.version_rule_proven(proofs[subject.VERSION]))
            for v,p in self.old[usage].items():
                if v != subject.VERSION:
                    self.assertEqual(proofs[v],p)
            rule=proofs[subject.VERSION]["rule"]
            self.assertIn("NOT standalone",rule["branch"])
            self.assertIn("independent obligation",rule["resource_binding"])
        self.assertEqual(self.result["stage2_status_ready_v1"]["required_effect_links"],11258)
        self.assertEqual(self.path.read_bytes(),self.raw)

    def test_missing_or_duplicate_owner_is_rejected(self):
        for duplicate in (False,True):
            data=self.small();effect,stage=self.selected(data)
            if duplicate:
                effect["stages"].append(copy.deepcopy(stage))
            else:
                stage["owner"]="NON_EXISTENT_OWNER"
            with self.assertRaisesRegex(ValueError,"OWNER_JOIN"):
                subject.consumers(data)

    def test_unreachable_or_wrong_output_rejected(self):
        for field,value in (("selected_output_status","UNKNOWN"),("source_graph_outputs",[])):
            data=self.small();_,stage=self.selected(data);stage[field]=value
            with self.assertRaisesRegex(ValueError,"OUTPUT_SELECTION"):
                subject.consumers(data)

    def test_stale_system_compilation_rejected(self):
        data=self.small();effect,_=self.selected(data)
        stage=next(s for s in effect["stages"] if s["usage"]==subject.system.USAGES[0])
        stage["current_compiled_source"]["source_synchronized"]=False
        with self.assertRaisesRegex(ValueError,"COMPILED_IDENTITY"):
            subject.consumers(data)

    def test_system_scheduler_unknown_rejected(self):
        data=self.small()
        data["stage2_active_dependency_worklist"]["items"]["STAGE_USAGE::"+subject.system.USAGES[0]]["control"]["version_proofs"][subject.VERSION]["ue_rule"]="UNASSESSED"
        with self.assertRaisesRegex(ValueError,"SCHEDULER_NOT_PROVEN"):
            subject.consumers(data)

    def test_missing_state_reader_fallback_rejected(self):
        texts=dict(self.texts);name=list(subject.SOURCES)[0]
        texts[name]=texts[name].replace("GetSafe(SystemIndex, ENiagaraExecutionState::Disabled)","GetSafe(SystemIndex, ENiagaraExecutionState::Active)")
        with self.assertRaisesRegex(ValueError,"READER_FALLBACK"):
            subject.verify_semantics(texts)

    def test_module_alias_invalidation_and_terminal_guard_required(self):
        for index,old in ((1,"ParamMapSetVariablesToChunks[ParamMapHistoryIdx][i] = INDEX_NONE;"),
                          (0,"if (EmitterInst.IsComplete())")):
            texts=dict(self.texts);name=list(subject.SOURCES)[index]
            texts[name]=texts[name].replace(old,"REMOVED_CAUSAL_GUARD")
            with self.assertRaisesRegex(ValueError,"SOURCE_ORDER"):
                subject.verify_semantics(texts)

    def test_sim_targets_are_source_routes_not_gpu_dispatch_proof(self):
        for target in subject.TARGETS:
            proofs=self.result["stage2_active_dependency_worklist"]["items"]["SIM_TARGET::"+target]["control"]["version_proofs"]
            self.assertTrue(subject.version_rule_proven(proofs[subject.VERSION]))
            rule=proofs[subject.VERSION]["rule"]
            self.assertIn("NOT immediate GPU execution",rule["state"])
            self.assertIn("break BEFORE commit",rule["side_effects"])
            self.assertIn("SpawnTotal=0",rule["side_effects"])
            self.assertEqual(len(rule["saved_consumers"]),111 if target=="CPUSim" else 61)
            prior=self.old_targets[target]
            for v,p in prior.items():
                if v!=subject.VERSION:
                    self.assertEqual(proofs[v],p)

    def test_gpu_budget_and_previous_parameter_copy_order_required(self):
        name=list(subject.SOURCES)[2]
        for needle in ("if (NumSpawnedOnGPUThisFrame > MaxParticlesSpawnedPerFrame)",
                       "SpawnExecContext.PostTick();"):
            texts=dict(self.texts);texts[name]=texts[name].replace(needle,"REMOVED_TARGET_GUARD")
            with self.assertRaisesRegex(ValueError,"SOURCE_ORDER"):
                subject.verify_semantics(texts)

    def test_unknown_target_and_missing_gpu_compiled_identity_rejected(self):
        for unknown in (True,False):
            data=self.small();index=next(i for i,e in enumerate(data["effects"]) if e["saved_engine"]==subject.VERSION
                and any(m["sim_target"]=="GPUComputeSim" for m in e["emitters"]))
            effect=copy.deepcopy(data["effects"][index]);data["effects"][index]=effect
            emitter=next(m for m in effect["emitters"] if m["sim_target"]=="GPUComputeSim")
            if unknown:
                emitter["sim_target"]="UNKNOWN"
            else:
                stage=next(s for s in effect["stages"] if s["owner"]==emitter["instance"] and s["usage"]=="ParticleGPUComputeScript")
                stage["current_compiled_source"]["code"]["LastHlslTranslationGPU"]={}
            # Reuse exact saved-input checker; no full-ledger derive in negative fixtures.
            data["stage2_active_dependency_worklist"]["items"].update({"STAGE_USAGE::"+u:
                self.result["stage2_active_dependency_worklist"]["items"]["STAGE_USAGE::"+u]
                for u in subject.particle.USAGES})
            with self.assertRaisesRegex(ValueError,"UNKNOWN_SIM_TARGET|GPU_COMPOSITE_IDENTITY"):
                subject.particle.verify_saved_inputs(data)


if __name__=="__main__":
    unittest.main()
