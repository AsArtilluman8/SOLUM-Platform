#!/usr/bin/env python3
"""Inventory independent UE5.1.1 compiled DI/event requirements for all 50 VFX.

This records source requirements, not SOLUM support or Niagara runtime parity.
The saved Editor supplement is streamed once; no Editor/cloud work is launched.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_source_behavior_selection import selected_renderer_pairs


DI_BINDING = re.compile(r'Name="([^"]+)",Type=\(ClassStructOrEnum=/Script/CoreUObject.Class.'
                        r'"(/Script/Niagara.NiagaraDataInterface[^"]+)"')
EXTERNAL_CALL = re.compile(r'Name="([^"]+)",OwnerName="([^"]+)"')
EVENT_READ = re.compile(r'Name="([^"]+)"')
EVENT_WRITE = re.compile(r'ID=\(Name="([^"]+)"')
EXTERNAL_SOURCE_RULES = {
    'SampleCurve': ('NiagaraDataInterfaceCurve.cpp:175-195; NiagaraDataInterfaceCurveTemplate.ush:10-72',
                    'CPU RichCurve or LUT; GPU LUT sampling requires bound curve and time'),
    'SampleVectorCurve': ('NiagaraDataInterfaceVectorCurve.cpp; NiagaraDataInterfaceCurveTemplate.ush',
                          'Component-wise vector curve sampling with curve/LUT input'),
    'SampleColorCurve': ('NiagaraDataInterfaceColorCurve.cpp; NiagaraDataInterfaceCurveTemplate.ush',
                         'RGBA curve/LUT sampling with curve and time'),
    'SampleField': ('NiagaraDataInterfaceVectorField.cpp:384-394,554-662',
                    'GPU bounds-normalized Texture3D sample; CPU normalized half-cell FilteredSample if accessible, else zero'),
    'GetCameraPropertiesCPU/GPU': ('NiagaraDataInterfaceCamera.cpp:224-239,421-469',
                                   'Current world camera position and forward/up/right from camera rotation'),
    'PlayAudioAtLocation': ('NiagaraDataInterfaceAudioPlayer.cpp:192-220,458-502,802-850',
                            'Audio request is queued and processed post-simulation; gameplay and per-tick limits apply'),
    'FastMatrixToQuaternion': ('NiagaraFunctionLibrary.cpp:937-1000,1801-1803',
                               'FastPathLibrary matrix-to-quaternion function, not a DataInterface table owner'),
}


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def inventory(archive, requirements):
    expected = requirements['stage2_editor_supplement']['archive_sha256']
    if digest(archive) != expected:
        raise ValueError('STAGE2_COMPILED_DOMAIN_ARCHIVE_HASH_MISMATCH')
    stages = {}
    for effect in requirements['effects']:
        for stage in effect['stages']:
            key = (effect['asset_path'], stage['script_key'], stage['usage'])
            if key in stages:
                raise ValueError('STAGE2_COMPILED_DOMAIN_STAGE_DUPLICATE')
            stages[key] = stage
    found = set()
    rows = defaultdict(lambda: {'compiled_programs': 0, 'di_bindings': Counter(),
                                'external_functions': Counter(), 'event_reads': Counter(),
                                'event_writes': Counter(), 'programs_with_di': 0,
                                'programs_with_external': 0, 'program_bindings': [],
                                'unmatched_external_owners': Counter()})
    stats = Counter()
    with tarfile.open(archive, 'r|gz') as source:
        for member in source:
            if '/systems/' not in member.name or not member.isfile():
                continue
            system = json.load(source.extractfile(member))
            root = system['system_path']
            for program in system['after']:
                key = (root, program['path'] + '@' + program['version'], program['usage'])
                if key not in stages or key in found:
                    raise ValueError('STAGE2_COMPILED_DOMAIN_PROGRAM_IDENTITY_MISMATCH')
                found.add(key)
                if not program['compilable']:
                    stats['inlined_noncompilable_programs'] += 1
                    continue
                if not program['source_synchronized'] or program['compile_status'] != 'NCS_UpToDate':
                    raise ValueError('STAGE2_COMPILED_DOMAIN_PROGRAM_NOT_FRESH')
                code = stages[key]['current_compiled_source']['code']
                for name, meta in code.items():
                    raw = program['vm_fields'].get(name, '')
                    if (len(raw.encode()) != meta['bytes'] or
                            hashlib.sha256(raw.encode()).hexdigest() != meta['sha256']):
                        raise ValueError('STAGE2_COMPILED_DOMAIN_HLSL_HASH_MISMATCH')
                stats['fresh_compiled_programs'] += 1
                row = rows[root]
                row['compiled_programs'] += 1
                vm = program['vm_fields']
                di = DI_BINDING.findall(vm.get('DataInterfaceInfo', ''))
                calls = EXTERNAL_CALL.findall(vm.get('CalledVMExternalFunctions', ''))
                reads = EVENT_READ.findall(vm.get('ReadDataSets', ''))
                writes = EVENT_WRITE.findall(vm.get('WriteDataSets', ''))
                row['programs_with_di'] += bool(vm.get('DataInterfaceInfo'))
                row['programs_with_external'] += bool(vm.get('CalledVMExternalFunctions'))
                row['di_bindings'].update(cls for _, cls in di)
                row['external_functions'].update(name for name, _ in calls)
                row['event_reads'].update(reads)
                row['event_writes'].update(writes)
                known_di_owners = {owner for owner, _ in di}
                unmatched = [(name, owner) for name, owner in calls if owner not in known_di_owners]
                row['unmatched_external_owners'].update(name for name, _ in unmatched)
                if di or calls or reads or writes:
                    row['program_bindings'].append({
                        'script': key[1], 'usage': key[2],
                        'compiled_code_sha256': {name: meta['sha256'] for name, meta in code.items()},
                        'di_owners': sorted({(owner, cls) for owner, cls in di}),
                        'external_calls': sorted(set(calls)),
                        'event_reads': sorted(set(reads)), 'event_writes': sorted(set(writes)),
                        'external_owners_not_in_compiled_di_table': sorted(set(unmatched))})
                stats['compiled_di_bindings'] += len(di)
                stats['compiled_external_calls'] += len(calls)
                stats['compiled_event_reads'] += len(reads)
                stats['compiled_event_writes'] += len(writes)
                stats['external_owners_not_in_compiled_di_table'] += len(unmatched)
    if found != set(stages) or len(found) != 1679 or stats['fresh_compiled_programs'] != 937:
        raise ValueError('STAGE2_COMPILED_DOMAIN_ALL50_COVERAGE_MISMATCH')
    per_effect = {}
    all_external = Counter()
    for effect in requirements['effects']:
        root = effect['asset_path']
        row = rows[root]
        all_external.update(row['external_functions'])
        materials = {item for contract in effect.get('renderer_resource_requirements', [])
                     for chain in contract['material_parent_chains'] for item in
                     [node['path'] for node in chain]}
        renderer_classes = Counter(renderer['class'] for _, renderer in selected_renderer_pairs(effect))
        renderers = [renderer for emitter in effect['emitters'] if emitter['enabled']
                     for renderer in emitter['renderers']]
        disabled_renderer_classes = Counter(renderer['class'] for renderer in renderers
                                            if renderer['source_properties']['bIsEnabled'] == 'False')
        per_effect[root] = {
            'pack': effect['pack'], 'fresh_compiled_programs': row['compiled_programs'],
            'programs_with_di': row['programs_with_di'],
            'programs_with_external': row['programs_with_external'],
            'compiled_di_classes': dict(sorted(row['di_bindings'].items())),
            'compiled_external_functions': dict(sorted(row['external_functions'].items())),
            'compiled_event_reads': dict(sorted(row['event_reads'].items())),
            'compiled_event_writes': dict(sorted(row['event_writes'].items())),
            'external_owners_not_in_compiled_di_table': dict(sorted(row['unmatched_external_owners'].items())),
            'program_bindings': row['program_bindings'],
            'enabled_renderer_classes': dict(sorted(renderer_classes.items())),
            'disabled_renderer_classes_in_enabled_emitters': dict(sorted(disabled_renderer_classes.items())),
            'referenced_material_chain_objects': len(materials),
            'source_behavior_status': 'PARTIAL_REQUIREMENTS_NOT_FULL_UE_RUNTIME_TRACE'}
    if set(all_external) != set(EXTERNAL_SOURCE_RULES):
        raise ValueError('STAGE2_COMPILED_EXTERNAL_FUNCTION_SOURCE_REGISTRY_INCOMPLETE')
    return {'status': 'ALL50_FRESH_COMPILED_REQUIREMENT_INVENTORY_NOT_SOURCE_BEHAVIOR_PARITY',
            'archive_sha256': expected, 'ue_engine': requirements['stage2_editor_supplement']['engine_version'],
            'ue_source_commit': requirements['stage2_independent_resources']['source_commit'],
            'counts': {**dict(sorted(stats.items())),
                       'enabled_renderer_layers': sum(sum(e['enabled_renderer_classes'].values()) for e in per_effect.values()),
                       'disabled_renderer_layers_in_enabled_emitters': sum(sum(e['disabled_renderer_classes_in_enabled_emitters'].values()) for e in per_effect.values()),
                       'effects_with_compiled_external_calls': sum(bool(r['external_functions']) for r in rows.values()),
                       'effects_with_compiled_event_reads': sum(bool(r['event_reads']) for r in rows.values()),
                       'effects_with_compiled_event_writes': sum(bool(r['event_writes']) for r in rows.values()),
                       'effects_with_enabled_renderers': sum(bool(e['enabled_renderer_classes']) for e in per_effect.values())},
            'per_effect': per_effect,
            'external_function_source_rules': {
                name: {'compiled_calls': all_external[name], 'ue_source': source,
                       'source_behavior': behavior, 'status': 'SOURCE_IMPLEMENTATION_LOCATED_INPUT_BINDING_NOT_FULLY_PROVEN'}
                for name, (source, behavior) in EXTERNAL_SOURCE_RULES.items()},
            'limits': ['Compiled DI call tables identify required consumers, not runtime call order or values',
                       'Material instances/renderer references are not selected compiled shader variants',
                       'GPU shader and vertex factory behavior, RNG/seed order, owner activation and UE5.0 equivalence unproven']}


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--requirements', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_text())
    result = inventory(args.archive, data)
    data['stage2_compiled_domain_inventory'] = result
    data['stage2_completion_gate']['selection_counts'] = data['stage2_selection_batch']['counts']
    data['stage2_completion_gate']['status'] = 'NOT_CLOSED'
    data['stage2_completion_gate']['independent_domain_counts'].update(result['counts'])
    data['stage2_completion_gate'].setdefault('next_source_acquisition', {
        'permission': 'NOT_REQUESTED_OR_GRANTED_FOR_NEW_JOB',
        'owner': 'UE_EDITOR_MATERIAL_VARIANT_AND_VECTOR_FIELD_SOURCE',
        'reason_code': 'ACTIVE_RENDERER_MATERIAL_AND_FIELD_PAYLOAD_NOT_IN_SAVED_COMPILED_SUPPLEMENT',
        'input_state': '50 effects/385 enabled renderer references; 51 authored material bases, '
                       '119 instance override sets; fresh Niagara program HLSL exists but material shader '
                       'variants do not; SampleField occurs in 10 effects and exported field objects lack voxel payload',
        'expected': 'Effective selected material variant/shader inputs and exact referenced vector-field samples '
                    'for source behavior and later SOLUM resource translation',
        'actual': 'EditorOnlyData graphs/overrides and vector-field metadata only; no selected material shader '
                  'or 3D field sample bytes in the saved supplement',
        'action_taken': 'Preserved UNKNOWN, did not launch a second cloud/Editor job or substitute a guessed shader/field',
        'acquire_if_approved': ['Compile/export only the referenced effective material instances and source-derived '
                                'static variants, with exact renderer bindings, shader platform, code/hash, uniform/texture map',
                                'Export exact referenced VectorFieldStatic payload, bounds/tiling/CPU-access identity and hash'],
        'not_requested': ['No full 50 Niagara re-export', 'No package resave', 'No APK, GPU capture, or VFX cosmetic pass']})
    acquisition = data['stage2_completion_gate']['next_source_acquisition']
    acquisition['active_renderer_selection_correction'] = {
        'ue_source': 'NiagaraRendererProperties.h:337-338,379; GetIsEnabled returns bIsEnabled',
        'enabled_layers': result['counts']['enabled_renderer_layers'],
        'disabled_layers_in_enabled_emitters': result['counts']['disabled_renderer_layers_in_enabled_emitters'],
        'active_material_leaf_count': len({chain[0]['path'] for effect in data['effects']
                                           for contract in effect['renderer_resource_requirements']
                                           for chain in contract['material_parent_chains'] if chain}),
        'v1_observed_material_rows': 129,
        'meaning': 'V1 material supplement includes three inactive-only leaf materials; saved rows remain evidence, not selected execution'}
    temporary = args.requirements.with_suffix(args.requirements.suffix + '.pending')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(args.requirements)
    print(json.dumps(result['counts'], sort_keys=True))


if __name__ == '__main__':
    main()
