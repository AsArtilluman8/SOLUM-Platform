"""Pinned authored Energy material source graph; host value fixtures only.

Not production effect-name logic, a GPU sampler, or selected-shader parity.
Full symbolic saved graph and exact function GUID joins accompany value rules.
"""
import hashlib
import math
from pathlib import Path
from ue_source_behavior_cache import read_cached
from ue_stage2_particle_material_completion_contract import material_graph
from ue_stage2_status_ready import digest, publish_version_proof
from ue_stage2_subuv_material_source_contract import depth_reference
import ue_stage2_particle_material_kernel_contract as kernel
import ue_stage2_material_instance_chain as mi

PATH='/Game/Barbar/Materials/ShockWaveEnergy/M_Energy_Main.M_Energy_Main'
VERSION='5.1.1-23901901 ++UE5+Release-5.1'
GRAPHS={
 PATH:'3412952708f9c4c008f697018eabfa61480ab54a1957964d9b9b13030118c473',
 '/Game/Barbar/Materials/Function/MF_TextureCrop.MF_TextureCrop':'0aa5fcb69c9beccae75418ab3581d7358163443151c21fd4b81daee564b1d5e2',
 '/Engine/Functions/Engine_MaterialFunctions02/Utility/MakeFloat2.MakeFloat2':'8b36a97b84c081b0359797dc36aa7c33b2454f97903b7a912c4518cbc4530a99',
 '/Engine/Functions/Engine_MaterialFunctions02/Utility/MakeFloat3.MakeFloat3':'7bf0c2111ffec3810e34a93d10669d23131b94fd116eead58de4fa1a6345cc3e',
 '/Engine/Functions/Engine_MaterialFunctions02/Utility/BreakOutFloat2Components.BreakOutFloat2Components':'6ba6c59b75a7ca94c8b4c827c8135cf01025baaea206201fa662784450395fbe',
}
BINDINGS_SHA='ffce1e592e872eaded296800e8800e7955de1a892a582990357db315d2324a8f'
DEPENDENCY_AUDIT_SHA='ffcdb0a3eb1763436338ff001cbc8180248dc56ced10db50173bd8164884738d'
EXTRA_SOURCE={
 'Engine/Shaders/Private/Common.ush':'c2dad1bd9e926a50c79b4310484ad9bc64e1cffe319bf3c860ccd70328213f9a',
 'Engine/Source/Runtime/Engine/Private/Materials/HLSLMaterialTranslator.h':'75782ca2ea77dc0dafa4fa4e6600c2a95c645a6de0b4f3c671008cc27db758d5',
}


def inspect(data, cache, index, source_root, audit, dependency_audit_path):
    if data['stage2_native_source_batch']['ue_commit']!=mi.UE_COMMIT:
        raise ValueError('ENERGY_SOURCE_VERSION_CHANGED')
    dep_raw=Path(dependency_audit_path).read_bytes()
    if hashlib.sha256(dep_raw).hexdigest()!=DEPENDENCY_AUDIT_SHA:
        raise ValueError('ENERGY_FUNCTION_AUTHORITY_CHANGED')
    import json
    dep=json.loads(dep_raw)
    hashes=kernel.verify_sources(source_root/mi.UE_COMMIT)
    hashes.update(kernel.verify_curve_atlas_sources(source_root/mi.UE_COMMIT))
    for path,sha in EXTRA_SOURCE.items():
        if hashlib.sha256((source_root/mi.UE_COMMIT/path).read_bytes()).hexdigest()!=sha:
            raise ValueError('ENERGY_NATIVE_SOURCE_CHANGED:'+path)
    hashes.update(EXTRA_SOURCE)
    graphs={}
    for path,expected in GRAPHS.items():
        filename=index['packages'][path.split('.')[0]]['file']
        if path==PATH:
            saved=audit['package_inputs'].get(filename)
            if not saved or saved!=audit['original_package_verification'].get(filename):
                raise ValueError('ENERGY_ORIGINAL_AUTHORITY_MISSING')
            if hashlib.sha256((cache/filename).read_bytes()).hexdigest()!=saved['cache_sha256']:
                raise ValueError('ENERGY_COMPACT_PACKAGE_CHANGED')
        elif filename not in dep['verified_function_packages']:
            raise ValueError('ENERGY_FUNCTION_PACKAGE_NOT_VERIFIED')
        row=material_graph(read_cached(cache/filename),path,function=path!=PATH)
        if path==PATH:row.update(shader_runtime_parity='NOT_CERTIFIED')
        if digest(row)!=expected:
            raise ValueError('ENERGY_SELECTED_GRAPH_CHANGED:'+path)
        graphs[path]=row
    owners={PATH,'/Game/Barbar/Materials/Function/MF_TextureCrop.MF_TextureCrop'}
    bindings=[r for r in dep['function_bindings']['receipts'] if r['owner'] in owners]
    if len(bindings)!=10 or digest(bindings)!=BINDINGS_SHA:
        raise ValueError('ENERGY_FUNCTION_GUID_JOIN_CHANGED')
    return graphs,bindings,hashes


def crop(uv, clamps=(1.,1.)):
    # MF_TextureCrop uses ceil -> equality If, NOT saturate/frac of coordinates.
    flags=[kernel.material_if(1.,math.ceil(v),1.,0.,1.,.00001) for v in uv]
    return 1.-max(flags[0]*clamps[0],flags[1]*clamps[1])


def positive_power(base, exponent):
    return 0. if base<=0 else math.pow(base,exponent)


def evaluate(*, uv, particle_color, vertex_alpha, dynamic_slots, compiled_mask,
             valid_mask, current_game_time, parameters, use_dynamic_offset,
             use_depthfade, offset_row, mask_row, atlas_height,
             scene_depth, pixel_depth, mobile, texture_query):
    """Finite VALUE fixture with caller-owned source-compatible sample values.

texture_query(resource,coords,effective_sampler_type) must supply actual sampling
semantics, including source-derived footprint/LOD. No simulated texture filtering
or precision equivalence is claimed. All parameters are already MI-resolved.
"""
    if type(use_dynamic_offset)is not bool or type(use_depthfade)is not bool:
        raise ValueError('ENERGY_RESOLVED_STATIC_BOOL_REQUIRED')
    dyn=kernel.dynamic_parameter('NIAGARA',0,compiled_mask,valid_mask,dynamic_slots,(0.,1.,1.,1.))
    c=parameters['Curve Control']; ml=parameters['MultiplyLerp']
    n=parameters['Noise UV']; n2=parameters['Noise2 UV']; tile=parameters['Tile UV']
    tc=parameters['Tile Control']; ref=parameters['Refraction']
    noise_uv=(uv[0]*n[0]+n[2],uv[1]*n[1]+dyn[3])
    noise=texture_query('Noise Tex',noise_uv,'SAMPLERTYPE_Color')[0]
    offset=uv[1]*c[0]+(dyn[0] if use_dynamic_offset else c[1])
    offset=noise*(parameters['Noise']*dyn[2])+offset
    offset_sample=texture_query('CurveAtlas',kernel.curve_atlas_uv(offset,offset_row,atlas_height),'SAMPLERTYPE_LinearColor')[0]
    # Scalar FunctionInput is ValidCast-replicated to float2, not padded with0.
    base=crop((offset,offset))*offset_sample
    blend=(positive_power(base,ml[0])*ml[1])*(1.-ml[3])+(base*ml[2])*ml[3]
    mask=texture_query('CurveAtlas',kernel.curve_atlas_uv(uv[1],mask_row,atlas_height),'SAMPLERTYPE_LinearColor')[0]
    alpha_mask=max(0.,min(1.,blend*mask))*c[2]
    particle_alpha=particle_color[3]*alpha_mask
    opacity=particle_alpha
    if use_depthfade:
        opacity*=depth_reference(1.,parameters['Depthfade'],scene_depth,pixel_depth,mobile)
    opacity=vertex_alpha*opacity
    noise2_uv=tuple(uv[i]*n2[i]+n2[i+2]*current_game_time for i in range(2))
    noise2=texture_query('Noise Tex',noise2_uv,'SAMPLERTYPE_Color')[0]*parameters['Noise2']
    tile_uv=tuple(noise2+(uv[i]*tile[i]+tile[i+2]*current_game_time) for i in range(2))
    delta=tc[2]*.001
    # TextureObject's LinearColor overrides TextureSample's serialized Color.
    rgb=(texture_query('Tile Tex',tuple(x+delta for x in tile_uv),'SAMPLERTYPE_LinearColor')[0],
         texture_query('Tile Tex',tile_uv,'SAMPLERTYPE_LinearColor')[1],
         texture_query('Tile Tex',tuple(x-delta for x in tile_uv),'SAMPLERTYPE_LinearColor')[2])
    grey=sum(rgb[i]*(.3,.59,.11)[i] for i in range(3))
    desat=tuple(x*(1.-tc[0])+grey*tc[0] for x in rgb)
    emission=tuple(((x*tc[1])*blend+c[3])*particle_color[i] for i,x in enumerate(desat))
    refraction=1.*(1.-particle_alpha*(dyn[1]*ref[3]))+1.05*(particle_alpha*(dyn[1]*ref[3]))
    return dict(emissive=emission,opacity=opacity,normal=tuple(ref[:3]),
                refraction=refraction,offset=offset,alpha_mask=alpha_mask)


def source_rule(graphs,bindings):
    return dict(
        inputs='Exact82reachable material nodes+5authored-only;4nested function graphs and10preverifiedGUIDjoins. Resolved material parameters/static set, current VF particle/vertex/UV/dynamic masks, GameTime/current depth, actual CurveAtlas texture query',
        defaults_overrides='Exact selected graph records below retain defaults. Dynamic0=(0,1,1,1). Use Dynamic OffsetFalse selects Curve Control.g else Dynamic.r; static DepthfadeFalse bypasses fade. Function Clamp unconnected uses preview(1,1); linked scalar Texcoord ValidCast replicates tofloat2. Curve row default comes from Atlas.GetCurveIndex before scalar override, not stale scalar default',
        branch='Native StaticSwitch/StaticSwitchParameter selects only resolved bool branch; invalidtype rejects. Effective texture sampler type obtained from TextureObject, so Tile samples use LinearColor despite serialized Color. Custom primitive data disabled in saved scalar/vector/atlas nodes; unknownfuture modes not inferred',
        ordering='noise6R=queryNoise(uv*NoiseUV.rg+(NoiseUV.b,dynamic.a));s=noise6R*(Noise*dynamic.b)+(uv.g*CurveControl.r+selectedOffset). base=MFcrop(float2(s,s))*queryAtlas(s,OffsetRow). blend=lerp(PositiveClampedPow(base,MultiplyLerp.r)*MultiplyLerp.g,base*MultiplyLerp.b,MultiplyLerp.a). alphaMask=saturate(blend*queryAtlas(uv.g,MaskRow))*CurveControl.b. ParticleAlpha=particle.a*alphaMask. Opacity=vertex.a*(DepthfadeEnabled?ParticleAlpha*fade:ParticleAlpha). Noise2 offset -> TileUV pannedGameTime -> three displaced tile samples -> Desat/extrapolate -> emissive. Refraction separate from vertex/depthfade',
        time='Both authored Time nodes bIgnorePauseFalse/bOverridePeriodFalse => View.GameTime, not particleAge; previousframe compile uses View.PrevFrameGameTime. Period0 does not stop nonperiodic time. Atlas InputTime is exact graph scalar s or uv.g, not automatically normalized age',
        units='UV normalized resource query; raw color/depth. Dynamic Noise/Offset/Panner are source channels not names guessed. Tile RGB offset is TileControl.b*.001 in both UV axes. Lerp and Desaturation fractions are NOT clamped; PositiveClampedPow returns0 when base<=0',
        space='Current VF UV0; MFcrop ceil-based (0,1] domain for defaultclamps includes rightedge/excludes0. No world projection/mesh deformation. Symbolic nested graphs/native derivative lowering retained; finite fixture does not invent sampling footprint after noise-based UV',
        rng='No material RNG; current noise texture query is supplied, not generated random',
        state='Stateless current material graph; resolved static compile context plus texture/sampler/atlas state. No cachedRGB or material-owned spawn state',
        outputs='Emissive=(DesatRGB*TileControl.g*blend+CurveControl.a)*ParticleColor.rgb; Opacity=vertexAlpha*selectedParticleAlpha/fade. Normal=Refraction.rgb; Refraction=lerp(1,1.05,ParticleAlpha*(dynamic.g*Refraction.a)); actual screen refraction/pass execution separately required',
        side_effects='Compiler marks particle/vertex/UV/dynamic usage, queries scene depth when selected; curve node rebuild updates default row from actual curve index; no world/particle/owner mutation',
        resource_binding='Noise Tex Color / Tile Tex LinearColor default objects retained; current TextureObject sampled effective type verified. Atlas LinearColor,SSM_Clamp_WorldGroupSettings,TMVM_None,autoBiasFalse;rowUV=(time,(row+.5)/actualheight),not curve-count division. Texture filters/SRGB/mips/current query required. Selectedshader/cook/VF binding remains independent',
        typed_external_inputs='Actual current sampler resources/source footprints/LOD, featurelevel/viewbias, game/previousframe time, linear scene/pixeldepth, resolved current MI static/parameter values, atlas GradientCurves identity list and actual textureheight, VF inputs; no unknown value replaced with invented scene state',
        selected_graphs=graphs,function_guid_bindings=bindings,
        derivative_scope='Native analytic expression lowering authority included. PowPositiveClamped value uses base<=0=>0; source derivative code computes log/base terms and guards exponent>0, no invented nan-repair. Texture sample results are NotValid derivatives, so later noise-based UV may use finite sampling; current source footprint remains an explicit external query',
        surface_policy='Authored MD_Surface/BLEND_Translucent/MSM_Unlit/TwoSidedFalse/RM_IndexOfRefraction; current blend/fog/refraction pass and MI overrides independently owned',
        proof_scope='AUTHORED_MATERIAL_GRAPH_SOURCE_NOT_SELECTED_SHADER_OR_TARGET_EXECUTION',execution='NOT_TESTED')


def publish(data,graphs,bindings,hashes):
    refs=['UE_COMMIT:'+mi.UE_COMMIT,'ORIGINAL_ARCHIVE_SHA256:'+mi.ARCHIVE,
          'VERIFIED_FUNCTION_AUDIT_SHA256:'+DEPENDENCY_AUDIT_SHA,'FUNCTION_GUID_JOIN_SHA256:'+BINDINGS_SHA]
    refs += [path+':sha256='+sha for path,sha in hashes.items()]
    refs += ['SELECTED_GRAPH:'+path+':sha256='+sha for path,sha in GRAPHS.items()]
    return publish_version_proof(data,'MATERIAL_CHAIN_OBJECT::'+PATH,VERSION,
        source_rule(graphs,bindings),refs,['test_stage2_energy_material_source_contract.py'],
        'ue_stage2_energy_material_source_v1')
