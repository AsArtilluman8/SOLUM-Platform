#!/usr/bin/env python3
"""Exact UE5.1.1 SampleField source semantics; no physical sampling claim."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_fastpath_binding_contract as bridge
import ue_stage2_random_wrappers_contract as wrapper
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
CLASS = '/Script/Niagara.NiagaraDataInterfaceVectorField'
DI = 'COMPILED_DI_CLASS::' + CLASS
FUNCTION = 'COMPILED_EXTERNAL_FUNCTION::SampleField'
GRAPH = 'GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Forces/V2/CurlNoiseForce.CurlNoiseForce@DB9989B743D1DC8896C57197B35B0314'
MEMBER = 'REACHABLE_SCRIPTLESS_SIGNATURE::' + GRAPH.split('::', 1)[1] + ':40A9C9DD4F407BA4745CFFA0EB9B2FC6:SampleField'
KEYS = (DI, FUNCTION, MEMBER)
BINDINGS_SHA = '70fb23ad1f35a850b326f297fe8d65be597121adf73e7ff8f8bcacbc6404ed13'
PROJECTION_SHA = '122507b5da5bc171fe03d15cf0c605182c2c4d32e6d90f41ef947678633a71b1'
SPECS = {GRAPH: ('06ba0cb31afcdea6081f0855dc1d4be13ce7b5eec46f83a34df28224030b0a04', 119, 9, False)}
SOURCES = {
    'Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraDataInterfaceVectorField.cpp': '80001559eb9a078bb27e17d74bbd940360c4a9f359ce6c55c2c3d611df60f2b5',
    'Engine/Plugins/FX/Niagara/Source/Niagara/Classes/NiagaraDataInterfaceVectorField.h': 'c7b65d57dd9aecaab018649a205f5383d2b6da4ef97cd420c2e8aba6197df593',
    'Engine/Source/Runtime/Engine/Private/VectorField.cpp': '85d7d475b542a015b4617996800c998a8ef5af9c39ca91dc3bd96099512214b9',
    'Engine/Source/Runtime/Engine/Classes/VectorField/VectorFieldStatic.h': 'ed1a8182969b2c91ee431f1137122f248fa2f60cf593a0cb71e958c34cf01631',
    'Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraDataInterfaceVectorField.ispc': 'bec66fdf73c30c76de84241fc2e7851b4a889b91b8a58dd22daf8c73edd1366e',
    'Engine/Source/Runtime/Engine/Classes/VectorField/VectorField.h': '5f7376300ce042bcaa0b29299d11a95233148c98415f1151384aaaaf9d8947a5',
}
SIGNATURE = '(Name="SampleField",Inputs=((Name="Vector Field",TypeDefHandle=(RegisteredTypeIndex=63)),(Name="Sample Point",TypeDefHandle=(RegisteredTypeIndex=78))),Outputs=((Name="Sampled Value",TypeDefHandle=(RegisteredTypeIndex=78))),bMemberFunction=True,bSupportsCPU=True,bSupportsGPU=True,ContextStageIndex=-1)'


def binding_rows(data):
    inventory = data['stage2_compiled_domain_inventory']
    if (inventory['archive_sha256'] != bridge.ARCHIVE or inventory['ue_engine'] != '5.1.1-23901901+++UE5+Release-5.1'
            or inventory['ue_source_commit'] != COMMIT):
        raise ValueError('VECTOR_FIELD_COMPILED_EPOCH_CHANGED')
    rows = []
    for effect, record in inventory['per_effect'].items():
        if not effect.startswith('/Game/Barbar/'):
            continue
        for program in record['program_bindings']:
            for name, alias in program['external_calls']:
                if name != 'SampleField':
                    continue
                if [alias, CLASS] not in program['di_owners']:
                    raise ValueError('VECTOR_FIELD_COMPILED_OWNER_CHANGED')
                rows.append(dict(effect=effect, script=program['script'], usage=program['usage'],
                                 code=program['compiled_code_sha256'], receiver=alias))
    rows.sort(key=lambda r: r['script'])
    if len(rows) != 18 or hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest() != BINDINGS_SHA:
        raise ValueError('VECTOR_FIELD_COMPILED_BINDINGS_CHANGED')
    return rows


def sample_stencil(point, minimum, maximum, size, tile):
    """Scalar CPU finite-input stencil; original resource sampler remains caller-owned."""
    if any(type(t) is not bool for t in tile) or any(n <= 0 for n in size) or any(b <= a for a, b in zip(minimum, maximum)):
        raise ValueError('VECTOR_FIELD_INVALID_STENCIL_FIXTURE')
    coordinate = tuple((p - lo) / (hi - lo) * n - .5 for p, lo, hi, n in zip(point, minimum, maximum, size))
    floor = tuple(math.floor(v) for v in coordinate)
    fractions = tuple(v - i for v, i in zip(coordinate, floor))
    indices = []
    for end in (0, 1):
        candidate = [i + end for i in floor]
        indices.append(tuple(min(max(i - (math.floor(i/n)*n if wrap else 0), 0), n-1)
                             for i, n, wrap in zip(candidate, size, tile)))
    return indices[0], indices[1], fractions


def verify_source(root):
    shared.verify_source(root)
    engine = root.parents[3]
    for path, digest in SOURCES.items():
        if shared.sha_file(engine / path) != digest:
            raise ValueError('VECTOR_FIELD_NATIVE_SOURCE_CHANGED:' + path)
    cpp = (engine / next(iter(SOURCES))).read_text()
    checks = ('BindingInfo.GetNumInputs() == 3 && BindingInfo.GetNumOutputs() == 3',
              'StaticVectorField != nullptr && StaticVectorField->bAllowCPUAccess',
              'Pos = Pos - FVector(0.5f, 0.5f, 0.5f);', 'StaticVectorField->FilteredSample(Pos, TilingAxes)',
              'float3 SamplePoint = (In_SamplePoint - {MinBoundsName}) / ({MaxBoundsName} - {MinBoundsName});',
              'Texture3DSample({TextureName}, {SamplerName}, SamplePoint).xyz',
              'GBlackVolumeTexture->TextureRHI', 'RT_Proxy->TextureRHI = TextureAccessor.GetTexture();')
    if any(text not in cpp for text in checks):
        raise ValueError('VECTOR_FIELD_SAMPLING_RULE_CHANGED')


def graph_binding(data, graph):
    if (graph['script_path'] + '@' + graph['requested_version'] != GRAPH.split('::', 1)[1]
            or graph['engine_version'] != '5.1.1-23901901+++UE5+Release-5.1'):
        raise ValueError('VECTOR_FIELD_MEMBER_GRAPH_VERSION_CHANGED')
    if (graph.get('resolved_version') != GRAPH.rsplit('@', 1)[1] or
            hashlib.sha256(json.dumps(wrapper.projection(graph), sort_keys=True, separators=(',', ':')).encode()).hexdigest() != PROJECTION_SHA):
        raise ValueError('VECTOR_FIELD_MEMBER_GRAPH_SEMANTICS_CHANGED')
    node = graph['nodes'][45]
    props = shared.properties(node)
    if (node['guid'] != '40A9C9DD4F407BA4745CFFA0EB9B2FC6' or props['FunctionScript'] != 'None'
            or props['Signature'] != SIGNATURE or props['FunctionSpecifiers'] != '()'):
        raise ValueError('VECTOR_FIELD_MEMBER_SIGNATURE_CHANGED')
    for index, name, links in ((0, 'Vector Field', ['40:1']), (1, 'Sample Point', ['60:2']), (2, 'Sampled Value', ['44:2'])):
        pin = node['pins'][index]
        if pin['name'] != name or pin['linked_pin_keys'] != links:
            raise ValueError('VECTOR_FIELD_MEMBER_BINDING_CHANGED')
    defaults, digest = shared.parameter_map_defaults(data, graph, (40,))
    if defaults.get('Local.Module.VectorField') != ('', []):
        raise ValueError('VECTOR_FIELD_RECEIVER_FALLBACK_CHANGED')
    return digest


def build_proof(data, graphs, root):
    if data['stage2_native_source_batch']['ue_commit'] != COMMIT or set(graphs) != {GRAPH}:
        raise ValueError('VECTOR_FIELD_SOURCE_IDENTITY_CHANGED')
    verify_source(root)
    rows = binding_rows(data)
    mapsha = graph_binding(data, graphs[GRAPH])
    rule = shared.pure_contract(
        'Typed VectorField DI receiver with Field object and X/Y/Z tile bools; SamplePoint float3 in field-bounds coordinates; current CPU-access/data/resource and GPU proxy state',
        'Receiver graph Local.Module.VectorField fallback blank, NOT proof that selected receiver/Field is null. Authored/current Field pointer and tile properties retained. CPU invalid/static-inaccessible/animated/null path writes actual (0,0,0), despite stale source comment mentioning +X100cm/s',
        'CPU static field requires bAllowCPUAccess, HasCPUData, positive sizes, Bounds.GetSize().GetMin()>SMALL_NUMBER; otherwise zero. Optional source ISPC/half branch separately source controlled. GPU uses current proxy texture or GBlackVolumeTexture and sampler selected by tileX+2tileY+4tileZ',
        'CPU scalar: q=((SamplePoint-MinBounds)/BoundSize)*Size-.5; i0=floor(q),i1=i0+1,f=q-i0. Each index wraps i-=tile*floor(i/Size)*Size then clamps[0,Size-1]. Fetch8corners x+SizeX*y+SizeX*SizeY*z; lerpX thenY thenZ. GPU normalizedUV=(SamplePoint-proxyMin)/(proxyMax-proxyMin);Texture3DSample.xyz, SF_Bilinear with axis Wrap/Clamp. No extra half-cell shift in GPU normalized UV',
        'Field coordinates from caller/bounds; no owner world/local/LWC conversion, normalization of sampled vector, force multiplier or time step in DI member',
        'SampledValue float3 only; exact compiled member receiver aliases are DI-owned, not FastPathLibrary')
    rule.update(time='Sample at caller invocation/current resource state; no own particle clock/spawn/death semantics',
                space='SamplePoint already field-bounds space; parent CurlNoise transformations/panning/frequency remain separate unproven parent requirements',
                state='Field/tiles copied by CopyToInternal then MarkRenderDataDirty; PostLoad loads Field and marks dirty. ENQUEUE_RENDER_COMMAND snapshots dimensions,bounds,tiles,texture accessor to proxy. GPU proxy is asynchronous, not automatically same-current as CPU',
                side_effects='Reads resource and advances CPU3input/3output registers per VM instance; no particle force write by member; GPU render proxy snapshot is native DI infrastructure, no fake per-instance payload',
                resource_binding='Source UVectorFieldStatic FilteredSample/Xfastest indexed half-or-float CPU data; CPUaccess guard. GPU field texture accessor/proxy and8sampler states. Missing actual resource/bounds/data still explicit external binding, never invented noise or guessed texture',
                typed_external_inputs='Actual Field/resource data, bounds/sizes, CPUaccess/ISPC choice, tileflags, CPU/GPU context/proxy readiness and caller SamplePoint. This certifies matching source semantics/binding declarations, NOT backend-identical sampling, SOLUM DI execution, full CurlNoise or actual selected source values',
                ispc='Exact separate half-data source uses reciprocal-size multiply for wrapped indices and half_to_float_fast; native passes DataSize=FieldSamples.Num()-sizeof(ispc::FHalfVector) literally, ISPC accepts SampleIndex>=0 && <=DataSize else record0. Do not replace this guard with a guessed vector-count or claim scalar-CPU/ISPC floating equivalence. Constant input handlers preserved by LoadFloat flags',
                compiled_bindings=rows, current_pin_map_sha256=mapsha)
    refs = ['UE_COMMIT:' + COMMIT, 'EDITOR_GRAPH_SHA256:' + SPECS[GRAPH][0], 'CURRENT_PIN_MAP_SHA256:' + mapsha]
    refs += [path + ':sha256=' + digest for path, digest in SOURCES.items()]
    items = data['stage2_active_dependency_worklist']['items']
    if items[MEMBER]['control']['id'] not in items[GRAPH]['control']['outgoing_graph_edges']:
        raise ValueError('VECTOR_FIELD_MEMBER_DEPENDENCY_CHANGED')
    for key in KEYS:
        if not version_rule_proven(items[key]['control']['version_proofs'][VERSION]):
            publish_version_proof(data, key, VERSION, rule, refs,
                                  ['tools/ue_asset_tool/tests/test_ue_stage2_vector_field_contract.py'], 'ue_stage2_vector_field_contract_v1')
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--requirements', type=Path, required=True)
    parser.add_argument('--editor-archive', type=Path, required=True)
    parser.add_argument('--ue-source', type=Path, required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(); raw = args.requirements.read_bytes(); data = json.loads(raw)
    before = data['stage2_status_ready_v1']['proven_effect_links']
    updated = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    if args.write: write_atomic(args.requirements, raw, updated)
    print(json.dumps(dict(before=before, after=updated['stage2_status_ready_v1']['proven_effect_links'], written=args.write, execution='NOT_TESTED')))


if __name__ == '__main__':
    main()
