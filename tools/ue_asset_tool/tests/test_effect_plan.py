import unittest

from ueassettool.effect_plan import compile_effect_plan
from ueassettool.vfx_pipeline import _decoder_tool_paths


def fixture():
    renderers = {"schema": "solum.vfx-active-renderer-plan/v1", "renderers": [
        {"owner": "effect.emitter.mesh", "kind": "MESH", "mesh": "/Game/Test/Mesh.Mesh",
         "host_adapter": "HOST_ADAPTER_AVAILABLE_PHYSICAL_UNVERIFIED"},
        {"owner": "effect.emitter.ribbon", "kind": "RIBBON", "host_adapter": "BLOCKED"}]}
    bindings = {"schema": "solum.vfx-runtime-binding-plan/v1", "bindings": [
        {"owner": "effect.emitter.mesh", "consumer": "MESH",
         "state": "HOST_BINDABLE_PHYSICAL_UNVERIFIED", "quality_obligations": []},
        {"owner": "effect.emitter.ribbon", "consumer": "RIBBON",
         "state": "BLOCKED", "reason_code": "RIBBON_TUBE_GEOMETRY_NOT_EXECUTED",
         "quality_obligations": []}]}
    motion = {"schema": "solum.niagara-motion-bindings/v2"}
    return renderers, bindings, motion


class EffectPlanTest(unittest.TestCase):
    def test_live_birth_is_diagnostic_not_complete_even_if_other_flags_clean(self):
        renderers, bindings, motion = fixture()
        renderers['renderers']=renderers['renderers'][:1]
        bindings['bindings']=bindings['bindings'][:1]
        def lower(*_args):
            return {'particle_setup':{'status':'SOURCE_BIRTH_PROGRAM_DIAGNOSTIC'},
                    'operations':[], 'ready_for_full_effect':True}
        plan=compile_effect_plan(renderers,bindings,motion,lower)
        self.assertEqual(plan['diagnostic_candidate_count'],1)
        self.assertEqual(plan['compile_ready_count'],0)
        self.assertIn('BIRTH_DISPATCH_PARITY_UNVERIFIED',plan['nodes'][0]['blockers'])

    def test_lifetime_kill_disabled_never_enters_finite_diagnostic_executor(self):
        renderers, bindings, motion = fixture()
        renderers["renderers"] = renderers["renderers"][:1]
        bindings["bindings"] = bindings["bindings"][:1]
        def lower(_motion, _owner, _consumer):
            return {"particle_setup": {"status": "BOUNDED_ADAPTATION"},
                    "particle_state": {"status": "SERIALIZED_CALLSITE_POLICY",
                                       "kill_when_lifetime_elapsed": False},
                    "operations": [], "unhandled_target_count": 0,
                    "gpu_composite_status": "BINDINGS_COMPARED",
                    "ready_for_full_effect": True}
        plan = compile_effect_plan(renderers, bindings, motion, lower)
        self.assertFalse(plan["nodes"][0]["diagnostic_candidate"])
        self.assertIn("PARTICLE_STATE_LIFETIME_KILL_DISABLED_EXECUTOR_MISSING",
                      plan["nodes"][0]["blockers"])

    def test_decode_cache_excludes_downstream_compiler_and_includes_decoder(self):
        names = {path.name for path in _decoder_tool_paths()}
        self.assertIn("contracts.py", names)
        self.assertIn("package.py", names)
        self.assertIn("summarize_niagara_contract.py", names)
        self.assertNotIn("effect_plan.py", names)
        self.assertNotIn("vfx_pipeline.py", names)

    def test_all_owners_preserved_and_partial_never_published(self):
        def lower(_motion, _owner, _consumer):
            return {"particle_setup": {"status": "BOUNDED_ADAPTATION",
                                       "update_execution_status": "NOT_LOWERED"},
                    "operations": [], "unhandled_target_count": 0,
                    "gpu_composite_status": "UNVERIFIED_GRAPH",
                    "ready_for_full_effect": False}
        plan = compile_effect_plan(*fixture(), semantic_lowerer=lower)
        self.assertEqual(plan["source_renderer_count"], 2)
        self.assertEqual(plan["diagnostic_candidate_count"], 1)
        self.assertEqual(plan["compile_ready_count"], 0)
        self.assertFalse(plan["bundle_published"])
        self.assertEqual(plan["nodes"][1]["blockers"][0],
                         "RIBBON_TUBE_GEOMETRY_NOT_EXECUTED")

    def test_ready_is_only_compile_ready_not_physical(self):
        renderers, bindings, motion = fixture()
        renderers["renderers"] = renderers["renderers"][:1]
        bindings["bindings"] = bindings["bindings"][:1]
        def lower(_motion, _owner, _consumer):
            return {"particle_setup": {"status": "BOUNDED_ADAPTATION"},
                    "operations": [], "unhandled_target_count": 0,
                    "gpu_composite_status": "BINDINGS_COMPARED",
                    "ready_for_full_effect": True}
        plan = compile_effect_plan(renderers, bindings, motion, lower)
        self.assertTrue(plan["complete_source_coverage"])
        self.assertEqual(plan["status"], "COMPILE_READY_PHYSICAL_UNVERIFIED")
        self.assertFalse(plan["physical_executed"])
        self.assertFalse(plan["bundle_published"])

    def test_duplicate_or_missing_owner_rejects_instead_of_dropping(self):
        renderers, bindings, motion = fixture()
        bindings["bindings"].pop()
        with self.assertRaisesRegex(ValueError, "EFFECT_ACTIVE_OWNER_COVERAGE_INVALID"):
            compile_effect_plan(renderers, bindings, motion)

    def test_semantic_failure_is_per_owner_blocker(self):
        renderers, bindings, motion = fixture()
        def fail(_motion, _owner, _consumer):
            raise ValueError("EXACT_MODULE_UNKNOWN")
        plan = compile_effect_plan(renderers, bindings, motion, fail)
        self.assertEqual(plan["source_renderer_count"], 2)
        self.assertEqual(plan["diagnostic_candidate_count"], 0)
        self.assertIn("MOTION_SEMANTIC_LOWERING_FAILED:EXACT_MODULE_UNKNOWN",
                      plan["nodes"][0]["blockers"])


if __name__ == "__main__":
    unittest.main()
