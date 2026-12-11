"""Source-only Unlit fixture: 26 reachable nodes, one disconnected constant.

The evaluator is a host value fixture, not a renderer or a translator override.
Caller supplies resolved current parameters, VF inputs and resource query.
"""
import hashlib
from ue_source_behavior_cache import read_cached
from ue_stage2_particle_material_completion_contract import material_graph
from ue_stage2_status_ready import digest, publish_version_proof
from ue_stage2_subuv_material_source_contract import depth_reference
import ue_stage2_particle_material_kernel_contract as kernel
import ue_stage2_material_instance_chain as mi

PATH = '/Game/Barbar/Materials/M_Unlit.M_Unlit'
VERSION = '5.1.1-23901901 ++UE5+Release-5.1'
GRAPH_SHA = '783941832d56eb11c884ab5c5164ea48818b56527071f07bea53eedd431063d3'
REMAP = 'Engine/Plugins/Interchange/Runtime/Source/Import/Private/MaterialX/MaterialExpressionRemap.cpp'
REMAP_SHA = '3a6f87902f7fbd1f894a70aae968acc57543b9cd86738725bac6c5107195c4fb'


def inspect(data, cache, index, source_root, audit):
    if data['stage2_native_source_batch']['ue_commit'] != mi.UE_COMMIT:
        raise ValueError('UNLIT_UV_SOURCE_VERSION_CHANGED')
    root = source_root / mi.UE_COMMIT
    hashes = kernel.verify_sources(root)
    if hashlib.sha256((root / REMAP).read_bytes()).hexdigest() != REMAP_SHA:
        raise ValueError('UNLIT_UV_REMAP_SOURCE_CHANGED')
    hashes[REMAP] = REMAP_SHA
    filename = index['packages'][PATH.split('.')[0]]['file']
    saved = audit['package_inputs'].get(filename)
    if (not saved or saved != audit['original_package_verification'].get(filename)
            or audit['archive_sha256'] != mi.ARCHIVE):
        raise ValueError('UNLIT_UV_ORIGINAL_AUTHORITY_MISSING')
    if hashlib.sha256((cache / filename).read_bytes()).hexdigest() != saved['cache_sha256']:
        raise ValueError('UNLIT_UV_COMPACT_PACKAGE_CHANGED')
    row = material_graph(read_cached(cache / filename), PATH)
    row.update(shader_runtime_parity='NOT_CERTIFIED')
    if digest(row) != GRAPH_SHA:
        raise ValueError('UNLIT_UV_SELECTED_GRAPH_CHANGED')
    return row, hashes


def evaluate(particle_color, vertex_alpha, dynamic_slots, compiled_mask,
             valid_mask, uv, ddx, ddy, uv_parameter, movement_parameter,
             debug_movement, depthfade, scene_depth, pixel_depth, mobile,
             texture_query, factory='NIAGARA'):
    if type(debug_movement) is not bool:
        raise ValueError('UNLIT_UV_RESOLVED_STATIC_BOOL_REQUIRED')
    # Only selected branch is compiled/evaluated. Dormant input is not read.
    if debug_movement:
        movement = movement_parameter
    else:
        movement = kernel.dynamic_parameter(factory, 0, compiled_mask, valid_mask,
            dynamic_slots, (1.,1.,1.,1.))[0]
    # Native Remap: TargetLow + (Input-InputLow) * (TargetDelta/InputDelta).
    # Exact saved defaults: -0.5 / +0.5 -> 1 / 0. Not clamped.
    remapped = 1. + (movement - (-.5)) * ((0. - 1.) / (.5 - (-.5)))
    sampled_uv = (uv[0]*uv_parameter[2] + (uv[0]+uv_parameter[0]),
                  uv[1]*uv_parameter[3] + (uv[1]+remapped))
    footprint = tuple(tuple(x[i]*uv_parameter[i+2] + x[i] for i in range(2))
                      for x in (ddx,ddy))
    sample = kernel.color_texture_lookup(texture_query(sampled_uv,*footprint))
    fade = depth_reference(1.,depthfade,scene_depth,pixel_depth,mobile)
    # Preserve authored multiply order, including the UV0.G factor; no clamp.
    alpha = (((particle_color[3]*sample[3])*fade)*(uv[1]*2.))*vertex_alpha
    return dict(emissive=tuple(particle_color[i]*sample[i] for i in range(3)),
                opacity=alpha, sampled_uv=sampled_uv)


def source_rule(row):
    return dict(
        inputs='Hash-bound26reachable nodes including InterchangeRemap; one disconnected constant excluded. Resolved typed Texture/UV/Movement/Depthfade and static DebugMovement parameters, VF UV0/footprint/ParticleColor/VertexColor.a/dynamic masks, source linear depths',
        defaults_overrides='Texture=T_trail_soft_01;UV=(1,1,1,1);Movement0;Depthfade0;DebugMovementFalse. Dynamic0 defaultones. MI first-valid parameter resolution is separate already-proven chain. Remap InputLow=-.5 InputHigh=.5 TargetLow1 TargetHigh0',
        branch='StaticBoolParameter compiles first matching resolved StaticParameters ParameterInfo else authoredFalse; StaticSwitch selects A Movement whenTrue, B Dynamic0.R whenFalse. Failed/nonstatic bool rejects; no runtime blend of both branches. Dynamic VF mask rules retained',
        ordering='movement=DebugMovement?Movement:Dynamic0.R; remap=1+(movement+.5)*(-1/1). textureUV=(uv0*UV.ba)+(uv0+(UV.r,remap)); color=ParticleColor.rgb*sample.rgb. alpha=((ParticleColor.a*sample.a)*DepthFade)*(uv0.g*2)*VertexColor.a',
        time='Current material invocation; movement is supplied scalar or current dynamic input, not material-owned clock. No synthetic scrolling/flicker. Uniform parameters/static branch compile ownership separate',
        units='Normalized UV and source linear depth units; raw LinearColor. Remap and uv0.g*2 are NOT clamped; opacity graph value can exceed1 before downstream material saturation',
        space='VF UV0 and vertex/particle color. Footprint scales through multiply then add: ddxUV=ddx*UV.ba+ddx and likewise ddy; analytic dynamic/uniform parameter offsets are zero-derivative source chunks. No screen/world remapping',
        rng='No material RNG',
        state='Read-only current inputs and Texture resource; compiled static selected branch, no own phase state or cached RGB',
        outputs='Emissive=particleRGB*textureRGB. Opacity=authored alpha chain including DepthFade, UV vertical weighting and VertexColor alpha; no geometry/position output',
        side_effects='Compiler marks UV/vertex/particle/dynamic usage; resource queries only; no spawn/owner activation',
        resource_binding='TextureParameter2D named Texture, SAMPLERTYPE_Color, SSM_FromTextureAsset, TMVM_None, automatic view bias authoredTrue. Color lookup identity after sampler decode; mip/Grad/current featurelevel/view bias follow same verified translator source as Lava, not hardcoded bilinear/mip0',
        typed_external_inputs='Resolved parameter values and compile static set with exact ParameterInfo; actual VF color/UV/valid masks, current scene/pixel depth and featurelevel, source-compatible Texture query with address/filter/sRGB/mips/viewbias. Selectedshader/VF/cook/execution remain independent',
        selected_graph=row,
        depth_formula='d=max(Depthfade,.00001);p=mobile?min(pixelDepth,65500-d):pixelDepth;fade=saturate((sceneDepth-p)/d);InOpacity default1',
        surface_policy='Authored MD_Surface/BLEND_Translucent/MSM_Unlit/TwoSidedTrue. MI property overrides, blend/fog/post/pass remain separately owned; graph values do not certify raster output',
        proof_scope='AUTHORED_MATERIAL_GRAPH_SOURCE_NOT_SELECTED_SHADER_OR_TARGET_EXECUTION',
        execution='NOT_TESTED')


def publish(data, row, hashes):
    refs=['UE_COMMIT:'+mi.UE_COMMIT,'ORIGINAL_ARCHIVE_SHA256:'+mi.ARCHIVE,
          'SELECTED_GRAPH_SHA256:'+GRAPH_SHA]
    refs += [path+':sha256='+sha for path,sha in hashes.items()]
    return publish_version_proof(data,'MATERIAL_CHAIN_OBJECT::'+PATH,VERSION,
        source_rule(row),refs,['test_stage2_unlit_uv_material_source_contract.py'],
        'ue_stage2_unlit_uv_material_source_v1')
