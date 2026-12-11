import copy
import json
from pathlib import Path
import unittest

from ueassettool.motion_plan import plan_motion
from ueassettool.semantic_adapter import (
    _initialize_call_chain_status, _mesh_scalar_curve_chain, _curve, _dynamic_write_enabled,
    diagnose_layer_capabilities, diagnose_particle_setup, lower_layer)


EMITTER = "/Game/Fx.Fx.Emitter_0"
OWNER = EMITTER + ".NiagaraMeshRendererProperties_0"


def curve(channel, interpolation=0):
    return {"channel": channel, "keys": [
        {"time": 0.0, "value": 0.0, "interp_mode": interpolation,
         "arrive_tangent": 0.0, "leave_tangent": 0.0},
        {"time": 1.0, "value": 1.0, "interp_mode": interpolation,
         "arrive_tangent": 0.0, "leave_tangent": 0.0}]}


def fixture():
    assignments = [
        {"target_name": "DynamicMaterialParameters.Index 0 Param 1",
         "source_kind": "LINKED_CURVE_FUNCTION", "curve_object": EMITTER + ".FloatCurve",
         "curve_channels": [curve("Curve", 2)], "curve_scale": 2.0,
         "source_function": "/Niagara/FloatFromCurve", "source_function_version": None},
        {"target_name": "ScaleMeshSize.Scale Factor",
         "source_kind": "LINKED_CURVE_FUNCTION", "curve_object": EMITTER + ".VectorCurve",
         "curve_channels": [curve("XCurve"), curve("YCurve"), curve("ZCurve")],
         "curve_scale": [1.0, 2.0, 3.0],
         "source_function": "/Niagara/VectorFromCurve", "source_function_version": None},
        {"target_name": "Particles.Velocity", "source_kind": "LINKED_FUNCTION_UNEXECUTED"}]
    return {"schema": "solum.niagara-motion-bindings/v2",
            "emitter_local_spaces": {EMITTER: True}, "stages": [
        {"script": EMITTER + ".UpdateScript", "blockers": [],
         "typed_assignments": copy.deepcopy(assignments)},
        {"script": EMITTER + ".GPUComputeScript", "blockers": [],
         "typed_assignments": copy.deepcopy(assignments)}]}


def cached_real_summary(effect):
    """Use a source-hash fixture, independent of a resumable active matrix."""
    root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated")
    catalog_path = root / "three_pack_effect_catalog.json"
    if not catalog_path.is_file():
        raise unittest.SkipTest("exact cross-pack source catalog unavailable")
    systems = json.loads(catalog_path.read_text())["niagara_systems"]
    entry = next((row for row in systems if row["object"] == effect), None)
    if entry is None:
        raise unittest.SkipTest("exact cross-pack source absent from catalog")
    summary_path = root / "_matrix_cache" / entry["pack"] / (
        entry["source_sha256"] + ".niagara.summary.json")
    if not summary_path.is_file():
        raise unittest.SkipTest("exact source-hash summary unavailable")
    return json.loads(summary_path.read_text())


class SemanticAdapterTests(unittest.TestCase):
    def test_single_key_curve_is_constant_without_synthetic_keys(self):
        channel = {"channel": "RedCurve", "keys": [{"time": .5, "value": 7.0,
            "interp_mode": 2, "arrive_tangent": 12.0, "leave_tangent": -8.0}]}
        result = _curve(channel, 2.0, "source.color")
        self.assertEqual(len(result["keys"]), 1)
        self.assertEqual(result["keys"][0]["value"], 14.0)
        channel["keys"] = []
        with self.assertRaisesRegex(ValueError, "CURVE_KEY_COUNT_INVALID"):
            _curve(channel, 2, "source.color")

    def test_real_dynamic_write_policy_does_not_execute_disabled_curves(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        path = root / "translated/warrior/ultimate_chain_shield/import_pipeline/motion_bindings.json"
        if not path.is_file():
            self.skipTest("exact UE51 Ultimate data unavailable")
        motion = json.loads(path.read_text())
        stage = next(s for s in motion["stages"] if s["script"].endswith("Chain_Shield_Burst_0.UpdateScript"))
        graph_key = "/Niagara/Modules/Update/Material/DynamicMaterialParameters.DynamicMaterialParameters|e99c83f5-4f75d4dd-7a7927bc-29afa84c"
        if graph_key not in motion.get("source_module_graphs", {}):
            self.skipTest("source policy graph not yet attached")
        actual = [_dynamic_write_enabled(stage,
            "DynamicMaterialParameters.Index 0 Param %d" % (i + 1),
            motion["source_module_graphs"])[0] for i in range(4)]
        self.assertEqual(actual, [True, False, False, True])
        changed = copy.deepcopy(motion["source_module_graphs"])
        changed[graph_key]["source_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "UPDATE_SOURCE_UNAVAILABLE"):
            _dynamic_write_enabled(stage, "DynamicMaterialParameters.Index 0 Param 1", changed)

    def test_independent_diagnosis_retains_other_gaps_after_velocity_failure(self):
        motion = fixture()
        motion["emitter_sim_targets"] = {EMITTER: "ENiagaraSimTarget::CPUSim"}
        motion["stages"].append({"script": EMITTER + ".SpawnScript", "blockers": [],
                                 "typed_assignments": [{"target_name": "AddVelocity.Velocity",
                                     "source_kind": "LINKED_FUNCTION_UNEXECUTED",
                                     "source_function": "/Unknown.Unknown"}]})
        update = motion["stages"][0]
        update["typed_assignments"][0]["curve_scale"] = None
        update["typed_assignments"][1]["source_kind"] = "UNRESOLVED"
        update["function_calls"] = [{"display_name": "GravityForce"}, {
            "function_script": "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState",
            "selected_script_version": "fixture-version", "input_pins": [{
                "name": "Kill Particles When Lifetime Has Elapsed",
                "value_source": "LITERAL_OVERRIDE", "literal": "false"}]}]
        before = copy.deepcopy(motion)
        with self.assertRaisesRegex(ValueError, "SEMANTIC_VELOCITY_SOURCE_UNSUPPORTED"):
            lower_layer(motion, OWNER)
        checks = {row["capability"]: row for row in
                  diagnose_layer_capabilities(motion, EMITTER, "MESH")}
        self.assertEqual(checks["INITIAL_VELOCITY"]["reason_code"],
                         "SEMANTIC_VELOCITY_SOURCE_UNSUPPORTED")
        self.assertEqual(checks["DYNAMIC_MATERIAL_0_X"]["reason_code"],
                         "SEMANTIC_CURVE_SCALE_INVALID")
        self.assertEqual(checks["MESH_SCALE_UE_XYZ"]["reason_code"],
                         "SEMANTIC_TARGET_NOT_CURVE:ScaleMeshSize.Scale Factor")
        self.assertEqual(checks["GRAVITY"]["reason_code"],
                         "SEMANTIC_GRAVITY_VALUE_UNVERIFIED")
        self.assertEqual(checks["PARTICLE_LIFECYCLE"]["status"], "BLOCKED")
        self.assertIs(checks["PARTICLE_LIFECYCLE"]["actual"]["kill_when_lifetime_elapsed"], False)
        self.assertEqual(motion, before)

    def test_missing_active_update_never_diagnoses_stale_named_stage(self):
        motion = fixture()
        motion["emitter_stage_scripts"] = {EMITTER: {"update": EMITTER + ".MISSING",
            "spawn": EMITTER + ".SpawnScript", "emitter_update": EMITTER + ".EmitterUpdateScript"}}
        checks = diagnose_layer_capabilities(motion, EMITTER, "MESH")
        self.assertEqual(checks[-1]["reason_code"], "SEMANTIC_UPDATE_STAGE_UNVERIFIED")
        self.assertNotIn("DYNAMIC_MATERIAL_0_X", [row["capability"] for row in checks])

    def test_initializer_chain_counts_only_graph_reachable_modules(self):
        old = "/Niagara/Modules/Spawn/Initialization/InitializeParticle.InitializeParticle"
        newer = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
        stage = {"function_calls": [
            {"node": "old", "display_name": "InitializeParticle", "function_script": old},
            {"node": "new", "display_name": "InitializeParticle001", "function_script": newer}],
            "nodes": [{"object": "old", "export_index": 1, "class": "NiagaraNodeFunctionCall"},
                      {"object": "new", "export_index": 2, "class": "NiagaraNodeFunctionCall"},
                      {"object": "output", "export_index": 3, "class": "NiagaraNodeOutput"}],
            "edges": [{"source_node": 1, "target_node": 3}]}
        self.assertIsNone(_initialize_call_chain_status(stage))
        stage["edges"].append({"source_node": 2, "target_node": 1})
        self.assertEqual(_initialize_call_chain_status(stage),
                         "INITIALIZE_CALL_CHAIN_UNLOWERED")

    def test_versioned_initializer_chain_is_not_silently_dropped(self):
        source = fixture()
        spawn = EMITTER + ".SpawnScript"
        source["emitter_stage_scripts"] = {EMITTER: {
            "update": EMITTER + ".UpdateScript", "spawn": spawn,
            "emitter_update": EMITTER + ".EmitterUpdateScript"}}
        source["stages"].extend([
            {"script": spawn, "function_calls": [
                {"display_name": "InitializeParticle",
                 "function_script": "/Niagara/Modules/Spawn/Initialization/InitializeParticle.InitializeParticle"},
                {"display_name": "InitializeParticle001",
                 "function_script": "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"}]},
            {"script": EMITTER + ".EmitterUpdateScript", "function_calls": [
                {"display_name": "SpawnRate"}]}])
        self.assertEqual(lower_layer(source, OWNER)["particle_setup"]["reason"],
                         "INITIALIZE_CALL_CHAIN_UNLOWERED")
        self.assertEqual(diagnose_particle_setup(source, EMITTER, "MESH")["reason"],
                         "INITIALIZE_CALL_CHAIN_UNLOWERED")

    def test_short_curve_holds_endpoint_only_with_source_extrapolation_proof(self):
        source = fixture()
        channels = [stage["typed_assignments"][0]["curve_channels"][0]
                    for stage in source["stages"]]
        for channel in channels:
            channel["keys"][-1]["time"] = 0.4
        with self.assertRaisesRegex(ValueError, "SEMANTIC_CURVE_NORMALIZED_DOMAIN_UNVERIFIED"):
            lower_layer(source, OWNER)
        for channel in channels:
            channel["post_infinity_extrap"] = "RCCE_None"
        result = lower_layer(source, OWNER)
        curve = next(row for row in result["operations"]
                     if row["operation"] == "DYNAMIC_MATERIAL_0_X")["curves"][0]
        self.assertEqual(curve["keys"][-1]["time"], 0.4)
        self.assertEqual(curve["post_infinity_extrap"], "RCCE_None")
        for channel in channels:
            channel["post_infinity_extrap"] = "RCCE_Linear"
        with self.assertRaisesRegex(ValueError, "SEMANTIC_CURVE_NORMALIZED_DOMAIN_UNVERIFIED"):
            lower_layer(source, OWNER)

    def test_numbered_curve_input_is_handled_only_when_exact_source_consumed(self):
        source = fixture()
        used = source["stages"][0]["typed_assignments"][0]["curve_object"]
        for stage in source["stages"]:
            stage["typed_assignments"].append({
                "target_name": "FloatFromCurve001.FloatCurve",
                "source_kind": "CURVE_DATA_INTERFACE", "curve_object": used})
        self.assertNotIn("FloatFromCurve001.FloatCurve",
                         lower_layer(source, OWNER)["unhandled_targets"])
        for stage in source["stages"]:
            stage["typed_assignments"][-1]["curve_object"] = EMITTER + ".OtherCurve"
        self.assertIn("FloatFromCurve001.FloatCurve",
                      lower_layer(source, OWNER)["unhandled_targets"])

    def test_real_ue51_initialize_enum_assets_match_direct_uniform_branch(self):
        from ueassettool.contracts import export_niagara_contract
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/"
                    "ue51_builtin_selected/Enums")
        expected = {
            "ENiagara_LifetimeMode": {"NewEnumerator0": "Direct Set",
                                      "NewEnumerator1": "Random"},
            "ENiagara_SizeScaleMode": {"NewEnumerator1": "Random Uniform",
                                       "NewEnumerator2": "Random Non-Uniform",
                                       "NewEnumerator3": "Uniform"},
        }
        for name, choices in expected.items():
            source = root / (name + ".uasset")
            if not source.is_file():
                self.skipTest("exact UE5.1 InitializeParticle enum unavailable")
            props = export_niagara_contract(source)["exports"][0]["properties"]
            labels = next(row["value"]["entries"] for row in props
                          if row["name"] == "DisplayNameMap")
            actual = {row["key"]: row["value"]["source"] for row in labels}
            for key, value in choices.items():
                self.assertEqual(actual[key], value)

    def test_real_ue50_scalar_curve_to_mesh_xyz_cross_pack(self):
        cases = (
            ("None.Vfx_AttackUp", "NE_decal_bottom", 1.0),
            ("None.NS_JumpCyclone", "NE_decal_bottom_1", 1.5),
        )
        for effect, emitter_name, expected_scale in cases:
            with self.subTest(effect=effect):
                summary = cached_real_summary(effect)
                motion = plan_motion(summary)
                emitter = effect + "." + emitter_name
                result = lower_layer(motion,
                    emitter + ".NiagaraMeshRendererProperties_0", "MESH")
                operation = next(item for item in result["operations"]
                                 if item["operation"] == "MESH_SCALE_UE_XYZ")
                self.assertEqual(len(operation["curves"]), 3)
                self.assertEqual([item["keys"] for item in operation["curves"]],
                                 [operation["curves"][0]["keys"]] * 3)
                self.assertEqual(operation["source_chain"],
                    ["FloatFromCurve", "VectorFromFloat", "ScaleMeshSize"])
                self.assertEqual(operation["curve_scale"], expected_scale)

    def test_real_ue50_vector_from_float_rejects_broken_link_or_version(self):
        motion = plan_motion(cached_real_summary("None.Vfx_AttackUp"))
        emitter = "None.Vfx_AttackUp.NE_decal_bottom"
        owner = emitter + ".NiagaraMeshRendererProperties_0"
        result = lower_layer(motion, owner, "MESH")
        stage = next(item for item in motion["stages"]
                     if item["script"] == result["source_stage"])
        target = next(item for item in stage["typed_assignments"]
                      if item["target_name"] == "ScaleMeshSize.Scale Factor")
        original_edges = stage["edges"]
        stage["edges"] = [edge for edge in original_edges
                          if edge["target_node"] != target["source_node"]]
        with self.assertRaisesRegex(ValueError,
                                    "SEMANTIC_VECTOR_FROM_FLOAT_INPUT_MAP_MISSING"):
            lower_layer(motion, owner, "MESH")
        stage["edges"] = original_edges
        target["source_function_version"] = "unverified-version"
        with self.assertRaisesRegex(ValueError,
                                    "SEMANTIC_TARGET_NOT_CURVE:ScaleMeshSize.Scale Factor"):
            lower_layer(motion, owner, "MESH")

    def test_real_ue511_numbered_vector_curve_chain_preserves_source_keys(self):
        effect = "/Game/Barbar/Particles/Impacts/PS_Impact_ExplosionHeavy.PS_Impact_ExplosionHeavy"
        motion = plan_motion(cached_real_summary(effect))
        emitter = effect + ".Upward_Stones_Small_3"
        stage = next(item for item in motion["stages"] if item["script"] ==
                     motion["emitter_stage_scripts"][emitter]["update"])
        row = next(item for item in stage["typed_assignments"]
                   if item["target_name"] == "ScaleMeshSize.Scale Factor")
        result = _mesh_scalar_curve_chain(stage, row, motion["source_engine"])
        self.assertEqual(result["source_kind"], "LINKED_CURVE_FUNCTION")
        self.assertEqual(result["source_chain_binding_target"], "VectorFromFloat001.Value")
        self.assertEqual(result["curve_channels"], [result["curve_channels"][0]] * 3)
        # Keep source time; don't snap the first key to zero to force admission.
        self.assertGreater(result["curve_channels"][0]["keys"][0]["time"], 0.0)
        unsupported = _mesh_scalar_curve_chain(stage, row, "5.2.0-unverified")
        self.assertEqual(unsupported["source_kind"], "LINKED_FUNCTION_UNEXECUTED")

    def test_serialized_spawn_and_emitter_update_owners_override_stale_exports(self):
        source = fixture()
        spawn = EMITTER + ".SpawnScript_1"
        emitter_update = EMITTER + ".EmitterUpdateScript_3"
        source["emitter_stage_scripts"] = {EMITTER: {
            "update": EMITTER + ".UpdateScript",
            "spawn": spawn, "emitter_update": emitter_update}}
        source["stages"].extend([
            {"script": spawn, "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator0"},
                 {"name": "Mesh Scale Mode", "literal": "NewEnumerator3"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime", "value": .4},
                 {"name": "Fx.InitializeParticle.Mesh Uniform Scale", "value": 8.0},
                 {"name": "Fx.InitializeParticle.Color", "value": [1, 1, 1, 1]}]},
            {"script": emitter_update, "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnRate.SpawnRate", "value": 5.0}]},
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [], "rapid_iteration_parameters": []},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [], "rapid_iteration_parameters": []}])
        setup = lower_layer(source, OWNER)["particle_setup"]
        self.assertEqual(setup["source_spawn_stage"], spawn)
        self.assertEqual(setup["source_emitter_update_stage"], emitter_update)
        self.assertEqual(setup["spawn_rate_per_second"], 5.0)
        del source["emitter_stage_scripts"][EMITTER]["spawn"]
        with self.assertRaisesRegex(ValueError, "SEMANTIC_ACTIVE_STAGE_POINTER_MISSING:spawn"):
            lower_layer(source, OWNER)

    def test_selected_update_script_pointer_wins_over_suffix(self):
        source = fixture()
        source["stages"][0]["script"] = EMITTER + ".UpdateScript_1"
        source["emitter_stage_scripts"] = {EMITTER: {
            "update": EMITTER + ".UpdateScript_1",
            "spawn": EMITTER + ".SpawnScript",
            "emitter_update": EMITTER + ".EmitterUpdateScript"}}
        self.assertEqual(lower_layer(source, OWNER)["source_stage"],
                         EMITTER + ".UpdateScript_1")
        source["emitter_stage_scripts"][EMITTER]["update"] = EMITTER + ".UpdateScript_2"
        with self.assertRaisesRegex(ValueError, "SEMANTIC_UPDATE_STAGE_UNVERIFIED"):
            lower_layer(source, OWNER)

    def test_particle_state_callsite_lifetime_policy_is_not_guessed(self):
        source = fixture()
        call = {"function_script":
                "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState",
                "selected_script_version": "5257d106-49130170-9e7d6b92-13dee327",
                "input_pins": [{"name": "Kill Particles When Lifetime Has Elapsed",
                                "value_source": "LITERAL_OVERRIDE", "literal": "false"}]}
        source["stages"][0]["function_calls"] = [call]
        contract = lower_layer(source, OWNER)["particle_state"]
        self.assertEqual(contract["status"], "SERIALIZED_CALLSITE_POLICY")
        self.assertIs(contract["kill_when_lifetime_elapsed"], False)
        self.assertEqual(contract["execution_status"], "MODULE_BODY_NOT_LOWERED")
        call["input_pins"][0]["literal"] = "true"
        self.assertIs(lower_layer(source, OWNER)["particle_state"]["kill_when_lifetime_elapsed"],
                      True)
        call["input_pins"][0]["value_source"] = "LINKED_GRAPH"
        self.assertEqual(lower_layer(source, OWNER)["particle_state"]["status"],
                         "LIFETIME_POLICY_INPUT_UNRESOLVED")

    def test_cpu_emitter_does_not_execute_or_require_inactive_gpu_composite(self):
        source = fixture()
        source["emitter_sim_targets"] = {EMITTER: "ENiagaraSimTarget::CPUSim"}
        source["stages"][1]["blockers"] = [{"reason_code": "GPU_GRAPH_NOT_VERIFIED"}]
        result = lower_layer(source, OWNER)
        self.assertEqual(result["gpu_composite_status"], "INACTIVE_CPU_SIM_TARGET")
        self.assertEqual(result["source_emitter_sim_target"], "ENiagaraSimTarget::CPUSim")
        source["emitter_sim_targets"][EMITTER] = "ENiagaraSimTarget::GPUComputeSim"
        self.assertEqual(lower_layer(source, OWNER)["gpu_composite_status"], "UNVERIFIED_GRAPH")

    def test_mesh_instant_burst_keeps_exact_count_and_rejects_probability(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator0"},
                 {"name": "Mesh Scale Mode", "literal": "NewEnumerator3"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime", "value": .4},
                 {"name": "Fx.InitializeParticle.Mesh Uniform Scale", "value": 8.0},
                 {"name": "Fx.InitializeParticle.Color", "value": [25, 1.4, 0, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnBurst_Instantaneous"}],
             "input_bindings": [
                 {"name": "Use Spawn Probability", "literal": "false"},
                 {"name": "Use Spawn Probability", "literal": "false"},
                 {"name": "Scale Spawn Count", "literal": "false"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Count", "value": 30},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Time", "value": 0.0},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Probability", "value": 1.0}]}])
        setup = lower_layer(source, OWNER)["particle_setup"]
        self.assertEqual(setup["emission_kind"], "INSTANT_BURST_DIAGNOSTIC")
        self.assertEqual(setup["burst_count"], 30)
        self.assertEqual(setup["budget"], 30)
        self.assertEqual(setup["mesh_scale"], [8.0, 8.0])
        source["stages"][-1]["rapid_iteration_parameters"][-1]["value"] = .5
        self.assertEqual(lower_layer(source, OWNER)["particle_setup"]["reason"],
                         "BURST_SCHEDULE_UNSUPPORTED")

    def test_mesh_combined_rate_and_burst_preserves_both_source_owners(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator0"},
                 {"name": "Mesh Scale Mode", "literal": "NewEnumerator3"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime", "value": .4},
                 {"name": "Fx.InitializeParticle.Mesh Uniform Scale", "value": 8.0},
                 {"name": "Fx.InitializeParticle.Color", "value": [1, 1, 1, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"},
                                {"display_name": "SpawnBurst_Instantaneous",
                                 "function_script": ("/Niagara/Modules/Emitter/"
                                     "SpawnBurst_Instantaneous.SpawnBurst_Instantaneous"),
                                 "selected_script_version":
                                     "2bf98148-4c8c7d22-b0e909bb-fe8aac7d"}],
             "input_bindings": [
                 {"name": "Use Spawn Probability", "literal": "false"},
                 {"name": "Scale Spawn Count", "literal": "false"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnRate.SpawnRate", "value": 10.0},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Count", "value": 3},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Time", "value": 0.0},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Probability", "value": 1.0}]}])
        setup = lower_layer(source, OWNER)["particle_setup"]
        self.assertEqual(setup["emission_kind"], "COMBINED_RATE_BURST_DIAGNOSTIC")
        self.assertEqual((setup["spawn_rate_per_second"], setup["burst_count"]),
                         (10.0, 3))
        self.assertEqual(setup["budget"], 8)  # 3 burst + ceil(10*.4)+1 rate
        source["stages"][-1]["rapid_iteration_parameters"][-1]["value"] = .5
        self.assertEqual(lower_layer(source, OWNER)["particle_setup"]["reason"],
                         "BURST_SCHEDULE_UNSUPPORTED")

    def test_rich_curve_enum_constant_and_cubic_are_not_interp_curve_point_enum(self):
        source = fixture()
        source["emitter_sim_targets"] = {EMITTER: "ENiagaraSimTarget::CPUSim"}
        source["stages"][0]["typed_assignments"][0]["curve_channels"] = [curve("Curve", 1)]
        result = lower_layer(source, OWNER)
        self.assertEqual(result["operations"][0]["curves"][0]["keys"][0]["interpolation"],
                         "CONSTANT")
        source["stages"][0]["typed_assignments"][0]["curve_channels"] = [curve("Curve", 2)]
        result = lower_layer(source, OWNER)
        self.assertEqual(result["operations"][0]["curves"][0]["keys"][0]["interpolation"],
                         "CUBIC")
        for unsupported in (3, 4, 5):
            source["stages"][0]["typed_assignments"][0]["curve_channels"] = [curve("Curve", unsupported)]
            with self.assertRaisesRegex(ValueError, "SEMANTIC_CURVE_INTERPOLATION_UNSUPPORTED"):
                lower_layer(source, OWNER)

    def test_ribbon_color_module_uses_source_curve_not_spawn_hdr(self):
        source = fixture()
        source["stages"] = []
        color_channels = [curve(name) for name in
                          ("RedCurve", "GreenCurve", "BlueCurve", "AlphaCurve")]
        scale_channels = [curve("Curve", 2)]
        output = lambda target, object_id, channels, function: {
            "target_name": target, "source_kind": "LINKED_CURVE_FUNCTION",
            "curve_object": object_id, "curve_channels": channels,
            "curve_scale": None if target == "Color.Color" else 1.0,
            "source_function": function}
        input_row = lambda target, object_id, channels: {
            "target_name": target, "source_kind": "CURVE_DATA_INTERFACE",
            "curve_object": object_id, "curve_channels": channels,
            "curve_scale": None}
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [{"name": "Lifetime Mode", "literal": "NewEnumerator0"},
                                {"name": "Ribbon Width Mode", "literal": "NewEnumerator1"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime", "value": .4},
                 {"name": "Fx.InitializeParticle.Ribbon Width", "value": 25},
                 {"name": "Fx.InitializeParticle.Color", "value": [25, 1.4, 0, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"}],
             "rapid_iteration_parameters": [{"name": "Fx.SpawnRate.SpawnRate", "value": 50}]},
            {"script": EMITTER + ".UpdateScript", "blockers": [],
             "function_calls": [{"display_name": "Color", "function_script":
                 "/Niagara/Modules/Update/Color/Color.Color"}],
             "typed_assignments": [
                 output("Color.Color", "color_di", color_channels,
                        "/Niagara/DynamicInputs/ValueFromCurve/ColorFromCurve.ColorFromCurve"),
                 output("Color.Scale Alpha", "alpha_di", scale_channels,
                        "/Niagara/DynamicInputs/ValueFromCurve/FloatFromCurve.FloatFromCurve"),
                 input_row("ColorFromCurve.ColorCurve", "color_di", color_channels),
                 input_row("FloatFromCurve.FloatCurve", "alpha_di", scale_channels)]}])
        setup = lower_layer(source, EMITTER + ".NiagaraRibbonRendererProperties_0",
                            consumer="RIBBON")["particle_setup"]
        self.assertEqual(setup["color_rgba"], [25.0, 1.4, 0.0, 1.0])
        self.assertEqual(setup["color_update"]["status"], "BOUNDED_COLOR_MODULE")
        self.assertEqual(setup["color_update"]["channels"][0][0]["interpolation"],
                         "LINEAR")
        self.assertEqual(setup["color_update"]["alpha_scale"][0]["interpolation"],
                         "CUBIC")
        source["stages"][-1]["typed_assignments"][-1]["curve_object"] = "other"
        setup = lower_layer(source, EMITTER + ".NiagaraRibbonRendererProperties_0",
                            consumer="RIBBON")["particle_setup"]
        self.assertEqual(setup["color_update"]["reason"], "COLOR_CURVE_LINK_NOT_VERIFIED")

    def test_ribbon_uses_direct_width_not_unrelated_mesh_scale_mode(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [{"name": "Lifetime Mode", "literal": "NewEnumerator0"},
                                {"name": "Ribbon Width Mode", "literal": "NewEnumerator1"},
                                {"name": "Mesh Scale Mode", "literal": "NewEnumerator0"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime", "value": .4},
                 {"name": "Fx.InitializeParticle.Ribbon Width", "value": 25},
                 {"name": "Fx.InitializeParticle.Color", "value": [25, 1.4, 0, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnRate.SpawnRate", "value": 50}]}])
        result = lower_layer(source, EMITTER + ".NiagaraRibbonRendererProperties_0",
                             consumer="RIBBON")["particle_setup"]
        self.assertEqual(result["status"], "BOUNDED_ADAPTATION")
        self.assertEqual(result["budget"], 21)
        self.assertEqual(result["ribbon_width_meters"], .25)
        self.assertEqual(result["tube_geometry_status"], "NOT_EXECUTED")
        source["stages"][2]["input_bindings"][1]["literal"] = "NewEnumerator9"
        self.assertEqual(lower_layer(source, EMITTER + ".Ribbon", "RIBBON")
                         ["particle_setup"]["status"], "UNSUPPORTED")

    def test_unverified_gpu_composite_does_not_override_verified_update(self):
        source = fixture()
        source["stages"][1]["blockers"] = [{"reason_code": "MOTION_STAGE_GRAPH_NOT_VERIFIED"}]
        source["stages"][1]["typed_assignments"][0]["curve_scale"] = None
        result = lower_layer(source, OWNER)
        self.assertEqual(result["gpu_composite_status"], "UNVERIFIED_GRAPH")
        self.assertEqual(result["dispatch_policy"], "UPDATE_ONLY_NO_GPU_DOUBLE_EXECUTION")
        self.assertEqual(result["operations"][0]["curves"][0]["keys"][1]["value"], 2.0)

    def test_sprite_vector2_size_is_preserved_as_two_independent_ranges(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator1"},
                 {"name": "Sprite Size Mode", "literal": "NewEnumerator2"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime Min", "value": 0.3},
                 {"name": "Fx.InitializeParticle.Lifetime Max", "value": 0.4},
                 {"name": "Fx.InitializeParticle.Sprite Size Min", "value": [2.0, 4.0]},
                 {"name": "Fx.InitializeParticle.Sprite Size Max", "value": [3.0, 10.0]},
                 {"name": "Fx.InitializeParticle.Color", "value": [1, 0.5, 0.2, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnRate.SpawnRate", "value": 150.0}]}])
        setup = lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                            consumer="SPRITE")["particle_setup"]
        self.assertEqual(setup["status"], "BOUNDED_ADAPTATION")
        self.assertEqual(setup["sprite_size_xy_meters"],
                         {"min": [0.02, 0.04], "max": [0.03, 0.1]})
        self.assertEqual(setup["budget"], 61)

    def test_sprite_subuv_module_is_typed_but_not_claimed_exact(self):
        source = fixture()
        call = {"display_name": "SubUVAnimation",
                "function_script": "/Niagara/Modules/Update/SubUV/V2/SubUVAnimation.SubUVAnimation"}
        source["stages"][0]["function_calls"] = [call]
        source["stages"][1]["function_calls"] = [copy.deepcopy(call)]
        result = lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                             consumer="SPRITE")
        self.assertEqual(result["sub_uv_animation"]["status"], "BOUNDED_ADAPTATION")
        self.assertEqual(result["sub_uv_animation"]["playback"],
                         "PARTICLE_NORMALIZED_AGE_UNVERIFIED_UE51_ENUM")
        source["stages"][0]["function_calls"] = []
        with self.assertRaisesRegex(ValueError, "SEMANTIC_GPU_COMPOSITE_SUBUV_MISMATCH"):
            lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                        consumer="SPRITE")

    def test_uniform_sprite_setup_retains_burst_and_world_units(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator1"},
                 {"name": "Sprite Size Mode", "literal": "NewEnumerator1"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime Min", "value": 1.0},
                 {"name": "Fx.InitializeParticle.Lifetime Max", "value": 2.0},
                 {"name": "Fx.InitializeParticle.Uniform Sprite Size Min", "value": 300.0},
                 {"name": "Fx.InitializeParticle.Uniform Sprite Size Max", "value": 400.0},
                 {"name": "Fx.InitializeParticle.Color", "value": [3.0, 3.0, 3.0, 1.0]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"},
                                {"display_name": "SpawnBurst_Instantaneous",
                                 "function_script": ("/Niagara/Modules/Emitter/"
                                     "SpawnBurst_Instantaneous.SpawnBurst_Instantaneous"),
                                 "selected_script_version":
                                     "2bf98148-4c8c7d22-b0e909bb-fe8aac7d"}],
             "input_bindings": [
                 {"name": "Use Spawn Probability", "literal": "false"},
                 {"name": "Use Spawn Probability", "literal": "false"},
                 {"name": "Scale Spawn Count", "literal": "false"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnRate.SpawnRate", "value": 10.0},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Count", "value": 1},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Time", "value": 0.0},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Probability", "value": 1.0}]}])
        setup = lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                            consumer="SPRITE")["particle_setup"]
        self.assertEqual(setup["status"], "BOUNDED_ADAPTATION")
        self.assertEqual(setup["sprite_size_meters"], [3.0, 4.0])
        self.assertEqual(setup["budget"], 22)
        self.assertEqual(setup["burst"]["execution_status"],
                         "BOUNDED_RATE_BURST_DIAGNOSTIC")
        self.assertEqual(setup["emission_kind"], "COMBINED_RATE_BURST_DIAGNOSTIC")
        source["stages"][-1]["input_bindings"][1]["literal"] = "true"
        with self.assertRaisesRegex(ValueError, "SEMANTIC_MODE_AMBIGUOUS"):
            lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                        consumer="SPRITE")
        source["stages"][-1]["input_bindings"][1]["literal"] = "false"
        source["stages"][-1]["function_calls"][1]["selected_script_version"] = None
        self.assertEqual(lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                                     consumer="SPRITE")["particle_setup"]["burst"]
                         ["execution_status"], "NOT_LOWERED")
        source["stages"][-1]["function_calls"][1]["selected_script_version"] = \
            "2bf98148-4c8c7d22-b0e909bb-fe8aac7d"
        source["stages"][2]["input_bindings"][1]["literal"] = "NewEnumerator2"
        self.assertEqual(lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                                     consumer="SPRITE")["particle_setup"]["status"], "UNSUPPORTED")

    def test_sprite_burst_only_admits_exact_schedule_and_rejects_unknown(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator1"},
                 {"name": "Sprite Size Mode", "literal": "NewEnumerator2"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime Min", "value": 0.4},
                 {"name": "Fx.InitializeParticle.Lifetime Max", "value": 0.7},
                 {"name": "Fx.InitializeParticle.Sprite Size Min", "value": [4, 8]},
                 {"name": "Fx.InitializeParticle.Sprite Size Max", "value": [6, 14]},
                 {"name": "Fx.InitializeParticle.Color", "value": [500, 28, 0, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnBurst_Instantaneous",
                 "function_script": "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous",
                 "selected_script_version": "2bf98148-4c8c7d22-b0e909bb-fe8aac7d"}],
             "input_bindings": [],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Count", "value": 4},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Time", "value": 0},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Probability", "value": 1}]}])
        owner = EMITTER + ".NiagaraSpriteRendererProperties_0"
        setup = lower_layer(source, owner, consumer="SPRITE")["particle_setup"]
        self.assertEqual((setup["status"], setup["emission_kind"], setup["budget"]),
                         ("BOUNDED_ADAPTATION", "INSTANT_BURST_DIAGNOSTIC", 4))
        self.assertEqual(setup["burst"]["execution_status"],
                         "BOUNDED_INSTANT_BURST_DIAGNOSTIC")
        source["stages"][-1]["function_calls"][0]["selected_script_version"] = None
        self.assertEqual(lower_layer(source, owner, consumer="SPRITE")["particle_setup"]["reason"],
                         "SPRITE_BURST_ONLY_SCHEDULE_UNVERIFIED")
        source["stages"][-1]["function_calls"][0]["selected_script_version"] = \
            "2bf98148-4c8c7d22-b0e909bb-fe8aac7d"
        source["stages"][-1]["rapid_iteration_parameters"][2]["value"] = 0.5
        self.assertEqual(lower_layer(source, owner, consumer="SPRITE")["particle_setup"]["reason"],
                         "SPRITE_BURST_ONLY_SCHEDULE_UNVERIFIED")

    def test_sprite_direct_lifetime_uniform_size_uses_active_ue51_fields(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator0"},
                 {"name": "Sprite Size Mode", "literal": "NewEnumerator3"}],
             "rapid_iteration_parameters": [
                 {"name": "Fx.InitializeParticle.Lifetime", "value": 1.2},
                 {"name": "Fx.InitializeParticle.Lifetime Min", "value": 9.0},
                 {"name": "Fx.InitializeParticle.Lifetime Max", "value": 9.0},
                 {"name": "Fx.InitializeParticle.Uniform Sprite Size", "value": 999.0},
                 {"name": "Fx.InitializeParticle.Uniform Sprite Size Min", "value": 1.0},
                 {"name": "Fx.InitializeParticle.Uniform Sprite Size Max", "value": 2.0},
                 {"name": "Fx.InitializeParticle.Color", "value": [25, 1.4, 0, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnBurst_Instantaneous",
                 "function_script": "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous",
                 "selected_script_version": "2bf98148-4c8c7d22-b0e909bb-fe8aac7d"}],
             "input_bindings": [],
             "rapid_iteration_parameters": [
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Count", "value": 1},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Time", "value": 0},
                 {"name": "Fx.SpawnBurst_Instantaneous.Spawn Probability", "value": 1}]}])
        owner = EMITTER + ".NiagaraSpriteRendererProperties_0"
        setup = lower_layer(source, owner, consumer="SPRITE")["particle_setup"]
        self.assertEqual(setup["lifetime_seconds"], [1.2, 1.2])
        self.assertEqual(setup["sprite_size_meters"], [9.99, 9.99])
        self.assertEqual(setup["mode_certainty"],
                         "VERIFIED_UE51_DIRECT_LIFETIME_UNIFORM_SIZE_ENUMS")
        source["stages"][2]["rapid_iteration_parameters"][3]["name"] = "Wrong.Size"
        self.assertEqual(lower_layer(source, owner, consumer="SPRITE")["particle_setup"]["reason"],
                         "SPRITE_INITIALIZE_VALUE_MISSING")

    def test_local_space_is_typed_and_unverified_is_not_invented(self):
        source = fixture()
        self.assertIs(lower_layer(source, OWNER)["source_emitter_local_space"], True)
        del source["emitter_local_spaces"]
        self.assertIsNone(lower_layer(source, OWNER)["source_emitter_local_space"])

    def test_source_initialization_and_emission_are_typed_not_fixture_constants(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator1"},
                 {"name": "Mesh Scale Mode", "literal": "NewEnumerator1"}],
             "rapid_iteration_parameters": [
                 {"name": "Constants.Fx.InitializeParticle.Lifetime Min", "value": 0.5},
                 {"name": "Constants.Fx.InitializeParticle.Lifetime Max", "value": 0.6},
                 {"name": "Constants.Fx.InitializeParticle.Mesh Uniform Scale Min", "value": 100.0},
                 {"name": "Constants.Fx.InitializeParticle.Mesh Uniform Scale Max", "value": 100.0},
                 {"name": "Constants.Fx.InitializeParticle.Color", "value": [25.0, 1.4, 0.0, 1.0]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"}],
             "rapid_iteration_parameters": [
                 {"name": "Constants.Fx.SpawnRate.SpawnRate", "value": 20.0}]}])
        setup = lower_layer(source, OWNER)["particle_setup"]
        self.assertEqual(setup["status"], "BOUNDED_ADAPTATION")
        self.assertEqual(setup["lifetime_seconds"], [0.5, 0.6])
        self.assertEqual(setup["mesh_scale"], [100.0, 100.0])
        self.assertEqual(setup["color_rgba"], [25.0, 1.4, 0.0, 1.0])
        self.assertEqual(setup["spawn_rate_per_second"], 20.0)
        self.assertGreaterEqual(setup["budget"], 12)
        self.assertEqual(setup["mode_certainty"], "UNVERIFIED_UE_ENUM_ORDER")

    def test_unknown_or_conflicting_initialization_fails_closed(self):
        source = fixture()
        source["stages"].append({"script": EMITTER + ".SpawnScript", "blockers": [],
            "function_calls": [{"display_name": "InitializeParticle"}],
            "input_bindings": [{"name": "Lifetime Mode", "literal": "NewEnumerator9"}],
            "rapid_iteration_parameters": []})
        self.assertEqual(lower_layer(source, OWNER)["particle_setup"]["status"], "UNSUPPORTED")
        source["stages"].append(copy.deepcopy(source["stages"][-1]))
        with self.assertRaisesRegex(ValueError, "SEMANTIC_SPAWN_STAGE_AMBIGUOUS"):
            lower_layer(source, OWNER)

    def test_direct_lifetime_and_nonuniform_mesh_source_fields_are_bounded(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "function_calls": [{"display_name": "InitializeParticle"}],
             "input_bindings": [
                 {"name": "Lifetime Mode", "literal": "NewEnumerator0"},
                 {"name": "Mesh Scale Mode", "literal": "NewEnumerator4"}],
             "rapid_iteration_parameters": [
                 {"name": "Constants.Fx.InitializeParticle.Lifetime", "value": .3},
                 {"name": "Constants.Fx.InitializeParticle.Mesh Scale", "value": [1.5, 1, 1.5]},
                 {"name": "Constants.Fx.InitializeParticle.Color", "value": [5, .28, 0, 1]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [{"display_name": "SpawnRate"}],
             "rapid_iteration_parameters": [
                 {"name": "Constants.Fx.SpawnRate.SpawnRate", "value": 5.0}]}])
        setup = lower_layer(source, OWNER)["particle_setup"]
        self.assertEqual(setup["status"], "BOUNDED_ADAPTATION")
        self.assertEqual(setup["lifetime_seconds"], [.3, .3])
        self.assertEqual(setup["mesh_scale"], [1, 1])
        self.assertEqual(setup["mesh_axis_scale_ue"], [1.5, 1, 1.5])
        self.assertEqual(setup["budget"], 3)
        self.assertNotEqual(setup["mode_certainty"], "VERIFIED_EQUIVALENT")

    def test_linked_random_velocity_and_constant_gravity_use_ue_basis(self):
        source = fixture()
        source["stages"].extend([
            {"script": EMITTER + ".SpawnScript", "blockers": [],
             "typed_assignments": [{"target_name": "AddVelocity.Velocity",
                 "source_kind": "LINKED_FUNCTION_UNEXECUTED",
                 "source_function": "/Niagara/RandomRangeVector.RandomRangeVector",
                 "source_function_rapid_parameters": [
                     {"name": "Minimum", "value": [100, 100, 200]},
                     {"name": "Maximum", "value": [-100, -100, 400]}]}],
             "rapid_iteration_parameters": [
                 {"name": "Constants.Fx.AddVelocity.Rotation Angle", "value": 0.0},
                 {"name": "Constants.Fx.AddVelocity.Velocity Speed Scale", "value": 1.0},
                 {"name": "Constants.Fx.AddVelocity.Rotation Quaternion",
                  "value": [0.0, 0.0, 0.0, 1.0]},
                 {"name": "Constants.Fx.AddVelocity.Yaw / Pitch / Roll",
                  "value": [0.0, 0.0, 0.0]},
                 {"name": "Constants.Fx.AddVelocity.Additional Yaw / Pitch / Roll",
                  "value": [0.0, 0.0, 0.0]}]},
            {"script": EMITTER + ".EmitterUpdateScript", "blockers": [],
             "function_calls": [], "rapid_iteration_parameters": []}])
        source["stages"][0]["function_calls"] = [{"display_name": "GravityForce"}]
        source["stages"][0]["rapid_iteration_parameters"] = [
            {"name": "Constants.Fx.GravityForce.Gravity", "value": [0, 0, -980]}]
        plan = lower_layer(source, OWNER)
        velocity, gravity = plan["operations"][0:2]
        self.assertEqual(velocity["operation"], "INITIAL_VELOCITY_UE_RANDOM_VECTOR")
        self.assertEqual(velocity["min_mps"], [-1.0, 2.0, -1.0])
        self.assertEqual(velocity["max_mps"], [1.0, 4.0, 1.0])
        self.assertEqual(gravity["operation"], "CONSTANT_ACCELERATION_UE")
        self.assertEqual(gravity["mps2"], [0.0, -9.8, 0.0])

    def test_linked_velocity_missing_range_fails_closed(self):
        source = fixture()
        source["stages"].append({"script": EMITTER + ".SpawnScript", "blockers": [],
            "typed_assignments": [{"target_name": "AddVelocity.Velocity",
                "source_kind": "LINKED_FUNCTION_UNEXECUTED",
                "source_function": "/Niagara/RandomRangeVector.RandomRangeVector",
                "source_function_rapid_parameters": [
                    {"name": "Minimum", "value": [0, 0, 0]}]}]})
        with self.assertRaisesRegex(ValueError, "SEMANTIC_VELOCITY_RANGE_UNVERIFIED"):
            lower_layer(source, OWNER)

    def test_typed_curves_lower_to_shared_particle_operators(self):
        source = fixture()
        plan = lower_layer(source, OWNER)
        self.assertEqual(plan["status"], "BOUNDED_ADAPTATION")
        self.assertEqual([row["operation"] for row in plan["operations"]],
                         ["DYNAMIC_MATERIAL_0_X", "MESH_SCALE_UE_XYZ"])
        self.assertEqual(plan["operations"][0]["curves"][0]["keys"][1]["value"], 2.0)
        self.assertEqual([row["keys"][1]["value"] for row in plan["operations"][1]["curves"]],
                         [1.0, 2.0, 3.0])
        self.assertEqual(plan["unhandled_targets"], ["Particles.Velocity"])
        self.assertFalse(plan["ready_for_full_effect"])
        self.assertEqual(source, fixture())

    def test_composite_gpu_binding_conflict_fails_closed(self):
        source = fixture()
        source["stages"][1]["typed_assignments"][0]["curve_scale"] = 3.0
        with self.assertRaisesRegex(ValueError, "SEMANTIC_GPU_COMPOSITE_BINDING_MISMATCH"):
            lower_layer(source, OWNER)

    def test_source_particle_alpha_curve_uses_existing_opacity_module(self):
        source = fixture()
        alpha = {"target_name": "Color.Scale Alpha",
                 "source_kind": "LINKED_CURVE_FUNCTION",
                 "curve_object": EMITTER + ".AlphaCurve",
                 "curve_channels": [curve("Curve", 2)],
                 "curve_scale": 1.0,
                 "source_function": "/Niagara/FloatFromCurve",
                 "source_function_version": None}
        for stage in source["stages"]:
            stage["typed_assignments"].append(copy.deepcopy(alpha))
        plan = lower_layer(source, OWNER)
        operation = plan["operations"][-1]
        self.assertEqual(operation["operation"], "PARTICLE_ALPHA_CURVE")
        self.assertEqual(operation["curves"][0]["keys"][-1]["value"], 1.0)
        self.assertNotIn("Color.Scale Alpha", plan["unhandled_targets"])
        source["stages"][1]["typed_assignments"][-1]["curve_scale"] = 2.0
        with self.assertRaisesRegex(ValueError, "SEMANTIC_GPU_COMPOSITE_BINDING_MISMATCH"):
            lower_layer(source, OWNER)

    def test_source_sprite_scale_curve_uses_existing_scale_module(self):
        source = fixture()
        size = {"target_name": "ScaleSpriteSize.Uniform Curve Sprite Scale",
                "source_kind": "CURVE_DATA_INTERFACE",
                "curve_object": EMITTER + ".SizeCurve",
                "curve_channels": [curve("Curve")], "curve_scale": None}
        for stage in source["stages"]:
            stage["typed_assignments"].append(copy.deepcopy(size))
        plan = lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                           consumer="SPRITE")
        self.assertEqual(plan["operations"][-1]["operation"],
                         "PARTICLE_UNIFORM_SPRITE_SCALE_CURVE")
        self.assertNotIn(size["target_name"], plan["unhandled_targets"])
        source["stages"][1]["typed_assignments"][-1]["curve_object"] += "_different"
        with self.assertRaisesRegex(ValueError, "SEMANTIC_GPU_COMPOSITE_BINDING_MISMATCH"):
            lower_layer(source, EMITTER + ".NiagaraSpriteRendererProperties_0",
                        consumer="SPRITE")

    def test_unknown_clock_domain_does_not_silently_rescale(self):
        source = fixture()
        for stage in source["stages"]:
            stage["typed_assignments"][0]["curve_channels"][0]["keys"][1]["time"] = 2.0
        with self.assertRaisesRegex(ValueError, "SEMANTIC_CURVE_NORMALIZED_DOMAIN_UNVERIFIED"):
            lower_layer(source, OWNER)

    def test_missing_or_ambiguous_update_is_not_executable(self):
        source = fixture()
        source["stages"].pop(0)
        with self.assertRaisesRegex(ValueError, "SEMANTIC_UPDATE_STAGE_UNVERIFIED"):
            lower_layer(source, OWNER)


if __name__ == "__main__":
    unittest.main()
