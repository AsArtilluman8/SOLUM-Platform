"""Typed UE5.1.1 user-float store/override rules, not final runtime values.

An exposed default is not a forced particle value. Instance/world history and
actual consumers remain independent source contracts and execution boundaries.
"""
import hashlib
import json
import struct
import argparse
from pathlib import Path

from ue_source_behavior_cache import read_cached
from ue_source_behavior_inventory import decode_parameter_store
from ue_stage2_status_ready import digest, derive, publish_version_proof, version_rule_proven, write_atomic

VERSION = '5.1.1-23901901 ++UE5+Release-5.1'
COMMIT = 'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
EXPORT_SHA = 'ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613'
PREFIX = 'Engine/Plugins/FX/Niagara/Source/Niagara/'
SOURCES = {
    'Private/NiagaraComponent.cpp': '30f0e4b362e17faac57325405bd5478b7a5c4b78fae1085338b982a248156767',
    'Private/NiagaraSystemInstanceController.cpp': 'ad312ab9fac85dbcd65eb5052ae64a19fabeda9bb031fd61a5d0052a1fae1387',
    'Public/NiagaraSystemInstanceController.h': 'c9c4059d875ac45b71c54f7cf4fdf57f8db7f1153f77618e454ffe3127d18c80',
    'Private/NiagaraSystemInstance.cpp': '0506140ed78a83fcf9371925d207d67e7811dbc687bc199257c15993e242547f',
    'Public/NiagaraUserRedirectionParameterStore.h': 'd22fa9fc9cf9e42d39c64879715d609d7885afad2477beb449e49f5d63ee5dc5',
    'Private/NiagaraUserRedirectionParameterStore.cpp': '7adb92a1859a169b4aedbd2dd8e5459a260f834f80f1d0db243fafb867f3666a',
    'Public/NiagaraParameterStore.h': '23fb0db978cb724b297fd199bf8b3a9edefec010f51ee83f371e7712ef1434bd',
}


def verify_sources(root):
    if root.name != COMMIT:
        raise ValueError('USER_FLOAT_SOURCE_COMMIT_CHANGED')
    for relative, expected in SOURCES.items():
        if hashlib.sha256((root / PREFIX / relative).read_bytes()).hexdigest() != expected:
            raise ValueError('USER_FLOAT_NATIVE_SOURCE_CHANGED:' + relative)
    return {PREFIX + p: h for p, h in SOURCES.items()}


def override_reference(default_bytes, template=None, instance=None, is_template=False):
    """Finite float32 fixture for existing keys AFTER source default copy.

    Optional overrides are already type/key-resolved valid four-byte payloads.
    This does not simulate setter queues, unknown-name adds or consumer ticks.
    """
    selected = default_bytes
    if not isinstance(default_bytes, bytes) or len(default_bytes) != 4:
        raise ValueError('USER_FLOAT_TYPED_PAYLOAD_REQUIRED')
    for payload in (template, None if is_template else instance):
        if payload is not None:
            selected = payload
    if not isinstance(selected, bytes) or len(selected) != 4:
        raise ValueError('USER_FLOAT_TYPED_PAYLOAD_REQUIRED')
    return selected


def build(data, source_root, cache, index):
    authority = verify_sources(source_root)
    manifest = json.loads((cache / 'manifest.json').read_bytes())
    if manifest.get('schema') != 2 or manifest.get('source_sha256') != EXPORT_SHA:
        raise ValueError('USER_FLOAT_EXPORT_CACHE_IDENTITY_CHANGED')
    if data['stage2_active_dependency_worklist']['source_archive_sha256'] != EXPORT_SHA:
        raise ValueError('USER_FLOAT_ORIGINAL_EXPORT_CHANGED')
    root_rows = {row['asset_path']: row for row in index['roots']}
    if len(root_rows) != 50:
        raise ValueError('USER_FLOAT_ROOT_SCOPE_CHANGED')
    items = data['stage2_active_dependency_worklist']['items']
    bindings = {}
    for effect in data['effects']:
        if effect['saved_engine'] != VERSION:
            continue
        original = root_rows[effect['asset_path']]
        if (original['saved_engine'] != VERSION or original['status'] != 'EXPORTED'
                or original['source_sha256'] != effect['source_sha256']):
            raise ValueError('USER_FLOAT_ROOT_SOURCE_CHANGED')
        name = original['file']
        if name not in manifest['files'] or Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError('USER_FLOAT_CACHE_MEMBER_CHANGED')
        doc = read_cached(cache / name)
        if (doc['system']['path'] != effect['asset_path']
                or doc['system']['class'] != '/Script/Niagara.NiagaraSystem'
                or doc['status'] != 'EXPORTED'
                or doc['engine_version'] != '5.1.1-23901901+++UE5+Release-5.1'):
            raise ValueError('USER_FLOAT_SYSTEM_JOIN_CHANGED')
        decoded = decode_parameter_store(doc['exposed_parameters'])
        if decoded != effect['source_exposed_parameters']:
            raise ValueError('USER_FLOAT_EXPOSED_STORE_CHANGED')
        for parameter in decoded:
            key = 'USER_PARAMETER::' + parameter['name'] + '::' + parameter['type']
            if (key not in items or effect['asset_path'] not in items[key]['effect_refs']
                    or VERSION not in items[key]['source_versions']):
                raise ValueError('USER_FLOAT_WORKLIST_JOIN_CHANGED')
            if (parameter['type'] != 'NiagaraFloat' or not parameter['name'].startswith('User.')
                    or parameter['data_interface'] or parameter['uobject']
                    or parameter['size'] != 4 or parameter['byte_count'] != 4
                    or parameter['value_status'] != 'NATIVE_TYPED_STORED_VALUE'):
                raise ValueError('USER_FLOAT_UNSUPPORTED_NATIVE_LAYOUT')
            payload = bytes.fromhex(parameter['raw_le_hex'])
            if len(payload) != 4 or struct.unpack('<f', payload)[0] != parameter['value']:
                raise ValueError('USER_FLOAT_DEFAULT_BITS_CHANGED')
            bindings.setdefault(key, []).append(dict(effect=effect['asset_path'],
                default=parameter, store_sha256=digest(doc['exposed_parameters']),
                original_member_sha256=manifest['files'][name]['source_sha256']))
    if sum(map(len, bindings.values())) != 11 or len(bindings) != 4:
        raise ValueError('USER_FLOAT_SELECTED_SCOPE_CHANGED')
    rule = dict(
        inputs='Typed NiagaraFloat FName and float32 payload; source exposed store; current component/archetype stores; explicit setter calls and bound consumer stores',
        defaults_overrides='Stored four-byte source value is a default only. CopyParametersFromAsset copies new/reset values, always copies DI separately and removes absent variables. ApplyOverridesToParameterStore applies user template overrides for existing keys then instance overrides for non-template components. Existing runtime setter writes may replace them',
        branch='User prefix/redirection is type-aware. Native AddParameter prefixes bare names with User.; no suffix/string fuzzy matching. SetVariableFloat chooses controller path if valid, otherwise writes OverrideParameters directly with add=true; absent controller pointer in native SetVariable is a no-op',
        ordering='SynchronizeWithSourceSystem destroys current instance before editor CopyParametersFromAsset+ApplyOverrides, then Rebind. Default/reset copying is not repeated blindly each frame. Template pass precedes instance pass; setters follow actual caller event order',
        time='No lifetime countdown or spawn scheduling in parameter storage. _Deferred macro passes through immediately under default ASYNC=0; ASYNC=1 enqueues on actual world deferred queue. Store write/dirty marking and consumer Tick propagation are separate phases, not a fabricated frame delay',
        units='NiagaraFloat exact sizeof(float)=4 payload; these named lifetime parameters carry caller-defined seconds only at their actual module consumer; store itself does not clamp, normalize or convert',
        space='Scalar user parameter has no local/world transform or LWC position conversion; NiagaraPosition follows a separate native path and is not certified here',
        rng='No random generation in default copy, typed user lookup, override application or scalar setter; consuming modules retain independent RNG rules',
        state='OverrideParameters belongs to component. Initialized controller retains same store pointer; changed parameters mark dirty. BindParameters binds instance store once and legacy solo system spawn/update contexts conditionally; emitter BindParameters follows. Raw serialized default is not current controller state',
        outputs='Exact typed stored/overridden float bytes at resolved user key; not final particle attribute, draw output or material parameter and not evidence that any conditional consumer executed',
        side_effects='SetParameterValue validates native sizeof, memcpy writes resolved offset and OnParameterChange marks dirty; add=true may create/rebind absent key. Synchronization can destroy instance. No implicit Activate or zero fallback',
        resource_binding='Original source root path/hash/version joins exact native exposed store; no shared offsets between unrelated stores. FNiagaraUserRedirectionParameterStore preserves full typed variable identity. Actual controller/world binding and consumer selection remain separate source owners',
        typed_external_inputs='Current archetype/component template status, TemplateParameterOverrides/InstanceParameterOverrides, setter name/type/value/order, controller validity, ASYNC compile setting and actual queue/drain/dirty propagation history. These are required ports, not assumed empty or replaced with source default',
        execution='NOT_TESTED', visual='NOT_TESTED')
    source_refs = ['UE5.1.1:' + p + ':sha256=' + h for p, h in authority.items()]
    for key, rows in bindings.items():
        if not version_rule_proven(items[key]['control']['version_proofs'][VERSION]):
            publish_version_proof(data, key, VERSION, dict(rule, selected_bindings=rows),
                source_refs + ['TYPED_SOURCE_BINDINGS_SHA256:' + digest(rows)],
                ['tools/ue_asset_tool/tests/test_ue_stage2_user_float_binding_contract.py'],
                'ue_stage2_user_float_binding_contract_v1')
    return {'source_version': VERSION, 'bindings': bindings, 'required_links': 11,
            'actual_consumer_execution': 'NOT_TESTED', 'final_values': 'NOT_ASSUMED_DEFAULT'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('ledger', 'source-root', 'export-cache', 'index'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--expected', required=True)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    raw = args.ledger.read_bytes()
    data = json.loads(raw)
    if digest(data) != args.expected:
        raise ValueError('USER_FLOAT_PUBLICATION_CHECKPOINT_CHANGED')
    items = data['stage2_active_dependency_worklist']['items']
    other_before = digest({k: {v: p for v, p in r['control']['version_proofs'].items() if v != VERSION}
                           for k, r in items.items()})
    before = data['stage2_gate21']['proven_effect_links']
    packet = build(data, args.source_root, args.export_cache, json.loads(args.index.read_bytes()))
    from ue_stage2_batch_exit_gate import classify
    data['stage2_batch_exit_gate'] = classify(data, json.loads(args.index.with_name('extraction_triage.json').read_bytes()))
    derive(data)
    other_after = digest({k: {v: p for v, p in r['control']['version_proofs'].items() if v != VERSION}
                          for k, r in items.items()})
    if other_before != other_after:
        raise ValueError('USER_FLOAT_OTHER_SOURCE_VERSION_CHANGED')
    data['stage2_user_float_binding_contract_v1'] = packet
    after = data['stage2_gate21']['proven_effect_links']
    if args.publish:
        write_atomic(args.ledger, raw, data)
    warrior = [r for k, r in data['stage2_gate21']['per_effect_source_coverage'].items() if k.startswith('/Game/Barbar/')]
    print(json.dumps(dict(written=args.publish, before=before, after=after, delta=after-before,
                          warrior_proven=sum(r['proven'] for r in warrior),
                          warrior_required=sum(r['required'] for r in warrior),
                          canonical_sha256=digest(data), other_versions_unchanged=True)))


if __name__ == '__main__':
    main()
