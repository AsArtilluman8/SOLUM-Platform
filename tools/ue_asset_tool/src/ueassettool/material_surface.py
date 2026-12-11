"""Compose an imported emissive function into the existing gltfio PBR material.

Surface authoring deliberately does NOT apply a translucent particle's depth
fade/opacity to the opaque receiver. Only the selected emissive closure is used;
the original particle material remains unchanged and separately executable.
"""
import hashlib
import re

from .errors import UEAssetError


SURFACE_FUNCTION_CONTRACT = 'solum.surface-emissive-function/v1'


def compose_surface_overlay(base_template,kernel):
    """Separate additive pass on shared source buffers; SOURCE material untouched."""
    composed=compose_surface_function(base_template,kernel,
        absent_base_textures=('emissiveMap','clearCoatNormalMap'))
    shader=composed.pop('shader')
    start=shader.index('if (materialParams.vfxSurfaceWeight > 0.0) {')
    finish=shader.index('material.emissive.rgb +=',start)
    # Reuse the same validated input declarations and source SSA body, not a
    # second handwritten material approximation. No PBR/base texture sampling.
    body=shader[start:finish]
    expression,width=kernel['outputs']['EmissiveColor']
    if width==1:expression='vec3('+expression+')'
    if 'Opacity' in kernel['outputs']:
        expression='('+expression+') * clamp('+kernel['outputs']['Opacity'][0]+',0.0,1.0)'
    params=[]
    for binding in composed['bindings']:
        params.append('{ type : '+binding['type']+', name : '+binding['name']+' }')
    overlay=('material { name : source_surface_overlay, shadingModel : unlit, blending : add, '
        'doubleSided : false, culling : back, depthWrite : false, '
        'requires : [ uv0, color, tangents ], parameters : ['+','.join(params)+'] }\n'
        'fragment { void material(inout MaterialInputs material) { prepareMaterial(material); '
        'material.baseColor = vec4(0.0);\n'+body+'material.baseColor = vec4(('+expression+
        ') * materialParams.vfxSurfaceWeight, 1.0);\n} } }\n')
    composed.update(shader=overlay,geometry_policy='SOURCE_SHARED_BUFFERS_SKIN_ATTACHED_TO_SOURCE_INSTANCE',
                    output_policy='SEPARATE_ADDITIVE_PASS_SOURCE_MATERIAL_UNCHANGED')
    return composed


def compose_surface_function(base_template, kernel, *, blending='opaque', two_sided=False,
                             absent_base_textures=()):
    if (kernel.get('status')!='LOWERED_HOST_ONLY' or kernel.get('shader_stage')!='fragment'
            or 'EmissiveColor' not in kernel.get('outputs',{})
            or set(kernel.get('outputs',{}))-{'EmissiveColor','Opacity'}
            or kernel.get('vertex_kernel') or not kernel.get('source_engine','').startswith('5.1.')):
        raise UEAssetError('SURFACE_REQUIRES_SELECTED_EMISSIVE_CLOSURE')
    if blending not in ('opaque','masked') or type(two_sided) is not bool:
        raise UEAssetError('SURFACE_BASE_VARIANT_UNSUPPORTED')
    if base_template.count('${CUSTOM_FRAGMENT}')!=1 or base_template.count('${CUSTOM_PARAMS}')!=1:
        raise UEAssetError('SURFACE_BASE_EXTENSION_POINT_NOT_UNIQUE')
    # These are SOURCE MaterialKey feature decisions, not quality reductions.
    # Keep factors and all authored textures. The provider must reject a key
    # that actually uses one of these channels, and retain its SOURCE material.
    optional={'emissiveMap':('emissiveIndex','hasEmissiveTexture'),
              'clearCoatNormalMap':('clearCoatNormalIndex','hasClearCoatNormalTexture')}
    if len(set(absent_base_textures))!=len(absent_base_textures) or set(absent_base_textures)-set(optional):
        raise UEAssetError('SURFACE_ABSENT_TEXTURE_FEATURE_INVALID')
    # Supported input domain is explicitly the target's OWN material surface.
    # Scene depth, arbitrary particle positions, SubUV and WPO require a
    # different producer; never supply guessed zero values to these inputs.
    supported={'sourceUv0','meshColor','particleColor','gameTime','realTime',
               'sourcePixelNormalWS','sourceCameraVectorWS','validatedSamplers',
               'dynamic0','dynamic1','dynamic2','dynamic3'}
    required=set(kernel.get('required_inputs',[]))
    if required-supported:
        raise UEAssetError('SURFACE_INPUT_PRODUCER_REQUIRED:'+','.join(sorted(required-supported)))
    params=['{ type : float, name : vfxSurfaceWeight }']
    bindings=[dict(name='vfxSurfaceWeight',type='float',initial=0.)]
    declarations=[]
    for resource in kernel.get('resources',[]):
        name=resource['parameter']
        if not re.fullmatch(r'tex[0-7]',name):
            raise UEAssetError('SURFACE_SAMPLER_NAME_INVALID')
        params.append('{ type : sampler2d, name : '+name+' }')
        bindings.append(dict(name=name,type='sampler2d',source=resource))
    for name in ('gameTime','realTime'):
        if name in required:
            params.append('{ type : float, name : vfxSurface_'+name+' }')
            declarations.append('highp float '+name+' = materialParams.vfxSurface_'+name+';')
            bindings.append(dict(name='vfxSurface_'+name,type='float',producer='CURRENT_SCENE_CLOCK'))
    if 'particleColor' in required:
        params.append('{ type : float4, name : vfxSurfaceColor }')
        declarations.append('highp vec4 particleColor = materialParams.vfxSurfaceColor;')
        bindings.append(dict(name='vfxSurfaceColor',type='float4',producer='CURRENT_MATERIAL_FUNCTION_INPUT'))
    if 'sourceUv0' in required:declarations.append('highp vec2 sourceUv0 = getUV0();')
    if 'meshColor' in required:declarations.append('highp vec4 meshColor = getColor();')
    if 'sourcePixelNormalWS' in required:
        declarations += ['highp vec3 surfaceNormalWS = getWorldGeometricNormalVector();',
            'highp vec3 sourcePixelNormalWS = vec3(-surfaceNormalWS.z,surfaceNormalWS.x,surfaceNormalWS.y);']
    if 'sourceCameraVectorWS' in required:
        declarations += ['highp vec3 surfaceViewWS = getWorldViewVector();',
            'highp vec3 sourceCameraVectorWS = vec3(-surfaceViewWS.z,surfaceViewWS.x,surfaceViewWS.y);']
    for bank in range(4):
        name='dynamic'+str(bank)
        if name not in required:continue
        params += ['{ type : float4, name : vfxSurface_'+name+' }',
                   '{ type : bool, name : vfxSurface_'+name+'Bound }']
        declarations += ['highp vec4 '+name+' = materialParams.vfxSurface_'+name+';',
                         'bool '+name+'Bound = materialParams.vfxSurface_'+name+'Bound;']
        bindings += [dict(name='vfxSurface_'+name,type='float4',producer='CURRENT_MATERIAL_FUNCTION_INPUT'),
                     dict(name='vfxSurface_'+name+'Bound',type='bool',producer='EXPLICIT_PARAMETER_BINDING')]
    expression,width=kernel['outputs']['EmissiveColor']
    if width not in (1,3):raise UEAssetError('SURFACE_EMISSIVE_WIDTH_UNSUPPORTED')
    if width==1:expression='vec3('+expression+')'
    if 'Opacity' in kernel['outputs']:
        opacity,ow=kernel['outputs']['Opacity']
        if ow!=1:raise UEAssetError('SURFACE_COVERAGE_SCALAR_REQUIRED')
        expression='('+expression+') * clamp('+opacity+',0.0,1.0)'
    fragment=('if (materialParams.vfxSurfaceWeight > 0.0) {\n'+ '\n'.join(declarations)
              +'\n'+kernel['glsl_body']+'\nmaterial.emissive.rgb += ('+expression
              +') * materialParams.vfxSurfaceWeight;\n}')
    replacements=dict(SHADINGMODEL='lit',BLENDING=blending,DOUBLESIDED=str(two_sided).lower(),
                      TRANSPARENCY='default',CUSTOM_VERTEX='',CUSTOM_PARAMS=','+','.join(params),
                      CUSTOM_FRAGMENT=fragment)
    shader=base_template
    for sampler in absent_base_textures:
        index,feature=optional[sampler]
        shader,count=re.subn(r'\s*\{ type : sampler2d, name : '+sampler+r' \},','',shader)
        if count!=1:raise UEAssetError('SURFACE_SOURCE_SAMPLER_DECLARATION_NOT_UNIQUE')
        shader,count=re.subn(r'\s*if \(materialParams\.'+index+r' > -1\) \{[^{}]*\}', '',shader)
        if count!=1:raise UEAssetError('SURFACE_SOURCE_TEXTURE_BRANCH_NOT_UNIQUE')
    for key,value in replacements.items():shader=shader.replace('${'+key+'}',value)
    if '${' in shader:raise UEAssetError('SURFACE_UNRESOLVED_BASE_TEMPLATE_FIELD')
    # Source template remains the standard gltfio implementation, including
    # normal/clearcoat/occlusion/metallic-roughness/alpha and skinning variants.
    if 'sourcePixelNormalWS' in required or 'sourceCameraVectorWS' in required:
        shader=shader.replace('requires : [ uv0, uv1, color ]','requires : [ uv0, uv1, color, tangents ]')
    return dict(schema=SURFACE_FUNCTION_CONTRACT,status='COMPOSED_NOT_EXECUTED',
        shader=shader,base_template_sha256=hashlib.sha256(base_template.encode()).hexdigest(),
        kernel_input_sha256=kernel['input_sha256'],bindings=bindings,
        base_variant=dict(blending=blending,two_sided=two_sided),
        required_absent_material_features=[optional[s][1] for s in absent_base_textures],
        geometry_policy='EXISTING_TARGET_GEOMETRY_AND_SKINNING_UNCHANGED',
        output_policy='ADD_EMISSIVE_PRESERVE_BASE_PBR_AND_ALPHA',
        source_particle_opacity='NOT_APPLIED_TO_SURFACE_FUNCTION')
