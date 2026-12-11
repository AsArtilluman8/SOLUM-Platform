"""Compile verified UE material kernels with the existing Filament matc toolchain.

Programs are only host/device-target binaries. They are not bound to scene resources
or certified as physical VFX execution until the existing SOLUM presenter proves it.
"""
from collections import Counter
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile

from .errors import UEAssetError
from .material_kernel import (filament_adaptation_blockers, filament_source,
                              filament_mobile_decal_source, filament_distortion_source,
                              filament_distortion_resolve_source, filament_distortion_material_pair)


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def find_matc():
    configured = os.environ.get("SOLUM_FILAMENT_MATC")
    if configured:
        target = Path(configured)
        return target if target.is_file() and os.access(target, os.X_OK) else None
    installed = shutil.which("matc")
    if installed:
        return Path(installed)
    repo = Path(__file__).resolve().parents[4]
    bundled = repo / "_work/toolchains/filament_1_71_4_arm/filament/bin/matc"
    return bundled if bundled.is_file() and os.access(bundled, os.X_OK) else None


def _program_id(item, material_stream_contract=None):
    identity = item.get("instance") or item.get("material")
    if not isinstance(identity, str) or not identity:
        raise UEAssetError("PROGRAM_MATERIAL_IDENTITY_MISSING")
    key=identity if material_stream_contract is None else identity+'\0'+material_stream_contract
    return hashlib.sha256(key.encode()).hexdigest()[:20]


def compile_programs(kernels, output, previous=None, matc=None, scene_depth_contract=None,
                     decal_render_contract=None, material_stream_contract=None, source_world_contract=None,
                     source_distortion=False):
    if source_distortion not in (False,True,'resolve','color'):
        raise UEAssetError('PROGRAM_SOURCE_DISTORTION_ROLE_INVALID')
    output = Path(output)
    compiler = Path(matc) if matc is not None else find_matc()
    compiler_hash = _sha256(compiler) if compiler and compiler.is_file() and os.access(compiler, os.X_OK) else None
    old = {row.get("id"): row for row in (previous or {}).get("programs", [])}
    rows = []
    for item in kernels:
        identity = item.get("instance") or item.get("material")
        program_id = _program_id(item,material_stream_contract)
        if source_distortion:
            program_id += {'resolve':'_source_distortion_resolve',
                           'color':'_source_distortion_color'}.get(source_distortion,'_source_distortion')
        kernel = item["kernel"]
        is_decal=(kernel.get('material_contract') or {}).get('domain')=='MD_DeferredDecal'
        decal_shader=None
        if source_distortion=='resolve':
            decal_shader=filament_distortion_resolve_source()
            blockers=[]
        elif source_distortion=='color':
            try:
                decal_shader=filament_distortion_material_pair(kernel,scene_depth_contract=scene_depth_contract,
                    material_stream_contract=material_stream_contract,source_world_contract=source_world_contract)['color_shader']
                blockers=[]
            except UEAssetError as exc:
                blockers=[str(exc)]
        elif source_distortion:
            try:
                decal_shader=filament_distortion_source(kernel,scene_depth_contract=scene_depth_contract,
                    material_stream_contract=material_stream_contract,source_world_contract=source_world_contract)
                blockers=[]
            except UEAssetError as exc:
                blockers=[str(exc)]
        elif is_decal and decal_render_contract is not None:
            try:
                decal_shader=filament_mobile_decal_source(kernel,render_contract=decal_render_contract)
                blockers=[]
            except UEAssetError as exc:
                blockers=[str(exc)]
        else:
            blockers = filament_adaptation_blockers(kernel,
                scene_depth_contract=scene_depth_contract,material_stream_contract=material_stream_contract,
                source_world_contract=source_world_contract)
        row = {"id": program_id, "source_material": identity, "status": "BLOCKED",
               "reason_codes": blockers, "cache_hit": False, "source_path": None,
               "binary_path": None, "source_sha256": None, "binary_sha256": None,
               "compiler_sha256": compiler_hash, "physical_executed": False,
               "scene_depth_contract": scene_depth_contract if
               source_distortion or "linearSceneDepthCm" in kernel.get("required_inputs", []) else None}
        if source_distortion:
            row['pass_role']=('SOURCE_DISTORTION_HDR_RESOLVE' if source_distortion=='resolve' else
                              'SOURCE_TRANSLUCENT_COLOR_PAIRED' if source_distortion=='color' else
                              'SOURCE_DISTORTION_ACCUMULATION')
            row['execution_obligations']=['SEPARATE_LINEAR_RGBA_ACCUMULATOR',
                'EXPLICIT_NATIVE_ONE_ONE_RGBA_OVERRIDE','PRESERVED_CURRENT_HDR_RESOLVE',
                'CURRENT_SOURCE_VIEW_AND_PROJECTION_INPUTS','CURRENT_OPAQUE_DEPTH',
                'EXCLUDED_FROM_MAIN_COLOR_DEPTH_SHADOW']
            if source_distortion=='resolve':
                row['execution_obligations']=['DISTINCT_CURRENT_HDR_INPUT_AND_OUTPUT',
                    'CURRENT_ACCUMULATED_DISTORTION','CURRENT_BILINEAR_UV_BOUNDS',
                    'BEFORE_COLOR_GRADING_NO_TONEMAP_OR_EXPOSURE_CHANGE']
            elif source_distortion=='color':
                row['execution_obligations']=['MATCHING_AUXILIARY_PROGRAM_REQUIRED',
                    'IDENTICAL_CURRENT_GEOMETRY_AND_HOST_INPUTS','NORMAL_REFRACTION_OWNED_BY_AUXILIARY',
                    'ORDINARY_TRANSLUCENT_COLOR_PASS_ONLY']
        row['decal_render_contract']=dict(decal_render_contract) if is_decal and isinstance(decal_render_contract,dict) else None
        if material_stream_contract is not None:
            row['material_stream_contract']=material_stream_contract
            if is_decal:row['reason_codes'].append('SOURCE_MATERIAL_STREAM_NOT_A_DECAL_CONTRACT')
        if source_world_contract is not None:
            row['source_world_contract'] = source_world_contract
        if blockers:
            rows.append(row)
            continue
        contract = kernel["material_contract"]
        try:
            shader = decal_shader if decal_shader is not None else filament_source(kernel, blend=contract["blend"],
                                     mask_threshold=contract["mask_threshold"]
                                     if contract["blend"] == "masked" else None,
                                     two_sided=contract["two_sided"],
                                     shading=contract["shading"],
                                     scene_depth_contract=scene_depth_contract,
                                     material_stream_contract=material_stream_contract,
                                     source_world_contract=source_world_contract)
        except UEAssetError as exc:
            row["reason_codes"] = [str(exc)]
            rows.append(row)
            continue
        source_hash = hashlib.sha256(shader.encode()).hexdigest()
        source = output / "programs" / (program_id + ".mat")
        binary = output / "programs" / (program_id + ".filamat")
        row.update(source_path=str(source), binary_path=str(binary), source_sha256=source_hash)
        cached = old.get(program_id, {})
        if (compiler_hash and cached.get("status") == "COMPILED_HOST_ONLY"
                and cached.get("source_material") == identity
                and cached.get("scene_depth_contract") == row["scene_depth_contract"]
                and cached.get("decal_render_contract") == row["decal_render_contract"]
                and cached.get("material_stream_contract") == material_stream_contract
                and cached.get("compiler_sha256") == compiler_hash
                and cached.get("source_sha256") == source_hash
                and cached.get("source_path") == str(source)
                and cached.get("binary_path") == str(binary)
                and source.is_file() and binary.is_file()
                and _sha256(source) == source_hash
                and _sha256(binary) == cached.get("binary_sha256")):
            rows.append({**cached, "cache_hit": True})
            continue
        if not compiler_hash:
            row["reason_codes"] = ["FILAMENT_MATC_UNAVAILABLE"]
            rows.append(row)
            continue
        source.parent.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(prefix=".program-pending-", dir=source.parent) as temporary:
                candidate_source = Path(temporary) / "program.mat"
                candidate_binary = Path(temporary) / "program.filamat"
                candidate_source.write_text(shader, encoding="utf-8")
                result = subprocess.run([str(compiler), "-p", "mobile", "-a", "vulkan",
                                         "-o", str(candidate_binary), str(candidate_source)],
                                        capture_output=True, text=True, timeout=90)
                if result.returncode or not candidate_binary.is_file() or candidate_binary.stat().st_size == 0:
                    row.update(reason_codes=["FILAMENT_MATC_FAILED"],
                               compiler_exit_code=result.returncode,
                               compiler_error_tail=result.stderr.strip()[-600:])
                else:
                    binary_hash = _sha256(candidate_binary)
                    candidate_source.replace(source)
                    candidate_binary.replace(binary)
                    row.update(status="COMPILED_HOST_ONLY", reason_codes=[], binary_sha256=binary_hash)
        except (OSError, subprocess.TimeoutExpired) as exc:
            row.update(reason_codes=["FILAMENT_MATC_EXECUTION_FAILED"],
                       error_type=type(exc).__name__)
        rows.append(row)
    counts = Counter(reason for row in rows for reason in row["reason_codes"])
    return {"schema": "solum.vfx-program-plan/v1", "status": "BLOCKED" if counts else "COMPILED_HOST_ONLY",
            "program_count": len(rows),
            "program_compiled_count": sum(row["status"] == "COMPILED_HOST_ONLY" for row in rows),
            "programs": rows, "blocker_counts": dict(sorted(counts.items())),
            "runtime_bound": False, "ready_for_capture": False}


def programs_cache_fresh(receipt, matc=None, scene_depth_contract=None,decal_render_contract=None,
                         material_stream_contract=None):
    if receipt.get("schema") != "solum.vfx-program-plan/v1":
        return False
    auxiliary=receipt.get('source_distortion_preparation')
    if auxiliary is not None and not programs_cache_fresh(auxiliary,matc=matc,
            scene_depth_contract=scene_depth_contract,material_stream_contract=material_stream_contract):
        return False
    paired=receipt.get('source_distortion_color_preparation')
    if paired is not None and not programs_cache_fresh(paired,matc=matc,
            scene_depth_contract=scene_depth_contract,material_stream_contract=material_stream_contract):
        return False
    resolve=receipt.get('source_distortion_resolve')
    if resolve is not None and not programs_cache_fresh(resolve,matc=matc):
        return False
    compiler = Path(matc) if matc is not None else find_matc()
    compiler_hash = _sha256(compiler) if compiler and compiler.is_file() and os.access(compiler, os.X_OK) else None
    for row in receipt.get("programs", []):
        if row.get('material_stream_contract') != material_stream_contract:
            return False
        if row.get('decal_render_contract') is not None and row['decal_render_contract'] != decal_render_contract:
            return False
        if row.get("scene_depth_contract") is not None and (
                row["scene_depth_contract"] != scene_depth_contract):
            return False
        if row.get("status") != "COMPILED_HOST_ONLY":
            # Source/tool changes invalidate the enclosing importer fingerprint.
            # Preserve the same failed compile instead of looping without new evidence.
            if row.get("compiler_sha256") != compiler_hash:
                return False
            continue
        source = Path(row["source_path"])
        binary = Path(row["binary_path"])
        if (row.get("compiler_sha256") != compiler_hash or not source.is_file()
                or not binary.is_file() or _sha256(source) != row.get("source_sha256")
                or _sha256(binary) != row.get("binary_sha256")):
            return False
    return True
