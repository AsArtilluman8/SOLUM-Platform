"""Selected source bindings across packs; NOT emitter execution or visual parity."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from ueassettool.module_eval import (bind_callsite_parameters, UnresolvedCallInput,
                                   evaluate_graph, evaluate_assignment_call, source_system_parameters)
from ueassettool.module_graph import attach_source_policy_graphs, advance_module_graphs
from ueassettool.module_sources import inventory_module_sources
from ueassettool.motion_plan import plan_motion, plan_stage
from ueassettool.semantic_adapter import (
    _initialize_binding_contract, diagnose_layer_capabilities, diagnose_particle_setup, evaluate_initialize_birth)


ROOT = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
IDENTITY = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
MAP = {"object": "/Script/Niagara.NiagaraParameterMap", "container": "none"}
COLOR = {"object": "/Script/CoreUObject.LinearColor", "container": "none"}


class InitializeBindingTests(unittest.TestCase):
    def test_current_two_effects_full_birth_bodies_with_explicit_host_context(self):
        import runpy
        inspect = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                                    "scripts/probe_initialize_body.py"))["inspect_pipeline"]
        for effect, expected in (("slash_heavy_proj", 8), ("ultimate_chain_shield", 12)):
            pipeline = ROOT / "translated/warrior" / effect / "import_pipeline"
            if not (pipeline / "motion_bindings.json").is_file():
                self.skipTest("current source pipeline fixture absent: " + effect)
            result = inspect(pipeline)
            self.assertEqual(result["first_body_reasons"],
                             {"HOST_BODY_EVALUATED_SYNTHETIC_VM_ONLY": expected})
            self.assertFalse(result["runtime_admitted"])
            self.assertFalse(result["physical_executed"])
            for row in result["rows"]:
                birth = row["birth"]
                self.assertIn("Particles.MaterialRandom", birth["fields"])
                self.assertGreater(birth["fields"]["Particles.Lifetime"], 0)
                self.assertEqual(tuple(birth["fields"]["Particles.Position"]),
                    (0., 0., 0.) if birth["context"]["local_space"] else (173., 231., 389.))
                self.assertFalse(birth["runtime_admitted"])

    def test_failed_birth_is_atomic_and_owner_position_is_not_invented(self):
        pipeline = ROOT / "translated/warrior/slash_heavy_proj/import_pipeline"
        if not (pipeline / "motion_bindings.json").is_file():
            self.skipTest("current source pipeline absent")
        motion = json.loads((pipeline / "motion_bindings.json").read_text())
        emitter = next(key for key in motion["emitter_sim_targets"]
                       if key.endswith(".Lava_Splashes_2"))
        state = {"Niagara.GpuRandom": {"source_release": "UE5.1.1",
            "sim_target": "ENiagaraSimTarget::GPUComputeSim", "linear_thread_id": 8,
            "emitter_tick_counter": 9, "deterministic_counter": 0, "nondeterministic_counter": -1}}
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, "Engine.Owner.Position"):
            evaluate_initialize_birth(motion, emitter, vm_intrinsics=state)
        self.assertEqual(state, before)
        result = evaluate_initialize_birth(motion, emitter, vm_intrinsics=state,
                                          engine_parameters={"Engine.Owner.Position": (1., 2., 3.)})
        self.assertEqual(tuple(result["fields"]["Particles.Position"]), (1., 2., 3.))
        self.assertNotEqual(state, before)
        self.assertFalse(result["physical_executed"])
        with self.assertRaisesRegex(ValueError, "VM_BACKEND_MISMATCH"):
            evaluate_initialize_birth(motion, emitter,
                vm_intrinsics={"Niagara.GpuRandom": {"sim_target": "ENiagaraSimTarget::CPUSim"}})
        with self.assertRaisesRegex(ValueError, "VM_CONTEXT_INVALID"):
            evaluate_initialize_birth(motion, emitter, vm_intrinsics={"Niagara.GpuRandom": None})
        with self.assertRaisesRegex(ValueError, "ENGINE_CONTEXT_NAME_INVALID"):
            evaluate_initialize_birth(motion, emitter, engine_parameters={"Particles.Scale": (1,1,1)})

    def test_explicit_vm_context_reaches_real_heal_initialize_input_chain(self):
        # This is a host-only synthetic-VM dependency probe. It protects the
        # nested callsite/Assignment context path, not emitter seed scheduling.
        import runpy
        script = Path(__file__).resolve().parents[1] / "scripts/probe_initialize_body.py"
        if not (ROOT / "translated/three_pack_active_gap_matrix.json").is_file():
            self.skipTest("saved exact Heal source fixture absent")
        inspect = runpy.run_path(str(script))["inspect"]
        row = inspect(ROOT, (("Heal", "Vfx_HpUp"),))["rows"][0]
        self.assertEqual(row["selected_roots"], 7)
        self.assertEqual(row["source_graphs_blocked"], 0)
        self.assertEqual(sum(row["first_body_reasons"].values()), 7)
        self.assertEqual(row["first_body_reasons"].get(
            "HOST_BODY_EVALUATED_SYNTHETIC_VM_ONLY"), 6)
        self.assertNotIn("MODULE_EVAL_RNG_CONTEXT_MISSING", row["first_body_reasons"])
        self.assertEqual(row["first_body_reasons"].get(
            "MODULE_EVAL_COMPILER_LOCAL_SPACE_UNVERIFIED"), 1)
        self.assertFalse(row["runtime_admitted"])
        self.assertFalse(row["physical_executed"])

    def test_system_defaults_retain_unsupported_values_and_reject_ambiguous_owner(self):
        system = {"object": "system", "exposed_parameter_count": 2, "exposed_parameters": [
            {"name": "User.Size", "value": {"status": "VERIFIED", "value": 2.5}},
            {"name": "User.Unknown", "value": {"status": "RAW_VERIFIED"}}]}
        motion = {"emitter_systems": {"emitter": ["system"]}, "system_parameter_sources": {"system": system}}
        result = source_system_parameters(motion, "emitter")
        self.assertEqual(result["InputMap"]["User.Size"], 2.5)
        self.assertIsInstance(result["InputMap"]["User.Unknown"], UnresolvedCallInput)
        self.assertEqual(source_system_parameters(motion, "no_context"), {})
        with self.assertRaises(TypeError):
            json.dumps(result)
        motion["emitter_systems"]["emitter"].append("other")
        with self.assertRaisesRegex(ValueError, "OWNER_AMBIGUOUS"):
            source_system_parameters(motion, "emitter")
        motion["emitter_systems"]["emitter"] = ["system"]
        system["exposed_parameters"][1]["name"] = "user.size"
        with self.assertRaisesRegex(ValueError, "NAME_UNVERIFIED"):
            source_system_parameters(motion, "emitter")

    def test_linked_read_observes_its_snapshot_before_later_write(self):
        f = {"object": "/Script/Niagara.NiagaraFloat", "container": "none"}
        def node(index, kind, name):
            return {"object": name, "export_index": index, "class": kind,
                    "pins": [{"pin_id": "src", "name": "Source", "direction": "input", "type": MAP}]}
        stage = {"nodes": [
            {"object": "input", "export_index": 1, "class": "NiagaraNodeInput", "pins": []},
            node(2, "NiagaraNodeParameterMapSet", "first"),
            node(3, "NiagaraNodeParameterMapGet", "read"),
            node(4, "NiagaraNodeParameterMapSet", "second"),
            node(5, "NiagaraNodeParameterMapSet", "override"),
            node(6, "NiagaraNodeFunctionCall", "init")],
            "edges": [{"source_node": a, "source_pin": "out", "target_node": b, "target_pin": "src"}
                      for a, b in ((1,2), (2,3), (2,4), (4,5), (5,6))],
            "typed_assignments": [
                {"target_node": 2, "target_name": "Particles.Size", "target_type": f,
                 "source_kind": "LITERAL_OVERRIDE", "literal": "3"},
                {"target_node": 4, "target_name": "Particles.Size", "target_type": f,
                 "source_kind": "LITERAL_OVERRIDE", "literal": "9"},
                {"target_node": 5, "target_name": "Init.Size", "source_kind": "LINKED_PARAMETER_READ",
                 "source_node": 3, "source_pin": "value", "source_parameter": "Particles.Size"}]}
        stage["nodes"][2]["pins"].append({"pin_id": "value", "name": "Particles.Size",
            "direction": "output", "type": f})
        result = bind_callsite_parameters(stage, {"node": "init", "display_name": "Init"})
        self.assertEqual(result["Module.Size"], 3)
        self.assertEqual(result["InputMap"]["Particles.Size"], 9)
        stage["typed_assignments"][-1]["source_parameter"] = "User.Absent"
        stage["nodes"][2]["pins"][-1]["name"] = "User.Absent"
        result = bind_callsite_parameters(stage, {"node": "init", "display_name": "Init"}, defer_unresolved=True)
        self.assertIsInstance(result["Module.Size"], UnresolvedCallInput)
        with self.assertRaisesRegex(ValueError, "DYNAMIC_INPUT_UNLOWERED"):
            bind_callsite_parameters(stage, {"node": "init", "display_name": "Init"})

    def test_real_portal_assignment_payload_and_embedded_call_survive_translation(self):
        for pack, asset in (("Portal", "NS_ArchGate"), ("Heal", "Vfx_HpUp")):
            with self.subTest(pack=pack):
                self._assert_assignment_source_pack(pack, asset)

    def _assert_assignment_source_pack(self, pack, asset):
        from ueassettool.effect_semantic_gap import dependency_breadth
        from ueassettool.vfx_pipeline import _decode_raw_niagara
        catalog_path = ROOT / "translated/three_pack_effect_catalog.json"
        if not catalog_path.is_file():
            self.skipTest("saved Portal source fixture absent")
        catalog = json.loads(catalog_path.read_text())["niagara_systems"]
        effect = next(e for e in catalog if e["pack"] == pack
                      and e["object"].endswith("." + asset))
        saved = json.loads((ROOT / "translated/_matrix_cache" / pack /
                           (effect["source_sha256"] + ".niagara.summary.json")).read_text())
        source = Path(saved["source"]["path"])
        if not source.is_file():
            self.skipTest("exact Portal source package absent")
        # One fresh extraction is necessary because saved stage IR omitted this payload.
        source_contracts = {}
        fresh = _decode_raw_niagara(source, source_contracts=source_contracts)
        self.assertEqual(fresh["source"]["sha256"], effect["source_sha256"])
        motion = plan_motion(fresh)
        assignments = [(stage, node) for stage in motion["stages"] for node in stage["nodes"]
                       if node["class"] == "NiagaraNodeAssignment"]
        self.assertGreater(len(assignments), 0)
        for stage, node in assignments:
            payload = node["source_properties"]
            targets, defaults = payload["AssignmentTargets"], payload["AssignmentDefaultValues"]
            self.assertEqual(targets["count"], len(targets["items"]))
            self.assertEqual(targets["count"], len(defaults["items"]))
            call = next(call for call in stage["function_calls"] if call["node"] == node["object"])
            self.assertEqual(call["node_class"], "NiagaraNodeAssignment")
            self.assertEqual(call["function_script"], payload["FunctionScript"]["object"])
            self.assertIn(call["function_script"], motion["local_function_sources"])
        inventory = inventory_module_sources(motion, source, {"Niagara": ROOT / "ue50_builtin_selected"})
        local = [row for row in inventory["functions"] if row["source_scope"] == "SAME_PACKAGE"]
        self.assertGreater(len(local), 0)
        for row in local:
            self.assertEqual(row["source_sha256"], effect["source_sha256"])
            self.assertEqual(row["state"], "PRESENT_HASHED_GRAPH_UNVERIFIED")
        self.assertFalse(inventory["executable"])
        with tempfile.TemporaryDirectory(prefix="solum_assignment_source_") as directory:
            subset = {**inventory, "functions": local}
            progress = advance_module_graphs(subset, directory, "assignment-source-test", 64,
                                            source_contracts=source_contracts)
            self.assertEqual(progress["blocked_count"], 0)
            self.assertEqual(progress["pending_count"], 0)
            cached = advance_module_graphs(subset, directory, "assignment-source-test", 64)
            self.assertEqual(cached["new_compile_attempts"], 0)
            graphs = {}
            for row in progress["functions"]:
                graph = json.loads(Path(row["artifact"]).read_text())["graph"]
                graphs[row["identity"] + "|" + str(row["selected_script_version"])] = graph
                self.assertEqual(graph["source_sha256"], effect["source_sha256"])
                # Inputs are explicit host vectors, not guessed runtime particle truth.
                values = {}
                for node in graph["nodes"]:
                    if node["kind"] != "NiagaraNodeParameterMapSet":
                        continue
                    for pin in node["pins"]:
                        if pin["direction"] != "input" or pin["name"] in ("Source", "Add", "None"):
                            continue
                        typ = pin["type"]["object"]
                        values[pin["name"]] = {
                            "/Script/Niagara.NiagaraFloat": 7.25,
                            "/Script/Niagara.NiagaraInt32": 7,
                            "/Script/Niagara.NiagaraBool": True,
                            "/Script/CoreUObject.Vector2D": (7.25, 2.5),
                            "/Script/CoreUObject.Vector2f": (7.25, 2.5),
                            "/Script/CoreUObject.Vector": (7.25, 2.5, 1.0),
                            "/Script/CoreUObject.Vector3f": (7.25, 2.5, 1.0),
                            "/Script/Niagara.NiagaraPosition": (7.25, 2.5, 1.0),
                            "/Script/CoreUObject.Vector4f": (7.25, 2.5, 1.0, 0.5),
                            "/Script/CoreUObject.Quat4f": (0.0, 0.0, 0.0, 1.0),
                            "/Script/CoreUObject.LinearColor": (0.2, 0.4, 0.6, 0.8),
                        }[typ]
                original = {"InputMap": {"User.Keep": 123, **{
                    "Module." + name: value for name, value in values.items()}}}
                result = evaluate_graph(graph, original)
                self.assertEqual({name: result[name] for name in values}, values)
                self.assertEqual(result["User.Keep"], 123)
                self.assertNotIn("Particles.MySize", original["InputMap"])
                self.assertFalse(graph["executable"])
            # Exact linked input roots plus their transitive source graphs use
            # the SAME policy cache, not a Heal-specific quaternion shortcut.
            linked_keys = {(r.get("source_function"), r.get("source_function_version"))
                           for s in motion["stages"] for r in s["typed_assignments"]
                           if r.get("source_kind") == "LINKED_FUNCTION_UNEXECUTED"}
            selected = {**inventory, "functions": [r for r in inventory["functions"]
                if r["source_scope"] == "SAME_PACKAGE" or
                r["identity"] == IDENTITY or
                (r["identity"], r["selected_script_version"]) in linked_keys]}
            linked_progress = attach_source_policy_graphs(motion, selected, directory,
                "assignment-source-test", source_contracts=source_contracts)
            graphs = motion["source_module_graphs"]
            cached_linked = attach_source_policy_graphs(motion, selected, directory,
                "assignment-source-test", source_contracts=source_contracts)
            self.assertEqual(cached_linked["new_compile_attempts"], 0)
            executed, blocked, context_executed, context_blocked = 0, [], 0, []
            context_baseline = 0
            for stage, node in assignments:
                call = next(c for c in stage["function_calls"] if c["node"] == node["object"])
                baseline_ok = False
                try:
                    result = evaluate_assignment_call(stage, call, assignment_graphs=graphs)
                    self.assertEqual(set(result), {t["name"] for t in node["source_properties"][
                        "AssignmentTargets"]["items"] if t["name"] != "None"})
                    executed += 1
                    baseline_ok = True
                except ValueError as exc:
                    blocked.append(str(exc).split(":", 1)[0])
                emitter = next((e for e, pointers in motion["emitter_stage_scripts"].items()
                                if stage["script"] in pointers.values() and e in motion["emitter_systems"]), None)
                if emitter is not None:
                    context_baseline += int(baseline_ok)
                    try:
                        evaluate_assignment_call(stage, call, source_system_parameters(motion, emitter),
                                                 assignment_graphs=graphs, compiler_context={
                            "usage": stage["usage"], "local_space": motion["emitter_local_spaces"].get(emitter),
                            "sim_target": motion["emitter_sim_targets"].get(emitter),
                            "determinism": motion["emitter_random_contexts"].get(emitter, {}).get("deterministic")})
                        context_executed += 1
                    except ValueError as exc:
                        context_blocked.append(str(exc).split(":", 1)[0])
            self.assertGreater(executed, 0, blocked)
            self.assertGreater(context_executed, context_baseline, context_blocked)
            # The real rotation consumes a source random angle; source defaults
            # alone do not supply current RNG/particle/dispatch context.
            self.assertTrue(all(reason in ("MODULE_EVAL_RNG_CONTEXT_MISSING",
                "MODULE_EVAL_PARAMETER_MISSING", "MODULE_EVAL_ENGINE_CONTEXT_MISSING",
                "MODULE_EVAL_COMPILER_DETERMINISM_UNVERIFIED")
                for reason in context_blocked), context_blocked)
            self.assertTrue(all(reason not in ("MODULE_EVAL_CALL_ASSIGNMENT_WRITES_UNLOWERED",
                "MODULE_EVAL_CALL_ASSIGNMENT_PAYLOAD_UNAVAILABLE") for reason in blocked), blocked)
            from collections import Counter
            print("SOURCE_ASSIGNMENT_GATE=" + json.dumps({"pack": pack, "asset": asset,
                "source_sha256": effect["source_sha256"], "generated_graphs": len(local),
                "linked_graphs_available": len(graphs) - len(local),
                "linked_graphs_blocked": linked_progress["blocked_count"],
                "serialized_call_positions": len(assignments), "bound_calls_executed": executed,
                "source_defaults_calls_executed": context_executed,
                "matching_context_baseline_calls": context_baseline,
                "source_defaults_remaining_reasons": dict(Counter(context_blocked)),
                "remaining_dependency_reasons": dict(Counter(blocked)), "runtime_admitted": False}))
            # Reuse this fresh owning-package decode to expose the next shared
            # selected Initialize obligations, rather than launch another audit.
            bindings = [_initialize_binding_contract(motion, emitter) for emitter in motion["emitter_systems"]]
            bodies = [body for binding in bindings for body in binding.get("bindings", [])]
            print("SOURCE_INITIALIZE_NEXT_GATE=" + json.dumps({"pack": pack, "asset": asset,
                "active_roots": len(bodies), "nested_functions": sorted({str(n["identity"])
                    for body in bodies for n in body["active_nested_functions"]}),
                "operators": sorted({op for body in bodies for op in body["active_operators"]}),
                "barriers": [barrier for binding in bindings for barrier in binding.get("barriers", [])],
                "runtime_admitted": False}))
        before, after = dependency_breadth(saved), dependency_breadth(fresh)
        def extraction_gaps(result):
            return [f for stage in result["stages"] for f in stage["findings"]
                    if f["reason_code"] == "ASSIGNMENT_PAYLOAD_OMITTED_FROM_STAGE_IR"]
        # A source-hash/decoder-keyed summary may already have been refreshed
        # by the bounded cross-pack gate. Do not require a stale fixture.
        if extraction_gaps(before):
            self.assertLess(len(extraction_gaps(after)), len(extraction_gaps(before)))
        self.assertEqual(extraction_gaps(after), [])
        self.assertEqual(len(before["stages"]), len(after["stages"]))
        self.assertGreater(sum(len(stage["findings"]) for stage in after["stages"]), 0)
        self.assertFalse(after["executable"])  # extraction closure != generated writes executor

    def test_exact_parameter_read_and_nearest_map_write_ignore_unrelated_nodes(self):
        def pin(ident, name, direction, typ):
            return {"pin_id": ident, "name": name, "direction": direction, "type": typ}
        nodes = [
            {"object": "input", "export_index": 1, "class": "NiagaraNodeInput", "pins": []},
            {"object": "old", "export_index": 2, "class": "NiagaraNodeParameterMapSet",
             "pins": [pin("src", "Source", "input", MAP)]},
            {"object": "current", "export_index": 3, "class": "NiagaraNodeParameterMapSet",
             "pins": [pin("src", "Source", "input", MAP)]},
            {"object": "init", "export_index": 4, "class": "NiagaraNodeFunctionCall",
             "pins": [pin("map", "InputMap", "input", MAP)]}]
        stage = {"nodes": nodes, "edges": [
            {"source_node": 1, "source_pin": "out", "target_node": 2, "target_pin": "src"},
            {"source_node": 2, "source_pin": "out", "target_node": 3, "target_pin": "src"},
            {"source_node": 3, "source_pin": "out", "target_node": 4, "target_pin": "map"}],
            "typed_assignments": [
                {"target_node": 2, "target_name": "Initialize.Color", "source_kind": "LINKED_NODE_UNEXECUTED"},
                {"target_node": 3, "target_name": "Initialize.Color", "source_kind": "LINKED_PARAMETER_READ",
                 "source_parameter": "User.Tint"},
                {"target_node": 999, "target_name": "Initialize.Color", "source_kind": "LINKED_NODE_UNEXECUTED"}]}
        call = {"display_name": "Initialize", "node": "init"}
        params = {"InputMap": {"User.Tint": (1, 2, 3, 4), "Module.Color": (9, 9, 9, 9)}}
        before = copy.deepcopy(params)
        result = bind_callsite_parameters(stage, call, params)
        self.assertEqual(result["Module.Color"], (1, 2, 3, 4))
        self.assertEqual(result["InputMap"]["Module.Color"], (1, 2, 3, 4))
        self.assertEqual(params, before)
        unresolved = bind_callsite_parameters(stage, call, defer_unresolved=True)
        self.assertIsInstance(unresolved["Module.Color"], UnresolvedCallInput)
        self.assertEqual(unresolved["Module.Color"].source_parameter, "User.Tint")
        with self.assertRaisesRegex(ValueError, "DYNAMIC_INPUT_UNLOWERED"):
            bind_callsite_parameters(stage, call)
        stage["edges"][0]["source_node"] = 3
        with self.assertRaisesRegex(ValueError, "MAP_CYCLE"):
            bind_callsite_parameters(stage, call, params)

    def test_motion_preserves_linked_read_pin_and_rejects_type_mismatch(self):
        a = {"pin_id": "field", "name": "User.Tint", "type": COLOR, "direction": "output",
             "status": "VERIFIED", "links": [{"node_index": 2, "pin_id": "value"}]}
        b = {"pin_id": "value", "name": "Initialize.Color", "type": COLOR, "direction": "input",
             "status": "VERIFIED", "links": [{"node_index": 1, "pin_id": "field"}]}
        script = {"object": "Fx.Spawn", "usage": "ENiagaraScriptUsage::ParticleSpawnScript",
                  "graph": {"assignment_status": "VERIFIED"}, "binding_graph": {"nodes": [
                      {"export_index": 1, "class": "NiagaraNodeParameterMapGet", "pins": [a]},
                      {"export_index": 2, "class": "NiagaraNodeParameterMapSet", "pins": [b]}]}}
        row = plan_stage(script)["typed_assignments"][0]
        self.assertEqual(row["source_kind"], "LINKED_PARAMETER_READ")
        self.assertEqual(row["source_parameter"], "User.Tint")
        a["type"] = {"object": "/Script/Niagara.NiagaraFloat", "container": "none"}
        row = plan_stage(script)["typed_assignments"][0]
        self.assertEqual(row["source_kind"], "LINKED_PARAMETER_TYPE_UNVERIFIED")
        with self.assertRaisesRegex(ValueError, "DYNAMIC_INPUT_UNLOWERED"):
            bind_callsite_parameters({"typed_assignments": [row]}, {"display_name": "Initialize"},
                                     {"User.Tint": (1, 2, 3, 4)})

    def test_three_pack_real_selected_binding_roots_cache_and_no_admission(self):
        catalog_path = ROOT / "translated/three_pack_effect_catalog.json"
        if not catalog_path.is_file():
            self.skipTest("saved exact three-pack fixtures unavailable")
        catalog = json.loads(catalog_path.read_text())["niagara_systems"]
        for pack, asset, ue in (("Heal", "Vfx_HpUp", "ue50"),
                                ("Portal", "NS_ArchGate", "ue50"),
                                ("Warrior", "PS_BarBar_FireWall_Slash", "ue51")):
            with self.subTest(pack=pack):
                effect = next(e for e in catalog if e["pack"] == pack
                              and e["object"].rsplit(".", 1)[-1] == asset)
                path = ROOT / "translated/_matrix_cache" / pack / (effect["source_sha256"] + ".niagara.summary.json")
                source = ROOT / (ue + "_builtin_selected/Modules/Spawn/Initialization/V2/InitializeParticle.uasset")
                if not path.is_file() or not source.is_file():
                    self.skipTest("exact saved source/builtin absent")
                summary = json.loads(path.read_text())
                self.assertEqual(summary["source"]["sha256"], effect["source_sha256"])
                active = {(h.get("emitter") or {}).get("object") for system in summary["systems"]
                          for h in system.get("emitters", []) if h.get("enabled")}
                # Keep generated Assignment function bodies from the same
                # package; pruning to Spawn stages creates a false gap.
                motion = plan_motion(summary)
                mounts = {"Niagara": ROOT / (ue + "_builtin_selected")}
                inventory = inventory_module_sources(motion, summary["source"]["path"], mounts)
                with tempfile.TemporaryDirectory(prefix="solum_init_binding_") as directory:
                    result = attach_source_policy_graphs(motion, inventory, directory, "selected-binding-test")
                    cached = attach_source_policy_graphs(motion, inventory, directory, "selected-binding-test")
                    self.assertEqual(result["blocked_count"], 0)
                    self.assertEqual(cached["new_compile_attempts"], 0)
                    count = 0
                    assignment_barriers = 0
                    for emitter in sorted(active):
                        binding = _initialize_binding_contract(motion, emitter)
                        if binding["status"] == "NOT_PRESENT":
                            continue
                        count += 1
                        self.assertEqual(binding["execution_status"], "NOT_EXECUTED")
                        for barrier in binding["barriers"]:
                            assignment_barriers += 1
                        if binding["barriers"]:
                            self.assertEqual(binding["status"], "BINDING_BLOCKED")
                            checks = diagnose_layer_capabilities(motion, emitter, "MESH")
                            receipt = next(c for c in checks if
                                           c["capability"] == "INITIALIZE_SELECTED_BINDINGS")
                            self.assertEqual(receipt["status"], "BLOCKED")
                            self.assertEqual(receipt["binding_barriers"], binding["barriers"])
                        for body in binding["bindings"]:
                            self.assertEqual(body["source_identity"], IDENTITY)
                            self.assertEqual(body["source_sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
                            self.assertFalse(body["executable"])
                        # Binding diagnostics do NOT remove setup's actual executor barrier.
                        setup = diagnose_particle_setup(motion, emitter, "MESH")
                        self.assertEqual(setup["status"], "UNSUPPORTED")
                    self.assertGreater(count, 0)
                    self.assertEqual(assignment_barriers, 0)


if __name__ == "__main__":
    unittest.main()
