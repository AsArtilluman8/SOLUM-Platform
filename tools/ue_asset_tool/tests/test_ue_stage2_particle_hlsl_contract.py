import sys
from pathlib import Path
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_particle_hlsl_contract import (SCOPED_EQUATIONS, canonicalize_body,
                                              extract_function_body, function_signature,
                                              mark_scoped_family_evidence)


class ParticleHlslContractTests(unittest.TestCase):
    def test_definition_not_declaration_and_balanced_body(self):
        code = ("void ParticleState_Emitter_Func_(inout FSimulationContext Context);\n"
                "void Other() { x(); }\n"
                "void ParticleState_Emitter_Func_(inout FSimulationContext Context)\n"
                "{ if (true) { work(); } finish(); }\n")
        body = extract_function_body(code, "ParticleState_Emitter_Func_")
        self.assertEqual(body, "{ if (true) { work(); } finish(); }")

    def test_gpu_temp_renumbering_does_not_create_fake_semantic_variant(self):
        cpu = "{ bool Result = Context.Map.Particles.Age < 1; float Constant1 = 2; return Result; }"
        gpu = "{ bool Result99 = Context.MapUpdate.Particles.Age < 1; float Constant245 = 2; return Result99; }"
        self.assertEqual(canonicalize_body(cpu), canonicalize_body(gpu))

    def test_true_formula_change_is_not_normalized_away(self):
        a = "{ bool Result = Context.Map.Particles.Age < 1; }"
        b = "{ bool Result = Context.Map.Particles.Age > 1; }"
        self.assertNotEqual(canonicalize_body(a), canonicalize_body(b))

    def test_source_function_alias_is_resolved_in_compiled_hlsl(self):
        code = "void UpdateAge_Emitter_Func_(inout FSimulationContext Context) { work(); }"
        self.assertIsNotNone(function_signature(code, "UpdateAge"))
        self.assertIsNone(function_signature(code, "ParticleState"))

    def test_gpu_helper_output_renumbering_does_not_create_fake_variant(self):
        cpu = "{ float NiagaraScript_5_Particle_Func_Output_ClampedValue; use(NiagaraScript_5_Particle_Func_Output_ClampedValue); }"
        gpu = "{ float NiagaraScript_99_Particle_Func_Output_ClampedValue1; use(NiagaraScript_99_Particle_Func_Output_ClampedValue1); }"
        self.assertEqual(canonicalize_body(cpu), canonicalize_body(gpu))

    def test_nested_custom_hlsl_helper_is_in_source_signature(self):
        base = ("void ParticleState_Emitter_Func_(inout FSimulationContext Context) "
                "{ NiagaraScript_7_Particle_Func_(x, y, Context); }\n"
                "void NiagaraScript_7_Particle_Func_(float x, out float y, inout FSimulationContext Context) "
                "{ CustomHlslAAAA_Func_(x, y); }\n")
        a = base + "void CustomHlslAAAA_Func_(float x, out float y) { y = saturate(x); }"
        b = base + "void CustomHlslAAAA_Func_(float x, out float y) { y = x; }"
        self.assertNotEqual(function_signature(a, "ParticleState")[0],
                            function_signature(b, "ParticleState")[0])

    def test_equation_packet_is_exact_signature_scoped(self):
        self.assertEqual(len(SCOPED_EQUATIONS), 5)
        self.assertTrue(all(len(key) == 64 for key in SCOPED_EQUATIONS))

    def test_incomplete_packet_cannot_promote_family_status(self):
        data = {"families": {"/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState":
                             {"versions": {"5257D106491301709E7D6B9213DEE327":
                                           {"semantic_status": "SOURCE_SEMANTICS_UNKNOWN"},
                                           "AE768863410258ABBB1ACA98A10435B9":
                                           {"semantic_status": "SOURCE_SEMANTICS_UNKNOWN"}}}}}
        result = {"status": "PARTIAL", "source_equations_status": "FIVE_EXACT_SIGNATURES_REVIEWED_SCOPED"}
        self.assertFalse(mark_scoped_family_evidence(data, result))
        self.assertEqual(data["families"]["/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"]
                         ["versions"]["5257D106491301709E7D6B9213DEE327"]["semantic_status"],
                         "SOURCE_SEMANTICS_UNKNOWN")


if __name__ == "__main__":
    unittest.main()
