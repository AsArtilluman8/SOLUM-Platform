"""Inspect exact Editor-preprocessed material programs, not shader candidates.

This joins material/VF/permutation/output hash before traversing functions.
It is source evidence for translation, never a Filament or pixel-parity test.
Bodies stay in the validated cache: the ledger only retains hashes and paths.
"""
import gzip
import hashlib
import json
import re
from pathlib import Path

from ue_stage2_status_ready import digest


# HLSL language intrinsics, not unresolved Unreal helper implementations.
# A newly encountered name is reported rather than implicitly admitted.
INTRINSICS = set('abs acos all any asin atan atan2 ceil clamp clip cos cosh countbits '
    'cross ddx ddx_coarse ddx_fine ddy ddy_coarse ddy_fine degrees determinant '
    'distance dot exp exp2 f16tof32 f32tof16 firstbithigh firstbitlow floor fmod '
    'frac frexp fwidth isfinite isinf isnan ldexp length lerp log log2 log10 '
    'max min modf mul normalize pow radians rcp reflect refract reversebits round '
    'rsqrt saturate sign sin sincos sinh smoothstep sqrt step tan tanh transpose '
    'trunc asdouble asfloat asint asuint uint64_t int64_t EvaluateAttributeSnapped '
    'EvaluateAttributeAtSample EvaluateAttributeCentroid GetDimensions '
    'InterlockedAdd InterlockedAnd InterlockedCompareExchange InterlockedExchange '
    'InterlockedMax InterlockedMin InterlockedOr InterlockedXor '
    'GroupMemoryBarrier GroupMemoryBarrierWithGroupSync DeviceMemoryBarrier '
    'DeviceMemoryBarrierWithGroupSync AllMemoryBarrier AllMemoryBarrierWithGroupSync '
    'WaveReadLaneFirst WaveReadLaneAt WaveActiveSum WaveActiveMin WaveActiveMax '
    'WaveActiveAllTrue WaveActiveAnyTrue WaveGetLaneIndex WaveGetLaneCount '
    'WavePrefixSum WaveActiveBallot'.split())
CONTROL = {'if', 'for', 'while', 'switch', 'return', 'sizeof'}
CONSTRUCTOR = re.compile(r'(?:bool|int|uint|half|float|double|dword)(?:[1-4](?:x[1-4])?)?\Z')
METHODS = set('Sample SampleBias SampleLevel SampleGrad SampleCmp SampleCmpLevelZero '
              'Load Gather GatherRed GatherGreen GatherBlue GatherAlpha GetDimensions '
              'Append RestartStrip'.split())


def clean_source(text):
    # Preserve offsets so extracted original bodies/hash remain authoritative.
    return re.sub(r'/\*.*?\*/|//[^\n]*|^[ \t]*#[^\n]*',
                  lambda m: re.sub(r'[^\n]', ' ', m[0]), text, flags=re.S | re.M)


def functions(text):
    clean = clean_source(text)
    signature = re.compile(
        r'^[ \t]*(?:(?:static|inline|precise|const)\s+)*'
        r'(?P<type>[A-Za-z_]\w*)\s+(?P<name>[A-Za-z_]\w*)\s*'
        r'\((?P<parameters>[^{};]*?)\)\s*(?::\s*[A-Za-z_]\w*)?\s*\{', re.M)
    found = {}
    end = 0
    for match in signature.finditer(clean):
        if match.start() < end or match['type'] in CONTROL or match['name'] in CONTROL:
            continue
        opening = match.end() - 1
        cursor, depth = opening + 1, 1
        while cursor < len(clean) and depth:
            depth += (clean[cursor] == '{') - (clean[cursor] == '}')
            cursor += 1
        if depth:
            raise ValueError('COMPILED_MATERIAL_FUNCTION_BODY_TRUNCATED:' + match['name'])
        end = cursor
        found.setdefault(match['name'], []).append(dict(
            signature=text[match.start():opening].strip(), body=text[opening:cursor],
            clean_body=clean[opening:cursor], return_type=match['type']))
    return found, set(re.findall(r'\bstruct\s+([A-Za-z_]\w*)', clean))


def source_function_closure(text, roots):
    """Traverse all reachable branches/overloads; never prune by guessed values."""
    table, structs = functions(text)
    pending, visited, gaps = list(roots), {}, []
    for name in roots:
        if name not in table:
            raise ValueError('COMPILED_MATERIAL_ENTRY_MISSING:' + name)
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        records = []
        for function in table[name]:
            calls, intrinsics, methods = set(), set(), set()
            for match in re.finditer(r'(?P<method>\.)?\b(?P<name>[A-Za-z_]\w*)\s*\(', function['clean_body']):
                call = match['name']
                if call in CONTROL or CONSTRUCTOR.fullmatch(call) or call in structs:
                    continue
                if match['method']:
                    if call not in METHODS:
                        gaps.append(dict(owner=name, reason='HLSL_RESOURCE_METHOD_UNASSESSED', actual=call))
                    else:
                        methods.add(call)
                elif call in table:
                    calls.add(call)
                    pending.append(call)
                elif call in INTRINSICS:
                    intrinsics.add(call)
                else:
                    gaps.append(dict(owner=name, reason='HLSL_FUNCTION_SOURCE_MISSING', actual=call))
            records.append(dict(signature=function['signature'],
                body_sha256=hashlib.sha256(function['body'].encode()).hexdigest(),
                callees=sorted(calls), intrinsics=sorted(intrinsics), resource_methods=sorted(methods)))
        visited[name] = records
    return dict(roots=roots, functions=visited, structs=sorted(structs), gaps=gaps,
                proof_credit=0, scope='EXACT_SOURCE_CALL_CLOSURE_NOT_EXECUTED_TRANSLATION')


def read_blob(directory, manifest, filename):
    row = manifest['cache_manifest'][filename]
    raw = gzip.decompress((directory / row['cache']).read_bytes())
    if len(raw) != row['bytes'] or hashlib.sha256(raw).hexdigest() != row['sha256']:
        raise ValueError('COMPILED_MATERIAL_SOURCE_CACHE_CHANGED:' + filename)
    return raw


def exact_variant_programs(directory, bases):
    """Join actual variant identity to output hash and retained USF source.

    All BasePass pixel policies/VFs are retained. An output hash shared across
    materials is legal; a candidate HLSL with matching type alone is not.
    """
    directory = Path(directory)
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    if manifest['missing_output_hashes']:
        raise ValueError('COMPILED_MATERIAL_OUTPUT_HASH_JOIN_INCOMPLETE')
    variants = {}
    for filename in manifest['cache_manifest']:
        if filename.startswith('materials/'):
            row = json.loads(read_blob(directory, manifest, filename))
            if row['base_material'] in bases:
                if (row['status'] != 'NATIVE_VARIANT_CAPTURED' or
                        not all(row[k] for k in ('map_present', 'map_finalized', 'map_successful'))):
                    raise ValueError('COMPILED_MATERIAL_NATIVE_VARIANT_INVALID')
                variants[row['path']] = row
    join = json.loads(read_blob(directory, manifest, 'selected_shader_debug_output_join.json'))
    programs, definitions, coverage = {}, {}, {path: [] for path in variants}
    for row in join['joins']:
        identities = [r for r in row['matched_shader_identities']
                      if r['material'] in variants and 'BasePassPS' in r['shader']['shader_type']]
        if not identities:
            continue
        for identity in identities:
            native = variants[identity['material']]
            if identity['shader'] not in native['shaders'] or identity['shader']['output_hash'].upper() != row['output_hash'].upper():
                raise ValueError('COMPILED_MATERIAL_VARIANT_OUTPUT_IDENTITY_CHANGED')
        sources = [f for f in row['files'] if f['retained'].endswith('.usf')]
        if not sources:
            raise ValueError('COMPILED_MATERIAL_BASEPASS_SOURCE_MISSING')
        for source in sources:
            raw = read_blob(directory, manifest, source['retained'])
            if hashlib.sha256(raw).hexdigest() != source['sha256']:
                raise ValueError('COMPILED_MATERIAL_RETAINED_SOURCE_IDENTITY_CHANGED')
            key = source['sha256']
            if key not in programs:
                # Opaque DefaultLit writes a GBuffer in BasePass; its direct
                # BxDF consumer is separate. Retain that exact source too,
                # without pretending it ran inside the material invocation.
                closure = source_function_closure(raw.decode(),
                    ['MainPS', 'CalcPixelMaterialInputs', 'DefaultLitBxDF'])
                # Hundreds of permutations share helper implementations.
                # Store each definition once, not a copy for every program.
                for name, records in closure['functions'].items():
                    refs = []
                    for record in records:
                        identity = digest(record)
                        definitions[identity] = record
                        refs.append(identity)
                    closure['functions'][name] = refs
                closure['structs_sha256'] = digest(closure.pop('structs'))
                programs[key] = dict(file=source['retained'], source_sha256=key,
                    output_hash=row['output_hash'], closure=closure,
                    shader_entry_closure='SOURCE_FUNCTIONS_JOINED' if not closure['gaps'] else 'UNASSESSED',
                    pixel_equivalence='NOT_TESTED')
            for identity in identities:
                coverage[identity['material']].append(dict(
                    shader={k:identity['shader'][k] for k in (
                        'vertex_factory','shader_type','permutation_id','shader_platform',
                        'output_hash','material_shader_map_hash')}, source_sha256=key,
                    base_material=variants[identity['material']]['base_material']))
    missing = [p for p, rows in coverage.items() if not rows]
    if missing:
        raise ValueError('COMPILED_MATERIAL_VARIANT_BASEPASS_UNJOINED:' + repr(missing))
    return dict(archive_sha256=manifest['archive_sha256'], source_programs=programs,
                shared_function_definitions=definitions,
                variants=coverage, proof_credit=0,
                gaps=[dict(source_sha256=h, **g) for h, p in programs.items() for g in p['closure']['gaps']])


def selected_material_packet(data, export_cache, index, source_root, instance_audit, graph_audit, shader_caches):
    """Validate all independent source graphs/variants before any proof credit."""
    import ue_stage2_material_instance_chain as mi
    from ue_source_behavior_cache import read_cached
    from ue_stage2_particle_material_completion_contract import material_graph, function_bindings
    import ue_stage2_particle_material_kernel_contract as kernel
    if (data['stage2_native_source_batch']['ue_commit'] != mi.UE_COMMIT or
            graph_audit['ue_commit'] != mi.UE_COMMIT or
            graph_audit['archive_sha256'] != mi.ARCHIVE):
        raise ValueError('COMPILED_MATERIAL_SOURCE_AUTHORITY_CHANGED')
    hashes = kernel.verify_sources(source_root/mi.UE_COMMIT)
    bases = {p for p, g in graph_audit['materials'].items()
             if g['material']['ShadingModel'] == 'MSM_DefaultLit'}
    graphs = {}
    for path in bases:
        filename = index['packages'][path.split('.')[0]]['file']
        saved = instance_audit['package_inputs'].get(filename)
        if (not saved or saved != instance_audit['original_package_verification'].get(filename) or
                hashlib.sha256((export_cache/filename).read_bytes()).hexdigest() != saved['cache_sha256']):
            raise ValueError('COMPILED_MATERIAL_ORIGINAL_GRAPH_AUTHORITY_CHANGED:' + path)
        graph = material_graph(read_cached(export_cache/filename), path)
        if graph != graph_audit['materials'][path]:
            raise ValueError('COMPILED_MATERIAL_AUTHORED_GRAPH_CHANGED:' + path)
        graphs[path] = graph
    nested = graph_audit['functions']
    for path, expected in nested.items():
        filename = index['packages'][path.split('.')[0]]['file']
        if filename not in graph_audit['verified_function_packages']:
            raise ValueError('COMPILED_MATERIAL_FUNCTION_AUTHORITY_MISSING')
        if material_graph(read_cached(export_cache/filename), path, function=True) != expected:
            raise ValueError('COMPILED_MATERIAL_FUNCTION_GRAPH_CHANGED:' + path)
    interfaces = function_bindings(graphs, nested)
    if interfaces['unassessed']:
        raise ValueError('COMPILED_MATERIAL_FUNCTION_GUID_JOIN_UNASSESSED')
    packets = [exact_variant_programs(directory, bases) for directory in shader_caches]
    gaps = [g for packet in packets for g in packet['gaps']]
    coverage = {base: [] for base in bases}
    for cache, packet in zip(shader_caches, packets):
        for path, variants in packet['variants'].items():
            base = variants[0]['base_material']
            coverage[base].append(dict(material=path, cache=str(cache),
                                      variants=variants, packet_sha256=digest(packet)))
    if any(not variants for variants in coverage.values()):
        raise ValueError('COMPILED_MATERIAL_BASE_VARIANTS_UNASSESSED')
    return dict(schema='SOLUM_EXACT_DEFAULTLIT_SOURCE_PROGRAMS_V1',
        commit=mi.UE_COMMIT, original_archive_sha256=mi.ARCHIVE,
        selected_graphs=graphs, nested_graphs=nested, function_interfaces=interfaces,
        source_hashes=hashes, packets=packets, family_variants=coverage, gaps=gaps,
        current_lighting_boundary={
            'translucent': 'Authored VolumetricNonDirectional: current position/offset -> inner/outer volume UVs -> current ambient volume samples and border lerp -> SH1 diffuse response. Source preprocessed BasePass policy determines cached/volumetric/skylight indirect and optional self-shadow branches; do not invent per-fragment direct specular when absent',
            'opaque_masked': 'Material normal/roughness/AO/diffuse/specular feed source GBuffer. BasePass indirect/emissive and mask/dither stay here; current direct DefaultLitBxDF is a separate consumer with exact source kernel, not an extra material invocation. Current world light/shadow/IBL integration inputs remain renderer-owned',
            'source_algorithms': 'All branches and overloads of selected generated CalcPixelMaterialInputs/MainPS/DefaultLitBxDF joined recursively to source definitions or explicitly listed HLSL language/resource intrinsics. Bodies remain in hash-validated exact output-hash caches; no type-only candidate HLSL used',
            'runtime_uniform_binding': 'Named authored graph/MI chain is canonical input binding. Flat Material_PreshaderBuffer indices are compiled source ports, not guessed editable parameter names; translator lowering must bind named source expressions or reconstruct the exact uniform expression contract',
            'not_proven': 'SOLUM lowering/uniform uploads, actual renderer policy selection, GPU execution, compositing, device image parity'},
        proof_credit=0, execution='NOT_TESTED', visual='NOT_TESTED')


def publish_selected_material_sources(data, packet, **source_inputs):
    """Source semantics only; publication refuses unresolved source functions."""
    from ue_stage2_status_ready import publish_version_proof, version_rule_proven
    import ue_stage2_material_instance_chain as mi
    version = '5.1.1-23901901 ++UE5+Release-5.1'
    if (packet['schema'] != 'SOLUM_EXACT_DEFAULTLIT_SOURCE_PROGRAMS_V1' or
            packet['commit'] != mi.UE_COMMIT or packet['original_archive_sha256'] != mi.ARCHIVE or
            packet['gaps']):
        raise ValueError('COMPILED_MATERIAL_SOURCE_CLOSURE_INCOMPLETE')
    if digest(selected_material_packet(data, **source_inputs)) != digest(packet):
        raise ValueError('COMPILED_MATERIAL_SOURCE_PACKET_CHANGED')
    prepared = []
    items = data['stage2_active_dependency_worklist']['items']
    for path, graph in packet['selected_graphs'].items():
        key = 'MATERIAL_CHAIN_OBJECT::'+path
        if version_rule_proven(items[key]['control']['version_proofs'].get(version, {})):
            continue
        rule = dict(
            inputs='Exact selected original graph, GUID-bound nested function interfaces, current VF/particle/vertex fields, resolved named MI parameters and source-compatible texture/scene/current lighting queries',
            defaults_overrides={'graph': graph, 'selected_source_variants': packet['family_variants'][path]},
            branch='Exact authored and generated source variants, all conditional branches/overloads retained. New static combinations require matching native cook/source closure; no silent extension from one sibling material or VF',
            ordering='Exact shader source function body dependencies and authored graph edges; current normal preparation before Fresnel/lighting; source masks/channels, implicit conversions and derivative sampling remain as compiled. No arbitrary node order or artistic remapping',
            time='Current source GameTime where authored; particle life/dynamic/SubUV fields where bound; temporal dither uses current view TAA state, not substituted lifetime noise',
            units='Native normalized UV/raw linear material color, UE source world/LWC/depth units, shader float/half casts. Resource sRGB/normal/linear decoding and sampling are preserved source intrinsics',
            space='Source VF UV/subUV/tangent and vertex/particle colors remain distinct. Decal projection uses current scene depth/world position, particle origin and instance inverse transform; Rocks bounding/local space and normal map are not world-space substitutes',
            rng='No new particle RNG. Exact source temporal-dither CustomExpression and current view sequence retained where authored',
            state='Read-only current material/VF/resource/view ports. No stale final RGB and no substituted fake current lighting',
            outputs='Exact authored material attributes plus explicit native current-light source consumer contract; not composited target pixels',
            side_effects='Source coverage/mask/depth and GBuffer/blend/fog/pre-exposure pass behavior remain distinct source operations, not a second VFX renderer',
            resource_binding={'graph_sha256':digest(graph), 'shared_packet_sha256':digest(packet),
                              'shared_packet_field':'stage2_warrior_defaultlit_source_programs_v1'},
            typed_external_inputs=packet['current_lighting_boundary'],
            proof_scope='SELECTED_AUTHORED_AND_NATIVE_SHADER_SOURCE_SEMANTICS_NOT_SOLUM_LOWERING_OR_RENDERER_PIXEL_PARITY',
            execution='NOT_TESTED', visual='NOT_TESTED')
        prepared.append((key, rule))
    data['stage2_warrior_defaultlit_source_programs_v1'] = packet
    for key, rule in prepared:
        publish_version_proof(data, key, version, rule,
            ['UE_COMMIT:'+mi.UE_COMMIT, 'ORIGINAL_ARCHIVE_SHA256:'+mi.ARCHIVE,
             'EXACT_SHADER_SOURCE_PROGRAM_PACKET_SHA256:'+digest(packet)],
            ['test_ue_stage2_compiled_material_semantics.py'], 'ue_stage2_exact_defaultlit_source_v1')
    return [k for k, _ in prepared]
