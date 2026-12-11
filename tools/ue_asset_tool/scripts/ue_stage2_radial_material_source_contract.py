"""Source-only radial-distance material closure; no renderer or pixel parity.

Function outputs are selected by their saved GUID/ordinal. The unused angle
branch is not executed just because it exists in the exported function graph.
"""
import hashlib
import json
import math

from ue_source_behavior_cache import read_cached
from ue_stage2_particle_material_completion_contract import material_graph
from ue_stage2_status_ready import digest, publish_version_proof
import ue_stage2_particle_material_kernel_contract as kernel
import ue_stage2_material_instance_chain as mi

VERSION = '5.1.1-23901901 ++UE5+Release-5.1'
PATH = '/Game/Barbar/Materials/ShockWaveEnergy/M_Refraction.M_Refraction'
RADIAL = '/Engine/Functions/Engine_MaterialFunctions02/Utility/VectorToRadialValue.VectorToRadialValue'
GRAPHS = {
    PATH: '55b7d103d98c6384edf3679811edd0ce38908bab59b6805ea86f872c574f3769',
    RADIAL: '1eba8e1e5fcaf27dae97a24f343969eaf47aba88e41073a179302e6eeeda4e76',
}


def inspect(data, cache, index, source_root, audit):
    if data['stage2_native_source_batch']['ue_commit'] != mi.UE_COMMIT:
        raise ValueError('RADIAL_MATERIAL_SOURCE_VERSION_CHANGED')
    root = source_root / mi.UE_COMMIT
    hashes = kernel.verify_sources(root)
    hashes.update(kernel.verify_curve_atlas_sources(root))
    # Reuse the prior bounded raw-archive verification of engine function
    # packages, which are not part of the material-instance package inventory.
    function_audit = json.loads((cache.parent / 'stage2_particle_material_dependency_audit.json').read_bytes())
    rows = {}
    for path, expected in GRAPHS.items():
        filename = index['packages'][path.split('.')[0]]['file']
        saved = audit['package_inputs'].get(filename)
        raw_hash = hashlib.sha256((cache / filename).read_bytes()).hexdigest()
        if path == RADIAL:
            valid = (function_audit['archive_sha256'] == mi.ARCHIVE
                     and function_audit['ue_commit'] == mi.UE_COMMIT
                     and filename in function_audit['verified_function_packages']
                     and digest(function_audit['functions'][path]) == expected
                     and raw_hash == '2788ffd5b48daa064ae3dc0a3c4887ff80141a45ee1d7e774a5ddec27ed9eee2')
        else:
            valid = (saved and saved == audit['original_package_verification'].get(filename)
                     and audit['archive_sha256'] == mi.ARCHIVE and raw_hash == saved['cache_sha256'])
        if not valid:
            raise ValueError('RADIAL_MATERIAL_ORIGINAL_PACKAGE_CHANGED:' + path)
        row = material_graph(read_cached(cache / filename), path, function=path == RADIAL)
        if digest(row) != expected:
            raise ValueError('RADIAL_MATERIAL_SELECTED_GRAPH_CHANGED:' + path)
        rows[path] = row
    body = (root / 'Engine/Source/Runtime/Engine/Private/Materials/MaterialExpressions.cpp').read_text()
    if any(x not in body for x in (
            'MaterialFunction->Compile(Compiler, FunctionOutputs[OutputIndex])',
            'ExpressionResult = CompilePreviewValue(Compiler);',
            'ExpressionResult = Compiler->ValidCast(ExpressionResult, ResultType);',
            'return Compiler->SquareRoot(Input.Compile(Compiler));')):
        raise ValueError('RADIAL_MATERIAL_FUNCTION_COMPILE_RULE_CHANGED')
    return rows, hashes


def distance_reference(uv):
    """Exact selected Linear Distance expression, finite value fixture only."""
    v = tuple(2. * c - 1. for c in uv)
    return math.sqrt(v[0] * v[0] + v[1] * v[1])


def evaluate(*, uv, particle_color, refraction_parameter, dynamic_slots,
             compiled_mask, valid_mask, resolved_atlas_row, atlas_height, atlas_query):
    distance = distance_reference(uv)
    sample_uv = kernel.curve_atlas_uv(distance, resolved_atlas_row, atlas_height)
    mask = atlas_query(sample_uv)[0]
    dynamic = kernel.dynamic_parameter('NIAGARA', 0, compiled_mask, valid_mask,
                                       dynamic_slots, (1., 1., 1., 1.))
    opacity = particle_color[3] * mask
    response = opacity * (refraction_parameter[3] * dynamic[0])
    return dict(distance=distance, sample_uv=sample_uv,
                emissive=tuple(c * mask for c in particle_color[:3]), opacity=opacity,
                normal=tuple(refraction_parameter[:3]),
                refraction=1. * (1. - response) + 1.05 * response)


def source_rule(rows):
    return dict(
        inputs='Exact10node authored graph and exact nested VectorToRadialValue source; current VF UV0/ParticleColor/Dynamic0 masks, resolved Refraction float4, atlas identity/row/height and source-compatible sample',
        defaults_overrides='Refraction=(0,0,0,0);Dynamic0 defaults ones;CurveMask default curve CurveRefraction in CurveAtlas. Saved scalar row3 is not authoritative over actual ordered atlas identity or MI scalar override. Unconnected Vector input uses connected Preview UV0*2-1, not PreviewValue(1,1)',
        branch='Compile selected function output ordinal2 joined GUID98AC11FC46ECEDC0D53818A07F4C8CED Linear Distance. Angle atan2/frac and Swizzle branch are not dependencies of this output. Dynamic compiled+valid mask chooses input or authored ones',
        ordering='v=(2*UV0)-1;distance=sqrt(v.x*v.x+v.y*v.y);atlasUV=(distance,(resolvedRow+.5)/actualHeight);mask=atlasSample.RED;Emissive=ParticleColor.rgb*mask;Opacity=ParticleColor.a*mask;Normal=Refraction.rgb;IndexOfRefraction=lerp(1,1.05,Opacity*(Refraction.a*Dynamic0.R))',
        time='No own time or phase clock; caller supplies current particle fields on each invocation',
        units='Normalized UV, raw linear color and unclamped index response. Distance is not saturated to1; source atlas sampler owns addressing. No alpha-channel mask substitution',
        space='Current VF UV0 and tangent-space material normal; nested Preview remains same VF space. Derivatives pass through selected source sqrt/arithmetic and atlas sampling, not guessed mip0',
        rng='No material RNG', state='Read-only current VF/resources and resolved uniform/static parameters; no cached final RGB',
        outputs='Unlit emissive, opacity, normal and refraction graph outputs; not composited pixel',
        side_effects='Compiler records current VF/dynamic/texture requirements; no spawn or actor mutation',
        resource_binding={'selected_graphs': rows, 'atlas_sampler': 'Source curve-atlas parameter compile/binding; actual resource color decode/filter/mips/address and current query remain typed ports'},
        typed_external_inputs='Actual VF UV0+footprint/color/dynamic validity; source-compatible atlas sample, ordered curve identities/actual height/resolved scalar override and Refraction uniform. Selected shader/cook and current blend/refraction/fog scene pass are independent renderer contracts',
        surface_policy='MD_Surface/BLEND_Additive/MSM_Unlit/TwoSidedFalse/depthtestenabled/RM_IndexOfRefraction; additive material does not become a generic alpha billboard',
        proof_scope='AUTHORED_SELECTED_MATERIAL_GRAPH_NOT_RENDERER_OR_PIXEL_PARITY',
        execution='NOT_TESTED', visual='NOT_TESTED')


def publish(data, rows, hashes):
    if set(rows) != set(GRAPHS) or any(digest(rows[k]) != v for k, v in GRAPHS.items()):
        raise ValueError('RADIAL_MATERIAL_PUBLISH_GRAPH_CHANGED')
    refs = ['UE_COMMIT:' + mi.UE_COMMIT, 'ORIGINAL_ARCHIVE_SHA256:' + mi.ARCHIVE]
    refs += [p + ':sha256=' + h for p, h in hashes.items()]
    refs += ['SELECTED_GRAPH_SHA256:' + h for h in GRAPHS.values()]
    publish_version_proof(data, 'MATERIAL_CHAIN_OBJECT::' + PATH, VERSION, source_rule(rows), refs,
                          ['test_ue_stage2_radial_material_source_contract.py'],
                          'ue_stage2_radial_material_source_v1')
