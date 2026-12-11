"""Exact authored UV/erosion/refraction source contract, not a renderer.

The named material is an immutable source fixture shared by three effects.
Sampling, resolved MI parameters and current VF/scene inputs remain typed ports.
"""
import hashlib
from ue_source_behavior_cache import read_cached
from ue_stage2_particle_material_completion_contract import material_graph
from ue_stage2_status_ready import digest, publish_version_proof
import ue_stage2_particle_material_kernel_contract as kernel
import ue_stage2_material_instance_chain as mi
from ue_stage2_unlit_uv_material_source_contract import REMAP, REMAP_SHA

VERSION='5.1.1-23901901 ++UE5+Release-5.1'
PATH='/Game/Barbar/Materials/Slashes/M_Slash_Master.M_Slash_Master'
GRAPH_SHA='eb2d069834ae508d64fa6ed0d9e03ba08293d88c21948065050cd779dc889dc0'


def inspect(data,cache,index,source_root,audit):
    if data['stage2_native_source_batch']['ue_commit']!=mi.UE_COMMIT:
        raise ValueError('SLASH_MATERIAL_SOURCE_VERSION_CHANGED')
    root=source_root/mi.UE_COMMIT
    hashes=kernel.verify_sources(root)
    if hashlib.sha256((root/REMAP).read_bytes()).hexdigest()!=REMAP_SHA:
        raise ValueError('SLASH_MATERIAL_REMAP_SOURCE_CHANGED')
    hashes[REMAP]=REMAP_SHA
    filename=index['packages'][PATH.split('.')[0]]['file']
    saved=audit['package_inputs'].get(filename)
    if (not saved or saved!=audit['original_package_verification'].get(filename)
        or audit['archive_sha256']!=mi.ARCHIVE
        or hashlib.sha256((cache/filename).read_bytes()).hexdigest()!=saved['cache_sha256']):
        raise ValueError('SLASH_MATERIAL_ORIGINAL_PACKAGE_CHANGED')
    row=material_graph(read_cached(cache/filename),PATH)
    if digest(row)!=GRAPH_SHA or len(row['nodes'])!=24 or row['function_calls']:
        raise ValueError('SLASH_MATERIAL_SELECTED_GRAPH_CHANGED')
    expression=(root/'Engine/Source/Runtime/Engine/Private/Materials/MaterialExpressions.cpp').read_text()
    if any(t not in expression for t in (
        'Compiler->GameTime(false, 0.0f)',
        'Compiler->PeriodicHint(Compiler->Mul(TimeArg, SpeedXArg))',
        'Coordinate.GetTracedInput().Expression ? Coordinate.Compile(Compiler) : Compiler->TextureCoordinate(ConstCoordinate, false, false)')):
        raise ValueError('SLASH_MATERIAL_PANNER_SOURCE_CHANGED')
    return row,hashes


def evaluate(*,uv,current_game_time,particle_color,dynamic_slots,compiled_mask,
             valid_mask,texture_query):
    """Finite value fixture with caller-supplied source-compatible texture reads.

    It does not implement sampling/LOD/sRGB, clamp values or emulate a shader.
    The source uses the Slash sample's RED channel, not RGB or alpha.
    """
    d=kernel.dynamic_parameter('NIAGARA',0,compiled_mask,valid_mask,dynamic_slots,(1.,1.,1.,1.))
    pan=(uv[0]+current_game_time*(-.7),uv[1])
    noise=texture_query('T_tiling_noise_001',pan,'SAMPLERTYPE_Color')[0]
    offset=(noise*.05)*.5
    slash_uv=(uv[0]+offset,uv[1]+offset)
    slash=texture_query('Slash',slash_uv,'SAMPLERTYPE_Color')[0]
    dirt=texture_query('T_curve_dirt',uv,'SAMPLERTYPE_LinearColor')[0]
    remap=1.+(d[0]-0.)*((0.-1.)/(1.-0.))
    coverage=kernel.material_if(remap,dirt,0.,0.,1.,0.)
    alpha=((particle_color[3]*slash)*d[2])*coverage
    refraction_noise=texture_query('T_tiling_noise_001',uv,'SAMPLERTYPE_Color')[0]
    response=refraction_noise*(d[1]*particle_color[3])
    return dict(emissive=tuple(c*slash for c in particle_color[:3]),opacity=alpha,
        refraction=1.*(1.-response)+1.05*response,slash_uv=slash_uv,
        coverage=coverage,remap=remap)


def source_rule(row):
    return dict(
        inputs='Exact24node selected material graph; current UV0/game time/ParticleColor/Dynamic0 masks and values; resolved Slash texture and source-compatible resource queries',
        defaults_overrides='Dynamic0 default(1,1,1,1);Slash defaultT_word_slash_001. Remap source defaults0..1 to1..0;If greater/equal0,less1,threshold0. Source MI overrides independently resolve Slash',
        branch='Dynamic valid/compiled masks select slot or authored default. Remap unclamped;If abs(A-B)>0 thenA>=B?0:1 else0; equal boundary erodes, not retained. Texture/sampler compile validity independently required',
        ordering='PannerUV=UV0+(-.7*GameTime,0);noiseR sampled there;offset=(noiseR*.05)*.5 replicated to BOTH UV components. SlashUV=UV0+offset;Emissive=ParticleColor.rgb*Slash.R. Opacity=((ParticleColor.a*Slash.R)*Dynamic0.B)*If(1-Dynamic0.R,T_curve_dirt.R,0,0,1). Refraction=lerp(1,1.05,NoiseAtUV0.R*(Dynamic0.G*ParticleColor.a))',
        time='Panner uses CURRENT game time,not particle age or time-since-emission;no fractional part authored. Dynamic channels supplied by source particle evaluation each invocation',
        units='Normalized UV;rawLinearColor/resource-format decode. Offset and shader graph opacity/refraction response are not clamped',
        space='Current VF UV0;uniform game-time haszero derivative. Noise-induced UV offset retains source derivatives/sampling footprint;query supplied by caller,not approximated here',
        rng='No independent material RNG;noise comes from actual textures',
        state='Read-only material/VF/resource query;no cached final RGB;parent/instance static and texture changes invalidate related bindings',
        outputs='UnlitEmissive particleRGB*SlashRED,opacity erosion product,IndexOfRefraction graph output;not target composite color',
        side_effects='Compiler records UV/particle/dynamic/resource usage;no birth/death or world state writes',
        resource_binding={'graph':row,'sampler_contract':'Slash parameter and two T_tiling_noise_001 reads use source Color decoding;T_curve_dirt usesLinearColor. DefaultUV0 for unconnected coordinates;actualsampler/sRGB/mips/address/footprint preserved as source ports'},
        typed_external_inputs='Current float2 VFUV0 with derivatives;float GameTime;float4 ParticleColor;dynamic compiled/valid masks andslot0;resolvedTexture2D/resource-sampler queries. Currentblend/fog/refraction scene pass and selectedVF/materialshader are separate renderer/cook contracts',
        surface_policy='MD_Surface/BLEND_Translucent/MSM_Unlit/TwoSidedTrue/depthtestenabled/source IndexOfRefraction. Not world decal,not fixed additive emitter;surface pass/MI overrides remain independently owned',
        execution='NOT_TESTED',visual='NOT_TESTED',proof_scope='AUTHORED_MATERIAL_SOURCE_GRAPH_NOT_PIXEL_PARITY')


def publish(data,row,hashes):
    if digest(row)!=GRAPH_SHA:raise ValueError('SLASH_MATERIAL_PUBLISH_GRAPH_CHANGED')
    refs=['UE_COMMIT:'+mi.UE_COMMIT,'ORIGINAL_ARCHIVE_SHA256:'+mi.ARCHIVE,
          'SELECTED_GRAPH_SHA256:'+GRAPH_SHA]
    refs.extend(path+':sha256='+value for path,value in hashes.items())
    publish_version_proof(data,'MATERIAL_CHAIN_OBJECT::'+PATH,VERSION,source_rule(row),refs,
        ['test_ue_stage2_slash_material_source_contract.py'],'ue_stage2_slash_material_source_v1')
