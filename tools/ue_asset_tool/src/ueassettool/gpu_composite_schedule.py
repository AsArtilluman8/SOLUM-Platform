"""Certify the retained Editor-generated SpawnUpdate wrapper, not GPU execution.

This deliberately accepts one exact source-selected stage shape. Unsupported
stages are rejected, not approximated by CPU scheduling. Particle body/RNG and
interpolation implementation readiness remain separate obligations.
"""
import hashlib
import re

SOURCE_REVISION = 'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'


def _function(text, name):
    matches = list(re.finditer(r'\bvoid\s+' + re.escape(name) + r'\s*\([^)]*\)\s*\{', text))
    if len(matches) != 1:
        raise ValueError('GPU_COMPOSITE_FUNCTION_MISSING_OR_AMBIGUOUS:' + name)
    start = matches[0].end() - 1
    depth = 0
    for end in range(start, len(text)):
        depth += (text[end] == '{') - (text[end] == '}')
        if depth == 0:
            return text[start:end + 1]
    raise ValueError('GPU_COMPOSITE_FUNCTION_UNTERMINATED:' + name)


def certify_gpu_composite_schedule(script, *, source_revision):
    if source_revision != SOURCE_REVISION:
        raise ValueError('GPU_COMPOSITE_SOURCE_VERSION_UNPROVEN')
    if not isinstance(script.get('path'), str) or not script['path'].endswith('.GPUComputeScript'):
        raise ValueError('GPU_COMPOSITE_SOURCE_SCRIPT_REQUIRED')
    if script.get('usage') != 'ParticleGPUComputeScript' or script.get('compile_status') != 'NCS_UpToDate' \
            or script.get('source_synchronized') is not True:
        raise ValueError('GPU_COMPOSITE_COMPILED_SOURCE_REQUIRED')
    fields = script['vm_fields']
    metadata = fields['SimulationStageMetaData']
    expected = '((SimulationStageName="ParticleSpawnUpdate",bWritesParticles=True,GpuDispatchNumThreads=(X=64,Y=1,Z=1)))'
    if metadata != expected:
        raise ValueError('GPU_COMPOSITE_STAGE_METADATA_UNSUPPORTED')
    hlsl = fields['LastHlslTranslationGPU']
    main = re.sub(r'\s+', '', _function(hlsl, 'SimulateMainComputeCS'))
    requirements = (
        'boolbRunSpawnUpdateLogic=true;',
        'if(ReadInstanceCountOffset==0xFFFFFFFF){GSpawnStartInstance=0;}else{GSpawnStartInstance=RWInstanceCounts[ReadInstanceCountOffset];}',
        'constuintMaxInstances=GSpawnStartInstance+NumSpawnedInstances;',
        'constboolbRunUpdateLogic=bRunSpawnUpdateLogic&&GLinearThreadId<GSpawnStartInstance&&GLinearThreadId<MaxInstances;',
        'constboolbRunSpawnLogic=bRunSpawnUpdateLogic&&GLinearThreadId>=GSpawnStartInstance&&GLinearThreadId<MaxInstances;',
        'if(bRunUpdateLogic){SetupExecIndexForGPU();InitConstants(Context);LoadUpdateVariables(Context,GLinearThreadId);ReadDataSets(Context);}',
        'elseif(bRunSpawnLogic){SetupExecIndexAndSpawnInfoForGPU();InitConstants(Context);InitSpawnVariables(Context);ReadDataSets(Context);',
        'Context.MapSpawn.Particles.UniqueID=Engine_Emitter_TotalSpawnedParticles+ExecIndex();',
        'ConditionalInterpolateParameters(Context);SimulateMapSpawn(Context);TransferAttributes(Context);}',
        'if(bRunUpdateLogic||bRunSpawnLogic){SimulateMapUpdate(Context);WriteDataSets(Context);}',
        'StoreUpdateVariables(Context,bRunUpdateLogic||bRunSpawnLogic);',
    )
    previous = -1
    for requirement in requirements:
        position = main.find(requirement)
        if position <= previous:
            raise ValueError('GPU_COMPOSITE_WRAPPER_SEMANTICS_UNSUPPORTED:' + requirement)
        previous = position
    store = re.sub(r'\s+', '', _function(hlsl, 'StoreUpdateVariables'))
    if 'constboolbValid=bIsValidInstance&&Context.MapUpdate.DataInstance.Alive;' not in store \
            or 'constintWriteIndex=OutputIndex(0,true,bValid);if(bValid){' not in store:
        raise ValueError('GPU_COMPOSITE_ALIVE_COMPACTION_UNPROVEN')
    transfer = _function(hlsl, 'TransferAttributes')
    interpolate = _function(hlsl, 'InterpolateParameters')
    timing = re.sub(r'\s+', '', interpolate)
    for requirement in (
        'intInterpSpawn_Index=ExecIndex();',
        'floatInterpSpawn_SpawnTime=Emitter_InterpSpawnStartDt+(Emitter_SpawnInterval*InterpSpawn_Index);',
        'floatInterpSpawn_UpdateTime=Engine_DeltaTime-InterpSpawn_SpawnTime;',
        'floatSpawnInterp=InterpSpawn_SpawnTime*Engine_InverseDeltaTime;',
        'Context.MapSpawn.Engine.Owner.Position=lerp(PREV_Engine_Owner_Position,Engine_Owner_Position,SpawnInterp);',
        'Context.MapUpdate.Engine.DeltaTime=InterpSpawn_UpdateTime;',
    ):
        if requirement not in timing:
            raise ValueError('GPU_COMPOSITE_BIRTH_INTERPOLATION_UNPROVEN:' + requirement)
    return {
        'schema': 'solum.source-gpu-composite-schedule/v1',
        'source_script': script['path'], 'source_version': script['version'],
        'source_revision': source_revision,
        'generated_hlsl_sha256': hashlib.sha256(hlsl.encode()).hexdigest(),
        'simulation_stage_metadata': metadata,
        'spawn_boundary': 'GPU previous instance count;zero only invalid read count offset',
        'existing_particle_sequence': ['load_current', 'update', 'write_alive_compacted'],
        'new_particle_sequence': ['spawn_group_inputs', 'source_unique_id', 'interpolate_parameters',
                                  'spawn', 'transfer_attributes', 'update_same_tick', 'write_alive_compacted'],
        'transfer_attributes_sha256': hashlib.sha256(transfer.encode()).hexdigest(),
        'interpolation_sha256': hashlib.sha256(interpolate.encode()).hexdigest(),
        'newborn_update_delta': 'Engine_DeltaTime-(InterpSpawnStartDt+SpawnInterval*group_relative_ExecIndex)',
        'newborn_owner_position': 'lerp(previous,current,spawn_time*Engine_InverseDeltaTime);not current-only',
        'source_kills_particles': True, 'dispatch_threads': [64, 1, 1],
        'source_schedule_certified': True, 'runtime_executed': False, 'UE_parity': False,
        'remaining_runtime_obligations': ['GPU count ownership and compaction',
            'source SpawnInfo grouping/interpolation inputs', 'immutable initial birth snapshot',
            'body bindings and original RNG invocation order', 'current world inputs and renderer consumption'],
    }
