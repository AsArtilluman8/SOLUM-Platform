"""Resumable entry point for the existing importer. Incomplete stages cannot publish a bundle."""
import ast
from collections import Counter
import fcntl
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

from .errors import UEAssetError
from .contracts import export_niagara_contract
from .dependency_plan import (prepare_material_dependencies,
                              material_dependencies_cache_fresh,
                              resolve_mesh_slot_materials,
                              mesh_slot_materials_cache_fresh)
from .import_preflight import preflight, _read
from .material_kernel import compile_material_stages, filament_source, filament_adaptation_blockers
from .motion_plan import plan_motion
from .renderer_plan import plan_renderers
from .resource_plan import prepare_resources, resources_cache_fresh, prepare_normal_sampling_inputs
from .program_plan import compile_programs, programs_cache_fresh
from .binding_plan import plan_runtime_bindings
from .effect_plan import compile_effect_plan
from .module_sources import inventory_module_sources
from .module_graph import attach_source_policy_graphs


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _atomic(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".pending-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _summary_tool_path():
    return Path(__file__).resolve().parents[2] / "scripts" / "summarize_niagara_contract.py"


def _decoder_tool_paths():
    """Hash the real local import closure, not unrelated downstream lowerers.

    A material/semantic/renderer edit must not re-decode a large unchanged UE
    package.  A decoder change must always invalidate its cached source truth.
    """
    directory = Path(__file__).parent
    pending = ["contracts"]
    visited = set()
    paths = []
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        path = directory / (name + ".py")
        if not path.is_file():
            raise UEAssetError("IMPORT_DECODER_MODULE_MISSING:" + name)
        visited.add(name)
        paths.append(path)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                candidates = ([node.module.split(".")[0]] if node.module else
                              [alias.name for alias in node.names])
                pending.extend(candidate for candidate in candidates
                               if (directory / (candidate + ".py")).is_file())
            elif isinstance(node, ast.Import):
                pending.extend(alias.name.split(".", 1)[1].split(".", 1)[0]
                               for alias in node.names
                               if alias.name.startswith("ueassettool.")
                               and (directory / (alias.name.split(".", 1)[1].split(".", 1)[0]
                                                 + ".py")).is_file())
    return sorted(paths) + [_summary_tool_path()]


def _decoder_fingerprint():
    paths = _decoder_tool_paths()
    return hashlib.sha256(json.dumps(
        [(path.name, _hash(path)) for path in paths], sort_keys=True).encode()).hexdigest()


def _decode_raw_niagara(path, *, source_contracts=None):
    """Use the existing strict decoder/summary without retaining a huge full dump.

    The standalone summarizer remains the single owner of compact Niagara
    semantics. Its source hash is included in the importer fingerprint below.
    """
    script = _summary_tool_path()
    if not script.is_file():
        raise UEAssetError("IMPORT_NIAGARA_SUMMARIZER_UNAVAILABLE")
    spec = importlib.util.spec_from_file_location("solum_niagara_summary", script)
    if spec is None or spec.loader is None:
        raise UEAssetError("IMPORT_NIAGARA_SUMMARIZER_LOAD_FAILED")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    contract = export_niagara_contract(path)
    result = module.summarize(contract)
    if result.get("schema") != "solum.niagara-translation-summary/v2":
        raise UEAssetError("IMPORT_NIAGARA_SUMMARY_SCHEMA_MISMATCH")
    if source_contracts is not None:
        # Ephemeral reuse inside this import, not another serialized truth/cache.
        source_contracts[str(path)] = contract
    return result


def _decode_raw_sprite_renderer_policies(path):
    """Selected properties only; never a full dependency/graph contract.

    Reuse strict package/property parsing and the canonical summarizer. Avoid
    scanning dependency maps or hashing every unrelated export payload.
    """
    from .package import UnrealPackage
    from .contracts import _exports,_source
    spec=importlib.util.spec_from_file_location('solum_sprite_policy_summary',_summary_tool_path())
    if spec is None or spec.loader is None:
        raise UEAssetError('IMPORT_NIAGARA_SUMMARIZER_LOAD_FAILED')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    with UnrealPackage(path,hash_export_payloads=False,read_dependency_maps=False) as package:
        exports=_exports(package,lambda i,c,p:c=='NiagaraSpriteRendererProperties')
        return {'source':_source(package),'renderers':[module.renderer_summary(row) for row in exports],
                'scope':'SPRITE_RENDERER_PROPERTIES_ONLY',
                'dependency_maps_loaded':False,'whole_source_contract':'NOT_ASSESSED'}


def refresh_material_consumers(output, **options):
    output=Path(output).resolve()
    if not (output/'.solum-vfx-pipeline').is_file():
        raise UEAssetError('MATERIAL_REFRESH_OUTPUT_NOT_PIPELINE_OWNED')
    lock_path=Path(tempfile.gettempdir())/('solum-vfx-import-'+hashlib.sha256(str(output).encode()).hexdigest()+'.lock')
    with lock_path.open('a+') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise UEAssetError('IMPORT_WRITER_BUSY') from exc
        return _refresh_material_consumers_locked(output, **options)


def _refresh_material_consumers_locked(output, *, scene_depth_contract=None, source_world_contract=None,
                               material_stream_contract=None, mount_roots=None):
    """Recompile retained material plans only; no Niagara/Editor/mesh export.

    Preserve renderer/resource receipts, validate their current resource hashes,
    then publish the dependent kernel/program/binding set in this existing path.
    An interrupted refresh is not an accepted runtime bundle.
    """
    output=Path(output)
    source_doc=json.loads((output/'decoded_source.json').read_text())
    # Saved derived plans may predate the current constructor/default rules.
    # Re-plan the bounded retained contracts, never re-extract Unreal assets.
    discovery=preflight(output/'decoded_source.json',output/'contracts',mount_roots=mount_roots)
    resources=json.loads((output/'resources.json').read_text())
    verified_resources=dict(resources,textures=[r for r in resources.get('textures',[])
                                               if r.get('state')=='VERIFIED_EXPORTED'])
    if not resources_cache_fresh(source_doc,verified_resources,mount_roots):
        raise UEAssetError('MATERIAL_REFRESH_RESOURCE_IDENTITY_STALE')
    rows=discovery.get('material_plans',[])
    plans=[row['plan'] for row in rows if 'plan' in row]
    if not plans or len(plans)>32:
        raise UEAssetError('MATERIAL_REFRESH_PLAN_BUDGET_OR_EMPTY')
    inputs=prepare_normal_sampling_inputs(source_doc,plans,mount_roots,include_all_textures=True)
    kernels=[]
    for row in rows:
        if 'plan' not in row:
            continue
        kernel=compile_material_stages(row['plan'],normal_texture_encodings=inputs['encodings'],
                                       texture_address_modes=inputs['address_modes'])
        kernel['normal_sampling_source_inputs']=inputs
        kernels.append({'source_kind':row.get('source_kind','MATERIAL_INSTANCE'),
                        'instance':row.get('instance'),'material':row.get('material'),
                        'parent':row.get('parent'),'kernel':kernel})
    # A newly lowered vertex closure can reveal a resource that was not in
    # the old fragment-only plan. Reuse verified exports; acquire only new deps.
    resources=prepare_resources(source_doc,kernels,output,resources,mount_roots=mount_roots)
    previous=json.loads((output/'programs.json').read_text())
    programs=compile_programs(kernels,output,previous,scene_depth_contract=scene_depth_contract,
                              source_world_contract=source_world_contract,
                              material_stream_contract=material_stream_contract)
    distortion_kernels=[k for k in kernels if 'Refraction' in (k['kernel'].get('outputs') or {})]
    if distortion_kernels:
        programs['source_distortion_color_preparation']=compile_programs(distortion_kernels,output,
            previous.get('source_distortion_color_preparation'),scene_depth_contract=scene_depth_contract,
            source_world_contract=source_world_contract,material_stream_contract=material_stream_contract,
            source_distortion='color')
        programs['source_distortion_preparation']=compile_programs(distortion_kernels,output,
            previous.get('source_distortion_preparation'),scene_depth_contract=scene_depth_contract,
            source_world_contract=source_world_contract,material_stream_contract=material_stream_contract,
            source_distortion=True)
        programs['source_distortion_resolve']=compile_programs([
            {'material':'SOLUM_SOURCE_DISTORTION_HDR_RESOLVE_V1',
             'kernel':{'material_contract':{},'required_inputs':[]}}],output,
            previous.get('source_distortion_resolve'),source_distortion='resolve')
    renderers=plan_renderers(source_doc,kernels,scene_depth_contract=scene_depth_contract,
                            source_world_contract=source_world_contract,mount_roots=mount_roots)
    bindings=plan_runtime_bindings(renderers,kernels,resources,programs,mount_roots=mount_roots)
    _atomic(output/'kernels.json',{'schema':'solum.import-material-kernels/v1','kernels':kernels})
    _atomic(output/'preflight.json',discovery)
    _atomic(output/'active_renderers.json',renderers)
    _atomic(output/'resources.json',resources)
    _atomic(output/'programs.json',programs)
    _atomic(output/'runtime_bindings.json',bindings)
    return {'material_plans':len(plans),'lowered':sum(k['kernel']['status']=='LOWERED_HOST_ONLY' for k in kernels),
            'compiled':sum(p['status']=='COMPILED_HOST_ONLY' for p in programs['programs']),
            'host_bindable':bindings['host_bindable_count'],'consumers':bindings['binding_count'],
            'remaining':[{'renderer':r.get('owner'),'reason':r.get('reason_code')}
                         for r in bindings['bindings'] if r.get('reason_code')],
            'physical_executed':False}


def import_vfx(root, directory, output, scene_depth_contract=None, mount_roots=None,
               source_material_bundle=None, material_stream_contract=None, source_world_contract=None):
    # This bounded route publishes one program variant per material. Mixed
    # stream variants require a separate explicit join, never a last-writer win.
    if material_stream_contract is not None:
        from .material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        records=[row.get('source_renderer_material') for row in
                 (source_material_bundle or {}).get('rows',[])]
        if (material_stream_contract != SOURCE_INDEXED_MATERIAL_STREAM or not records
                or any(not isinstance(record,dict) or
                       record.get('stream_contract') != material_stream_contract for record in records)):
            raise UEAssetError('IMPORT_SOURCE_MATERIAL_STREAM_BUNDLE_MISMATCH')
    elif source_material_bundle is not None:
        raise UEAssetError('IMPORT_SOURCE_MATERIAL_STREAM_CONTRACT_REQUIRED')
    root, directory, output = Path(root).resolve(), Path(directory).resolve(), Path(output).resolve()
    mount_roots = {str(name).lstrip("/"): Path(path).resolve()
                   for name, path in (mount_roots or {}).items()}
    if (any(not name.isidentifier() or name == "Game" or not path.is_dir()
            for name, path in mount_roots.items())):
        raise UEAssetError("IMPORT_SOURCE_MOUNT_INVALID")
    if not directory.is_dir() or not root.is_file():
        raise UEAssetError("IMPORT_INPUT_MISSING")
    raw_package = root.suffix == ".uasset"
    if not raw_package and root.suffix != ".json":
        raise UEAssetError("IMPORT_ROOT_FORMAT_UNSUPPORTED:expected_niagara_uasset_or_contract_json")
    if root == output or directory == output:
        raise UEAssetError("IMPORT_OUTPUT_OVERLAPS_SOURCE")
    marker = output / ".solum-vfx-pipeline"
    if output.exists() and any(output.iterdir()) and not marker.is_file():
        raise UEAssetError("IMPORT_OUTPUT_NOT_PIPELINE_OWNED")
    output.mkdir(parents=True, exist_ok=True)
    # Android shared storage (Download/FUSE) can return ENOSYS for flock.
    # Lock on private POSIX storage, keyed by the canonical output path.
    lock_path = Path(tempfile.gettempdir()) / (
        "solum-vfx-import-" + hashlib.sha256(str(output).encode()).hexdigest() + ".lock")
    with lock_path.open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise UEAssetError("IMPORT_WRITER_BUSY") from exc
        marker.touch(exist_ok=True)
        paths = sorted(set(directory.rglob("*.json")) | ({root} if not raw_package else set()))
        if len(paths) > 1024:
            raise UEAssetError("IMPORT_FILE_BUDGET")
        inputs = []
        for path in paths:
            if output in path.parents:
                continue
            if _read(path) is not None:
                inputs.append({"path": str(path), "sha256": _hash(path)})
        if raw_package:
            inputs.append({"path": str(root), "sha256": _hash(root)})
        tools = [{"name": p.name, "sha256": _hash(p)} for p in sorted(Path(__file__).parent.glob("*.py"))]
        if raw_package:
            summary_tool = _summary_tool_path()
            tools.append({"name": "summarize_niagara_contract.py",
                          "sha256": _hash(summary_tool) if summary_tool.is_file() else None})
        fingerprint = hashlib.sha256(json.dumps({"root": str(root), "inputs": inputs,
                                                "tools": tools,
                                                "mount_roots": {name: str(path) for name, path in sorted(mount_roots.items())},
                                                "scene_depth_contract": scene_depth_contract,
                                                "source_world_contract": source_world_contract,
                                                "source_material_bundle": source_material_bundle,
                                                "material_stream_contract": material_stream_contract},
                                               sort_keys=True).encode()).hexdigest()
        status_path = output / "status.json"
        decoded_root = output / "decoded_source.json" if raw_package else root
        source_doc = (_read(decoded_root) or {}) if decoded_root.is_file() else {}
        source_contracts = {}
        required_artifacts = ("preflight.json", "kernels.json", "motion_bindings.json",
                              "active_renderers.json", "resources.json", "programs.json",
                              "runtime_bindings.json", "effect_plan.json",
                              "module_sources.json")
        if raw_package:
            required_artifacts += ("decoded_source.json", "decoded_source_meta.json",
                                   "dependency_sources.json")
        if status_path.is_file():
            try:
                previous = json.loads(status_path.read_text())
                if previous.get("input_state") != str(root):
                    raise UEAssetError("IMPORT_OUTPUT_BOUND_TO_ANOTHER_SOURCE")
                cached = previous.get("input_fingerprint") == fingerprint and all(
                    (output / name).is_file() and _hash(output / name) == previous.get("artifacts", {}).get(name)
                    for name in required_artifacts)
                if cached:
                    if raw_package:
                        cached = mesh_slot_materials_cache_fresh(source_doc) and material_dependencies_cache_fresh(
                            source_doc, json.loads((output / "dependency_sources.json").read_text()),
                            mount_roots=mount_roots)
                if cached:
                    # Module bytes are independent inputs, not covered by material hashes.
                    # Only re-hash the consumed shared policy, not every transitive source.
                    old_inventory = json.loads((output / "module_sources.json").read_text())
                    cached_motion = json.loads((output / "motion_bindings.json").read_text())
                    identity = "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"
                    subset = {**cached_motion, "stages": [
                        {**stage, "function_calls": [call for call in stage.get("function_calls", [])
                            if call.get("function_script") == identity]}
                        for stage in cached_motion["stages"]]}
                    new_inventory = inventory_module_sources(subset, root, mount_roots=mount_roots)
                    cached = new_inventory["functions"] == [row for row in old_inventory["functions"]
                                                             if row["identity"] == identity]
                if cached:
                    cached = resources_cache_fresh(
                        source_doc, json.loads((output / "resources.json").read_text()),
                        mount_roots=mount_roots)
                if cached:
                    cached = programs_cache_fresh(json.loads((output / "programs.json").read_text()),
                                                  scene_depth_contract=scene_depth_contract,
                                                  material_stream_contract=material_stream_contract)
                if cached:
                    # Cached status cannot grant execution/capture: this implementation stops at lowering.
                    previous.update(cache_hit=True, status="BLOCKED", ready_for_capture=False,
                                    bundle_published=False, physical_executed=False)
                    return previous
            except (ValueError, OSError, TypeError) as exc:
                raise UEAssetError("IMPORT_STATUS_CORRUPT") from exc
        if raw_package:
            decoded_meta_path = output / "decoded_source_meta.json"
            decoder_fingerprint = _decoder_fingerprint()
            raw_sha = next(item["sha256"] for item in inputs if item["path"] == str(root))
            try:
                decoded_meta = json.loads(decoded_meta_path.read_text())
            except (OSError, ValueError):
                decoded_meta = {}
            decode_cache_hit = (decoded_meta.get("schema") == "solum.vfx-decoded-source-cache/v1"
                                and decoded_meta.get("source_sha256") == raw_sha
                                and decoded_meta.get("decoder_fingerprint") == decoder_fingerprint
                                and decoded_root.is_file()
                                and decoded_meta.get("decoded_sha256") == _hash(decoded_root)
                                and source_doc.get("schema") == "solum.niagara-translation-summary/v2"
                                and source_doc.get("source", {}).get("sha256") == raw_sha)
            if not decode_cache_hit:
                source_doc = _decode_raw_niagara(root, source_contracts=source_contracts)
                source_doc["mesh_material_slots"] = resolve_mesh_slot_materials(source_doc)
                _atomic(decoded_root, source_doc)
            elif not mesh_slot_materials_cache_fresh(source_doc):
                source_doc["mesh_material_slots"] = resolve_mesh_slot_materials(source_doc)
                _atomic(decoded_root, source_doc)
            _atomic(decoded_meta_path, {
                "schema": "solum.vfx-decoded-source-cache/v1",
                "source_sha256": raw_sha,
                "decoder_fingerprint": decoder_fingerprint,
                "decoded_sha256": _hash(decoded_root)})
            previous_deps_path = output / "dependency_sources.json"
            try:
                previous_deps = json.loads(previous_deps_path.read_text())
            except (OSError, ValueError):
                previous_deps = None
            dependencies = prepare_material_dependencies(source_doc, output, previous_deps,
                                                         mount_roots=mount_roots)
            _atomic(previous_deps_path, dependencies)
            contracts_dir = output / "contracts"
            contracts_dir.mkdir(parents=True, exist_ok=True)
            discovery = preflight(decoded_root, contracts_dir, mount_roots=mount_roots)
        else:
            dependencies = None
            discovery = preflight(decoded_root, directory, exclude_dirs=(output,),
                                  mount_roots=mount_roots)
        kernels = []
        reasons = Counter()
        backend_blockers = Counter()
        runtime_obligations = []
        normal_inputs = prepare_normal_sampling_inputs(source_doc,
            [r['plan'] for r in discovery['material_plans'] if 'plan' in r], mount_roots,
            include_all_textures=True)
        for item in discovery["material_plans"]:
            if "plan" not in item:
                reasons[item.get("reason", "MATERIAL_PLAN_UNAVAILABLE")] += 1
                continue
            kernel = compile_material_stages(item["plan"],
                normal_texture_encodings=normal_inputs['encodings'],
                texture_address_modes=normal_inputs['address_modes'])
            kernel['normal_sampling_source_inputs'] = normal_inputs
            asset = item.get("instance") or item.get("material")
            kernels.append({"source_kind": item.get("source_kind", "MATERIAL_INSTANCE"),
                            "instance": item.get("instance"), "material": item.get("material"),
                            "parent": item.get("parent"), "kernel": kernel})
            if kernel["status"] == "LOWERED_HOST_ONLY":
                # This query checks the existing output adapter only; it does not establish
                # runtime resource/stream bindings, even when source generation succeeds.
                adaptation_blockers = filament_adaptation_blockers(
                    kernel, scene_depth_contract=scene_depth_contract,
                    material_stream_contract=material_stream_contract,
                    source_world_contract=source_world_contract)
                for reason in adaptation_blockers:
                    backend_blockers[reason] += 1
                if not adaptation_blockers:
                    try:
                        contract = kernel["material_contract"]
                        filament_source(kernel, blend=contract["blend"],
                                        mask_threshold=contract.get("mask_threshold")
                                        if contract["blend"] == "masked" else None,
                                        two_sided=contract["two_sided"],
                                        shading=contract["shading"],
                                        scene_depth_contract=scene_depth_contract,
                                        material_stream_contract=material_stream_contract,
                                        source_world_contract=source_world_contract)
                    except UEAssetError as exc:
                        backend_blockers[str(exc)] += 1
                if "Refraction" in kernel["outputs"]:
                    backend_blockers["CURRENT_SCENE_REFRACTION_EXECUTOR_REQUIRED"] += 1
                for required in kernel["required_inputs"]:
                    runtime_obligations.append({"asset": asset, "input": required,
                                                "state": "BINDING_NOT_PROVEN"})
            for blocker in kernel["blockers"]:
                reason = blocker["reason_code"]
                if not reason.startswith("DEPENDENCY_NOT_LOWERED"):
                    reasons[reason] += 1
        _atomic(output / "preflight.json", discovery)
        _atomic(output / "kernels.json", {"schema": "solum.import-material-kernels/v1", "kernels": kernels})
        motion = plan_motion(source_doc)
        module_sources = inventory_module_sources(motion, root, mount_roots=mount_roots)
        _atomic(output / "module_sources.json", module_sources)
        attach_source_policy_graphs(motion, module_sources, output / "source_policy_graphs",
                                    _decoder_fingerprint(), source_contracts=source_contracts)
        source_contracts.clear()
        _atomic(output / "motion_bindings.json", motion)
        renderer_plan = plan_renderers(source_doc, kernels, scene_depth_contract=scene_depth_contract,
                                       mount_roots=mount_roots,
                                       source_material_bundle=source_material_bundle,
                                       source_world_contract=source_world_contract) if source_doc.get("renderers") is not None else {
            "schema": "solum.vfx-active-renderer-plan/v1", "status": "NOT_A_NIAGARA_SUMMARY",
            "active_renderer_count": 0, "renderers": [], "ready_for_capture": False,
            "physical_executed": False, "first_blocker": "ACTIVE_RENDERER_SOURCE_UNAVAILABLE"}
        _atomic(output / "active_renderers.json", renderer_plan)
        previous_resources_path = output / "resources.json"
        try:
            previous_resources = json.loads(previous_resources_path.read_text())
        except (OSError, ValueError):
            previous_resources = None
        resources = prepare_resources(source_doc, kernels, output, previous_resources,
                                      mount_roots=mount_roots)
        _atomic(previous_resources_path, resources)
        previous_programs_path = output / "programs.json"
        try:
            previous_programs = json.loads(previous_programs_path.read_text())
        except (OSError, ValueError):
            previous_programs = None
        programs = compile_programs(kernels, output, previous_programs,
                                    scene_depth_contract=scene_depth_contract,
                                    material_stream_contract=material_stream_contract,
                                    source_world_contract=source_world_contract)
        distortion_kernels=[k for k in kernels if 'Refraction' in (k['kernel'].get('outputs') or {})]
        if distortion_kernels:
            programs['source_distortion_color_preparation']=compile_programs(distortion_kernels,output,
                (previous_programs or {}).get('source_distortion_color_preparation'),
                scene_depth_contract=scene_depth_contract,source_world_contract=source_world_contract,
                material_stream_contract=material_stream_contract,source_distortion='color')
            programs['source_distortion_preparation']=compile_programs(distortion_kernels,output,
                (previous_programs or {}).get('source_distortion_preparation'),
                scene_depth_contract=scene_depth_contract,source_world_contract=source_world_contract,
                material_stream_contract=material_stream_contract,source_distortion=True)
            programs['source_distortion_resolve']=compile_programs([
                {'material':'SOLUM_SOURCE_DISTORTION_HDR_RESOLVE_V1',
                 'kernel':{'material_contract':{},'required_inputs':[]}}],output,
                (previous_programs or {}).get('source_distortion_resolve'),source_distortion='resolve')
        _atomic(previous_programs_path, programs)
        bindings = plan_runtime_bindings(renderer_plan, kernels, resources, programs,
                                         mount_roots=mount_roots)
        _atomic(output / "runtime_bindings.json", bindings)
        effect_plan = compile_effect_plan(renderer_plan, bindings, motion) \
            if renderer_plan["active_renderer_count"] else {
                "schema": "solum.vfx-effect-plan/v1", "status": "BLOCKED",
                "source_renderer_count": 0, "diagnostic_candidate_count": 0,
                "compile_ready_count": 0, "complete_source_coverage": False,
                "bundle_published": False, "physical_executed": False,
                "first_failed_gate": {"owner": "ueassettool.effect_plan",
                                      "reason_code": "ACTIVE_RENDERER_SOURCE_UNAVAILABLE"},
                "nodes": []}
        _atomic(output / "effect_plan.json", effect_plan)
        result = {
            "schema": "solum.vfx-import-pipeline/v1", "status": "BLOCKED",
            "owner": "ueassettool.vfx_pipeline", "reason_code": "EXECUTION_STAGES_INCOMPLETE",
            "input_state": str(root), "expected": "compiled validated executable effect bundle",
            "actual": "dependency and material-lowering stages executed",
            "action_taken": "SAVE_CHECKPOINT_BLOCK_BUNDLE_AND_CAPTURE",
            "input_fingerprint": fingerprint, "inputs": inputs, "cache_hit": False,
            "decode_cache_hit": decode_cache_hit if raw_package else None,
            "artifacts": {name: _hash(output / name) for name in required_artifacts},
            "motion_stage_count": motion["stage_count"],
            "module_source_count": module_sources["function_count"],
            "module_source_present_hashed_count": module_sources["present_hashed_count"],
            "module_source_blockers": module_sources["blocker_counts"],
            "motion_binding_blockers": motion["blocker_counts"],
            "motion_additional_semantic_obligations": motion["additional_semantic_obligations"],
            "material_dependency_count": dependencies["contract_count"] if dependencies else None,
            "material_dependency_verified": dependencies["verified_count"] if dependencies else None,
            "material_dependency_blockers": dependencies["blocker_counts"] if dependencies else {},
            "active_renderer_count": renderer_plan["active_renderer_count"],
            "active_renderer_first_blocker": renderer_plan["first_blocker"],
            "texture_resource_count": resources["texture_count"],
            "texture_resource_verified": resources["texture_verified_count"],
            "texture_resource_blockers": resources["blocker_counts"],
            "texture_runtime_upload_obligations": resources["runtime_upload_obligations"],
            "material_program_count": programs["program_count"],
            "material_program_compiled": programs["program_compiled_count"],
            "material_program_blockers": programs["blocker_counts"],
            "runtime_binding_count": bindings["binding_count"],
            "runtime_host_bindable_count": bindings["host_bindable_count"],
            "effect_diagnostic_candidate_count": effect_plan["diagnostic_candidate_count"],
            "effect_compile_ready_count": effect_plan["compile_ready_count"],
            "effect_first_failed_gate": effect_plan["first_failed_gate"],
            "scene_depth_contract": scene_depth_contract,
            "material_stream_contract": material_stream_contract,
            "material_plans": len(kernels),
            "material_kernels_lowered": sum(k["kernel"]["status"] == "LOWERED_HOST_ONLY" for k in kernels),
            "primary_material_blockers": dict(sorted(reasons.items())),
            "primary_backend_blockers": dict(sorted(backend_blockers.items())),
            "runtime_input_obligations": runtime_obligations,
            "pending_stages": (["complete_exact_material_dependency_acquisition"]
                               if dependencies and dependencies["status"] != "VERIFIED_CONTRACTS" else [])
                              + (["complete_active_material_lowering"] if reasons else [])
                              + (["resource_preparation"] if resources["status"] != "VERIFIED_EXPORTED" else [])
                              + ["motion_lowering", "resource_binding"]
                              + (["Filament_compile"] if programs["program_compiled_count"]
                                 != programs["program_count"] else [])
                              + ["runtime_proof", "visual_capture"],
            "raw_package_discovery_implemented": raw_package, "bundle_published": False,
            "physical_executed": False, "ready_for_capture": False,
        }
        _atomic(status_path, result)
        return result
