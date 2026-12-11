#!/usr/bin/env python3
"""Exact UE5.1 sprite-facing/alignment map writes; source only, no execution claim."""
import argparse
import hashlib
import json
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
import ue_stage2_shape_box_completion_contract as source
import ue_stage2_status_ready as status
import ue_stage2_batch_exit_gate as gate

KEY = ('GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Orientation/'
       'AlignSpriteToMeshOrientation.AlignSpriteToMeshOrientation@087310E74C979BC10A7FD49E5880D01C')
SPECS = {KEY: ('af764a015ef40f691f4506f660eece722ed0b01d4c1d0d991a76532ecbeacd1e', 10, 2, False)}
TOPOLOGY = '15c7cb33736cba2218c2f6526dec1fe5dd41b2c8f53c602b1688a062c97def16'


def verify(graph):
    expected = KEY.split('::', 1)[1]
    if graph['script_path'] + '@' + graph['requested_version'] != expected or (
            graph['resolved_version'] != expected.split('@')[1] or
            graph['engine_version'] != '5.1.1-23901901+++UE5+Release-5.1' or graph['status'] != 'OK'):
        raise ValueError('ALIGN_SOURCE_VERSION_CHANGED')
    topology = [(n['class'], [(p['name'], p['direction'], p['default_value'],
                p['linked_pin_keys']) for p in n['pins']]) for n in graph['nodes']]
    if hashlib.sha256(json.dumps(topology, sort_keys=True, separators=(',', ':')).encode()).hexdigest() != TOPOLOGY:
        raise ValueError('ALIGN_TOPOLOGY_CHANGED')
    for node_index, name in ((6, 'SetFacing'), (7, 'SetAlignment')):
        if shared.properties(graph['nodes'][node_index])['InputParameterName'] != name:
            raise ValueError('ALIGN_SWITCH_IDENTITY_CHANGED')
    for node_index in (4, 5):
        props = shared.properties(graph['nodes'][node_index])
        if props['SelectedScriptVersion'] != '0' * 32 or not props['FunctionScript'].endswith(
                '/Niagara/Functions/Rotation/MultiplyVectorWithQuaternion.MultiplyVectorWithQuaternion\''):
            raise ValueError('ALIGN_QUATERNION_CHILD_CHANGED')


def rotate(vector, quaternion):
    u, w = quaternion[:3], quaternion[3]
    dot = sum(a * b for a, b in zip(u, vector))
    norm = sum(a * a for a in u)
    cross = (u[1]*vector[2]-u[2]*vector[1],
             u[2]*vector[0]-u[0]*vector[2], u[0]*vector[1]-u[1]*vector[0])
    return tuple(2*dot*u[i] + (w*w-norm)*vector[i] + 2*w*cross[i] for i in range(3))


def reference(incoming, q=(0, 0, 0, 1), facing=(1, 0, 0), alignment=(0, 1, 0),
              set_facing=False, set_alignment=False):
    result = dict(incoming)
    if set_facing:
        result['Particles.SpriteFacing'] = rotate(facing, q)
    if set_alignment:
        result['Particles.SpriteAlignment'] = rotate(alignment, q)
    return result


def build(data, graph, niagara_root):
    verify(graph)
    sources = source.verify_source(niagara_root)
    items = data['stage2_active_dependency_worklist']['items']
    child = items[shared.QUAT_VECTOR]['control']['version_proofs'].get(shared.VERSION, {})
    if not status.version_rule_proven(child):
        raise ValueError('ALIGN_REQUIRED_QUATERNION_CHILD_NOT_PROVEN')
    defaults, pin_sha = shared.parameter_map_defaults(data, graph, (2,))
    expected = {'Module.Mesh Orientation Relative Sprite Facing Vector': ('1.000000,0.000,0.000', []),
                'Module.Mesh Orientation Relative Sprite Alignment Vector': ('0.000,1.000000,0.000', []),
                'Module.Orientation Quaternion': ('0.000,0.000,0.000,1.000', [])}
    if defaults != expected:
        raise ValueError('ALIGN_PERSISTENT_GUID_DEFAULT_CHANGED')
    rule = shared.pure_contract(
        'InputMap; float3 relative facing/alignment; float4 xyzw OrientationQuaternion; static bool SetFacing/SetAlignment',
        'PersistentGuid-selected defaults facing(1,0,0),alignment(0,1,0),q(0,0,0,1); actual caller map bindings override. Static switches belong to compiled caller, not guessed true',
        'SetFacing true writes rotated facing, false preserves incoming map; subsequent SetAlignment true writes rotated alignment, false preserves map produced by first switch',
        'F=MultiplyVectorWithQuaternion(relativeFacing,q); A=MultiplyVectorWithQuaternion(relativeAlignment,q). Map Input→conditional facing write→conditional alignment write→Output. Child uses 2dot(u,v)u+(w*w-dot(u,u))v+2w cross(u,v)',
        'Relative vectors/current quaternion retain source units; no unit-length repair, clamp or normalization',
        'OutputMap; SpriteFacing and SpriteAlignment only when their static branch is selected')
    rule.update(time='Current caller invocation in its selected particle stage; no own clock or history',
        space='Vectors are relative to supplied orientation; no additional owner/world transform is inserted',
        state='Preserves every other incoming map field and disabled attribute; reads inputs before writes',
        side_effects='Conditional parameter-map SpriteFacing/SpriteAlignment writes, in facing then alignment order; no spawn/event',
        resource_binding='Exact selected graph and PersistentGuid map plus proven zero-version quaternion child; renderer facing/alignment mode is a separate contract',
        typed_external_inputs='Caller current quaternion/vectors, parameter-map bindings and both static bool decisions. Renderer consumption, deformation and physical execution NOT proven',
        pin_map_sha256=pin_sha, execution='NOT_TESTED')
    refs = ['UE_COMMIT:' + source.COMMIT, 'SELECTED_GRAPH_SHA256:' + SPECS[KEY][0],
            'PROVEN_CHILD:' + shared.QUAT_VECTOR, 'PERSISTENT_GUID_MAP_SHA256:' + pin_sha]
    refs.extend(name + ':sha256=' + spec[1] for name, spec in sources.items())
    status.publish_version_proof(data, KEY, shared.VERSION, rule, refs,
        ['test_stage2_sprite_mesh_alignment_contract.py'], 'ue_stage2_sprite_mesh_alignment_contract_v1')
    return {'key': KEY, 'rule': rule, 'source_only': True, 'execution': 'NOT_TESTED', 'visual': 'NOT_TESTED'}


def main():
    parser = argparse.ArgumentParser(__doc__)
    for name in ('ledger', 'archive', 'source-root'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--expected', required=True)
    args = parser.parse_args()
    raw = args.ledger.read_bytes()
    data = json.loads(raw)
    if status.digest(data) != args.expected:
        raise ValueError('ALIGN_LEDGER_CAS_MISMATCH')
    before = data['stage2_status_ready_v1']['proven_effect_links']
    other = {k: {v: p for v, p in r['control']['version_proofs'].items() if v != shared.VERSION}
             for k, r in data['stage2_active_dependency_worklist']['items'].items()}
    graph = shared.load_graphs(data, args.archive, SPECS)[KEY]
    report = build(data, graph, args.source_root)
    data['stage22_sprite_mesh_alignment_packet'] = report
    data['stage2_batch_exit_gate'] = gate.classify(data,
        json.loads(args.archive.with_name('extraction_triage.json').read_bytes()))
    status.derive(data)
    if other != {k: {v: p for v, p in r['control']['version_proofs'].items() if v != shared.VERSION}
                 for k, r in data['stage2_active_dependency_worklist']['items'].items()}:
        raise ValueError('ALIGN_OTHER_VERSION_PROOF_CHANGED')
    if args.write:
        status.write_atomic(args.ledger, raw, data)
    print(json.dumps({'written': args.write,
                      'delta': data['stage2_status_ready_v1']['proven_effect_links'] - before,
                      'canonical_sha256': status.digest(data), 'source_only': True}))


if __name__ == '__main__':
    main()
