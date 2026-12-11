"""Exact UE5.1 CurlNoise and transient DrawLine source members; no runtime credit."""
import hashlib
import json
import ue_stage2_vector_field_contract as field
from ue_stage2_status_ready import derive,publish_version_proof,version_rule_proven

VERSION=field.VERSION
COMMIT=field.COMMIT
GRAPH=field.GRAPH
MEMBERS={
 'SampleNoiseField':('154945D54908C36B070774A5FFF07D2C',6),
 'DrawLine':('2DA07B7C48948CEBD6B1768CF9B4AA8E',102),
}
SOURCES={
 'Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraDataInterfaceCurlNoise.cpp':'169a47643e3197bfe60949f970cf8683654d24ebe1ab69e68227cfe6326b2ca4',
 'Engine/Shaders/Private/Random.ush':'3fb99bebcb94fed0b9ea447d0403557097d499570fdfa2c4848bdf7a0b136074',
 'Engine/Plugins/FX/Niagara/Source/Niagara/Private/DataInterface/NiagaraDataInterfaceDebugDraw.cpp':'50fb0c4cdc667d6c395d29aafa8094c0934e35e75421c212a7d08365589a3205',
 'Engine/Plugins/FX/Niagara/Shaders/Private/NiagaraDataInterfaceDebugDrawTemplate.ush':'35e7a41c23199ecabaa672dee760ac46c08c09358acd3a2ff24b94823471a004',
 'Engine/Plugins/FX/Niagara/Shaders/Private/NiagaraDataInterfaceDebugDraw.ush':'f521f20ba78f369fa14785259e176138c788a46d2cf1eb2bf846980879419591',
 'Engine/Plugins/FX/Niagara/Shaders/Private/NiagaraDebugDraw.ush':'34d6c2305c957b940fc7f9e20f6967a9e171681aa1d23b7f3b58c5f81c16b677',
}

def curl_from_jacobian(j):
    return j[1][2]-j[2][1],j[2][0]-j[0][2],j[0][1]-j[1][0]

def debug_allocation(execute,maximum,previous):
    """Serial capacity fixture; no claim about concurrent atomic ordering."""
    if not execute or maximum<=0:return previous,False
    return (previous+1,True) if previous<maximum else (previous,False)

def force_reference(sample,strength,falloff,masked,prior,write_intrinsic):
    force=tuple(v*strength*(falloff if masked else 1.) for v in sample)
    return force,tuple(a+b for a,b in zip(prior,force)) if write_intrinsic else tuple(prior)

def coordinate_reference(position,offset,frequency,pan,age,panning,baked):
    value=tuple((p+o)*frequency/1000.-(v*age if panning else 0.) for p,o,v in zip(position,offset,pan))
    return tuple(x*125. for x in value) if baked else value

def verify(root,graph):
    texts={}
    for path,expected in SOURCES.items():
        raw=(root/path).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('CURL_MEMBER_SOURCE_CHANGED:'+path)
        texts[path]=raw.decode()
    if (graph['script_path']+'@'+graph['requested_version']!=GRAPH.split('::',1)[1] or
        graph['resolved_version']!=GRAPH.rsplit('@',1)[1] or graph['engine_version']!='5.1.1-23901901+++UE5+Release-5.1' or
        hashlib.sha256(json.dumps(field.wrapper.projection(graph),sort_keys=True,separators=(',',':')).encode()).hexdigest()!=field.PROJECTION_SHA):
        raise ValueError('CURL_MEMBER_GRAPH_CHANGED')
    bindings={}
    for name,(guid,_) in MEMBERS.items():
        nodes=[n for n in graph['nodes'] if n['guid']==guid]
        if len(nodes)!=1:raise ValueError('CURL_MEMBER_NODE_CHANGED')
        node=nodes[0];props=field.shared.properties(node)
        if props['FunctionScript']!='None' or ('Name="'+name+'"') not in props['Signature']:
            raise ValueError('CURL_MEMBER_SIGNATURE_CHANGED')
        bindings[name]={'signature':props['Signature'],'pins':node['pins']}
    return bindings

def build(data,graphs,root):
    if set(graphs)!={GRAPH} or data['stage2_native_source_batch']['ue_commit']!=COMMIT:
        raise ValueError('CURL_MEMBER_SCOPE_CHANGED')
    bindings=verify(root,graphs[GRAPH])
    for name,(guid,_) in MEMBERS.items():
        r=field.shared.pure_contract(
            ('Typed native CurlNoise receiver and XYZ float3' if name=='SampleNoiseField' else 'Typed transient DebugDraw receiver, Execute bool, Start/End float3, linear RGBA float4 and impure map chain'),
            'Exact saved signature and links below, source receiver supplied by connected map producer, not created as arbitrary noise/debug instance',
            ('CPU VM direct member binding requires three inputs/outputs; GPU emits matching member function. No time or per-particle RNG selector' if name=='SampleNoiseField' else 'CPU compile-debug/global enable and caller Execute gate; GPU debug resources bound/valid and max>0 gate. This is NOT DrawLinePersistent'),
            ('XYZ+OffsetFromSeed feeds JacobianSimplex_ALU; result=(J[1][2]-J[2][1],J[2][0]-J[0][2],J[0][1]-J[1][0]). CPU helper in pinned cpp; GPU Random.ush uses non-tiling,false,RepeatSize1. Simplex skew tetrahedral corners, PCG16 gradients, cubic saturated smoothing and analytic derivatives are the exact retained source algorithm; not a sine/texture/random substitute' if name=='SampleNoiseField' else 'CPU consumes start/end/color registers even when Execute=false; enabled true append under lock, RGBA clamp0..1*255 truncation packed high-to-low bytes. GPU atomic reserve one line: prior index<capacity writes PackLine, else decrement count. PackLine7uints: six asuint coordinates then packed RGBA; not rendered particle data'),
            ('Dimensionless source noise coordinate and vector; caller frequency/strength remain independent CurlNoiseForce wrapper' if name=='SampleNoiseField' else 'Input coordinate units preserved, linear color clamped only for debug packing; no inferred world/local transform'),
            ('float3 curl result only, no force/map mutation' if name=='SampleNoiseField' else 'Impure map execution plus bounded debug line side effect; no particle position/color mutation'))
        r.update(time='Invocation at caller script stage, no own elapsed-time clock',space='Caller coordinate space preserved; wrapper current transforms remain separate',
            rng=('OffsetFromSeed=Rand3DPCG16(int3(seed,seed,seed))/100 computed on load/seed edit; deterministic spatial PCG gradients, not advancing particle stream' if name=='SampleNoiseField' else 'None'),
            state=('Seed/offset copied by CopyToInternal; MarkRenderDataDirty queues snapshot to render proxy. CPU current object and GPU queued snapshot need not be same revision; no per-instance particle cache' if name=='SampleNoiseField' else 'CPU per-system line buffer lock; GPU debug UAV capacity/current arguments are external; disabled path binds empty UAV/max0. Transient,not world geometry'),
            side_effects='CPU VM register advancement; '+('render-proxy revision upload only, query does not write force' if name=='SampleNoiseField' else 'optional debug buffer append; no authoritative world mutation'),
            resource_binding=bindings[name],typed_external_inputs='Exact connected source receiver, caller arguments, source script/compiler context and current receiver/proxy revision; debug additionally current enable/UAV/capacity. Producer actual live binding and wrapper remain separate obligations',
            execution='NOT_TESTED',visual='NOT_TESTED',precision='Exact source algorithm; CPU/GPU numeric bit parity not claimed')
        key='REACHABLE_SCRIPTLESS_SIGNATURE::'+GRAPH.split('::',1)[1]+':'+guid+':'+name
        refs=['UE_COMMIT:'+COMMIT,'EDITOR_GRAPH_SHA256:'+field.SPECS[GRAPH][0]]+[p+':sha256='+h for p,h in SOURCES.items()]
        publish_version_proof(data,key,VERSION,r,refs,['test_ue_stage2_curl_member_contract.py'],'ue_stage2_curl_members_v1')
    return derive(data)

def build_parent(data,graphs,root,analysis):
    """Compose the exact current map chain only after every child is proven."""
    verify(root,graphs[GRAPH]);field.shared.verify_arithmetic_source(root/'Engine/Plugins/FX/Niagara')
    path='/Niagara/Enums/ENiagaraCurlNoiseQuality.ENiagaraCurlNoiseQuality'
    labels=('Baked (Low)','Baked (Medium)','Baked (High)','Evaluated (Ultra)')
    expected=[{'index':i,'name':'ENiagaraCurlNoiseQuality::NewEnumerator'+str(i),'value':i} for i in range(4)]
    expected.append({'index':4,'name':'ENiagaraCurlNoiseQuality::ENiagaraCurlNoiseQuality_MAX','value':4})
    if (analysis['enum_tables'][path]!=expected or data['stage2_selection_batch']['enum_display_maps'][path]!=
        {'NewEnumerator'+str(i):v for i,v in enumerate(labels)}):raise ValueError('CURL_QUALITY_ENUM_CHANGED')
    items=data['stage2_active_dependency_worklist']['items'];byid={r['control']['id']:r for r in items.values()}
    edges=items[GRAPH]['control']['outgoing_graph_edges']
    if not edges or any(not version_rule_proven(byid[e]['control']['version_proofs'].get(VERSION,{})) for e in edges):
        raise ValueError('CURL_CHILD_UNPROVEN')
    g=graphs[GRAPH];indices=[i for i,n in enumerate(g['nodes']) if n['class']=='NiagaraNodeParameterMapGet']
    defaults,_=field.shared.parameter_map_defaults(data,g,indices)
    r=field.shared.pure_contract('InputMap, sample Position/current owner scale, Strength/Frequency/Pan, seed/randomization vector, compiler quality/mask/pan/intrinsic switches and current emitter/engine ages',
        'Saved PersistentGuid-associated defaults retained below; SamplePosition defaults linked Particles.Position, cone axis defaults linked velocity, not adjacent pin defaults; current map overrides win',
        'Quality0/1/2 selects VectorField16/32/64 and baked sampling;3 evaluates CurlNoise member. Optional pan/scale/randomization/mask/intrinsic selectors follow matching source type/name and compiler constants; not inferred from screenshot',
        'PositionToVector(sample position), optionally divide by current Engine.Owner.Scale. Offset=RandomizationVector*SeededRandFloat(max4096,Module.RandomSeed,selectedEmitterSeed,0); Randomize false selects typed seed0, NOT zero offset. Particle/Emitter usages supply Emitter.RandomSeed, System uses typed0. frequencyScaled=NoiseFrequency/1000; age=Emitter.Age if Emitter.Determinism else Engine.Time. Coordinate=(samplePosition+offset)*frequencyScaled minus PanNoiseField*age when PanNoise; baked multiplies coordinate125 before SampleField. Ultra DirectionAndLengthSafe(curl,fallback+Z,threshold1e-5,length1) then direction*clamp(length,0,1). Mask uses normalized SAMPLED NOISE direction, not velocity; ConeMask axis/angles with apex0 and no radial falloff. force=sample*strength*(mask if enabled else1). Output.Module.CurlNoiseForce always written; Transient.PhysicsForce adds force to prior ONLY when WriteIntrinsic. No dt integration here',
        'NoiseFrequency source per1000 length scaling, source position lengths, current age seconds, force source units; baked coordinate125 is literal, not changed to texture resolution',
        'Exact output force and optional additive transient force map; untouched map fields preserved')
    r.update(time='Source Emitter.Age versus Engine.Time selector; no invented wallclock or multiplied delta',space='Caller simulation position and current scale; debug LocalSpace uses exact child local-to-world transforms, no physics-space changes',
        rng='Exact seeded scalar native operation and source emitter seed; spatial CurlNoise seed is receiver state independent of wrapper offset. No extra random draws',
        state='Source map sequence offset→age/frequency→position→quality/sample→mask→force→debug; no wrapper-owned cache/recompute lifecycle',
        side_effects='Optional Transient.PhysicsForce write and source transient debug draw, no actor/world mutation',
        resource_binding={'graph_sha256':field.SPECS[GRAPH][0],'children':edges,'defaults':defaults,'quality_resources':{'0':'VectorField16','1':'VectorField32','2':'VectorField64','3':'Module.CurlNoise'}},
        typed_external_inputs='Compiler switches/constants, current InputMap/source world time/scale and receiver resources require authoritative producers; exact member/resource/transform rules separately proven',
        debug='Function.DebugState NoDebug bypass; Basic draws except SimulationStage. UniqueID % EveryN==0; GPU additionally NumParticles < EveryN*4096. Current force normalized*lineLength. LocalSpace transform uses position*OwnerScale, local→world noScale and transformed vector; color=.5*normalize(transformed force)+.5. Execute gating follows CPU/GPU target. Debug display is not a presentation layer',
        execution='NOT_TESTED',visual='NOT_TESTED',exceptional_domain='No added zero-scale/EveryN/normalize fallback; exact native operations determine exceptional results')
    refs=['UE_COMMIT:'+COMMIT,'EDITOR_GRAPH_SHA256:'+field.SPECS[GRAPH][0]]+[p+':sha256='+h for p,h in SOURCES.items()]+['MATCHING_CHILD:'+e for e in edges]
    publish_version_proof(data,GRAPH,VERSION,r,refs,['test_ue_stage2_curl_member_contract.py'],'ue_stage2_curl_parent_v1')
    return derive(data)
