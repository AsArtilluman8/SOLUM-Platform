import sys
from pathlib import Path
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_compiled_call_preflight import (classify_calls, extract_direct_body,
                                               generated_callsites, has_direct_body,
                                               has_generated_callsite, numeric_shape)


class CompiledCallPreflightTests(unittest.TestCase):
    def test_numbered_instance_does_not_certify_other_source_call(self):
        code = "void InitializeParticle002_Emitter_Func_(inout FSimulationContext Context) { x(); }"
        self.assertTrue(has_direct_body(code, "InitializeParticle002"))
        self.assertFalse(has_direct_body(code, "InitializeParticle"))

    def test_declaration_without_definition_is_not_body(self):
        code = "void SpawnRate_Emitter_Func_(inout FSimulationContext Context);"
        self.assertFalse(has_direct_body(code, "SpawnRate"))

    def test_direct_body_extraction_balances_nested_blocks(self):
        code = ("void Init_Emitter_Func_(FContext Context) { "
                "if (alive) { apply(); } finish(); }\nInit_Emitter_Func_(Context);")
        self.assertEqual(extract_direct_body(code, "Init"),
                         "{ if (alive) { apply(); } finish(); }")
        self.assertIsNone(extract_direct_body(code, "Other"))

    def test_numeric_shape_groups_values_but_not_operators(self):
        first = "{ float Result1 = Value * 2.5f; Item[0] = Result1; }"
        second = "{ float Result1 = Value * 7.0f; Item[2] = Result1; }"
        changed = "{ float Result1 = Value + 7.0f; Item[2] = Result1; }"
        self.assertEqual(numeric_shape(first), numeric_shape(second))
        self.assertNotEqual(numeric_shape(first), numeric_shape(changed))

    def test_system_module_body_has_no_emitter_suffix(self):
        code = "void SystemState001_Func_(inout FSimulationContext Context) { update(); }"
        self.assertTrue(has_direct_body(code, "SystemState001"))
        self.assertFalse(has_direct_body(code, "SystemState"))

    def test_generated_callsite_is_not_a_prototype_or_definition(self):
        code = ("void Init_Emitter_Func_(inout FSimulationContext Context);\n"
                "void Init_Emitter_Func_(inout FSimulationContext Context) {}")
        self.assertFalse(has_generated_callsite(generated_callsites(code), "Init"))
        self.assertTrue(has_generated_callsite(
            generated_callsites(code + "\nInit_Emitter_Func_(Context);"), "Init"))
        self.assertTrue(has_generated_callsite(generated_callsites(
            code + "\nInit_Emitter_Func_(Value, Context);"), "Init"))

    def test_missing_alias_keeps_sibling_and_inlined_scope_separate(self):
        calls = [{"script_path": "/Niagara/Initialize", "selected_version": "v1",
                  "function_display_name": alias}
                 for alias in ("Initialize", "Initialize002")]
        code = ("void Initialize002_Emitter_Func_(inout FSimulationContext Context) {}\n"
                "Initialize002_Emitter_Func_(Context);")
        findings = classify_calls(calls, code, "ParticleSpawnScript")
        self.assertEqual(findings[0]["outcome"],
                         "ALIAS_ABSENT_SAME_FAMILY_SIBLING_EMITTED")
        self.assertEqual(findings[0]["compiled_sibling_aliases"], ["Initialize002"])
        self.assertEqual(findings[1]["outcome"], "DIRECT_BODY_WITH_GENERATED_CALLSITE")
        inlined = classify_calls(calls, "", "EmitterUpdateScript")
        self.assertEqual({row["outcome"] for row in inlined},
                         {"EMITTER_UPDATE_INLINED_NO_STANDALONE_HLSL"})


if __name__ == "__main__":
    unittest.main()
