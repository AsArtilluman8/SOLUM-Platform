#!/usr/bin/env python3
"""Batch the independent material/DI/owner requirements from saved Editor data.

Preserve conditional chains. Graph reachability and a reflected reference are
NOT final material compilation, runtime binding, or a SOLUM defect.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from ue_source_behavior_cache import read_cached, props, UE_COMMIT
from ue_source_compiled_inventory import items, fields
RESOURCE_REF = re.compile(r"/(?:Game|Engine|Niagara)/[^'\"(),\s\\]+")

CHANNELS = ('BaseColor', 'Metallic', 'Specular', 'Roughness', 'Anisotropy', 'Normal', 'Tangent',
            'EmissiveColor', 'Opacity', 'OpacityMask', 'WorldPositionOffset', 'SubsurfaceColor',
            'AmbientOcclusion', 'Refraction', 'PixelDepthOffset', 'MaterialAttributes', 'CustomizedUVs')
RENDER_FLAGS = ('MaterialDomain', 'BlendMode', 'ShadingModel', 'ShadingModels', 'TwoSided',
                'bDisableDepthTest', 'OpacityMaskClipValue', 'TranslucencyPass', 'bUsesDistortion',
                'bUseMaterialAttributes', 'AllowTranslucentCustomDepthWrites')


def event_requirements(system):
    handles = {e['id']: e for e in system['emitters']}
    rows = []
    # Defaults come from FNiagaraEventScriptProperties ctor, NiagaraEmitter.h:160.
    defaults = {'ExecutionMode': 'EveryParticle', 'SpawnNumber': '0', 'MaxEventsPerFrame': '0',
                'bRandomSpawnNumber': 'False', 'MinSpawnNumber': '0', 'UpdateAttributeInitialValues': 'True',
                'SourceEmitterID': '0' * 32, 'SourceEventName': 'None'}
    for emitter in system['emitters']:
        if not emitter['enabled']:
            continue
        raw = props(emitter['selected_data']).get('EventHandlerScriptProps', '') or '()'
        for entry in items(raw):
            p = {**defaults, **fields(entry)}
            source_id = p['SourceEmitterID'] if p['SourceEmitterID'] != '0' * 32 else emitter['id']
            source = handles.get(source_id)
            rows.append({'consumer': emitter['instance'], 'consumer_id': emitter['id'],
                'source_id': source_id, 'source': source['instance'] if source else None,
                'source_enabled': source.get('enabled') if source else None, 'parameters': p,
                'status': 'SOURCE_EVENT_HANDLE_BINDING_PROVEN' if source else 'SOURCE_EVENT_HANDLE_NOT_EXPORTED',
                'runtime_limit': 'Actual generated event count and payload depend on selected producer code and tick history',
                'execution_rule': 'Producer emitter precedes consumer; consumer reads producer current event dataset, then regular Spawn and event Spawn/handler have distinct dispatches',
                'count_rule': 'Process min(eventCount,MaxEventsPerFrame) when cap>0, otherwise eventCount; random only when enabled AND MinSpawnNumber<SpawnNumber; admit positive count only while Active and cumulative count<INT_MAX',
                'rng_rule': 'CalculateEventSpawnCount uses FMath::RandRange, not just per-particle deterministic Niagara seed',
                'source_rule': 'NiagaraEmitterInstance.cpp:482-483,1338-1358,1926-1957,2149-2177; NiagaraEmitter.h:160-211'})
    return rows


def references(value):
    return RESOURCE_REF.findall(value or '')


def material_requirements(path, objects):
    obj = objects[path]
    p = obj['properties']
    editor_path = next(iter(references(p.get('EditorOnlyData'))), None)
    # UE5.1 moved material expression inputs. Legacy deprecated fields are often
    # empty/default and MUST NOT replace the connected EditorOnlyData inputs.
    ep = objects.get(editor_path, {}).get('properties', {}) if editor_path else p
    roots = {k: v for k, v in ep.items() if k in CHANNELS}
    pending = [r for v in roots.values() for r in references(v) if 'Expression=' in v]
    reached, missing, textures, functions = set(), set(), set(), set()
    if editor_path and editor_path not in objects:
        missing.add(editor_path)
    while pending:
        target = pending.pop()
        if target in reached:
            continue
        reached.add(target)
        node = objects.get(target)
        if not node:
            missing.add(target)
            continue
        for name, value in node['properties'].items():
            if name in ('Material', 'Function', 'SubgraphExpression', 'Desc', 'Outputs'):
                continue
            for ref in references(value):
                child = objects.get(ref)
                if child and child['class'].startswith('/Script/Engine.MaterialExpression'):
                    pending.append(ref)
                elif child and ('Texture' in child['class'] or 'CurveLinearColorAtlas' in child['class']):
                    textures.add(ref)
                elif child and child['class'].endswith('.MaterialFunction'):
                    functions.add(ref)
                elif name in ('Texture', 'MaterialFunction') and not child:
                    missing.add(ref)
    classes = Counter(objects[r]['class'] for r in reached if r in objects)
    return {'path': path, 'source_file': obj['file'], 'input_owner': editor_path or path,
            'flags': {k: p[k] for k in RENDER_FLAGS if k in p}, 'authored_output_inputs': roots,
            'connected_expression_classes': dict(sorted(classes.items())),
            'expression_objects': sorted(reached), 'texture_references': sorted(textures),
            'function_references': sorted(functions), 'missing_objects': sorted(missing),
            'status': 'AUTHORED_OUTPUT_REACHABILITY_NOT_COMPILED_SELECTION',
            'remaining': ['Material instance static overrides and runtime overrides must be applied',
                          'Material function input/output bindings and active outputs need independent closure',
                          'Per-expression shader semantics, sampler/mip and scene inputs are not inferred from names']}


def run(export_dir, cache, requirements):
    index = json.loads((export_dir / 'index.json').read_text())
    manifest = json.loads((cache / 'manifest.json').read_text())
    if manifest['source_sha256'] != requirements['authority']['editor_export_archive_sha256']:
        raise ValueError('RESOURCE_CACHE_SOURCE_MISMATCH')
    objects, owner_calls, components = {}, [], []
    for filename in sorted({v['file'] for v in index['packages'].values() if v.get('file')}):
        package = read_cached(cache / filename)
        for o in package.get('objects', []):
            cls = o['class']
            p = props(o)
            if any(s in cls for s in ('Material', 'Texture', 'NiagaraDataInterface', 'CurveLinearColor')):
                objects[o['path']] = {'class': cls, 'properties': p, 'file': filename}
            elif cls.endswith('.NiagaraComponent'):
                components.append({'path': o['path'], 'file': filename, 'properties': p,
                                   'status': 'AUTHORED_COMPONENT_NOT_RUNTIME_EVENT_TRACE'})
            elif cls.endswith('.K2Node_CallFunction'):
                member = re.search(r'MemberName="?([^,"\)]+)', p.get('FunctionReference', ''))
                if member and any(s in member[1] for s in ('Activate', 'Deactivate', 'SpawnSystem', 'SetNiagara', 'SetVariable', 'DestroyComponent')):
                    owner_calls.append({'path': o['path'], 'file': filename, 'function_reference': p['FunctionReference'],
                        'status': 'SERIALIZED_OWNER_CALL_NOT_PROVEN_EXECUTED',
                        'missing': 'Execution-pin/control-flow reachability and actual target binding'})
    used_materials = set()
    curve_classes = Counter()
    root_map = {r['asset_path']: r for r in index['roots']}
    for effect in requirements['effects']:
        paths = set()
        for renderer in effect.get('renderer_resource_requirements', []):
            renderer['status'] = 'AUTHORED_RENDERER_REFERENCES_NOT_FINAL_RUNTIME_BINDING'
            for chain in renderer['material_parent_chains']:
                for link in chain:
                    if link.get('class') == '/Script/Engine.Material':
                        paths.add(link['path'])
        used_materials.update(paths)
        prefix = effect['asset_path'].split('.', 1)[0] + '.'
        di = []
        for path, o in objects.items():
            if not path.startswith(prefix) or 'NiagaraDataInterface' not in o['class']:
                continue
            p = o['properties']
            row = {'path': path, 'class': o['class'], 'file': o['file'],
                   'status': 'SERIALIZED_DI_FINAL_SELECTED_BINDING_UNRESOLVED'}
            if o['class'].endswith(('Curve', 'VectorCurve', 'Vector2DCurve', 'ColorCurve')):
                curve_classes[o['class']] += 1
                row['curve_parameters'] = {k: v for k, v in p.items() if k in (
                    'Curve', 'XCurve', 'YCurve', 'ZCurve', 'WCurve', 'RedCurve', 'GreenCurve', 'BlueCurve',
                    'AlphaCurve', 'ShaderLUT', 'bUseLUT', 'LUTMinTime', 'LUTMaxTime', 'LUTInvTimeRange',
                    'LUTNumSamplesMinusOne')}
                row['source_formula'] = 'u=clamp((t-MinTime)*InvTimeRange,0,1)*N; a=floor(u); b=min(a+1,N); result=lerp(LUT[a*channels+c],LUT[b*channels+c],frac(u)); CPU bUseLUT=false uses RichCurve.Eval(t)'
                row['formula_source'] = 'NiagaraDataInterfaceCurve.cpp:175-195; NiagaraDataInterfaceCurveTemplate.ush:10-72'
            di.append(row)
        effect['independent_resource_requirements'] = {'material_bases': sorted(paths), 'data_interfaces': di,
            'component_instances': [c for c in components if effect['asset_path'] in c['properties'].get('Asset', '')],
            'external_inputs_required': ['activation/deactivation and reset history', 'owner transforms and parameters',
                                         'delta-time and seed history', 'scene depth/collision/camera/light where selected'],
            'status': 'PARTIAL_SOURCE_REQUIREMENTS_NOT_FULL_BEHAVIOR'}
        effect['event_source_requirements'] = event_requirements(read_cached(cache / root_map[effect['asset_path']]['file']))
    materials = {p: material_requirements(p, objects) for p in sorted(used_materials) if p in objects}
    requirements['stage2_independent_resources'] = {'source_commit': UE_COMMIT, 'materials': materials,
        'owner_calls': owner_calls, 'curve_class_counts_serialized_not_active': dict(curve_classes),
        'counts': {'material_bases': len(materials), 'component_instances': len(components),
                   'serialized_owner_calls': len(owner_calls),
                   'event_handlers': sum(len(e['event_source_requirements']) for e in requirements['effects']),
                   'unresolved_event_handles': sum(r['source'] is None for e in requirements['effects'] for r in e['event_source_requirements']),
                   'material_missing_objects': sum(len(m['missing_objects']) for m in materials.values())},
        'meaning': 'DI formulas and stored resources retained independently of unresolved spawn; not all serialized DIs are active'}
    requirements['stage2_independent_resources']['source_rules'] = [
        {'owner': 'Niagara CPU event consumption', 'status': 'SOURCE_SEMANTICS_PROVEN_SCOPED',
         'source': 'NiagaraEmitterInstance.cpp:482-483,1338-1358,1926-1957,2149-2177; NiagaraEmitter.h:160-211',
         'facts': ['SourceEmitterID selects another handle; zero GUID selects self',
                   'Handlers consume the producing emitter current-tick event dataset',
                   'SpawnedParticles handlers bind each event row separately after spawn; a handler may kill spawned particles',
                   'Random event spawn count uses FMath::RandRange, so system seed alone is insufficient for exact replay'],
         'limit': 'Producer selected code and exact event payload history not yet closed for Portal/Heal'},
        {'owner': 'Niagara component lifetime', 'status': 'SOURCE_SEMANTICS_PROVEN_SCOPED',
         'source': 'NiagaraComponent.cpp:1234-1323; NiagaraSystemInstance.cpp:640-661',
         'facts': ['Normal Deactivate requests Inactive and may remain active until Complete',
                   'DeactivateImmediate waits for concurrent tick/finalize and completes immediately',
                   'No fixed preview duration is implied by the system having a loop'],
         'limit': 'Actual caller/trigger timing is an external input; reflected Blueprint calls do not establish executed control flow'},
        {'owner': 'Sprite alignment renderer', 'status': 'SOURCE_SEMANTICS_PROVEN_SCOPED',
         'source': 'NiagaraRendererSprites.cpp:445-472',
         'facts': ['Custom facing falls back to camera facing if neither dataset attribute nor host binding is available',
                   'Custom alignment similarly falls back to unaligned; authored enum alone is not actual renderer behavior'],
         'limit': 'Need compiled attributes and bound runtime parameters for per-emitter final selection'},
        {'owner': 'Mesh pivot/space renderer', 'status': 'SOURCE_SEMANTICS_PROVEN_SCOPED',
         'source': 'NiagaraRendererMeshes.cpp:585-610; NiagaraTypes.h:532-541',
         'facts': ['Simulation coordinate space follows emitter local/world setting; not automatically world or local',
                   'Mesh pivot and Local/Simulation pivot offsets use different transform rules'],
         'limit': 'Complete vertex factory/ribbon/material current-state contract is still not closed'}]
    requirements['stage2_completion_gate'] = {
        'status': 'NOT_CLOSED',
        'fully_explained_effects': sum(e.get('behavior_status') == 'SOURCE_SEMANTICS_PROVEN'
                                     for e in requirements['effects']),
        'scope': len(requirements['effects']), 'runtime_parity': 'NOT_TESTED_NOT_STAGE2_CREDIT',
        'selection_counts': requirements.get('stage2_selection_batch', {}).get('counts'),
        'remaining_local_work': ['Complete material-function/static-instance bindings from already saved EditorOnlyData',
            'Native DI, RNG, renderer/ribbon/vertex-factory rules for the finally selected calls',
            'Per-effect birth/update/death explanation tied to selected compiled code and external inputs'],
        'editor_supplement_request': {
            'permission': 'SEPARATE_USER_APPROVAL_REQUIRED_NOT_SUBMITTED',
            'owner': 'UE_EDITOR_SOURCE_SELECTION_EVIDENCE',
            'reason_code': 'FINAL_SELECTED_PROGRAM_AND_PIN_IDENTITY_NOT_CLOSED',
            'input_state': '50 saved graphs; Warrior compiled cache present but live sync not recorded; Portal/Heal cache empty; PersistentGuid omitted',
            'expected': 'Exact selected behavior without recreating Niagara compiler or guessing branches',
            'actual': 'Graph reachability, partial static choices, typed stored inputs, cached Warrior code, independent resource requirements',
            'action_taken': 'Preserve all local evidence; request ONE targeted native Editor supplemental batch',
            'acquire': [
                'Fresh ComputeVMCompilationId/AreScriptAndSourceSynchronized receipts and compiler options per selected script; allow compilation for this check',
                'Missing/current CachedScriptVM HLSL CPU/GPU, compile status/error, attributes, DI binding table, external functions, typed constants; compile only when missing or unsynchronized',
                'PinId AND PersistentGuid/default-pin association for the selected dependency graphs, explicit enum name/index/value tables',
                'Exact owner Blueprint execution/data pin links where external activation/parameter control cannot be resolved from saved reflected nodes'],
            'reuse': ['Same50 source hashes and existing exports', 'Same UE5.1.1 identity', 'Existing Editor distribution/plugin cache where identities match'],
            'do_not_repeat': ['ALL50 raw property export', 'Typed RI stores already available', 'Existing curves/material EditorOnlyData', 'No package resave'],
            'out_of_scope': ['No SOLUM runtime or translator fixes', 'No APK/Filament/GPU/video', 'No new effect tuning'],
            'limits': ['Supplement acquisition is not automatically Stage2 PASS', 'Original UE5.0 runtime parity still distinct from loaded5.1.1 semantics']}}
    return requirements


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument('--export-dir', type=Path, required=True)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--requirements', type=Path, required=True)
    args = p.parse_args()
    result = run(args.export_dir, args.cache, json.loads(args.requirements.read_text()))
    temporary = args.requirements.with_suffix('.json.pending')
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(args.requirements)
    print(json.dumps(result['stage2_independent_resources']['counts']))


if __name__ == '__main__':
    main()
