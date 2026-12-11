"""Exact saved Lava material as regression fixture of common source kernels.

Authored graph source contract only. Not a production effect-name branch and
not a claim of selected shader, real resource binding or visual parity.
"""
import hashlib
from ue_source_behavior_cache import read_cached
from ue_stage2_particle_material_completion_contract import material_graph
from ue_stage2_status_ready import digest, publish_version_proof
import ue_stage2_particle_material_kernel_contract as kernel
import ue_stage2_material_instance_chain as mi

PATH = '/Game/Barbar/Materials/M_Lava.M_Lava'
VERSION = '5.1.1-23901901 ++UE5+Release-5.1'
GRAPH_SHA = 'd40094e8fff2984ddb16f1b4c29d40a065ee4ae75caf2a481791033bc2604cdc'


def inspect(data, cache, index, source_root, audit):
    if data['stage2_native_source_batch']['ue_commit'] != mi.UE_COMMIT:
        raise ValueError('LAVA_SOURCE_VERSION_CHANGED')
    hashes = kernel.verify_sources(source_root / mi.UE_COMMIT)
    filename = index['packages'][PATH.split('.')[0]]['file']
    saved = audit['package_inputs'].get(filename)
    original = audit['original_package_verification'].get(filename)
    if not saved or saved != original or audit['archive_sha256'] != mi.ARCHIVE:
        raise ValueError('LAVA_ORIGINAL_PACKAGE_AUTHORITY_MISSING')
    if hashlib.sha256((cache / filename).read_bytes()).hexdigest() != saved['cache_sha256']:
        raise ValueError('LAVA_COMPACT_PACKAGE_CHANGED')
    row = material_graph(read_cached(cache / filename), PATH)
    row.update(shader_runtime_parity='NOT_CERTIFIED')
    if digest(row) != GRAPH_SHA:
        raise ValueError('LAVA_SELECTED_GRAPH_CHANGED')
    return row, hashes


def evaluate(particle_color, dynamic_slots, compiled_mask, valid_mask,
             uv, ddx, ddy, texture_query, factory='NIAGARA'):
    """Source graph value evaluation with an explicitly supplied texture query.

Query receives tiled UV plus derivatives and returns ALREADY sampled/decoded
float4. This function does not simulate GPU filtering or choose a permutation.
"""
    dynamic = kernel.dynamic_parameter(factory, 0, compiled_mask, valid_mask,
                                       dynamic_slots, (1., 1., 1., 1.))
    coords = kernel.tiled_uv(uv, ddx, ddy, (2.5, 2.5))
    sample = kernel.color_texture_lookup(texture_query(*coords))
    mask = kernel.material_if(dynamic[0], sample[0], 0., 0., 1., 0.)
    return dict(emissive=tuple(particle_color[:3]), opacity=mask, opacity_mask=mask)


def source_rule(row):
    return dict(
        inputs='Exact saved selected EditorOnlyData seven reachable nodes; current VF particle color, dynamic slot0/compile-mask/valid-mask, UV0 and footprint, texture2D current source query; graph digest bound',
        defaults_overrides='DynamicParameter0 defaults(1,1,1,1); Constant4=0 Constant5=1; UV0 tiling2.5/2.5 no unmirror; If threshold0. Authored scalar dissolve and Constant3Vector are disconnected. MI base-property overrides remain separate first-valid chain contract',
        branch='DynamicParameter Niagara requires compile AND runtime mask bit0; otherwise default. Legacy particle index0 differs. If dynamic.R < sampled.R yields1 else0, including equality0. No authored static-switch nodes',
        ordering='VF UV0/derivatives multiplied2.5 -> texture query/color lookup -> sampled R; DynamicParameter.R -> If -> both Opacity and OpacityMask. ParticleColor.rgb independently -> EmissiveColor',
        time='Current shading invocation only; no timer/cache/RNG. Dissolve evolution comes from current VF dynamic channel, not scalar name or invented fade',
        units='UV normalized source texture coordinates; color raw current particle RGB; mask dimensionless. ProcessMaterialColorTextureLookup is identity after resource sampling, not an extra gamma operation',
        space='Renderer-provided mesh UV0 footprint/current VF attributes; geometry, transform and raster coverage owned by renderer. No generated world projection',
        rng='No RNG in material graph; texture is deterministic supplied resource query',
        state='Read-only inputs/resources; stateless graph. Actual shader permutation/VF/resource identity and blending/pass remain independent requirements',
        outputs='Emissive=ParticleColor.rgb, Opacity=OpacityMask=(dynamic0.R<textureR?1:0). Analytic If branch outputs constants therefore zero derivatives; output does not use particle alpha',
        side_effects='Native compile marks particle color/dynamic mask/UV use and one texture sample. No particle birth, activation or mutation',
        resource_binding='Authored Texture2D T_tiling_noise_001, SAMPLERTYPE_Color, SSM_FromTextureAsset, TMVM_None, AutomaticViewMipBias=True. Translator disables auto bias belowSM5/nonpixel; permitted surface2D pixel path can apply view bias; analytic valid UV emits Grad. Actual sRGB/address/filter/mips supplied by texture sampler, not guessed',
        typed_external_inputs='Current VF float4 ParticleColor/DynamicParameter with compiled and valid masks; UV0/DDX/DDY; source-compatible sampled texture query including current featurelevel/view mip bias. Shader/cook selection and GPU query values not certified by this rule',
        selected_graph=row,
        surface_policy='Authored MD_Surface/BLEND_Masked/MSM_Unlit/TwoSidedFalse/clip0.3333; current MI overrides separately resolved. Raster coverage/forward MSAA/dither permutations are NOT declared equivalent by evaluating graph values',
        proof_scope='AUTHORED_MATERIAL_GRAPH_SOURCE_NOT_SELECTED_SHADER_OR_TARGET_EXECUTION',
        execution='NOT_TESTED')


def publish(data, row, hashes):
    refs = ['UE_COMMIT:'+mi.UE_COMMIT, 'ORIGINAL_ARCHIVE_SHA256:'+mi.ARCHIVE,
            'SELECTED_GRAPH_SHA256:'+GRAPH_SHA]
    refs += [path+':sha256='+sha for path, sha in hashes.items()]
    return publish_version_proof(data, 'MATERIAL_CHAIN_OBJECT::'+PATH, VERSION,
        source_rule(row), refs, ['test_stage2_lava_material_source_contract.py',
        'test_stage2_particle_material_kernel_contract.py'], 'ue_stage2_lava_material_source_v1')
