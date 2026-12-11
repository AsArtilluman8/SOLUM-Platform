"""Source-derived particle/SubUV/depth-fade graph contract, not target shading parity."""
import hashlib
import json
import re
from pathlib import Path

from ue_source_behavior_cache import props, read_cached
from ue_source_resource_inventory import references
import ue_stage2_material_instance_chain as mi
from ue_stage2_status_ready import publish_version_proof

VERSION = '5.1.1-23901901 ++UE5+Release-5.1'
BASES = {
 '/Game/Barbar/Materials/M_Unlit_FB.M_Unlit_FB': 'd3189e48934b496a79ed9f388e0763f1003f719def92d199b1a444813c4a87a2',
 '/Game/Barbar/Materials/Smoke/M_Smoke_fb.M_Smoke_fb': 'be7d56bcbde1c7ce4648109e46f69350df395ff7fd570cc092cbf484206045aa',
}
SOURCE = {
 'MaterialExpressions.cpp': 'c8b673a2d95329bbaa5f0218cceb3282947893707057ce418f0cc8f41b678d13',
 'HLSLMaterialTranslator.cpp': 'a1be0ed7d57acecba53c39b4414276579fc1185bd7e2113141aa1d7094a8d9cd',
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def graph(document, path):
    objects = {o['path']: o for o in document['objects']}
    material = props(objects[path])
    links = references(material['EditorOnlyData'])
    if len(links) != 1 or objects[links[0]]['class'] != '/Script/Engine.MaterialEditorOnlyData':
        raise ValueError('MATERIAL_SELECTED_EDITOR_OWNER_MISSING')
    editor = props(objects[links[0]])
    nodes = {p: props(o) for p, o in objects.items()
             if o['class'].startswith('/Script/Engine.MaterialExpression')}
    if digest(dict(material=material, editor=editor, nodes=nodes)) != BASES[path]:
        raise ValueError('MATERIAL_SOURCE_GRAPH_CHANGED')
    allowed = {'MaterialExpressionMultiply', 'MaterialExpressionParticleColor',
               'MaterialExpressionScalarParameter', 'MaterialExpressionDepthFade',
               'MaterialExpressionTextureSampleParameterSubUV'}
    if len(nodes) != 7 or any(objects[p]['class'].split('.')[-1] not in allowed for p in nodes):
        raise ValueError('MATERIAL_OPERATION_UNASSESSED')
    for p in nodes:
        suffix = re.fullmatch(r'(MaterialExpression\w+)_[0-9]+', p.split(':')[-1])
        if not suffix or objects[p]['class'] != '/Script/Engine.'+suffix[1]:
            raise ValueError('MATERIAL_NODE_CLASS_JOIN_CHANGED')
    return dict(material=material, editor=editor, nodes=nodes, editor_owner=links[0])


def depth_reference(opacity, distance, scene_depth, pixel_depth, mobile):
    d = max(distance, .00001)
    p = min(pixel_depth, 65500. - d) if mobile else pixel_depth
    return opacity * max(0., min(1., (scene_depth-p)/d))


def inspect(data, cache, index, source_root, audit):
    if data['stage2_native_source_batch']['ue_commit'] != mi.UE_COMMIT:
        raise ValueError('MATERIAL_SOURCE_VERSION_CHANGED')
    source = source_root / mi.UE_COMMIT / 'Engine/Source/Runtime/Engine/Private/Materials'
    for filename, expected in SOURCE.items():
        if hashlib.sha256((source/filename).read_bytes()).hexdigest() != expected:
            raise ValueError('MATERIAL_SOURCE_HASH_CHANGED')
    expression = (source/'MaterialExpressions.cpp').read_text()
    translator = (source/'HLSLMaterialTranslator.cpp').read_text()
    if any(text not in expression for text in (
        'return Compiler->ParticleColor();', 'return Compiler->Mul(Arg1, Arg2);',
        'Compiler->TextureParameter(ParameterName, Texture, SamplerType)',
        'OpacityDefault = 1.0f;', 'FadeDistanceDefault = 100.0f;',
        'Compiler->GetFeatureLevel() <= ERHIFeatureLevel::ES3_1',
        'Compiler->Constant(65500.f)', 'Compiler->Constant(UE_DELTA)')) or any(
        text not in translator for text in (
            'Parameters.Particle.SubUVCoords[0].xy',
            'Parameters.Particle.SubUVCoords[1].xy', 'Parameters.Particle.SubUVLerp')):
        raise ValueError('MATERIAL_SOURCE_KERNEL_CHANGED')
    rows = {}
    for path in BASES:
        filename = index['packages'][path.split('.')[0]]['file']
        original = audit['original_package_verification'].get(filename)
        saved = audit['package_inputs'].get(filename)
        if not original or not saved or hashlib.sha256((cache/filename).read_bytes()).hexdigest() != saved['cache_sha256']:
            raise ValueError('MATERIAL_ORIGINAL_PACKAGE_AUTHORITY_MISSING')
        rows[path] = graph(read_cached(cache/filename), path)
    return rows


def source_rule(row):
    unlit = row['material']['ShadingModel'] == 'MSM_Unlit'
    return {
      'inputs': 'Exact source Material/selected EditorOnlyData graph, particle float4 color, two SubUV coordinates/lerp, typed Texture parameter and Depthfade scalar, current linear scene/pixel depths and ES feature level',
      'defaults_overrides': 'Saved seven-node graph below, scalar default0; DepthFade InOpacity disconnected uses1. Parent MI first-valid overrides resolved independently. SubUV bBlend savedTrue; unconnected Coordinates are ignored by this native expression, not default UV0',
      'branch': 'TextureIsValid and VerifySamplerType reject mismatched resources. SubUV requires Pixel/Compute frequency; bBlend selects two texture reads vs one. DepthFade mobile clamp only featurelevel<=ES3_1. This is not a guessed Android-device featurelevel',
      'ordering': 'TextureParameter sampler → Source ParticleSubUV texture samples → lerp with current VF SubUVLerp. Multiply0 color.rgb*sample.rgb; Multiply1 color.a*sample.a; Multiply2 alpha product*DepthFade. Scalar parameter feeds fade distance, not emissive intensity',
      'time': 'Current particle attributes and renderer SubUV inputs on each shading invocation; no own timer, synthesized flicker or cached final RGB',
      'units': 'Depth inputs/distance in matching UE linear depth units; raw LinearColor and sampler color decoding; no arbitrary exposure or gamma applied by graph',
      'space': 'VF provides both atlas coordinates; current scene/pixel depth relation; no guessed mesh UV or projector position',
      'rng': 'No RNG',
      'state': 'Read-only current material query and sampled resources. Exact shader compile, actual VF binding and runtime resource identity remain independent requirements',
      'outputs': ('EmissiveColor=color.rgb*sample.rgb, Opacity=color.a*sample.a*fade; unlit source translucent two-sided material' if unlit else 'BaseColor=color.rgb*sample.rgb, Opacity=color.a*sample.a*fade; DefaultLit source requires separately resolved current lighting, not emissive substitution'),
      'side_effects': 'Native compile marks particle-color/SubUV usage; no particle birth, world state or resource mutation',
      'resource_binding': 'Texture parameter/default object and sampler type, actual SRGB/mips/address state remain independent renderer-resource contract. SubUV samples VF coords0 and1, not self-computed frame tiles. Exact compiled shader/cook identity independently required',
      'typed_external_inputs': 'Current VF particle color/SubUV values, initialized Texture sampler with correct color decoding/LOD, current linear scene/pixel depth, material query overrides and source featurelevel; no input values invented',
      'depth_formula': 'd=max(Depthfade,UE_DELTA=0.00001); p=mobile?min(pixelDepth,65500-d):pixelDepth; fade=saturate((sceneDepth-p)/d). InOpacityDefault1 multiplies fade; final opacity remains alpha product*fade',
      'selected_graph': row,
      'surface_policy': 'Authored MD_Surface/BLEND_Translucent/TwoSided=True/depth-test enabled/MTP_AfterDOF and current material overrides retained; lighting/fog/blend/pass behavior must not be inferred from the seven expression kernels alone',
      'proof_scope': 'AUTHORED_PARTICLE_MATERIAL_GRAPH_SOURCE_NOT_TARGET_SHADER_EXECUTION',
      'execution': 'NOT_TESTED',
    }


def publish_unlit(data, rows):
    # DefaultLit master stays open: understanding its base-color graph does not close lighting.
    for path, row in rows.items():
        if row['material']['ShadingModel'] != 'MSM_Unlit':
            continue
        key = 'MATERIAL_CHAIN_OBJECT::'+path
        refs = ['UE_COMMIT:'+mi.UE_COMMIT, 'ORIGINAL_ARCHIVE_SHA256:'+mi.ARCHIVE,
                'SELECTED_GRAPH_SHA256:'+BASES[path]]
        refs += [filename+':sha256='+sha for filename, sha in SOURCE.items()]
        publish_version_proof(data, key, VERSION, source_rule(row), refs,
                              ['test_ue_stage2_subuv_material_source_contract.py'],
                              'ue_stage2_particle_material_source_v1')
    return data
