#!/usr/bin/env python3
"""Bounded host-only selected Initialize body diagnostic for three-pack fixtures.

Synthetic VM inputs expose the next operator gap; they are never runtime truth,
source-equivalent particle output, or a publication/admission signal.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from ueassettool.module_eval import (
    bind_callsite_parameters, evaluate_graph, resolve_callsite_static_switches,
    resolve_compiler_static_switches, source_system_parameters,
)
from ueassettool.effect_matrix import _active_row
from ueassettool.module_graph import attach_source_policy_graphs
from ueassettool.module_sources import inventory_module_sources
from ueassettool.motion_plan import plan_motion
from ueassettool.semantic_adapter import _active_initialize_calls, evaluate_initialize_birth
from ueassettool.birth_program import compile_initialize_birth
from ueassettool.vfx_pipeline import _decoder_fingerprint


ROOT = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
TARGETS = (("Heal", "Vfx_HpUp"), ("Portal", "NS_ArchGate"),
           ("Warrior", "PS_BarBar_Ultimate_Chain_Shield"))
IDENTITY = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"


def inspect_pipeline(directory):
    """Same host diagnostic on CURRENT active owners; never a sampled recipe.

    Nonzero synthetic owner/VM values intentionally expose missing binding and
    coordinate handling. The receipt cannot be used as particle runtime data.
    """
    directory = Path(directory)
    motion_bytes = (directory / "motion_bindings.json").read_bytes()
    plan_bytes = (directory / "effect_plan.json").read_bytes()
    motion, plan = json.loads(motion_bytes), json.loads(plan_bytes)
    rows = []
    for owner in plan["nodes"]:
        emitter = owner["owner"].rsplit(".", 1)[0]
        if emitter not in motion["emitter_stage_scripts"]:
            raise ValueError("INITIALIZE_PROBE_OWNER_NOT_IN_SOURCE:" + emitter)
        target = motion["emitter_sim_targets"].get(emitter)
        state = {"source_release": "UE5.1.1" if str(motion["source_engine"]).startswith("5.1")
                 else "UE5.0.0" if str(motion["source_engine"]).startswith("5.0") else "UNVERIFIED",
                 "sim_target": target}
        if target == "ENiagaraSimTarget::CPUSim":
            state.update(current_seed=823, lane_index=2)
            intrinsics = {"Niagara.CpuVectorVmRandom": state}
        else:
            state.update(deterministic_counter=0, nondeterministic_counter=-1,
                         linear_thread_id=7, emitter_tick_counter=13)
            intrinsics = {"Niagara.GpuRandom": state}
        row = {"owner": owner["owner"], "consumer": owner["consumer"]}
        try:
            row["birth_program"] = compile_initialize_birth(motion, emitter)
        except (KeyError, TypeError, ValueError) as exc:
            row["birth_program_blocker"] = str(exc)
        try:
            row["birth"] = evaluate_initialize_birth(motion, emitter,
                engine_parameters={"Engine.Owner.Position": (173.0, 231.0, 389.0)},
                vm_intrinsics=intrinsics)
            row["status"] = "HOST_BODY_EVALUATED_SYNTHETIC_VM_ONLY"
            row["vm_after"] = intrinsics
        except (KeyError, TypeError, ValueError) as exc:
            row.update(status="BLOCKED", reason_code=str(exc).split(":", 1)[0], detail=str(exc))
        rows.append(row)
    return {"schema": "solum.initialize-body-host-probe/v1", "pipeline": str(directory),
            "motion_sha256": hashlib.sha256(motion_bytes).hexdigest(),
            "effect_plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
            "tool_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (Path(__file__), *(Path(__file__).resolve().parents[1] / "src/ueassettool" / name
                    for name in ("module_eval.py", "semantic_adapter.py", "birth_program.py")))},
            "context": "SYNTHETIC_VM_DIAGNOSTIC_NOT_SOURCE_RUNTIME",
            "runtime_admitted": False, "physical_executed": False,
            "first_body_reasons": dict(Counter(row["status"] if row["status"] != "BLOCKED"
                                               else row["reason_code"] for row in rows)),
            "rows": rows}


def inspect(root=ROOT, targets=TARGETS):
    rows = json.loads((root / "translated/three_pack_active_gap_matrix.json").read_text())["rows"]
    result = []
    for pack, asset in targets:
        candidates = [row for row in rows if row["pack"] == pack and
                      row["effect"].endswith("." + asset)]
        if len(candidates) != 1:
            raise ValueError("INITIALIZE_PROBE_OWNER_AMBIGUOUS:" + pack)
        row = candidates[0]
        summary = json.loads(Path(row["source_summary"]).read_text())
        if summary["source"]["sha256"] != row["source_sha256"]:
            raise ValueError("INITIALIZE_PROBE_SOURCE_MISMATCH:" + pack)
        motion = plan_motion(summary)
        active_row = _active_row({"pack": pack, "object": row["effect"],
                                  "source_sha256": row["source_sha256"]}, summary)
        if active_row["state"] != "ACTIVE_DEPENDENCIES_EXTRACTED":
            raise ValueError("INITIALIZE_PROBE_ACTIVE_OWNER_CHANGED:" + pack)
        release = "ue51" if str(summary["source"]["engine"]).startswith("5.1") else "ue50"
        source = Path(summary["source"]["path"])
        inventory = inventory_module_sources(motion, source,
                                              {"Niagara": root / (release + "_builtin_selected")})
        cache = Path(row["source_summary"]).parent / (row["source_sha256"] + ".selected_graphs")
        progress = attach_source_policy_graphs(motion, inventory, cache, _decoder_fingerprint())
        reasons, outputs, roots, examples = Counter(), Counter(), 0, {}
        for emitter in sorted(owner["emitter"] for owner in active_row["owners"]):
            stage_path = motion["emitter_stage_scripts"][emitter].get("spawn")
            stages = [stage for stage in motion["stages"] if stage["script"] == stage_path]
            if len(stages) != 1:
                continue
            stage = stages[0]
            for call in _active_initialize_calls(stage):
                if call.get("function_script") != IDENTITY:
                    continue
                roots += 1
                context = {"usage": stage["usage"],
                           "sim_target": motion["emitter_sim_targets"].get(emitter),
                           "local_space": motion["emitter_local_spaces"].get(emitter),
                           "determinism": motion["emitter_random_contexts"].get(emitter, {}).get("deterministic")}
                try:
                    graph = motion["source_module_graphs"][IDENTITY + "|" +
                        str(call.get("selected_script_version"))]
                    if context["sim_target"] == "ENiagaraSimTarget::CPUSim":
                        intrinsics = {"Niagara.CpuVectorVmRandom": {
                            "source_release": "UE5.1.1" if release == "ue51" else "UE5.0.0",
                            "sim_target": context["sim_target"],
                            "current_seed": 0, "lane_index": 0}}
                    else:
                        intrinsics = {"Niagara.GpuRandom": {
                            "source_release": "UE5.1.1" if release == "ue51" else "UE5.0.0",
                            "sim_target": context["sim_target"],
                            "deterministic_counter": 0, "nondeterministic_counter": 0,
                            "linear_thread_id": 0, "emitter_tick_counter": 0}}
                    parameters = bind_callsite_parameters(stage, call,
                        source_system_parameters(motion, emitter), defer_unresolved=True,
                        assignment_graphs=motion["source_module_graphs"],
                        compiler_context=context, intrinsics=intrinsics)
                    switches = resolve_callsite_static_switches(graph, call, graph["source_enum_root"])
                    switches.update(resolve_compiler_static_switches(graph, **context))
                    evaluated = evaluate_graph(graph, parameters, switches=switches,
                        intrinsics=intrinsics, function_graphs=motion["source_module_graphs"],
                        compiler_context=context)
                    outputs.update(key for key in evaluated if key.startswith("Particles."))
                    reasons["HOST_BODY_EVALUATED_SYNTHETIC_VM_ONLY"] += 1
                except (KeyError, TypeError, ValueError) as exc:
                    reason = str(exc).split(":", 1)[0]
                    reasons[reason] += 1
                    examples.setdefault(reason, {"detail": str(exc), "emitter": emitter,
                                                 "stage": stage_path,
                                                 "sim_target": context["sim_target"],
                                                 "determinism": context["determinism"]})
        result.append({"pack": pack, "asset": asset, "selected_roots": roots,
                       "source_graphs_ready": progress["structural_ir_ready_count"],
                       "source_graphs_blocked": progress["blocked_count"],
                       "source_graphs_pending": progress["pending_count"],
                       "first_body_reasons": dict(sorted(reasons.items())),
                       "first_body_examples": dict(sorted(examples.items())),
                       "host_output_fields": dict(sorted(outputs.items())),
                       "runtime_admitted": False, "physical_executed": False,
                       "context": "SYNTHETIC_VM_DIAGNOSTIC_NOT_SOURCE_RUNTIME"})
    return {"schema": "solum.initialize-body-host-probe/v1", "rows": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--pipeline", type=Path, action="append", default=[])
    parser.add_argument("--save-pipeline-receipt", action="store_true")
    args = parser.parse_args()
    if args.pipeline:
        for directory in args.pipeline:
            result = inspect_pipeline(directory)
            if args.save_pipeline_receipt:
                (directory / "initialize_birth_host_receipt.json").write_text(
                    json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        if args.save_pipeline_receipt:
            parser.error("--save-pipeline-receipt requires --pipeline")
        print(json.dumps(inspect(args.root), ensure_ascii=False, sort_keys=True))
