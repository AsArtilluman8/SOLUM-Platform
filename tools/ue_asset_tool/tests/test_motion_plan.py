import copy
import unittest
from ueassettool.motion_plan import plan_stage, plan_motion


def fixture():
    return {"object": "/Game/Any.Update", "usage": "UpdateScript",
            "graph": {"assignment_status": "VERIFIED"},
            "binding_graph": {"nodes": [
                {"export_index": 9, "pins": [{"status": "VERIFIED", "pin_id": "in", "direction": "input",
                    "value_source": "LINKED_GRAPH", "literal": "WRONG_DEFAULT",
                    "links": [{"node_index": 20, "pin_id": "out"}]}]},
                {"export_index": 20, "pins": [{"status": "VERIFIED", "pin_id": "out", "direction": "output",
                    "links": [{"node_index": 9, "pin_id": "in"}]}]}]},
            "rapid_iteration_parameters": [{"name": "Any.Value", "value": 0.0}]}


class MotionPlanTests(unittest.TestCase):
    def test_color_curve_and_renderer_info_are_distinct_capabilities(self):
        script = {"object": "Fx.Update", "usage": "Update", "graph": {"assignment_status": "VERIFIED"},
                  "function_calls": [{"node": "Fx.ColorFunction", "display_name": "ColorFromCurve",
                                      "function_script": "Niagara.ColorFromCurve"}],
                  "binding_graph": {"nodes": [
                      {"export_index": 1, "class": "NiagaraNodeInput", "object": "Fx.CurveInput",
                       "pins": [{"pin_id": "curve", "direction": "output", "status": "VERIFIED",
                                 "links": [{"node_index": 2, "pin_id": "curveIn"}]}]},
                      {"export_index": 2, "class": "NiagaraNodeParameterMapSet", "object": "Fx.CurveMap",
                       "pins": [{"pin_id": "curveIn", "name": "ColorFromCurve.ColorCurve",
                                 "direction": "input", "status": "VERIFIED",
                                 "links": [{"node_index": 1, "pin_id": "curve"}]},
                                {"pin_id": "mapOut", "direction": "output", "status": "VERIFIED",
                                 "links": [{"node_index": 3, "pin_id": "mapIn"}]}]},
                      {"export_index": 3, "class": "NiagaraNodeFunctionCall", "object": "Fx.ColorFunction",
                       "pins": [{"pin_id": "mapIn", "name": "InputMap", "direction": "input",
                                 "status": "VERIFIED", "links": [{"node_index": 2, "pin_id": "mapOut"}]},
                                {"pin_id": "colorOut", "direction": "output", "status": "VERIFIED",
                                 "links": [{"node_index": 4, "pin_id": "colorIn"}]}]},
                      {"export_index": 4, "class": "NiagaraNodeParameterMapSet", "object": "Fx.Result",
                       "pins": [{"pin_id": "colorIn", "name": "Color.Color", "direction": "input",
                                 "status": "VERIFIED", "links": [{"node_index": 3, "pin_id": "colorOut"}]}]},
                      {"export_index": 5, "class": "NiagaraNodeInput", "object": "Fx.RendererInfo",
                       "pins": [{"pin_id": "rendererOut", "direction": "output", "status": "VERIFIED",
                                 "links": [{"node_index": 6, "pin_id": "rendererIn"}]}]},
                      {"export_index": 6, "class": "NiagaraNodeParameterMapSet", "object": "Fx.RendererMap",
                       "pins": [{"pin_id": "rendererIn", "name": "SubUVAnimation.Sprite Renderer",
                                 "type": {"object": "/Script/Niagara.NiagaraDataInterfaceSpriteRendererInfo"},
                                 "direction": "input", "status": "VERIFIED",
                                 "links": [{"node_index": 5, "pin_id": "rendererOut"}]}]},
                  ]}}
        curves = [{"object": "Fx.CurveInput.ColorCurve", "channels": [{"keys": []}]}]
        rows = plan_stage(script, curves)["typed_assignments"]
        self.assertEqual(next(row for row in rows if row["target_name"] == "Color.Color")
                         ["source_kind"], "LINKED_CURVE_FUNCTION")
        info = next(row for row in rows if row["target_name"].startswith("SubUVAnimation"))
        self.assertEqual(info["source_kind"], "DATA_INTERFACE_BINDING_REQUIRED")
        self.assertEqual(info["source_data_interface_type"],
                         "/Script/Niagara.NiagaraDataInterfaceSpriteRendererInfo")

    def test_curve_identity_follows_function_map_and_not_a_similarly_named_emitter(self):
        script = {"object": "other.Update", "usage": "Update", "graph": {"assignment_status": "VERIFIED"},
                  "function_calls": [{"node": "other.Curve", "display_name": "FloatFromCurve",
                                      "function_script": "FloatFromCurve", "selected_script_version": "v1"}],
                  "binding_graph": {"nodes": [
                      {"export_index": 1, "class": "NiagaraNodeInput", "object": "other.Input",
                       "pins": [{"pin_id": "curve", "direction": "output", "status": "VERIFIED", "links": []}]},
                      {"export_index": 2, "class": "NiagaraNodeParameterMapSet", "object": "other.Map",
                       "pins": [{"pin_id": "curveIn", "name": "FloatFromCurve.FloatCurve", "direction": "input",
                                  "status": "VERIFIED", "links": [{"node_index": 1, "pin_id": "curve"}]},
                                {"pin_id": "mapOut", "name": "Dest", "direction": "output",
                                 "status": "VERIFIED", "links": []}]},
                      {"export_index": 3, "class": "NiagaraNodeFunctionCall", "object": "other.Curve",
                       "pins": [{"pin_id": "mapIn", "name": "InputMap", "direction": "input",
                                  "status": "VERIFIED", "links": [{"node_index": 2, "pin_id": "mapOut"}]},
                                {"pin_id": "value", "name": "Value", "direction": "output",
                                 "status": "VERIFIED", "links": []}]},
                      {"export_index": 4, "class": "NiagaraNodeParameterMapSet", "object": "other.Output",
                       "pins": [{"pin_id": "alpha", "name": "DynamicMaterialParameters.Index 0 Param 1",
                                  "direction": "input", "status": "VERIFIED",
                                  "links": [{"node_index": 3, "pin_id": "value"}]}]}]}}
        curves = [{"object": "wrong.Input.Curve", "channels": [{"keys": [{"time": 0, "value": 7}]}]},
                  {"object": "other.Input.Curve", "channels": [{"keys": [{"time": 0, "value": 1}]}]}]
        plan = plan_stage(script, curves)
        alpha = next(a for a in plan["typed_assignments"] if a["target_name"].startswith("Dynamic"))
        self.assertEqual(alpha["curve_object"], "other.Input.Curve")
        self.assertEqual(alpha["source_function_version"], "v1")
        self.assertEqual(alpha["source_kind"], "LINKED_CURVE_FUNCTION")
        self.assertEqual(alpha["particle_age_semantics"], "NOT_CERTIFIED")
        self.assertFalse(plan["executable"])
        plan = plan_stage(script, curves[:1])
        alpha = next(a for a in plan["typed_assignments"] if a["target_name"].startswith("Dynamic"))
        self.assertEqual(alpha["source_kind"], "CURVE_IDENTITY_MISSING")

    def test_order_from_links_not_export_indices_and_no_default_substitution(self):
        source = fixture(); saved = copy.deepcopy(source)
        plan = plan_stage(source)
        self.assertEqual(plan["node_order"], [20, 9])
        self.assertEqual(len(plan["edges"]), 1)
        self.assertIsNone(plan["input_bindings"][0]["literal"])
        self.assertEqual(plan["state"], "BINDING_IR_ONLY")
        self.assertFalse(plan["executable"])
        self.assertEqual(source, saved)

    def test_missing_link_fails_closed(self):
        source = fixture(); source["binding_graph"]["nodes"].pop()
        self.assertEqual(plan_stage(source)["blockers"][0]["reason_code"], "MOTION_LINK_TARGET_MISSING")

    def test_cycles_block(self):
        source = fixture()
        for i, other in ((0, 20), (1, 9)):
            source["binding_graph"]["nodes"][i]["pins"].extend([
                {"pin_id": "cycle_in", "direction": "input", "links": [
                    {"node_index": other, "pin_id": "cycle_out"}]},
                {"pin_id": "cycle_out", "direction": "output", "links": []}])
        self.assertIn("MOTION_BINDING_CYCLE", [b["reason_code"] for b in plan_stage(source)["blockers"]])

    def test_revision_includes_constants_and_no_execution_promotion(self):
        source = fixture(); before = plan_stage(source)["sha256"]
        source["rapid_iteration_parameters"][0]["value"] = 2
        self.assertNotEqual(before, plan_stage(source)["sha256"])
        plan = plan_motion({"scripts": [source]})
        self.assertEqual(plan["stage_count"], 1)
        self.assertFalse(plan["executable"])

    def test_verified_emitter_space_is_preserved_without_guessing(self):
        source = fixture()
        plan = plan_motion({"scripts": [source], "emitters": [
            {"object": "/Game/Fx.Fx.Projectile_0", "truth_status": "VERIFIED",
             "local_space": True},
            {"object": "/Game/Fx.Fx.Unknown_1", "truth_status": "VERIFIED",
             "local_space": None, "sim_target": "ENiagaraSimTarget::CPUSim",
             "deterministic": False, "random_seed": 7}]})
        self.assertEqual(plan["emitter_local_spaces"], {"/Game/Fx.Fx.Projectile_0": True})
        self.assertEqual(plan["emitter_sim_targets"],
                         {"/Game/Fx.Fx.Unknown_1": "ENiagaraSimTarget::CPUSim"})
        self.assertEqual(plan["emitter_random_contexts"],
                         {"/Game/Fx.Fx.Unknown_1": {"deterministic": False,
                                                   "random_seed": 7}})

    def test_emitter_random_policy_is_preserved_without_runtime_seed_fabrication(self):
        source = fixture()
        emitters = [{"object": "A", "truth_status": "VERIFIED", "local_space": True,
                     "deterministic": False, "random_seed": -7},
                    {"object": "B", "truth_status": "VERIFIED", "local_space": False,
                     "deterministic": True, "random_seed": 9},
                    {"object": "C", "truth_status": "VERIFIED", "local_space": True,
                     "deterministic": True, "random_seed": True},
                    {"object": "D", "truth_status": "UNVERIFIED", "local_space": True,
                     "deterministic": True, "random_seed": 8}]
        plan = plan_motion({"scripts": [source], "emitters": emitters})
        self.assertEqual(plan["emitter_random_contexts"], {
            "A": {"deterministic": False, "random_seed": -7},
            "B": {"deterministic": True, "random_seed": 9},
            "C": {"deterministic": True}})
        self.assertFalse(plan["executable"])

    def test_reports_semantic_gaps_separately_from_binding_graph_failures(self):
        source = fixture()
        source["binding_graph"]["nodes"][0]["class"] = "NiagaraNodeParameterMapSet"
        source["binding_graph"]["nodes"][0]["pins"][0]["name"] = "Particles.Velocity"
        source["binding_graph"]["nodes"][1]["class"] = "NiagaraNodeFunctionCall"
        source["binding_graph"]["nodes"][1]["object"] = "other.Function"
        source["function_calls"] = [{"node": "other.Function", "display_name": "AddVelocity"}]
        source["rapid_iteration_parameters"].append(
            {"name": "Constants.Any.AddVelocity.Speed", "value": 12.5})
        result = plan_motion({"scripts": [source]})
        self.assertEqual(result["blocker_counts"], {})
        self.assertEqual(result["additional_semantic_obligations"],
                         {"LINKED_FUNCTION_UNEXECUTED": 1})
        assignment = result["stages"][0]["typed_assignments"][0]
        self.assertEqual(assignment["source_function_instance_name"], "AddVelocity")
        self.assertEqual(assignment["source_function_rapid_parameters"],
                         [{"name": "Speed", "value": 12.5}])
        self.assertFalse(result["executable"])

    def test_unverified_stage_and_duplicate_ids_block(self):
        source = fixture(); source["graph"] = {}
        source["binding_graph"]["nodes"].append(source["binding_graph"]["nodes"][0])
        reasons = [b["reason_code"] for b in plan_stage(source)["blockers"]]
        self.assertIn("MOTION_STAGE_GRAPH_NOT_VERIFIED", reasons)
        self.assertIn("MOTION_DUPLICATE_OR_MISSING_NODE_ID", reasons)
