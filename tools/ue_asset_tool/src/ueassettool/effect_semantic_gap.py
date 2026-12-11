"""Bounded existing-lowerer audit for the exact active three-pack VFX owners.

This reports both first failure and independent current capability gaps. It is not
an executable UE reference, a material verdict, or a visual parity receipt.
"""

from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from .effect_matrix import _atomic


_CONSUMERS = {
    "NiagaraMeshRendererProperties": "MESH",
    "NiagaraSpriteRendererProperties": "SPRITE",
    "NiagaraRibbonRendererProperties": "RIBBON",
}

# Existing owners, not another evaluator/renderer. These are implementation
# destinations and finite gap contracts, NEVER execution admission.
_TRANSFER_DESTINATIONS = {
    'PARTICLE_PROGRAM': (
        ('tools/ue_asset_tool/src/ueassettool/motion_plan.py', 'plan_stage'),
        ('tools/ue_asset_tool/src/ueassettool/semantic_adapter.py', 'lower_layer'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java', 'modules'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java', 'execute'),
        'typed stage/parameter-map instructions, selected child/default bindings and ordered state writes',
        'Source parent/child programs must lower completely; diagnostic Initialize traversal is not compiled RNG/stage parity',
        'test_imported_particle_runtime.py',
        'same seed/dt/history: birth order, persistent defaults, Shape transforms, Curl/forces, size/color and death'),
    'LIFECYCLE_SCHEDULER': (
        ('tools/ue_asset_tool/src/ueassettool/semantic_adapter.py', 'diagnose_particle_setup'),
        ('tools/ue_asset_tool/src/ueassettool/birth_program.py', 'compile_initialize_birth'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxParticleClock.java', 'spawnRateStep'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java', 'setBirthContextProvider'),
        'caller-owned emitter/system clock, remainder, source stage usage/reset/deactivation and typed birth context',
        'Connect authoritative source emitter lifecycle/scales/RNG/history; do not substitute constant age*rate or synthetic VM frame',
        'test_imported_particle_runtime.py',
        'variable-rate fractional carry, delayed start, reset/deactivation, CPU/GPU newborn-update distinction and final live particles'),
    'OWNER_WORLD': (
        ('tools/ue_asset_tool/src/ueassettool/motion_plan.py', 'plan_motion'),
        ('tools/ue_asset_tool/src/ueassettool/semantic_adapter.py', 'lower_layer'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java', 'beginFrame'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java', 'emitterSpace'),
        'required typed extension: source owner control program/current caller, pose, world actions and Timeline/latent state',
        'Saved Blueprint operation programs are not yet an executable Solum owner scheduler; world/camera side effects need existing authoritative consumers',
        'test_imported_particle_runtime.py',
        'saved Sequence order, latent siblings, Timeline terminal Update before Finished, explicit caller spawn, deferred property writes and local/world pose'),
    'MATERIAL_PROGRAM': (
        ('tools/ue_asset_tool/src/ueassettool/material_plan.py', 'plan_material'),
        ('tools/ue_asset_tool/src/ueassettool/material_kernel.py', 'compile_kernel'),
        ('tools/ue_asset_tool/src/ueassettool/binding_plan.py', 'plan_runtime_bindings'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java', 'dispatch'),
        'material kernel typed inputs/outputs plus resource, MI/static variant and current VF/scene bindings',
        'Complete selected graph outputs/inputs; current adapter does not admit every Normal/Refraction/WPO/scene input or UE lighting dependency',
        'test_material_kernel.py',
        'source graph/MI overrides, erosion/alpha/UV/subUV, BaseColor vs Emissive, normal/refraction/depth and current lighting separately'),
    'RENDERER_RESOURCES': (
        ('tools/ue_asset_tool/src/ueassettool/renderer_plan.py', 'plan_renderers'),
        ('tools/ue_asset_tool/src/ueassettool/binding_plan.py', 'plan_runtime_bindings'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java', 'dispatch'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxBackend.java', 'dispatchHero'),
        'renderer owner/material/resource identity and typed mesh/sprite/ribbon/component properties',
        'Mesh/sprite diagnostic staging is not complete component/ribbon/sort/coverage/property execution; every selected consumer remains required',
        'test_effect_plan.py',
        'one execution per active renderer, complete mesh slots/resources, component outputs, ribbon topology, sorting/alignment/coverage and restored state'),
    'NATIVE_DATA': (
        ('tools/ue_asset_tool/src/ueassettool/module_eval.py', 'evaluate_graph'),
        ('tools/ue_asset_tool/src/ueassettool/semantic_adapter.py', 'lower_layer'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxParameterSource.java', 'sample'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java', 'execute'),
        'typed native DI receiver, selected curve LUT/vector-field buffers, exact signature/context and sampled output',
        'Bind actual Curve/VectorField/SpriteInfo/native receivers and backend branch; Solum formula/noise defaults are not substitutes for native source data',
        'test_imported_particle_runtime.py',
        'curve CPU/GPU LUT bounds, selected field indices/weights/resources, native matrix/quaternion and receiver/default/override bindings'),
    'EVENT_DATA': (
        ('tools/ue_asset_tool/src/ueassettool/motion_plan.py', 'plan_stage'),
        ('tools/ue_asset_tool/src/ueassettool/semantic_adapter.py', 'lower_layer'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxEventChannel.java', 'publish'),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java', 'requestSharedEvents'),
        'typed DI/native/event payload, source dataset indices, revisions and existing world-effect request',
        'Generic Solum event channel is not Niagara DI/dataset parity; bind exact native signatures, event order and producer history',
        'test_imported_particle_runtime.py',
        'same dataset/caller payload and sequence produces same selected read/write/child activation, no world mutation inside VFX'),
}
_TRANSFER_KINDS = {
    **{k:'PARTICLE_PROGRAM' for k in ('GRAPH_FUNCTION_VERSION','NESTED_GRAPH_FUNCTION_VERSION','INLINE_CUSTOM_HLSL')},
    **{k:'LIFECYCLE_SCHEDULER' for k in ('STAGE_USAGE','SIM_TARGET','EMITTER_SIM_PROPERTY')},
    **{k:'OWNER_WORLD' for k in ('SOURCE_COMPONENT_INSTANCE','SYSTEM_OWNER_ACTIVATION','USER_PARAMETER')},
    **{k:'MATERIAL_PROGRAM' for k in ('MATERIAL_CHAIN_OBJECT','MATERIAL_COOK_EFFECT')},
    **{k:'RENDERER_RESOURCES' for k in ('RENDERER_CLASS','RENDERER_PROPERTY','RENDERER_RESOURCE')},
    **{k:'NATIVE_DATA' for k in ('COMPILED_DI_CLASS','COMPILED_EXTERNAL_FUNCTION','COMPILED_EXTERNAL_OWNER','REACHABLE_SCRIPTLESS_SIGNATURE')},
    **{k:'EVENT_DATA' for k in ('EVENT_DATASET_COMPILED_EVENT_READS','EVENT_DATASET_COMPILED_EVENT_WRITES')},
}


def source_transfer_backlog(data, repo, *, pack, source_version):
    """Map a proven bounded source scope to real owners; never certify runtime.

    Caller must first derive/validate the canonical source ledger. Rejected,
    candidate and inactive links are not executable implementation requests.
    Static absence stays scoped to its original caller, not a native rule.
    """
    repo = Path(repo)
    selected = {e['asset_path'] for e in data['effects']
                if e['pack']==pack and e['saved_engine']==source_version}
    if not selected:
        raise ValueError('TRANSFER_SOURCE_SCOPE_EMPTY')
    coverage = data['stage2_gate21']['per_effect_source_coverage']
    if any(coverage[e]['required']!=coverage[e]['proven'] for e in selected):
        raise ValueError('TRANSFER_SOURCE_SCOPE_NOT_CLOSED')
    exclusions = {'CANDIDATE','INACTIVE'}
    absences = {(r['item_key'],r['effect'],r['source_version'])
                for name in ('stage2_static_source_absence_v1','stage2_initialize_mesh_static_absence_v1','stage2_hue_static_absence_v1')
                for r in data.get(name,{}).get('records',[])}
    if absences and data['stage2_static_absence_validation']['REASON_CODE']!='SOURCE_ABSENCE_CONTEXTS_VALID':
        raise ValueError('TRANSFER_SOURCE_ABSENCE_NOT_VALIDATED')
    owners={};bundles={};links=[];absent=[];excluded=Counter()
    for key,row in sorted(data['stage2_active_dependency_worklist']['items'].items()):
        effects=[]
        for effect,state in row['control']['inventory_by_effect'].items():
            if effect not in selected:continue
            if state in exclusions:
                excluded[state]+=1;continue
            if (key,effect,source_version) in absences:
                absent.append(dict(item_key=key,effect=effect,source_version=source_version,
                                   transfer='PRESERVE_STATIC_ABSENCE_CONTEXT_NOT_EXECUTE'))
            else:effects.append(effect)
        if not effects:continue
        proof=row['control']['version_proofs'][source_version]
        if (proof['ue_rule']!='PROVEN' or proof['check']!='SOURCE_CONTRACT_PASS'
                or proof['blocker']!='NONE' or not proof['evidence_refs'] or not proof['test_refs']):
            raise ValueError('TRANSFER_REQUIRED_SOURCE_RULE_UNPROVEN:'+key)
        if any(not proof['rule'].get(field) for field in (
                'inputs','defaults_overrides','branch','ordering','time','units','space',
                'rng','state','outputs','side_effects','resource_binding','typed_external_inputs')):
            raise ValueError('TRANSFER_SOURCE_RULE_FIELDS_INCOMPLETE:'+key)
        family=_TRANSFER_KINDS.get(row['kind'])
        if family is None:raise ValueError('TRANSFER_REQUIRED_KIND_UNMAPPED:'+row['kind'])
        spec=_TRANSFER_DESTINATIONS[family]
        if family not in bundles:
            refs=[]
            for path,symbol in spec[:4]:
                raw=(repo/path).read_bytes()
                if symbol.encode()+b'(' not in raw:
                    raise ValueError('TRANSFER_OWNER_ENTRY_MISSING:'+path+':'+symbol)
                identity=path+'::'+symbol
                owners[identity]=dict(path=path,symbol=symbol,sha256=hashlib.sha256(raw).hexdigest())
                refs.append(identity)
            test_path='tools/ue_asset_tool/tests/'+spec[6]
            if not (repo/test_path).is_file():raise ValueError('TRANSFER_EXPECTED_TEST_OWNER_MISSING:'+test_path)
            bundles[family]=dict(id=family,owner_refs=refs,typed_representation_requirement=spec[4],
                implementation_status='SHARED_GAP_EXECUTION_UNVERIFIED',reason=spec[5],
                expected_test=dict(path=test_path,requirements=spec[7],source_vectors='PENDING',runtime='NOT_RUN'),
                effect_refs=set(),item_keys=[],dependencies=[])
        bundles[family]['effect_refs'].update(effects);bundles[family]['item_keys'].append(key)
        links.append(dict(item_key=key,proof_id=proof['id'],proof_generation=proof['generation'],
            source_rule_sha256=hashlib.sha256(json.dumps(proof['rule'],sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            family=family,effect_refs=sorted(effects)))
    count=sum(len(r['effect_refs']) for r in links)+len(absent)
    if count!=sum(coverage[e]['required'] for e in selected):
        raise ValueError('TRANSFER_SOURCE_LINK_COVERAGE_CHANGED')
    for name,dependencies in {
            'LIFECYCLE_SCHEDULER':['OWNER_WORLD'],'MATERIAL_PROGRAM':['RENDERER_RESOURCES'],
            'EVENT_DATA':['LIFECYCLE_SCHEDULER'],'PARTICLE_PROGRAM':['LIFECYCLE_SCHEDULER','NATIVE_DATA']}.items():
        if name in bundles:bundles[name]['dependencies']=[d for d in dependencies if d in bundles]
    def dependency_depth(name, visiting=()):
        if name in visiting:raise ValueError('TRANSFER_BUNDLE_DEPENDENCY_CYCLE:'+name)
        return 1+max((dependency_depth(d,visiting+(name,))
                      for d in bundles[name]['dependencies']),default=-1)
    ordered=sorted(bundles.values(),key=lambda b:(dependency_depth(b['id']),-len(b['effect_refs']),b['id']))
    for bundle in ordered:bundle['effect_refs']=sorted(bundle['effect_refs'])
    return dict(schema='solum.ue-source-transfer-backlog/v1',pack=pack,source_version=source_version,
        status='OWNER_MAPPING_BACKLOG_SOURCE_VECTORS_PENDING',source_effects=sorted(selected),
        required_links=count,mapped_links=count,unmapped_required=0,source_rule_links=links,
        static_absence_links=absent,excluded_links=dict(excluded),owners=owners,bundles=ordered,
        gate23='NOT_PASS_VECTORS_AND_DETAILED_EXECUTION_CONTRACTS_REQUIRED',gate24='NOT_RUN',
        runtime_execution='NOT_RUN',visual='NOT_TESTED',global_all50_closed=False)


def source_transfer_contracts(data, repo, vectors, *, pack, source_version):
    """Scoped pre-integration closure; SHARED_GAP is not an executable feature.

    No raw extraction, simulation, runtime admission or production edits occur.
    Source requirements are referenced in the single authoritative ledger rather
    than copying large graph/native bodies into a second source of truth.
    """
    repo=Path(repo)
    packet=source_transfer_backlog(data,repo,pack=pack,source_version=source_version)
    if vectors.get('source_version')!=source_version:
        raise ValueError('TRANSFER_VECTOR_SOURCE_VERSION_CHANGED')
    if vectors.get('runtime_test')!='NOT_RUN' or vectors.get('visual')!='NOT_TESTED':
        raise ValueError('TRANSFER_SOURCE_FIXTURE_RUNTIME_CREDIT_FORBIDDEN')
    # Rebuild from the accepted source helpers rather than trusting an editable
    # expected-value table. This is bounded and does not run the SOLUM executor.
    scripts=str(repo/'tools/ue_asset_tool/scripts')
    sys.path.insert(0,scripts)
    try:
        from ue_stage23_source_reference_vectors import build
        if vectors!=build(data,repo):
            raise ValueError('TRANSFER_REFERENCE_VECTORS_CHANGED')
    finally:
        sys.path.remove(scripts)
    for path,sha in vectors['helper_sha256'].items():
        if hashlib.sha256((repo/path).read_bytes()).hexdigest()!=sha:
            raise ValueError('TRANSFER_REFERENCE_HELPER_CHANGED:'+path)
    items=data['stage2_active_dependency_worklist']['items']
    vector_ids={};records=vectors['source_proof_records']
    for index,vector in enumerate(vectors['vectors']):
        if vector['family'] not in _TRANSFER_DESTINATIONS or not vector['source_proofs']:
            raise ValueError('TRANSFER_VECTOR_AUTHORITY_MISSING')
        for proof_id in vector['source_proofs']:
            saved=records[proof_id]
            proof=items[saved['item_key']]['control']['version_proofs'][source_version]
            sha=hashlib.sha256(json.dumps(proof['rule'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
            if (proof['id']!=proof_id or proof['generation']!=saved['generation']
                    or sha!=saved['rule_sha256'] or proof['evidence_refs']!=saved['authority_refs']
                    or proof['ue_rule']!='PROVEN' or proof['check']!='SOURCE_CONTRACT_PASS'):
                raise ValueError('TRANSFER_VECTOR_PROOF_STALE:'+saved['item_key'])
        vector_ids.setdefault(vector['family'],[]).append(index)
    fields=('inputs','defaults_overrides','branch','ordering','time','units','space',
            'rng','state','outputs','side_effects','resource_binding','typed_external_inputs')
    bundles={b['id']:b for b in packet['bundles']}
    contracts=[]
    for link in packet['source_rule_links']:
        key=link['item_key'];proof=items[key]['control']['version_proofs'][source_version]
        family=link['family'];bundle=bundles[family]
        # Each source contract retains its exact version, selected branch, state,
        # resource/current-world ports and source tests, not just its family name.
        tests=[]
        for ref in proof['test_refs']:
            name=Path(ref.split(':',1)[0]).name
            if not name.endswith('.py'):
                name=name.split('.',1)[0]+'.py'
            candidates=[repo/'tools/ue_asset_tool'/folder/name for folder in ('tests','scripts')]
            path=next((p for p in candidates if p.is_file()),None)
            if path is None:
                raise ValueError('TRANSFER_SOURCE_TEST_MISSING:'+ref)
            tests.append(dict(path=str(path.relative_to(repo)),source_check=ref,
                runtime_credit=False))
        if family not in vector_ids:
            raise ValueError('TRANSFER_FAMILY_REFERENCE_VECTORS_MISSING:'+family)
        contracts.append(dict(item_key=key,source_version=source_version,
            source_proof_id=link['proof_id'],source_generation=link['proof_generation'],
            source_rule_sha256=link['source_rule_sha256'],family=family,
            source_requirement=dict(ledger_field='stage2_active_dependency_worklist',
                item_key=key,proof_version=source_version,rule_fields=list(fields)),
            transfer=dict(owner_refs=bundle['owner_refs'],
                representation=bundle['typed_representation_requirement'],
                required_ports={f:dict(source_field=f,preserve=True) for f in fields},
                status='SHARED_GAP_EXECUTION_UNVERIFIED',effect_refs=link['effect_refs']),
            test=dict(source_tests=tests,transfer_test=bundle['expected_test'],
                family_boundary_vector_ids=vector_ids[family],
                vector_scope='SHARED_BOUNDARIES_NOT_EACH_OPERATION_OR_DONOR_TRACE')))
    # This gate is scoped by the latest user instruction. UE5.0/global50 is not
    # implicitly promoted when every Warrior contract has an implementation path.
    packet.update(status='SCOPED_SOURCE_AND_TRANSFER_CONTRACTS_CERTIFIED',
        gate23='PASS_SCOPED_TRANSFER_CONTRACT_NOT_RUNTIME',
        gate24='PASS_SCOPED_PREINTEGRATION_NOT_RUNTIME',
        contracts=contracts,source_vectors_sha256=hashlib.sha256(json.dumps(
            vectors,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        vector_count=len(vectors['vectors']),critical_unmapped_requirements=0,
        implementation_gaps=[b['id'] for b in packet['bundles']],
        source_identity_scope='ACCEPTED_STAGE22_PROOF_GENERATIONS_AND_RULE_HASHES; NO_REEXPORT',
        per_effect={e:dict(source_links=data['stage2_gate21']['per_effect_source_coverage'][e]['required'],
            transfer_links=sum(e in r['effect_refs'] for r in packet['source_rule_links'])+
                sum(e==r['effect'] for r in packet['static_absence_links']),
            transfer='CERTIFIED_IMPLEMENTATION_PATH',execution='NOT_RUN',visual='NOT_TESTED')
            for e in packet['source_effects']})
    for b in packet['bundles']:
        b['expected_test']['source_vectors']=vector_ids[b['id']]
    return packet


def _finding(kind, reason, owner, inputs, scope, *, depends_on=None):
    return {"classification": kind, "owner": owner, "reason_code": reason,
            "input_state": inputs, "scope": scope, "depends_on": depends_on,
            "expected": "Source-derived requirement matched by canonical SOLUM execution",
            "actual": "Not certified by this saved-source breadth pass",
            "action_taken": "INVENTORY_ONLY_NO_EXECUTION_ADMISSION"}


def dependency_breadth(summary):
    """Inspect independent stage requirements even when lowering one producer fails.

    Output-reachable means structurally reachable, not a certified selected branch.
    This consumes saved source only and never executes or fabricates node values.
    """
    from .motion_plan import plan_stage
    scripts = {row.get("object"): row for row in summary.get("scripts", [])}
    emitters = {row.get("object"): row for row in summary.get("emitters", [])}
    stages, gaps, seen = [], [], set()
    for system in summary.get("systems", []):
        for handle in system.get("emitters", []):
            if handle.get("enabled") is not True:
                continue
            emitter_path = (handle.get("emitter") or {}).get("object")
            emitter = emitters.get(emitter_path)
            if emitter is None:
                gaps.append(_finding("BLOCKED_BY_DEPENDENCY", "ACTIVE_EMITTER_OWNER_UNRESOLVED",
                    "source emitter handles", emitter_path, "EMITTER_STAGES"))
                continue
            if emitter_path in seen:
                # Several enabled handles can legally share one emitter prototype.
                # Instance overrides still require a separate runtime proof.
                gaps.append(_finding("UNASSESSED", "SHARED_EMITTER_INSTANCE_OVERRIDES_UNASSESSED",
                    "system emitter handles", emitter_path, "INSTANCE_PARAMETER_STATE"))
                continue
            seen.add(emitter_path)
            for role in ("emitter_spawn", "emitter_update", "spawn", "update"):
                path = emitter.get(role + "_script")
                script = scripts.get(path)
                identity = {"emitter": emitter_path, "role": role, "script": path}
                if script is None:
                    gaps.append(_finding("BLOCKED_BY_DEPENDENCY", "ACTIVE_STAGE_SOURCE_UNAVAILABLE",
                        "source stage pointer", identity, "STAGE_BODY"))
                    continue
                try:
                    stage = plan_stage(script, summary.get("curves", []))
                except (KeyError, TypeError, ValueError) as exc:
                    # Inventory unrelated stage/call requirements despite malformed bindings.
                    stage = {"nodes": (script.get("binding_graph") or {}).get("nodes", []),
                             "edges": [], "typed_assignments": [],
                             "function_calls": script.get("function_calls", []),
                             "blockers": [{"reason_code": "STAGE_BINDING_ANALYSIS_FAILED",
                                 "owner": "stage binding", "input_state": str(exc)}]}
                nodes = stage["nodes"]
                by_id = {node.get("export_index"): node for node in nodes}
                outputs = [node.get("export_index") for node in nodes
                           if node.get("class") == "NiagaraNodeOutput"]
                reach_known = (len(outputs) == 1 and len(by_id) == len(nodes)
                               and not stage["blockers"])
                reached = set(outputs) if reach_known else set(by_id)
                if reach_known:
                    for _ in nodes:
                        expanded = reached | {edge["source_node"] for edge in stage["edges"]
                                              if edge["target_node"] in reached}
                        if expanded == reached:
                            break
                        reached = expanded
                requirements, findings = [], []
                if not reach_known:
                    findings.append(_finding("BLOCKED_BY_DEPENDENCY",
                        "STAGE_OUTPUT_REACHABILITY_UNVERIFIED", "stage graph", identity,
                        "SELECTED_ACTIVE_BODY"))
                for barrier in stage["blockers"]:
                    findings.append(_finding("CONFIRMED_GAP", barrier["reason_code"],
                        barrier["owner"], barrier["input_state"], "STAGE_BINDING"))
                for node in nodes:
                    if node.get("export_index") not in reached:
                        continue
                    requirement = {"node": node.get("object"), "class": node.get("class"),
                                   "selection": "OUTPUT_REACHABLE_BRANCH_SELECTION_UNASSESSED"
                                   if reach_known else "CANDIDATE_REACHABILITY_UNVERIFIED"}
                    if node.get("class") == "NiagaraNodeAssignment":
                        payload = node.get("source_properties") or {}
                        requirement["assignment_payload_present"] = all(key in payload for key in
                            ("AssignmentTargets", "AssignmentDefaultValues"))
                        # Recover only a dependency candidate from retained object ownership.
                        # No implicit pointer/version choice or executor admission.
                        requirement["embedded_body_candidates"] = sorted(path for path in scripts
                            if isinstance(path, str) and isinstance(node.get("object"), str)
                            and path.startswith(node["object"] + "."))
                        if not requirement["assignment_payload_present"]:
                            findings.append(_finding("CONFIRMED_GAP",
                                "ASSIGNMENT_PAYLOAD_OMITTED_FROM_STAGE_IR", "stage source extraction",
                                {**identity, "node": node.get("object")}, "ASSIGNMENT_WRITES"))
                    if node.get("class") in ("NiagaraNodeStaticSwitch", "NiagaraNodeUsageSelector"):
                        findings.append(_finding("UNASSESSED", "SOURCE_SELECTOR_CONTEXT_NOT_RESOLVED",
                            "selected graph", {**identity, "node": node.get("object")},
                            "SELECTED_BRANCHES"))
                    requirements.append(requirement)
                calls = [call for call in stage["function_calls"] if any(
                    node.get("object") == call.get("node") and node.get("export_index") in reached
                    for node in nodes)]
                for call in calls:
                    findings.append(_finding("UNASSESSED", "CALL_SOURCE_BODY_AND_EXECUTOR_UNASSESSED",
                        "selected module dependency", {**identity, "node": call.get("node"),
                            "function": call.get("function_script"),
                            "version": call.get("selected_script_version"),
                            "signature": call.get("signature")}, "NESTED_SOURCE_AND_NATIVE_BEHAVIOR"))
                for row in stage["typed_assignments"]:
                    if row.get("target_node") not in reached:
                        continue
                    if row.get("source_kind") not in (
                            "LITERAL_OVERRIDE", "AUTOGENERATED_DEFAULT", "NO_VALUE"):
                        findings.append(_finding("UNASSESSED", "LINKED_INPUT_SEMANTICS_UNASSESSED",
                            "call input binding", {**identity, **{key: row.get(key) for key in (
                                "target_node", "target_name", "source_kind", "source_node",
                                "source_pin", "source_function", "source_function_version",
                                "source_parameter")}}, "UPSTREAM_PRODUCER",
                            depends_on={"node": row.get("source_node"),
                                        "function": row.get("source_function")}))
                stages.append({**identity, "requirements": requirements, "findings": findings,
                               "nested_dependency_closure": "UNASSESSED",
                               "runtime_execution": "NOT_ASSESSED"})
    renderers = []
    for renderer in summary.get("renderers", []):
        owner = renderer.get("object", "").rsplit(".", 1)[0]
        if owner not in seen:
            continue
        renderers.append({"owner": renderer.get("object"),
            "requirements": {key: renderer.get(key) for key in (
                "class", "material", "references", "sub_image_size", "alignment",
                "facing_mode", "sort_mode", "serialized_property_names", "ribbon_serialized_bindings")},
            "findings": [_finding("UNASSESSED", "RENDERER_RESOURCE_MATERIAL_EXECUTION_UNASSESSED",
                "renderer/material/resource consumers", renderer.get("object"),
                "GEOMETRY_MATERIAL_CHANNELS_SORT_COVERAGE_SCENE_INTEGRATION")]})
    return {"stages": stages, "findings": gaps, "renderers": renderers,
            "active_emitter_count": len(seen), "executable": False,
            "scope": "SAVED_SOURCE_STRUCTURAL_REQUIREMENTS_NOT_SELECTED_RUNTIME_PARITY"}


def audit_saved_breadth(matrix_path, output):
    """Augment the SAME ledger; keep historical audit and decoder freshness explicit."""
    from .vfx_pipeline import _decoder_fingerprint
    matrix = json.loads(Path(matrix_path).read_text())
    output = Path(output)
    previous = json.loads(output.read_text()) if output.is_file() else {}
    current_decoder, rows, shared = _decoder_fingerprint(), [], {}
    dependencies = {}
    for row in matrix["rows"]:
        identity = {key: row[key] for key in ("pack", "effect", "source_sha256")}
        try:
            raw = Path(row["source_summary"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != row.get("source_summary_sha256"):
                raise ValueError("SUMMARY_BYTES_CHANGED")
            summary = json.loads(raw)
            if summary.get("source", {}).get("sha256") != row["source_sha256"]:
                raise ValueError("SOURCE_IDENTITY_MISMATCH")
            result = dependency_breadth(summary)
            result.update(identity)
            result["source_engine"] = summary.get("source", {}).get("engine")
            result["source_summary_sha256"] = hashlib.sha256(raw).hexdigest()
            result["source_decoder_freshness"] = ("CURRENT" if summary.get(
                "matrix_decoder_fingerprint") == current_decoder else "STALE_RECHECK_REQUIRED")
            if result["source_decoder_freshness"] != "CURRENT":
                result["findings"].append(_finding("BLOCKED_BY_DEPENDENCY",
                    "SOURCE_DECODER_CHANGED", "source-summary cache", identity,
                    "CURRENT_EXTRACTION_CERTIFICATION"))
        except (OSError, KeyError, TypeError, ValueError) as exc:
            result = {**identity, "stages": [], "findings": [_finding("BLOCKED_BY_DEPENDENCY",
                "SAVED_SOURCE_UNAVAILABLE_OR_UNVERIFIED", "saved-source breadth", str(exc),
                "SOURCE_DEPENDENCIES")], "executable": False}
        rows.append(result)
        for finding in result["findings"] + [finding for stage in result["stages"]
                                             for finding in stage["findings"]] + [finding
                    for renderer in result.get("renderers", []) for finding in renderer["findings"]]:
            key = finding["classification"] + ":" + finding["reason_code"]
            group = shared.setdefault(key, {"effects": set(), "occurrences": 0})
            group["effects"].add(row["pack"] + ":" + row["effect"])
            group["occurrences"] += 1
            if finding["reason_code"] == "CALL_SOURCE_BODY_AND_EXECUTOR_UNASSESSED":
                inputs = finding["input_state"]
                # Same unselected identity across UE releases is not the same source body.
                signature_key = (hashlib.sha256(json.dumps(inputs.get("signature"),
                    sort_keys=True).encode()).hexdigest() if inputs.get("function") is None else None)
                dep_key = (inputs.get("function"), inputs.get("version"),
                           result.get("source_engine"), signature_key)
                dep = dependencies.setdefault(dep_key, {"effects": set(), "calls": 0})
                dep["effects"].add(row["pack"] + ":" + row["effect"])
                dep["calls"] += 1
    previous["saved_source_dependency_breadth"] = {
        "auditor_fingerprint": _fingerprint(), "source_decoder_fingerprint": current_decoder,
        "effects_inspected": len(rows), "executable": False,
        "diagnostic_scope": "DIRECT_STRUCTURAL_REQUIREMENTS_NOT_FULL_NESTED_CLOSURE",
        "prior_lowerer_matrix_status": "HISTORICAL_NOT_REVALIDATED_BY_BREADTH",
        "rows": rows,
        "shared_dependencies": [{"function": key[0], "selected_version": key[1],
            "source_engine": key[2], "native_signature_sha256": key[3],
            "effect_count": len(value["effects"]), "call_count": value["calls"],
            "effects": sorted(value["effects"]), "behavior_execution": "UNASSESSED"}
            for key, value in sorted(dependencies.items(),
                key=lambda item: (-len(item[1]["effects"]), str(item[0])))],
        "shared_findings": [{"cause": key, "effect_count": len(value["effects"]),
            "occurrences": value["occurrences"], "effects": sorted(value["effects"])}
            for key, value in sorted(shared.items(), key=lambda item: (-len(item[1]["effects"]), item[0]))]}
    _atomic(output, previous)
    return previous["saved_source_dependency_breadth"]


def audit_selected_current(matrix_path, output, indices):
    """Refresh only selected source roots and record a bounded cross-pack gap slice.

    The historical all-effect matrix stays untouched. This is still a diagnostic,
    never a runtime or whole-effect admission certificate.
    """
    from .effect_matrix import _active_row, _decode_one
    from .module_graph import attach_source_policy_graphs
    from .module_sources import inventory_module_sources
    from .motion_plan import plan_motion
    from .semantic_adapter import _initialize_binding_contract
    from .vfx_pipeline import _decoder_fingerprint

    matrix = json.loads(Path(matrix_path).read_text(encoding="utf-8"))
    rows = matrix.get("rows") or []
    selected = sorted(set(indices))
    if not selected or any(index < 0 or index >= len(rows) for index in selected):
        raise ValueError("SELECTED_CROSS_PACK_INDEX_INVALID")
    fingerprint = _decoder_fingerprint()
    current_rows, results, selected_graphs = [], [], []
    for index in selected:
        source_row = rows[index]
        if source_row.get("state") != "ACTIVE_DEPENDENCIES_EXTRACTED":
            raise ValueError("SELECTED_CROSS_PACK_OWNER_NOT_ACTIVE:" + str(index))
        old_summary = json.loads(Path(source_row["source_summary"]).read_text(encoding="utf-8"))
        source = old_summary.get("source") or {}
        source_path = Path(source.get("path") or "")
        source_sha = source_row["source_sha256"]
        if source.get("sha256") != source_sha or not source_path.is_file():
            raise ValueError("SELECTED_CROSS_PACK_SOURCE_IDENTITY_MISSING:" + str(index))
        digest = hashlib.sha256()
        with source_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != source_sha:
            raise ValueError("SELECTED_CROSS_PACK_SOURCE_BYTES_CHANGED:" + str(index))
        cache = (Path(source_row["source_summary"]).parent.parent / source_row["pack"] /
                 (source_sha + ".niagara.summary.json"))
        if old_summary.get("matrix_decoder_fingerprint") != fingerprint:
            _decode_one(str(source_path), source_sha, str(cache), fingerprint)
        else:
            cache = Path(source_row["source_summary"])
        raw = cache.read_bytes()
        summary = json.loads(raw)
        if (summary.get("source", {}).get("sha256") != source_sha or
                summary.get("matrix_decoder_fingerprint") != fingerprint):
            raise ValueError("SELECTED_CROSS_PACK_REFRESH_MISMATCH:" + str(index))
        current = _active_row({"pack": source_row["pack"], "object": source_row["effect"],
                               "source_sha256": source_sha}, summary)
        if current["state"] != "ACTIVE_DEPENDENCIES_EXTRACTED":
            raise ValueError("SELECTED_CROSS_PACK_ACTIVE_OWNER_CHANGED:" + str(index))
        current.update(source_summary=str(cache),
                       source_summary_sha256=hashlib.sha256(raw).hexdigest(),
                       matrix_decoder_fingerprint=fingerprint)
        current_rows.append(current)
        breadth = dependency_breadth(summary)
        findings = (breadth["findings"] +
                    [finding for stage in breadth["stages"] for finding in stage["findings"]] +
                    [finding for renderer in breadth["renderers"]
                     for finding in renderer["findings"]])
        reasons = Counter(finding["classification"] + ":" + finding["reason_code"]
                          for finding in findings)
        results.append({"pack": current["pack"], "effect": current["effect"],
                        "source_sha256": source_sha,
                        "source_summary_sha256": current["source_summary_sha256"],
                        "source_engine": summary.get("source", {}).get("engine"),
                        "active_emitters": current["active_emitters"],
                        "active_renderers": current["active_renderers"],
                        "active_stages_inspected": len(breadth["stages"]),
                        "source_dependency_reasons": dict(sorted(reasons.items())),
                        "nested_dependency_closure": "UNASSESSED",
                        "runtime_execution": "NOT_PROVEN"})
        active = {owner["emitter"] for owner in current["owners"]}
        # Generated Assignment bodies live beside active stage scripts in the
        # same package. Pruning summary.scripts to Spawn alone loses them and
        # produces a false ASSIGNMENT_WRITES_UNLOWERED diagnosis.
        motion = plan_motion(summary)
        release = "ue51" if str(results[-1]["source_engine"]).startswith("5.1") else "ue50"
        donor_root = source_path.parents[0]
        for parent in source_path.parents:
            if parent.name == "SOLUM_VFX_DONORS":
                donor_root = parent
                break
        builtin_root = donor_root / (release + "_builtin_selected")
        inventory = inventory_module_sources(motion, source_path,
                                              {"Niagara": builtin_root})
        graph_cache = cache.parent / (source_sha + ".selected_graphs")
        graph_progress = attach_source_policy_graphs(motion, inventory, graph_cache,
                                                     fingerprint)
        selected_graphs.append(motion["source_module_graphs"])
        selected_binding = Counter()
        active_roots, binding_barriers = 0, Counter()
        selected_ops, selected_functions = Counter(), Counter()
        active_unresolved, inactive_unresolved = Counter(), 0
        selected_writes = Counter()
        for emitter in sorted(active):
            try:
                binding = _initialize_binding_contract(motion, emitter)
            except (KeyError, TypeError, ValueError) as exc:
                selected_binding["BLOCKED:" + str(exc).split(":", 1)[0]] += 1
                continue
            selected_binding[binding["status"]] += 1
            active_roots += len(binding.get("bindings", []))
            binding_barriers.update(row["reason_code"] for row in binding.get("barriers", []))
            for body in binding.get("bindings", []):
                selected_ops.update(body.get("active_operators", []))
                selected_functions.update(str(row.get("identity")) for row in
                                          body.get("active_nested_functions", []))
                active_unresolved.update(row["reason_code"] for row in
                                         body.get("active_unresolved_inputs", []))
                inactive_unresolved += len(body.get("inactive_unresolved_inputs", []))
                selected_writes.update(body.get("selected_output_writes", []))
        results[-1]["selected_initialize"] = {
            "source_graphs_ready": graph_progress["structural_ir_ready_count"],
            "source_graphs_blocked": graph_progress["blocked_count"],
            "source_graphs_pending": graph_progress["pending_count"],
            "source_graph_cache": str(graph_cache),
            "active_roots": active_roots,
            "status_counts": dict(sorted(selected_binding.items())),
            "binding_barriers": dict(sorted(binding_barriers.items())),
            "selected_operator_occurrences": dict(sorted(selected_ops.items())),
            "selected_nested_function_occurrences": dict(sorted(selected_functions.items())),
            "active_unresolved_input_reasons": dict(sorted(active_unresolved.items())),
            "inactive_unresolved_input_count": inactive_unresolved,
            "selected_output_write_occurrences": dict(sorted(selected_writes.items())),
            "runtime_execution": "NOT_PROVEN"}
    temporary = {"schema": matrix["schema"], "confirmed_effects": len(current_rows),
                 "processed_effects": len(current_rows),
                 "active_dependency_effects": len(current_rows), "pending_effects": 0,
                 "rows": current_rows}
    with tempfile.TemporaryDirectory(prefix="solum-vfx-selected-") as directory:
        subset = Path(directory) / "active.json"
        _atomic(subset, temporary)
        for index, result in enumerate(results):
            lowered = audit_one(subset, index, source_graphs=selected_graphs[index])
            first = Counter(renderer["first_motion_blocker"]
                            for renderer in lowered["renderers"]
                            if renderer["first_motion_blocker"])
            independent = Counter(check["capability"] + ":" + check["reason_code"]
                                  for renderer in lowered["renderers"]
                                  for check in renderer["independent_capability_checks"]
                                  if check["status"] == "BLOCKED")
            result["first_lowerer_reasons"] = dict(sorted(first.items()))
            result["independent_lowerer_reasons"] = dict(sorted(independent.items()))
            result["lowerer_source_graph_join"] = "EXACT_SELECTED_GRAPH_CACHE_JOINED"
            result["material_execution"] = "UNASSESSED"
            result["whole_effect_execution"] = "NOT_PROVEN"
    output = Path(output)
    previous = json.loads(output.read_text(encoding="utf-8")) if output.is_file() else {}
    previous["fresh_selected_cross_pack"] = {
        "scope": "THREE_PACK_SELECTED_DIAGNOSTIC_NOT_FULL_50_RUNTIME_PARITY",
        "source_matrix_sha256": hashlib.sha256(Path(matrix_path).read_bytes()).hexdigest(),
        "source_decoder_fingerprint": fingerprint,
        "auditor_fingerprint": _fingerprint(),
        "effects_total": len(rows), "effects_refreshed": len(results),
        "effects_not_refreshed": len(rows) - len(results), "rows": results,
        "runtime_execution": "NOT_PROVEN", "visual_parity": "NOT_PROVEN"}
    _atomic(output, previous)
    return previous["fresh_selected_cross_pack"]


def _fingerprint():
    digest = hashlib.sha256()
    for name in ("effect_semantic_gap.py", "motion_plan.py", "semantic_adapter.py",
                 "module_graph.py", "module_eval.py", "curve.py", "renderer_plan.py"):
        digest.update((Path(__file__).parent / name).read_bytes())
    return digest.hexdigest()


def _blockers(semantic):
    from .semantic_adapter import particle_state_executor_blocker
    blockers = []
    state = semantic.get("particle_state") or {}
    setup = semantic.get("particle_setup") or {}
    clock_blocker = particle_state_executor_blocker(state, setup)
    if clock_blocker:
        blockers.append(clock_blocker)
    if setup.get("status") != "BOUNDED_ADAPTATION":
        blockers.append("PARTICLE_SETUP_NOT_LOWERED")
    if (setup.get("burst") or {}).get("execution_status") == "NOT_LOWERED":
        blockers.append("BURST_SCHEDULE_NOT_LOWERED")
    if setup.get("update_execution_status") == "NOT_LOWERED":
        blockers.append("PARTICLE_UPDATE_NOT_LOWERED")
    if semantic.get("unhandled_target_count", 0):
        # motion_plan includes module parameter-map inputs here; they are not
        # necessarily direct writes to Particles.* or visible motion.
        blockers.append("PARAMETER_MAP_BINDINGS_UNLOWERED")
    if semantic.get("gpu_composite_status") == "UNVERIFIED_GRAPH":
        blockers.append("GPU_COMPOSITE_UNVERIFIED")
    if not semantic.get("ready_for_full_effect", False):
        blockers.append("FULL_EFFECT_SEMANTICS_NOT_CERTIFIED")
    return list(dict.fromkeys(blockers))


def audit_one(matrix_path, index, *, source_graphs=None):
    from .motion_plan import plan_motion
    from .renderer_plan import plan_renderers
    from .semantic_adapter import diagnose_layer_capabilities, diagnose_particle_setup, lower_layer

    matrix = json.loads(Path(matrix_path).read_text(encoding="utf-8"))
    if matrix.get("schema") != "solum.ue-vfx-active-dependency-matrix/v1" or \
            matrix.get("pending_effects") or index < 0 or index >= len(matrix["rows"]):
        raise ValueError("SEMANTIC_AUDIT_SOURCE_MATRIX_INCOMPLETE")
    row = matrix["rows"][index]
    if row["state"] != "ACTIVE_DEPENDENCIES_EXTRACTED":
        raise ValueError("SEMANTIC_AUDIT_ACTIVE_OWNER_UNRESOLVED")
    summary_path = Path(row["source_summary"])
    summary_bytes = summary_path.read_bytes()
    if hashlib.sha256(summary_bytes).hexdigest() != row.get("source_summary_sha256"):
        raise ValueError("SEMANTIC_AUDIT_SUMMARY_CONTENT_CHANGED_REFRESH_MATRIX")
    summary = json.loads(summary_bytes)
    from .vfx_pipeline import _decoder_fingerprint
    if summary.get("matrix_decoder_fingerprint") != _decoder_fingerprint() or \
            summary.get("matrix_decoder_fingerprint") != row.get("matrix_decoder_fingerprint"):
        raise ValueError("SEMANTIC_AUDIT_DECODER_CHANGED_REFRESH_SUMMARY")
    if summary.get("source", {}).get("sha256") != row["source_sha256"]:
        raise ValueError("SEMANTIC_AUDIT_SOURCE_HASH_MISMATCH")
    motion = plan_motion(summary)
    if source_graphs is not None:
        motion["source_module_graphs"] = source_graphs
    active_emitters = {owner["emitter"] for owner in row["owners"]}
    renderers = [renderer for renderer in summary["renderers"]
                 if renderer.get("object", "").rsplit(".", 1)[0] in active_emitters]
    if len(renderers) != row["active_renderers"] or \
            len({r["object"] for r in renderers}) != len(renderers):
        raise ValueError("SEMANTIC_AUDIT_RENDERER_OWNER_MISMATCH")
    # Reuse the existing source resource owner. No kernels are passed here:
    # MATERIAL_PLAN_MISSING means unassessed in THIS batch, not proof that no
    # earlier importer produced that material. Do not credit or erase it.
    source_plan = plan_renderers({**summary, "renderers": renderers,
                                  "coverage": {**summary.get("coverage", {}),
                                               "renderer_count": len(renderers)}}, [])
    source_requirements = {item["owner"]: item for item in source_plan["renderers"]}
    results = []
    for renderer in renderers:
        kind = renderer.get("class")
        consumer = _CONSUMERS.get(kind)
        details = {}
        checks = []
        if consumer is None:
            blockers = ["RENDERER_CONSUMER_NOT_LOWERED:" + str(kind)]
        else:
            checks = diagnose_layer_capabilities(motion, renderer["object"].rsplit(".", 1)[0],
                                                  consumer)
            try:
                semantic = lower_layer(motion, renderer["object"], consumer)
                blockers = _blockers(semantic)
                setup = semantic.get("particle_setup") or {}
                targets = semantic.get("unhandled_targets", [])
                details = {"unhandled_targets": semantic.get("unhandled_targets", []),
                           "particle_named_bindings": sum(str(t).startswith("Particles.")
                                                          for t in targets),
                           "other_named_bindings": sum(not str(t).startswith("Particles.")
                                                       for t in targets),
                           "particle_setup_reason": setup.get("reason"),
                           "update_execution_status": setup.get("update_execution_status"),
                           "gpu_composite_status": semantic.get("gpu_composite_status"),
                           "lowered_operation_count": len(semantic.get("operations", []))}
            except (KeyError, TypeError, ValueError) as exc:
                blockers = ["SEMANTIC_LOWERING_FAILED:" + str(exc)]
                # A failing update curve/velocity must not conceal an
                # independent active SpawnScript initializer-chain gap.
                try:
                    emitter = renderer["object"].rsplit(".", 1)[0]
                    setup = diagnose_particle_setup(motion, emitter, consumer)
                    details = {"particle_setup_status": setup.get("status"),
                               "particle_setup_reason": setup.get("reason")}
                    if setup.get("status") != "BOUNDED_ADAPTATION":
                        blockers.append("PARTICLE_SETUP_NOT_LOWERED")
                except (KeyError, TypeError, ValueError) as setup_exc:
                    details = {"particle_setup_status": "DIAGNOSIS_FAILED",
                               "particle_setup_reason": str(setup_exc)}
        results.append({"owner": renderer["object"], "class": kind,
                        "first_motion_blocker": blockers[0] if blockers else None,
                        "motion_blockers": blockers, "details": details,
                        "independent_capability_checks": checks,
                        "renderer_requirements": {
                            "scope": "SOURCE_IDENTITIES_NOT_EXECUTION_PROOF",
                            **{key: source_requirements[renderer["object"]][key]
                               for key in ("material", "mesh", "ribbon_source_shape",
                                           "sub_image_size", "source_references")},
                            "unassessed_material_reason": "NO_CURRENT_KERNEL_RECEIPT_JOINED",
                            "source_obligations": source_requirements[renderer["object"]]["blockers"]}})
    return {"pack": row["pack"], "effect": row["effect"],
            "source_sha256": row["source_sha256"],
            "source_summary_sha256": row["source_summary_sha256"],
            "source_summary": str(summary_path),
            "source_graph_closure": "NOT_PROVEN_BY_THIS_AUDIT",
            "material_execution": "NOT_ASSESSED_BY_THIS_AUDIT",
            "visual_parity": "NOT_ASSESSED_BY_THIS_AUDIT",
            "active_renderer_count": len(results), "renderers": results}


def audit_all(matrix_path, output):
    matrix_path, output = Path(matrix_path), Path(output)
    matrix_bytes = matrix_path.read_bytes()
    matrix_sha = hashlib.sha256(matrix_bytes).hexdigest()
    matrix = json.loads(matrix_bytes)
    if matrix.get("processed_effects") != matrix.get("confirmed_effects") or \
            matrix.get("active_dependency_effects") != matrix.get("confirmed_effects") or \
            matrix.get("pending_effects"):
        raise ValueError("SEMANTIC_AUDIT_SOURCE_MATRIX_INCOMPLETE")
    fingerprint = _fingerprint()
    try:
        previous = json.loads(output.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    rows = previous.get("rows", []) if previous.get("source_matrix_sha256") == matrix_sha \
        and previous.get("auditor_fingerprint") == fingerprint else []
    rows = list(rows)
    if len(rows) == len(matrix["rows"]):
        return previous
    for index in range(len(rows), len(matrix["rows"])):
        completed = subprocess.run([sys.executable, "-m", "ueassettool.effect_semantic_gap",
                                    "--one", str(matrix_path), str(index)],
                                   capture_output=True, text=True, timeout=180, check=False)
        if completed.returncode:
            row = matrix["rows"][index]
            result = {"pack": row["pack"], "effect": row["effect"],
                      "state": "AUDIT_BLOCKED", "reason_code":
                      "SEMANTIC_AUDIT_CHILD_EXIT:" + str(completed.returncode),
                      "detail": completed.stderr[-700:]}
        else:
            result = json.loads(completed.stdout)
            result["state"] = "LOWERER_GAPS_EXTRACTED_NOT_RUNTIME_PARITY"
        rows.append(result)
        first = Counter(renderer["first_motion_blocker"] for effect in rows
                        for renderer in effect.get("renderers", [])
                        if renderer["first_motion_blocker"])
        independent = Counter(check["capability"] + ":" + check["reason_code"]
                              for effect in rows for renderer in effect.get("renderers", [])
                              for check in renderer.get("independent_capability_checks", [])
                              if check["status"] == "BLOCKED")
        materials = Counter(renderer["renderer_requirements"]["material"]
                            for effect in rows for renderer in effect.get("renderers", [])
                            if renderer.get("renderer_requirements", {}).get("material"))
        snapshot = {"schema": "solum.vfx-semantic-gap-matrix/v1",
                    "source_matrix_sha256": matrix_sha, "auditor_fingerprint": fingerprint,
                    "effects_total": len(matrix["rows"]), "effects_processed": len(rows),
                    "audit_failures": sum(r.get("state") == "AUDIT_BLOCKED" for r in rows),
                    "effects_with_motion_blockers": sum(any(
                        item.get("motion_blockers") for item in r.get("renderers", []))
                        for r in rows),
                    "renderers_audited": sum(r.get("active_renderer_count", 0) for r in rows),
                    "first_motion_blocker_counts": dict(sorted(first.items())),
                    "independent_blocker_counts": dict(sorted(independent.items())),
                    "shared_material_requirements": dict(sorted(materials.items())),
                    "diagnostic_scope": "EXISTING_MOTION_ADAPTERS_NOT_ALL_NIAGARA_SEMANTICS",
                    "unassessed_scopes": ["MATERIAL_EXECUTION", "RESOURCE_BINDING",
                                           "NATIVE_SOLVER_RNG_ORDER", "VISUAL_PARITY"],
                    "source_semantics_executable": False,
                    "parity_status": "NOT_PROVEN", "rows": rows}
        _atomic(output, snapshot)
    return snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--one", nargs=2, metavar=("MATRIX", "INDEX"))
    group.add_argument("--all", nargs=2, metavar=("MATRIX", "OUTPUT"))
    group.add_argument("--saved-breadth", nargs=2, metavar=("MATRIX", "OUTPUT"))
    group.add_argument("--selected-current", nargs="+", metavar="ARG")
    args = parser.parse_args()
    if args.one:
        print(json.dumps(audit_one(args.one[0], int(args.one[1])), sort_keys=True))
    elif args.saved_breadth:
        result = audit_saved_breadth(*args.saved_breadth)
        print(json.dumps({"effects_inspected": result["effects_inspected"],
                          "shared_findings": [{key: row[key] for key in (
                              "cause", "effect_count", "occurrences")}
                          for row in result["shared_findings"][:6]]}, sort_keys=True))
    elif args.selected_current:
        if len(args.selected_current) < 3:
            parser.error("--selected-current requires MATRIX OUTPUT INDEX [INDEX ...]")
        result = audit_selected_current(args.selected_current[0], args.selected_current[1],
                                        [int(index) for index in args.selected_current[2:]])
        print(json.dumps({"effects_refreshed": result["effects_refreshed"],
                          "packs": [row["pack"] for row in result["rows"]]}, sort_keys=True))
    else:
        result = audit_all(*args.all)
        print(json.dumps({key: result[key] for key in (
            "effects_total", "effects_processed", "audit_failures",
            "effects_with_motion_blockers", "renderers_audited")},
            sort_keys=True))
