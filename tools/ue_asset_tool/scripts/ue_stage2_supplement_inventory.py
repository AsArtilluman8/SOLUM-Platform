#!/usr/bin/env python3
"""Verify the ONE native UE Editor supplement against the prior selected graphs.

Streaming verification keeps full pin/HLSL receipts in the original archive and
writes only bounded counters/causal mismatches into the existing Stage2 ledger.
"""
from __future__ import annotations

from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

from ue_source_behavior_cache import props, read_cached

GUID = re.compile(r'[0-9A-F]{32}')
ZERO_GUID = '0' * 32
SOLVER_SCRIPT = '/Niagara/Modules/Solvers/SolveForcesAndVelocity.SolveForcesAndVelocity'
SOLVER_OR_MARKER = '/Solve Forces and Velocity/Logic OR (Static)->Result Value: '
SOLVER_DRAG_MARKER = '/Solve Forces and Velocity/Map Get->Particles.DragLocalOffsetEnabled Value: '
SOLVER_OR_STATIC = '/Solve Forces and Velocity/Logic OR (Static)->Result'
SOLVER_DRAG_STATIC = '/Solve Forces and Velocity/Map Get->Particles.DragLocalOffsetEnabled'


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            digest.update(part)
    return digest.hexdigest()


def verify_receipt(out: Path) -> tuple[dict, dict]:
    receipt = json.loads((out / 'stage2_execution_receipt.json').read_text())
    index = json.loads((out / 'stage2_index.json').read_text())
    if receipt['editor_exit'] != 0 or not receipt['input_files_unchanged'] or receipt['original_assets_resaved']:
        raise ValueError('STAGE2_EDITOR_EXECUTION_OR_INPUT_INTEGRITY_FAILED')
    if receipt['editor_version'] != index['engine_version'] or receipt['input_archive_sha256'] != index['input_archive_sha256']:
        raise ValueError('STAGE2_EDITOR_IDENTITY_MISMATCH')
    for name, row in receipt['output_files'].items():
        if Path(name).name != name or not (out / name).is_file() or sha(out / name) != row['sha256']:
            raise ValueError('STAGE2_OUTPUT_HASH_MISMATCH:' + name)
    if index['counts']['roots'] != 50 or index['counts']['graphs'] != 4858 or index['errors']:
        raise ValueError('STAGE2_ROOT_GRAPH_OR_EXPORT_ERRORS')
    return receipt, index


def pack(path: str) -> str:
    if '/Barbar/' in path:
        return 'Warrior'
    if '/PortalVFX/' in path:
        return 'Portal'
    if '/HealPositive/' in path:
        return 'Heal'
    return 'UNKNOWN'


def inspect_system(row: dict, counters: Counter, programs: list | None = None) -> None:
    source_pack = pack(row['system_path'])
    if source_pack == 'UNKNOWN' or row['status'] != 'OBSERVED' or len(row['before']) != len(row['after']):
        raise ValueError('STAGE2_SYSTEM_OWNER_OR_STAGE_MISMATCH')
    counters[(source_pack, 'roots')] += 1
    for before, after in zip(row['before'], row['after']):
        if before['path'] != after['path'] or before['version'] != after['version'] or before['usage'] != after['usage']:
            raise ValueError('STAGE2_SCRIPT_BEFORE_AFTER_IDENTITY_MISMATCH')
        counters[(source_pack, 'selected_script_rows')] += 1
        if programs is not None:
            code = {suffix: {'bytes': len(value.encode()), 'sha256': hashlib.sha256(value.encode()).hexdigest()}
                    for suffix in ('LastHlslTranslation', 'LastHlslTranslationGPU')
                    if (value := after['vm_fields'].get(suffix))}
            programs.append({'system_path': row['system_path'], 'pack': source_pack,
                             'path': after['path'], 'version': after['version'], 'usage': after['usage'],
                             'compilable': after['compilable'],
                             'source_synchronized': after['source_synchronized'],
                             'compile_status': after['compile_status'], 'code': code,
                             'nonempty_vm_fields': sorted(k for k, v in after['vm_fields'].items() if v)})
        if after['compilable']:
            counters[(source_pack, 'compilable')] += 1
            counters[(source_pack, 'before_sync')] += bool(before['source_synchronized'])
            counters[(source_pack, 'after_sync')] += bool(after['source_synchronized'])
            counters[(source_pack, 'up_to_date')] += after['compile_status'] == 'NCS_UpToDate'
            for suffix in ('LastHlslTranslation', 'LastHlslTranslationGPU'):
                counters[(source_pack, suffix + '_before')] += bool(before['vm_fields'].get(suffix))
                counters[(source_pack, suffix + '_after')] += bool(after['vm_fields'].get(suffix))
                if before['vm_fields'].get(suffix) and after['vm_fields'].get(suffix):
                    counters[(source_pack, suffix + '_text_identical')] += before['vm_fields'][suffix] == after['vm_fields'][suffix]
        else:
            if after['usage'] not in ('EmitterSpawnScript', 'EmitterUpdateScript'):
                raise ValueError('STAGE2_UNEXPECTED_NONCOMPILABLE_USAGE:' + after['usage'])
            counters[(source_pack, 'inlined_emitter_stages')] += 1


def inspect_graph(row: dict, prior: dict, cache: Path, counters: Counter,
                  enums: dict, samples: list, mismatches: list) -> None:
    key = row['graph_key']
    entry = prior['graphs'].get(key)
    if not entry or entry['status'] != 'EXPORTED':
        raise ValueError('STAGE2_GRAPH_NOT_IN_PRIOR_SELECTED_SET:' + key)
    old = read_cached(cache / entry['file'])
    counters[('graphs', 'seen')] += 1
    if row.get('graph_change_id') != old.get('graph_change_id'):
        counters[('graphs', 'change_id_mismatch')] += 1
        if len(samples) < 12:
            samples.append({'graph': key, 'reason': 'GRAPH_CHANGE_ID_MISMATCH'})
    else:
        counters[('graphs', 'change_id_match')] += 1
    old_nodes = {n['index']: n for n in old['nodes']}
    for node in row['nodes']:
        if node['class_name'] != 'NiagaraNodeParameterMapGet':
            continue
        old_node = old_nodes.get(node['index'])
        current_mapping = props(node.get('selected_native_properties') or {}).get(
            'PinOutputToPinDefaultPersistentId', '')
        old_mapping = old_node['properties'].get('PinOutputToPinDefaultPersistentId', '') if old_node else None
        counters[('map_get', 'mapping_text_match' if current_mapping == old_mapping else
                  'mapping_text_mismatch')] += 1
        if current_mapping != old_mapping and len(samples) < 12:
            samples.append({'graph': key, 'node_index': node['index'],
                            'reason': 'MAP_GET_MAPPING_TEXT_CHANGED'})
    def shape(node: dict) -> tuple:
        return (node.get('class', node.get('class_name')),
                tuple((p['key'], p.get('name'), p.get('direction'), p.get('default_value'),
                       tuple(p.get('linked_pin_keys') or ())) for p in node['pins']))
    old_shape = {n['index']: shape(n) for n in old['nodes']}
    current_shape = {n['index']: shape(n) for n in row['nodes']}
    shape_equal = old_shape == current_shape
    counters[('graphs', 'guid_agnostic_shape_match' if shape_equal else 'guid_agnostic_shape_mismatch')] += 1
    if len(old_nodes) != len(row['nodes']):
        counters[('graphs', 'node_count_mismatch')] += 1
        mismatches.append({'graph': key, 'pack': pack(key), 'reason': 'NODE_COUNT',
                           'prior': len(old_nodes), 'current': len(row['nodes'])})
        return
    changed_pins = []
    for node in row['nodes']:
        previous = old_nodes.get(node['index'])
        if not previous or previous['guid'] != node['guid'] or len(previous['pins']) != len(node['pins']):
            counters[('graphs', 'node_or_pin_set_mismatch')] += 1
            mismatches.append({'graph': key, 'pack': pack(key), 'reason': 'NODE_OR_PIN_SET',
                               'guid_agnostic_shape_match': shape_equal,
                               'node_index': node['index'], 'node_class': node['class_name'],
                               'old_node_guid': previous['guid'] if previous else None,
                               'current_node_guid': node['guid'],
                               'old_pin_count': len(previous['pins']) if previous else None,
                               'current_pin_count': len(node['pins'])})
            return
        old_pins = {p['key']: p for p in previous['pins']}
        for pin in node['pins']:
            original = old_pins.get(pin['key'])
            different = [field for field in ('guid', 'name', 'direction', 'default_value', 'linked_pin_keys')
                         if original is None or pin.get(field) != original.get(field)]
            if different:
                changed_pins.append({'node_index': node['index'], 'node_class': node['class_name'],
                                     'pin_key': pin['key'], 'changed_fields': different})
    if changed_pins:
        counters[('graphs', 'pin_identity_mismatch')] += 1
        mismatches.append({'graph': key, 'pack': pack(key), 'reason': 'PIN_IDENTITY',
                           'guid_agnostic_shape_match': shape_equal,
                           'changed_pin_count': len(changed_pins),
                           'changed_field_counts': dict(Counter(field for pin in changed_pins
                                                                for field in pin['changed_fields'])),
                           'examples': changed_pins[:3]})
        return
    counters[('graphs', 'pin_identity_match')] += 1
    for node in row['nodes']:
        persistent = set()
        persistent_to_pin = {}
        for pin in node['pins']:
            counters[('pins', 'joined')] += 1
            guid = pin.get('persistent_guid', '')
            if GUID.fullmatch(guid) and guid != ZERO_GUID:
                persistent.add(guid)
                persistent_to_pin[guid] = pin
                counters[('pins', 'persistent_nonzero')] += 1
            elif guid != ZERO_GUID:
                counters[('pins', 'persistent_invalid')] += 1
            if pin.get('enum_path'):
                signature = tuple((r.get('index'), r.get('name'), r.get('value')) for r in pin.get('enum_entries', ()))
                previous_enum = enums.setdefault(pin['enum_path'], signature)
                if previous_enum != signature:
                    counters[('enums', 'table_conflict')] += 1
                counters[('enums', 'pin_references')] += 1
        if node['class_name'] == 'NiagaraNodeParameterMapGet':
            mapping = props(node.get('selected_native_properties') or {}).get('PinOutputToPinDefaultPersistentId', '')
            ids = GUID.findall(mapping)
            if len(ids) % 2:
                counters[('map_get', 'malformed_mapping')] += 1
            for i in range(0, len(ids) - 1, 2):
                counters[('map_get', 'associations')] += 1
                if ids[i] not in persistent:
                    counters[('map_get', 'stale_output_association')] += 1
                elif ids[i + 1] not in persistent:
                    counters[('map_get', 'current_output_missing_default_pin')] += 1
                    if persistent_to_pin[ids[i]].get('linked_pin_keys'):
                        counters[('map_get', 'linked_output_missing_default_pin')] += 1
                    if len(samples) < 12:
                        samples.append({'graph': key, 'node_guid': node['guid'],
                                        'reason': 'CURRENT_OUTPUT_DEFAULT_PIN_ABSENT'})
                else:
                    counters[('map_get', 'current_association_pin_pair_present')] += 1


def inspect_archive(archive: Path, prior: dict, cache: Path) -> dict:
    counters = Counter()
    enums = {}
    samples = []
    mismatches = []
    programs = []
    seen_graphs = set()
    member_count = 0
    with tarfile.open(archive, 'r|gz') as source:
        for member in source:
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts or path.parts[0] != 'stage2':
                raise ValueError('STAGE2_UNSAFE_ARCHIVE_PATH')
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError('STAGE2_NONREGULAR_ARCHIVE_MEMBER')
            member_count += 1
            if path.parts[1] == 'systems':
                inspect_system(json.load(source.extractfile(member)), counters, programs)
            elif path.name == 'selected_graph_pins.jsonl.gz':
                with gzip.GzipFile(fileobj=source.extractfile(member)) as inner:
                    for line in inner:
                        row = json.loads(line)
                        if row['graph_key'] in seen_graphs:
                            raise ValueError('STAGE2_DUPLICATE_GRAPH_KEY')
                        seen_graphs.add(row['graph_key'])
                        inspect_graph(row, prior, cache, counters, enums, samples, mismatches)
            elif path.parts[1] == 'blueprint_pins':
                data = json.load(source.extractfile(member))
                counters[('blueprint', 'packages')] += 1
                counters[('blueprint', 'nodes')] += len(data['nodes'])
                counters[('blueprint', 'pins')] += sum(len(n['pins']) for n in data['nodes'])
                counters[('blueprint', 'linked_pins')] += sum(bool(p.get('linked_owner_pin_guids'))
                                                          for n in data['nodes'] for p in n['pins'])
    expected = {k for k, v in prior['graphs'].items() if v['status'] == 'EXPORTED'}
    if seen_graphs != expected:
        raise ValueError('STAGE2_SELECTED_GRAPH_KEY_SET_MISMATCH')
    return {'members': member_count, 'counters': {f'{a}.{b}': v for (a, b), v in sorted(counters.items())},
            'unique_enum_tables': len(enums),
            'enum_tables': {path: [{'index': index, 'name': name, 'value': value}
                                   for index, name, value in entries]
                            for path, entries in sorted(enums.items())},
            'current_compiled_programs': programs,
            'samples': samples,
            'pin_join_mismatches': mismatches,
            'source_behavior_parity': 'NOT_TESTED_EDITOR_EVIDENCE_ONLY'}


def mapget_association_truth(node: dict, text: str) -> dict:
    """Resolve only live output/default pairs, following UE5.1 GetDefaultPin.

    NiagaraNodeParameterMapGet.cpp looks up OutputPin->PersistentGuid and then
    searches existing input pins for the mapped GUID. Serialized entries whose
    output pin is gone do not participate in this lookup. Pin *keys* are used
    only to compare the same structurally matched graph across Editor exports.
    """
    if not isinstance(text, str):
        raise ValueError('MAPGET_ASSOCIATION_TEXT_MISSING')
    ids = GUID.findall(text.upper())
    if len(ids) % 2:
        raise ValueError('MAPGET_ASSOCIATION_ODD_GUID_COUNT')
    pins = {pin.get('persistent_guid', '').upper(): pin for pin in node['pins']
            if GUID.fullmatch(pin.get('persistent_guid', '').upper())
            and pin.get('persistent_guid', '').upper() != ZERO_GUID}
    if len(pins) != sum(GUID.fullmatch(pin.get('persistent_guid', '').upper()) is not None
                        and pin.get('persistent_guid', '').upper() != ZERO_GUID
                        for pin in node['pins']):
        raise ValueError('MAPGET_PERSISTENT_GUID_DUPLICATE')
    raw = list(zip(ids[::2], ids[1::2]))
    active = {}
    stale = 0
    for output_id, default_id in raw:
        output = pins.get(output_id)
        if output is None:
            stale += 1
            continue
        default = pins.get(default_id)
        if output.get('direction', '').upper() != 'OUTPUT' or default is None \
                or default.get('direction', '').upper() != 'INPUT':
            raise ValueError('MAPGET_LIVE_OUTPUT_DEFAULT_PIN_INVALID')
        key = output['key']
        if key in active:
            raise ValueError('MAPGET_LIVE_OUTPUT_DUPLICATE_ASSOCIATION')
        active[key] = default['key']
    return {'raw': raw, 'active': active, 'stale': stale}


def classify_mapget_change(old_node: dict, current_node: dict) -> dict:
    old_text = old_node.get('properties', {}).get('PinOutputToPinDefaultPersistentId', '')
    current_text = props(current_node.get('selected_native_properties') or {}).get(
        'PinOutputToPinDefaultPersistentId', '')
    # The prior exporter did not retain PersistentGuid on individual pins.
    # Compare raw pairs exactly first; for changed pairs, only the CURRENT
    # synchronized graph has an authoritative pin lookup. Project the prior
    # text onto current pins for diagnosis, never call that prior UE behavior.
    prior_pin_history_available = all('persistent_guid' in pin for pin in old_node['pins'])
    old_pins = {pin['key']: pin for pin in old_node['pins']}
    current_pins = {pin['key']: pin for pin in current_node['pins']}
    if old_pins.keys() != current_pins.keys() or any(
            (old_pins[key].get('name'), old_pins[key].get('direction'),
             old_pins[key].get('default_value'), old_pins[key].get('linked_pin_keys')) !=
            (pin.get('name'), pin.get('direction'), pin.get('default_value'),
             pin.get('linked_pin_keys')) for key, pin in current_pins.items()):
        raise ValueError('MAPGET_CHANGED_NODE_SHAPE_REQUIRES_SEPARATE_CLASSIFICATION')
    regenerated_pin_ids = sum(old_pins[key].get('guid') != pin.get('guid')
                              for key, pin in current_pins.items())
    regenerated_node_id = old_node.get('guid') != current_node.get('guid')
    old = mapget_association_truth(old_node if prior_pin_history_available else current_node,
                                   old_text)
    current = mapget_association_truth(current_node, current_text)
    if old_text == current_text:
        return {'class': 'TEXT_IDENTICAL', 'active_changed': False}
    if old['raw'] == current['raw']:
        cause = 'TEXT_ENCODING_ONLY'
    elif Counter(old['raw']) == Counter(current['raw']):
        cause = 'PAIR_ORDER_ONLY'
    elif old['active'] == current['active']:
        cause = ('LIVE_ASSOCIATIONS_SAME' if prior_pin_history_available else
                 'CURRENT_PIN_LOOKUP_SAME_PRIOR_PIN_HISTORY_UNAVAILABLE')
    else:
        cause = ('LIVE_ASSOCIATION_CHANGED' if prior_pin_history_available else
                 'CURRENT_PIN_LOOKUP_DIFFERENT_PRIOR_PIN_HISTORY_UNAVAILABLE')
    return {'class': cause, 'active_changed': old['active'] != current['active'],
            'prior_pin_history_available': prior_pin_history_available,
            'node_guid_regenerated': regenerated_node_id,
            'pin_id_regenerated_count': regenerated_pin_ids,
            'node_pin_shape_verified_same': True,
            'old_pairs': len(old['raw']), 'current_pairs': len(current['raw']),
            'old_stale': old['stale'], 'current_stale': current['stale'],
            'old_live': len(old['active']), 'current_live': len(current['active']),
            'old_text_sha256': hashlib.sha256(old_text.encode()).hexdigest(),
            'current_text_sha256': hashlib.sha256(current_text.encode()).hexdigest(),
            'changed_live_keys': sorted(k for k in old['active'].keys() | current['active'].keys()
                                        if old['active'].get(k) != current['active'].get(k))}


def classify_mapget_archive(archive: Path, prior: dict, cache: Path) -> dict:
    """One bounded saved-data pass; no UE Editor, material import, or runtime work."""
    counts = Counter()
    changes = []
    seen = set()
    with tarfile.open(archive, 'r|gz') as source:
        for member in source:
            if member.name != 'stage2/selected_graph_pins.jsonl.gz':
                continue
            with gzip.GzipFile(fileobj=source.extractfile(member)) as inner:
                for line in inner:
                    row = json.loads(line)
                    key = row['graph_key']
                    if key in seen or key not in prior['graphs']:
                        raise ValueError('MAPGET_GRAPH_KEY_DUPLICATE_OR_UNEXPECTED')
                    seen.add(key)
                    old = read_cached(cache / prior['graphs'][key]['file'])
                    old_nodes = {n['index']: n for n in old['nodes']}
                    for node in row['nodes']:
                        if node['class_name'] != 'NiagaraNodeParameterMapGet':
                            continue
                        previous = old_nodes.get(node['index'])
                        if previous is None or previous.get('class') != 'NiagaraNodeParameterMapGet':
                            raise ValueError('MAPGET_NODE_OWNER_MISMATCH')
                        result = classify_mapget_change(previous, node)
                        counts[result['class']] += 1
                        if result['class'] != 'TEXT_IDENTICAL':
                            changes.append({'graph': key, 'pack': pack(key),
                                            'node_index': node['index'], **result})
            break
    if len(seen) != 4858 or sum(counts.values()) != 14876 or len(changes) != 20:
        raise ValueError('MAPGET_PREFLIGHT_SOURCE_COUNT_CHANGED')
    return {'status': 'CURRENT_COMPILED_ASSOCIATION_CLASSIFICATION_NOT_EXECUTION_PARITY',
            'source': 'UE5.1.1 NiagaraNodeParameterMapGet.cpp::GetDefaultPin',
            'archive_sha256': sha(archive),
            'counts': dict(sorted(counts.items())), 'changes': changes}


def parse_solver_compiled_trace(hlsl: str) -> dict:
    """Read current UE compiler's static-selection receipt, never infer from a pin default."""
    lines = [line for line in hlsl.splitlines() if line.startswith('//')]
    first = [line.rsplit(SOLVER_OR_MARKER, 1)[-1] for line in lines if SOLVER_OR_MARKER in line]
    drag = [line.rsplit(SOLVER_DRAG_MARKER, 1)[-1] for line in lines if SOLVER_DRAG_MARKER in line]
    def compiled_bool(path: str) -> list[int]:
        pattern = (r'//SetConstantByStaticVariable "' + re.escape(path) +
                   r'"[ \t]*\n[ \t]*int Constant[0-9]+ = ([01]);')
        return [int(value) for value in re.findall(pattern, hlsl)]
    first_constants = compiled_bool(SOLVER_OR_STATIC)
    drag_constants = compiled_bool(SOLVER_DRAG_STATIC)
    if len(first) != 1 or first[0] not in ('0', '1'):
        raise ValueError('SOLVER_COMPILED_OR_CHOICE_NOT_UNIQUE_OR_BOOL')
    if first_constants != [int(first[0])]:
        raise ValueError('SOLVER_OR_COMMENT_VS_COMPILED_CONSTANT_MISMATCH')
    if (first[0] == '0' and drag) or (first[0] == '1' and len(drag) != 1):
        raise ValueError('SOLVER_COMPILED_DRAG_BRANCH_SHAPE_MISMATCH')
    if len(drag_constants) != len(drag):
        raise ValueError('SOLVER_DRAG_COMPILED_CONSTANT_MISSING_OR_DUPLICATE')
    return {'rotational_or_static_value': int(first[0]),
            'drag_selector_status': 'PRUNED_BY_ROTATIONAL_FALSE' if first[0] == '0' else
                                    'COMPILED_TRUE' if drag_constants == [1] else 'COMPILED_FALSE',
            'drag_static_value': drag_constants[0] if drag_constants else None,
            'drag_compiler_symbol': drag[0] if drag else None}


def classify_compiled_solver_archive(archive: Path, requirements: dict) -> dict:
    """Join every affected call to its exact fresh, hash-checked CPU/GPU HLSL."""
    targets = {}
    for effect in requirements['effects']:
        for stage in effect['stages']:
            calls = [call for call in stage['module_calls'] if call.get('script_path') == SOLVER_SCRIPT and
                     any(choice.get('authority') == 'STATIC_SELECTOR_REQUIRES_PARAMETER_HISTORY'
                         for choice in call.get('source_selection', {}).get('static_choices', {}).values())]
            if not calls:
                continue
            if len(calls) != 1:
                raise ValueError('SOLVER_CALL_NOT_UNIQUE_PER_STAGE')
            key = (effect['asset_path'], stage['script_key'], stage['usage'])
            if key in targets:
                raise ValueError('SOLVER_TARGET_STAGE_DUPLICATE')
            targets[key] = stage
    if len(targets) != 327:
        raise ValueError('SOLVER_AFFECTED_STAGE_COUNT_CHANGED')
    receipts, counts = [], Counter()
    with tarfile.open(archive, 'r|gz') as stream:
        for member in stream:
            if '/systems/' not in member.name or not member.isfile():
                continue
            system = json.load(stream.extractfile(member))
            for program in system['after']:
                key = (system['system_path'], program['path'] + '@' + program['version'], program['usage'])
                stage = targets.pop(key, None)
                if stage is None:
                    continue
                if not program['compilable'] or not program['source_synchronized'] or program['compile_status'] != 'NCS_UpToDate':
                    raise ValueError('SOLVER_PROGRAM_NOT_FRESH_COMPILABLE')
                code = stage['current_compiled_source']['code']
                if len(code) != 1:
                    raise ValueError('SOLVER_PROGRAM_CODE_VARIANT_NOT_UNIQUE')
                suffix, expected = next(iter(code.items()))
                hlsl = program['vm_fields'].get(suffix, '')
                if (len(hlsl.encode()) != expected['bytes'] or
                        hashlib.sha256(hlsl.encode()).hexdigest() != expected['sha256']):
                    raise ValueError('SOLVER_PROGRAM_HLSL_HASH_MISMATCH')
                result = parse_solver_compiled_trace(hlsl)
                counts[result['drag_selector_status']] += 1
                counts[suffix] += 1
                receipts.append({'effect': key[0], 'script': key[1], 'usage': key[2],
                                 'code_variant': suffix, 'code_sha256': expected['sha256'], **result})
    if targets or len(receipts) != 327:
        raise ValueError('SOLVER_COMPILED_STAGE_JOIN_INCOMPLETE')
    return {'status': 'FRESH_COMPILED_STATIC_BRANCH_RECEIPT_NOT_FULL_RUNTIME_PARITY',
            'source': 'UE5.1.1 fresh Niagara HLSL compile data; exact root/script/version/usage and code hash',
            'archive_sha256': sha(archive), 'counts': dict(sorted(counts.items())),
            'receipts': sorted(receipts, key=lambda row: (row['effect'], row['script'], row['usage']))}


def crosscheck_enum_choices(requirements: dict, tables: dict) -> dict:
    counts = Counter()
    examples = []
    for effect in requirements['effects']:
        for stage in effect['stages']:
            for call in stage['module_calls']:
                for choice in call.get('source_selection', {}).get('static_choices', {}).values():
                    if choice.get('limit') != 'ENUM_INDEX_TABLE_AND_OUTDATED_PIN_CHECK_NOT_EXPORTED':
                        continue
                    counts['choices_with_prior_enum_limit'] += 1
                    entries = tables.get(choice.get('enum'))
                    if entries is None:
                        counts['enum_table_absent'] += 1
                        if len(examples) < 8:
                            examples.append({'effect': effect['asset_path'], 'enum': choice.get('enum'),
                                             'raw': choice.get('raw'), 'reason': 'ENUM_TABLE_ABSENT'})
                        continue
                    counts['enum_table_present'] += 1
                    matched = [entry for entry in entries if entry['name'].rsplit('::', 1)[-1] == choice.get('raw')]
                    if len(matched) == 1 and matched[0]['value'] == matched[0]['index']:
                        counts['raw_index_value_unique_match'] += 1
                    else:
                        counts['raw_index_value_unresolved'] += 1
                        if len(examples) < 8:
                            examples.append({'effect': effect['asset_path'], 'enum': choice.get('enum'),
                                             'raw': choice.get('raw'), 'reason': 'RAW_INDEX_VALUE_UNRESOLVED'})
    return {'counts': dict(sorted(counts.items())), 'examples': examples,
            'limit': 'Enum index/value validates stored raw choice, not branch execution or UE5.0 runtime parity'}


def link_current_programs(requirements: dict, programs: list) -> dict:
    by_key = {}
    for index, program in enumerate(programs):
        key = (program['system_path'], program['path'] + '@' + program['version'], program['usage'])
        if key in by_key:
            raise ValueError('STAGE2_DUPLICATE_CURRENT_PROGRAM:' + str(key))
        by_key[key] = (index, program)
    seen = set()
    counts = Counter()
    for effect in requirements['effects']:
        for stage in effect['stages']:
            key = (effect['asset_path'], stage['script_key'], stage['usage'])
            if key not in by_key:
                raise ValueError('STAGE2_MISSING_CURRENT_PROGRAM:' + str(key))
            index, program = by_key[key]
            stage['current_compiled_source'] = {
                'supplement_program_index': index,
                'compilable': program['compilable'],
                'source_synchronized': program['source_synchronized'],
                'compile_status': program['compile_status'],
                'code': program['code']}
            seen.add(key)
            counts['matched'] += 1
            counts['compilable'] += program['compilable']
            counts['compiled_cpu_code'] += 'LastHlslTranslation' in program['code']
            counts['compiled_gpu_code'] += 'LastHlslTranslationGPU' in program['code']
    if seen != set(by_key):
        raise ValueError('STAGE2_CURRENT_PROGRAM_NOT_IN_REQUIREMENTS')
    return dict(sorted(counts.items()))


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--supplement-dir', type=Path, required=True)
    parser.add_argument('--prior-export-dir', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--requirements', type=Path, required=True)
    parser.add_argument('--mapget-preflight', action='store_true',
                        help='classify the 20 saved MapGet text mismatches only')
    parser.add_argument('--compiled-selector-preflight', action='store_true',
                        help='classify fresh compiled static selection in the shared solver module')
    args = parser.parse_args()
    receipt, index = verify_receipt(args.supplement_dir)
    prior = json.loads((args.prior_export_dir / 'index.json').read_text())
    if receipt['prior_export_sha256'] != sha(args.prior_export_dir / 'ue_editor_all50_export.tar.gz'):
        raise ValueError('STAGE2_PRIOR_EXPORT_HASH_MISMATCH')
    if prior['engine_version'] != index['engine_version'] or prior['input_archive_sha256'] != index['input_archive_sha256']:
        raise ValueError('STAGE2_PRIOR_ENGINE_OR_INPUT_MISMATCH')
    if args.mapget_preflight:
        result = classify_mapget_archive(args.supplement_dir / 'stage2_supplement.tar.gz',
                                         prior, args.cache)
        requirements = json.loads(args.requirements.read_text())
        requirements['stage2_selection_batch']['mapget_preflight'] = result
        pending = args.requirements.with_suffix('.json.mapget_pending')
        pending.write_text(json.dumps(requirements, ensure_ascii=False, indent=2) + '\n')
        pending.replace(args.requirements)
        print(json.dumps({'counts': result['counts'], 'changed': len(result['changes'])},
                         ensure_ascii=False))
        return
    if args.compiled_selector_preflight:
        requirements = json.loads(args.requirements.read_text())
        result = classify_compiled_solver_archive(args.supplement_dir / 'stage2_supplement.tar.gz',
                                                  requirements)
        requirements['stage2_compiled_selector_preflight'] = result
        gate = requirements['stage2_completion_gate']
        gate['selection_counts'] = requirements['stage2_selection_batch']['counts']
        gate['known_blocker_families'] = {
            'closed_source_analysis': [
                {'reason': 'FUNCTION_DEBUG_STATE_CALLER_CONTEXT', 'choices': 151},
                {'reason': 'ENUM_STALE_DISPLAY_VS_UE_ORDERED_PIN', 'choices': 35}],
            'open_compiled_active': [],
            'closed_by_fresh_compiled_source': [
                {'reason': 'DRAG_LOCAL_OFFSET_STATIC_CONSTANT_FALSE',
                 'cases': result['counts'].get('COMPILED_FALSE', 0),
                 'affected_effects': len({row['effect'] for row in result['receipts']
                                          if row['drag_selector_status'] == 'COMPILED_FALSE'}),
                 'source': 'hash-checked UE HLSL SetConstantByStaticVariable int literal'}],
            'compiled_pruned_not_active_blocker': [
                {'reason': 'ROTATIONAL_FALSE_PRUNES_DRAG_SELECTOR',
                 'cases': result['counts'].get('PRUNED_BY_ROTATIONAL_FALSE', 0)}],
            'open_provenance_not_proven_runtime_failure': [
                {'reason': 'MAGICUP_PRIOR_MAPGET_PIN_GUID_HISTORY_ABSENT', 'text_rows': 20,
                 'effects': 1}],
            'unassessed_domains_not_counted_as_closed': [
                'selected material/static-instance execution',
                'native DI, RNG and event payload/history',
                'renderer/ribbon/vertex-factory execution',
                'external Blueprint/owner activation and full per-effect lifecycle',
                'original UE5.0 versus loaded UE5.1.1 behavior where applicable'],
            'total_remaining_blocker_count': 'UNKNOWN_NOT_FULLY_INVENTORIED'}
        pending = args.requirements.with_suffix('.json.selector_pending')
        pending.write_text(json.dumps(requirements, ensure_ascii=False, indent=2) + '\n')
        pending.replace(args.requirements)
        print(json.dumps(result['counts'], sort_keys=True))
        return
    analysis = inspect_archive(args.supplement_dir / 'stage2_supplement.tar.gz', prior, args.cache)
    if analysis['counters'].get('graphs.seen') != index['counts']['graphs']:
        raise ValueError('STAGE2_GRAPH_COUNT_RECEIPT_MISMATCH')
    if sum(analysis['counters'].get(p + '.roots', 0) for p in ('Warrior', 'Portal', 'Heal')) != 50:
        raise ValueError('STAGE2_ROOT_COUNT_RECEIPT_MISMATCH')
    summary_path = args.supplement_dir / 'analysis.json'
    requirements = json.loads(args.requirements.read_text())
    analysis['enum_choice_crosscheck'] = crosscheck_enum_choices(requirements, analysis['enum_tables'])
    analysis['program_join'] = link_current_programs(requirements, analysis['current_compiled_programs'])
    summary_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + '\n')
    requirements['stage2_editor_supplement'] = {
        'status': 'NATIVE_EDITOR_ACQUISITION_COMPLETE_PIN_JOIN_PARTIAL_NOT_SOURCE_BEHAVIOR_PARITY',
        'archive_sha256': receipt['output_files']['stage2_supplement.tar.gz']['sha256'],
        'engine_version': index['engine_version'], 'input_files_unchanged': True,
        'counts': index['counts'], 'verification': analysis,
        'archive_path': str(args.supplement_dir / 'stage2_supplement.tar.gz')}
    request = requirements['stage2_completion_gate']['editor_supplement_request']
    request['permission'] = 'USER_APPROVED_20260928_ONE_JOB_COMPLETED'
    request['action_taken'] = 'One private native Editor supplement v1 collected, hash/identity checked, selected pin joins classified; source behavior analysis continues'
    pending = args.requirements.with_suffix('.json.editor_pending')
    pending.write_text(json.dumps(requirements, ensure_ascii=False, indent=2) + '\n')
    pending.replace(args.requirements)
    print(json.dumps({'status': 'ACQUISITION_PASS_PIN_JOIN_PARTIAL', 'counters': analysis['counters'],
                      'enum_tables': analysis['unique_enum_tables'],
                      'pin_join_mismatches': len(analysis['pin_join_mismatches'])},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
