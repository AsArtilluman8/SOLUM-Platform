#!/usr/bin/env python3
"""One bounded UE VFX import -> complete-coverage decision -> diagnostic proof cycle.

The source effect is never declared imported when even one active owner is
unsupported.  Device execution is opt-in and uses the existing SOLUM presenter.
"""

import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import subprocess
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ue_asset_tool/src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ueassettool.mesh import export_static_mesh
from ueassettool.module_graph import advance_module_graphs
from ueassettool.module_sources import inventory_nested_module_sources
from ueassettool.vfx_pipeline import _decoder_fingerprint, import_vfx
from stage_imported_vfx_layer import digest_file, mesh_identity, stage, stage_many, verify_mesh


def _write_receipt(path, payload):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix=".vfx-cycle-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(payload, stream, indent=2, ensure_ascii=False, sort_keys=True)
        stream.write("\n")
    temporary.replace(path)


def _source_mesh_path(root, identity):
    if not isinstance(identity, str) or not identity.startswith("/Game/") or "." not in identity:
        raise ValueError("MESH_IDENTITY_NOT_GAME_PACKAGE")
    parts = root.parts
    content_indexes = [index for index, part in enumerate(parts) if part == "Content"]
    if len(content_indexes) != 1:
        raise ValueError("SOURCE_CONTENT_ROOT_AMBIGUOUS")
    content = Path(*parts[:content_indexes[0] + 1])
    package, object_name = identity[6:].rsplit(".", 1)
    if not package or not object_name or any(part in ("", ".", "..") for part in package.split("/")):
        raise ValueError("MESH_IDENTITY_PATH_INVALID")
    path = (content / (package + ".uasset")).resolve()
    if content.resolve() not in path.parents or not path.is_file():
        raise ValueError("MESH_SOURCE_PACKAGE_MISSING:" + identity)
    return path


def _prepare_mesh(root, identity, mesh_dir, require_color=False):
    source = _source_mesh_path(root, identity)
    source_sha = digest_file(source)
    for metadata_path in mesh_dir.glob("*.mesh.json"):
        try:
            metadata = json.loads(metadata_path.read_text())
            if mesh_identity(metadata) != identity or metadata["source"]["sha256"] != source_sha:
                continue
            payload_path = metadata_path.with_name(metadata_path.name.removesuffix(".mesh.json") + ".svxm3")
            payload = payload_path.read_bytes()
            verify_mesh(payload, metadata)
            if require_color and struct.unpack_from("<I", payload, 20)[0] != 12:
                raise ValueError("MESH_REQUIRED_VERTEX_COLOR_MISSING:" + identity)
            return {"identity": identity, "state": "REUSED_VERIFIED", "path": str(payload_path)}
        except (OSError, KeyError, ValueError, TypeError):
            continue
    stem = "mesh_" + hashlib.sha256(identity.encode()).hexdigest()[:16]
    glb = mesh_dir / (stem + ".glb")
    metadata_path = mesh_dir / (stem + ".mesh.json")
    payload_path = mesh_dir / (stem + ".svxm3")
    metadata = export_static_mesh(source, glb)
    if mesh_identity(metadata) != identity or metadata["source"]["sha256"] != source_sha:
        raise ValueError("EXPORTED_MESH_IDENTITY_MISMATCH:" + identity)
    command = [sys.executable, str(ROOT / "tools/convert_solum_vfx_indexed_mesh.py"),
               str(glb), str(payload_path)]
    if require_color:
        command.append("--require-color")
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    if result.returncode:
        raise ValueError("MESH_CONVERT_FAILED:" + (result.stderr or result.stdout)[-300:])
    verify_mesh(payload_path.read_bytes(), metadata)
    _write_receipt(metadata_path, metadata)
    return {"identity": identity, "state": "EXPORTED_VERIFIED", "path": str(payload_path)}


def _diagnostic_device_environment(parent, output, mesh_dir, candidates, scene_depth):
    """Wire the existing explicit diagnostic VM, never a donor scheduler claim."""
    if not candidates:
        raise ValueError('NO_DIAGNOSTIC_CANDIDATES')
    environment = dict(parent)
    environment.update(SOLUM_VFX_PROOF_PHASE='imported_layer',
                       SOLUM_VFX_IMPORTED_LAYER='1',
                       SOLUM_VFX_IMPORT_ROOT=str(output.parent),
                       SOLUM_VFX_IMPORT_PIPELINE_DIR=str(output),
                       SOLUM_VFX_IMPORTED_MESH_DIR=str(mesh_dir),
                       SOLUM_VFX_SOURCE_BIRTH_BODY='1')
    for name in ('SOLUM_VFX_LAYER_OWNER', 'SOLUM_VFX_LAYER_OWNERS',
                 'SOLUM_VFX_IMPORTED_DEPTH_SUBUV'):
        environment.pop(name, None)
    environment['SOLUM_VFX_LAYER_OWNER' if len(candidates) == 1
                else 'SOLUM_VFX_LAYER_OWNERS'] = ','.join(candidates)
    if scene_depth:
        environment['SOLUM_VFX_IMPORTED_DEPTH_SUBUV'] = '1'
    return environment


def run_cycle(source, output, mount_roots=None, scene_depth=False, device=False,
              proof_output=None, graph_budget=2):
    source, output = Path(source).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    receipt_path = output / "cycle.json"
    receipt = {"schema": "solum.vfx-import-cycle/v1", "source": str(source),
               "status": "BLOCKED", "complete_effect": False,
               "device_executed": False, "first_failed_gate": None,
               "owner": "run_ue_vfx_cycle", "reason_code": "PENDING",
               "input_state": str(source),
               "expected": "all active source renderers accounted for and diagnostic path honest",
               "actual": "not evaluated", "action_taken": "START_BOUNDED_CYCLE"}
    try:
        importer = import_vfx(
            source, source.parent, output,
            scene_depth_contract={"source": "FULL_RES_CURRENT_OPAQUE_COLOR_COPY",
                                  "ue_mobile_depth_clamp": True} if scene_depth else None,
            mount_roots=mount_roots)
        plan = json.loads((output / "effect_plan.json").read_text())
        module_inventory = json.loads((output / "module_sources.json").read_text())
        graph_progress = advance_module_graphs(module_inventory, output / "module_graphs",
                                               _decoder_fingerprint(), graph_budget)
        nested_inventory = inventory_nested_module_sources(graph_progress, source, mount_roots)
        _write_receipt(output / "nested_module_sources.json", nested_inventory)
        nested_graph_progress = advance_module_graphs(
            nested_inventory, output / "module_graphs" / "nested", _decoder_fingerprint(),
            max(0, graph_budget - graph_progress["new_compile_attempts"]))
        receipt["module_graph_direct_count"] = graph_progress["direct_function_count"]
        receipt["module_graph_structural_ready_count"] = graph_progress["structural_ir_ready_count"]
        receipt["module_graph_pending_count"] = graph_progress["pending_count"]
        receipt["module_graph_blocked_count"] = graph_progress["blocked_count"]
        receipt["module_graph_new_attempts"] = graph_progress["new_compile_attempts"]
        receipt["nested_function_count"] = nested_inventory["function_count"]
        receipt["nested_source_present_hashed_count"] = nested_inventory["present_hashed_count"]
        receipt["nested_source_missing_identity_calls"] = nested_inventory["missing_identity_call_count"]
        receipt["nested_signature_call_count"] = nested_inventory["signature_call_count"]
        receipt["nested_graph_structural_ready_count"] = nested_graph_progress["structural_ir_ready_count"]
        receipt["nested_graph_blocked_count"] = nested_graph_progress["blocked_count"]
        receipt["nested_graph_pending_count"] = nested_graph_progress["pending_count"]
        receipt["nested_graph_new_attempts"] = nested_graph_progress["new_compile_attempts"]
        receipt["import_cache_hit"] = importer["cache_hit"]
        receipt["source_renderer_count"] = plan["source_renderer_count"]
        receipt["diagnostic_candidate_count"] = plan["diagnostic_candidate_count"]
        receipt["compile_ready_count"] = plan["compile_ready_count"]
        receipt["first_failed_gate"] = plan["first_failed_gate"]
        receipt["omitted_active_renderers"] = [
            {"owner": node["owner"], "reason_code": node["blockers"][0]}
            for node in plan["nodes"] if not node["diagnostic_candidate"]]
        candidates = [node["owner"] for node in plan["nodes"] if node["diagnostic_candidate"]]
        if not candidates:
            raise ValueError("NO_DIAGNOSTIC_CANDIDATES")
        if len(candidates) > 8:
            raise ValueError("DIAGNOSTIC_PRESENTER_LAYER_BUDGET_EXCEEDED")
        binding_plan = json.loads((output / "runtime_bindings.json").read_text())
        renderer_plan = json.loads((output / "active_renderers.json").read_text())
        motion_plan = json.loads((output / "motion_bindings.json").read_text())
        by_owner = {row["owner"]: row for row in binding_plan["bindings"]}
        renderer_by_owner = {row["owner"]: row for row in renderer_plan["renderers"]}
        mesh_dir = output.parent
        prepared = []
        for owner in candidates:
            renderer = renderer_by_owner[owner]
            if renderer["kind"] == "MESH":
                prepared.append(_prepare_mesh(
                    source, renderer["mesh"], mesh_dir,
                    require_color="meshColor" in by_owner[owner].get("runtime_input_obligations", [])))
        receipt["meshes"] = prepared
        with tempfile.TemporaryDirectory(prefix="solum-vfx-cycle-") as temporary:
            stage_output = Path(temporary)
            if len(candidates) == 1:
                manifest = stage(binding_plan, renderer_plan, motion_plan,
                                 mesh_dir, stage_output, candidates[0], depth_subuv=scene_depth)
                staged = [manifest]
            else:
                manifest = stage_many(binding_plan, renderer_plan, motion_plan,
                                      mesh_dir, stage_output, candidates, depth_subuv=scene_depth,
                                      omitted_active=receipt["omitted_active_renderers"])
                staged = manifest["layers"]
            receipt["diagnostic_staged_count"] = len(staged)
            receipt["diagnostic_staged_owners"] = [row["source_owner"] for row in staged]
        receipt["status"] = "DIAGNOSTIC_STAGE_PASS_NOT_FULL_EFFECT"
        receipt["reason_code"] = "FULL_EFFECT_SEMANTICS_INCOMPLETE"
        receipt["actual"] = f"{len(staged)}/{plan['source_renderer_count']} diagnostic layers staged; full effect not certified"
        receipt["action_taken"] = "PRESERVE_SOURCE_AND_BLOCK_PUBLICATION"
        # Physical execution still uses the already accepted scoped runner;
        # never infer it from a successful host stage or material compile.
        if device:
            if proof_output is None:
                raise ValueError("DEVICE_PROOF_OUTPUT_REQUIRED")
            environment = _diagnostic_device_environment(
                os.environ, output, mesh_dir, candidates, scene_depth)
            receipt['birth_dispatch_authority'] = 'SOLUM_EXPLICIT_DIAGNOSTIC_NOT_UE_SCHEDULER'
            command = ["bash", str(ROOT / "tools/device_reality_lab/run_vfx_visual_proof.sh"),
                       os.environ.get("SOLUM_VFX_APK", "/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk"),
                       str(proof_output)]
            receipt.update(status="RUNNING_DEVICE_DIAGNOSTIC", reason_code="DEVICE_PROCESS_PENDING",
                           actual="host stage complete; device result not yet received",
                           action_taken="START_EXISTING_PRESENTER_NO_PARITY_CLAIM")
            _write_receipt(receipt_path, receipt)
            # Do not keep decoded graph dictionaries resident beside javac/D8
            # and the native renderer on the same memory-constrained phone.
            del importer, plan, module_inventory, graph_progress, nested_inventory
            del nested_graph_progress, binding_plan, renderer_plan, motion_plan
            del by_owner, renderer_by_owner, manifest, staged
            gc.collect()
            completed = subprocess.run(command, cwd=ROOT, env=environment,
                                       capture_output=True, text=True, timeout=600)
            receipt["device_exit_code"] = completed.returncode
            receipt["device_output_tail"] = (completed.stdout + completed.stderr)[-2000:]
            receipt["device_executed"] = completed.returncode == 0
            if completed.returncode:
                raise ValueError("DEVICE_DIAGNOSTIC_RUN_FAILED")
            video = Path(proof_output) / "projectile_proof.mp4"
            if video.is_file():
                receipt["device_video"] = str(video)
                receipt["device_video_sha256"] = digest_file(video)
            device_log = Path(proof_output) / "device.log"
            if device_log.is_file():
                receipt["device_log"] = str(device_log)
            receipt["status"] = "DEVICE_DIAGNOSTIC_PASS_NOT_FULL_EFFECT"
    except Exception as exc:
        receipt["status"] = "BLOCKED"
        receipt["cycle_failure"] = type(exc).__name__ + ":" + str(exc)
        receipt["reason_code"] = str(exc).split(":", 1)[0]
        receipt["actual"] = receipt["cycle_failure"]
        receipt["action_taken"] = "BLOCK_DEVICE_AND_FULL_EFFECT_PUBLICATION"
        receipt["diagnostic_first_failed_gate"] = {"owner": "run_ue_vfx_cycle",
                                                   "reason_code": str(exc)}
        if receipt["first_failed_gate"] is None:
            receipt["first_failed_gate"] = receipt["diagnostic_first_failed_gate"]
    _write_receipt(receipt_path, receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-mount", action="append", default=[])
    parser.add_argument("--scene-depth-handoff", action="store_true")
    parser.add_argument("--device", action="store_true")
    parser.add_argument("--proof-output", type=Path)
    parser.add_argument("--graph-budget", type=int, default=2,
                        help="maximum number of new exact Niagara module graphs to decode this cycle")
    args = parser.parse_args()
    mounts = {}
    for value in args.source_mount:
        name, sep, path = value.partition("=")
        if not sep or not name or not path or name in mounts:
            parser.error("source mount must be a unique NAME=DIR")
        mounts[name] = path
    result = run_cycle(args.source, args.output_dir, mounts,
                       args.scene_depth_handoff, args.device, args.proof_output,
                       args.graph_budget)
    print(json.dumps({key: result.get(key) for key in (
        "status", "source_renderer_count", "diagnostic_staged_count",
        "compile_ready_count", "first_failed_gate", "cycle_failure")}, ensure_ascii=False))
    return 0 if result["status"] != "BLOCKED" else 3


if __name__ == "__main__":
    raise SystemExit(main())
