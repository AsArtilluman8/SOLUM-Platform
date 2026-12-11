"""Pinned source and downstream compiled-owner controls, not a visual test."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_particle_stage_contract as stages


class InterpolationTests(unittest.TestCase):
    def test_group_relative_time_is_not_frame_delta(self):
        t = stages.interpolation_times(.1, .01, .02, 3)
        self.assertAlmostEqual(t["spawn_time"], .07)
        self.assertAlmostEqual(t["update_time"], .03)
        self.assertAlmostEqual(t["spawn_interp"], .7)

    def test_no_artistic_clamp(self):
        t = stages.interpolation_times(.1, .02, .04, 3)
        self.assertLess(t["update_time"], 0)
        self.assertGreater(t["spawn_interp"], 1)


class GpuCompositeControls(unittest.TestCase):
    def test_base_stage_requires_actual_metadata_and_wrapper(self):
        metadata = '((SimulationStageName="ParticleSpawnUpdate",bWritesParticles=True,GpuDispatchNumThreads=(X=64,Y=1,Z=1)))'
        code = 'void SimulateMainComputeCS() {\n#if SimulationStageIndex == 0 // MapUpdate\n}\n'
        stages.verify_gpu_stage_shape(metadata, code)
        for broken in ('', metadata + ',extra', metadata.replace('X=64', 'X=32')):
            with self.assertRaisesRegex(ValueError, 'GPU_COMPOSITE_METADATA'):
                stages.verify_gpu_stage_shape(broken, code)
        with self.assertRaisesRegex(ValueError, 'GPU_COMPOSITE_STAGE_BRANCH'):
            stages.verify_gpu_stage_shape(metadata, code + '\n#elif SimulationStageIndex == 1\n')
        with self.assertRaisesRegex(ValueError, 'GPU_COMPOSITE_WRAPPER'):
            stages.verify_gpu_stage_shape(metadata, '')


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and os.getenv("SOLUM_STAGE2_PROGRAM_CACHE"), "select hash-bound current program cache")
class GpuCompositeBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.cache = Path(os.environ["SOLUM_STAGE2_PROGRAM_CACHE"])

    def test_actual_program_and_owner_join(self):
        self.assertEqual(stages.verify_gpu_composites(self.data, self.cache),
                         {"selected_composites": 61, "affected_effects": 17})

    def test_hash_presence_is_not_program_identity(self):
        chosen = next(e for e in self.data["effects"] if e["saved_engine"] == stages.VERSION
                      and any(s["usage"] == "ParticleGPUComputeScript" for s in e["stages"]))
        changed = copy.deepcopy(chosen)
        stage = next(s for s in changed["stages"] if s["usage"] == "ParticleGPUComputeScript")
        stage["current_compiled_source"]["code"]["LastHlslTranslationGPU"]["sha256"] = "0" * 64
        data = dict(self.data)
        data["effects"] = [changed if e is chosen else e for e in self.data["effects"]]
        with self.assertRaisesRegex(ValueError, "GPU_COMPOSITE_HLSL_IDENTITY"):
            stages.verify_gpu_composites(data, self.cache)

    def test_duplicate_or_wrong_owner_rejected(self):
        chosen = next(e for e in self.data["effects"] if e["saved_engine"] == stages.VERSION
                      and any(s["usage"] == "ParticleGPUComputeScript" for s in e["stages"]))
        changed = copy.deepcopy(chosen)
        stage = next(s for s in changed["stages"] if s["usage"] == "ParticleGPUComputeScript")
        changed["stages"].append(copy.deepcopy(stage))
        data = dict(self.data)
        data["effects"] = [changed if e is chosen else e for e in self.data["effects"]]
        with self.assertRaisesRegex(ValueError, "GPU_COMPOSITE_OWNER_JOIN"):
            stages.verify_gpu_composites(data, self.cache)


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and os.getenv("SOLUM_STAGE2_UE_SOURCE"), "select saved ledger/pinned Niagara root")
class SourceBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        # Only the exact saved-effects/worklist fields used by this verifier.
        cls.data = {key: data[key] for key in ("effects", "stage2_native_source_batch", "stage2_active_dependency_worklist")}
        cls.root = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.texts = {p: (cls.root / p).read_text() for p in stages.SOURCES}

    def test_exact_source_and_all_selected_bindings(self):
        stages.verify_source(self.root)
        counts = stages.verify_saved_inputs(self.data)
        self.assertEqual(counts, {"ParticleSpawnScriptInterpolated": 171, "ParticleUpdateScript": 172})

    def test_corrupt_source_rejected(self):
        with patch.object(stages.hashlib, "sha256") as sha:
            sha.return_value.hexdigest.return_value = "0" * 64
            with self.assertRaisesRegex(ValueError, "PARTICLE_STAGE_SOURCE_HASH_CHANGED"):
                stages.verify_source(self.root)

    def test_source_order_control(self):
        texts = dict(self.texts)
        p = next(iter(stages.SOURCES))
        texts[p] = texts[p].replace("UpdateExecContext.Execute(OrigNumParticles, UpdateConstantBufferTable);", "NoUpdate();", 1)
        with self.assertRaisesRegex(ValueError, "SOURCE_ORDER_CHANGED"):
            stages.verify_semantics(texts)

    def test_interpolation_source_control(self):
        texts = dict(self.texts)
        p = list(stages.SOURCES)[1]
        texts[p] = texts[p].replace("InterpSpawn_UpdateTime = Engine_DeltaTime - InterpSpawn_SpawnTime", "InterpSpawn_UpdateTime = Engine_DeltaTime")
        with self.assertRaisesRegex(ValueError, "SOURCE_ORDER_CHANGED"):
            stages.verify_semantics(texts)

    def mutate_stage(self, target, mutation, reason):
        # Clone one affected effect, not the large graph/ledger corpus.
        chosen = next(e for e in self.data["effects"] if e["saved_engine"] == stages.VERSION and target(e))
        changed = copy.deepcopy(chosen)
        mutation(changed)
        data = dict(self.data)
        data["effects"] = [changed if e is chosen else e for e in self.data["effects"]]
        with self.assertRaisesRegex(ValueError, reason):
            stages.verify_saved_inputs(data)

    def test_unsynchronized_script_rejected(self):
        target = lambda e: any(s["usage"] == stages.USAGES[0] for s in e["stages"])
        def mutation(e):
            next(s for s in e["stages"] if s["usage"] == stages.USAGES[0])["current_compiled_source"]["source_synchronized"] = False
        self.mutate_stage(target, mutation, "SELECTED_BINDING_CHANGED")

    def test_gpu_owner_identity_not_invented(self):
        target = lambda e: any(s["usage"] == "ParticleGPUComputeScript" for s in e["stages"])
        def mutation(e):
            for s in e["stages"]:
                if s["usage"] == "ParticleGPUComputeScript":
                    s["current_compiled_source"]["code"] = {}
        self.mutate_stage(target, mutation, "GPU_COMPOSITE_IDENTITY_MISSING")

    def test_saved_interpolated_flag_required(self):
        target = lambda e: any(s["usage"] == stages.USAGES[0] for s in e["stages"])
        def mutation(e):
            for emitter in e["emitters"]:
                emitter["simulation_properties"]["bInterpolatedSpawning"] = "False"
        self.mutate_stage(target, mutation, "INTERPOLATION_FLAG_MISMATCH")

    def test_foreign_version_cannot_be_promoted(self):
        data = dict(self.data)
        data["effects"] = [{**e, "saved_engine": "5.0"} for e in self.data["effects"]]
        with self.assertRaisesRegex(ValueError, "VERSION_SCOPE_CHANGED"):
            stages.verify_saved_inputs(data)


@unittest.skipUnless(all(os.getenv(n) for n in ('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_UE_SOURCE','SOLUM_STAGE2_PROGRAM_CACHE')), 'exact source and current program cache required')
class OrdinarySpawnTests(unittest.TestCase):
    def test_saved_source_and_no_other_proof_changes(self):
        d=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        original=copy.deepcopy(d['stage2_active_dependency_worklist']['items'])
        after=stages.apply_ordinary_spawn(d,Path(os.environ['SOLUM_STAGE2_UE_SOURCE']),Path(os.environ['SOLUM_STAGE2_PROGRAM_CACHE']))
        for key,row in original.items():
            for version,proof in row['control']['version_proofs'].items():
                if key!='STAGE_USAGE::ParticleSpawnScript' or version!=stages.VERSION:
                    self.assertEqual(proof,after['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])

    def test_interpolation_flag_cannot_be_ignored(self):
        d=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        for effect in d['effects']:
            for stage in effect['stages']:
                if effect['saved_engine']==stages.VERSION and stage['usage']=='ParticleSpawnScript':
                    next(e for e in effect['emitters'] if e['instance']==stage['owner'])['simulation_properties']['bInterpolatedSpawning']='True'
        with self.assertRaisesRegex(ValueError,'SELECTED_POLICY_CHANGED'):
            stages.apply_ordinary_spawn(d,Path(os.environ['SOLUM_STAGE2_UE_SOURCE']),Path(os.environ['SOLUM_STAGE2_PROGRAM_CACHE']))

if __name__ == "__main__":
    unittest.main()
