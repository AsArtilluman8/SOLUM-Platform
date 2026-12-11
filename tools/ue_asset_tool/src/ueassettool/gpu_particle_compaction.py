"""Alive record compaction for a certified source-killing GPU stage.

Pinned NiagaraEmitterInstanceShader.usf OutputIndex/AcquireIndex scalar atomic
branch supplies the algorithm. Wave/group output ordering is not claimed equal.
Initial records travel with current records; no CPU particle readback is needed.
"""
import hashlib
from ueassettool.gpu_composite_schedule import SOURCE_REVISION


def compile_gpu_particle_compaction(layout, source_schedule):
    if source_schedule.get('source_revision') != SOURCE_REVISION \
            or source_schedule.get('source_schedule_certified') is not True \
            or source_schedule.get('source_kills_particles') is not True:
        raise ValueError('GPU_COMPACTION_SOURCE_KILLING_STAGE_REQUIRED')
    if not isinstance(layout, list) or not 1 <= len(layout) <= 256:
        raise ValueError('GPU_COMPACTION_LAYOUT_BUDGET')
    names = set()
    alive = None
    for offset, field in enumerate(layout):
        if field.get('offset_vec4') != offset or field.get('name') in names \
                or field.get('kind') not in ('bool', 'int', 'float') \
                or type(field.get('width')) is not int or not 1 <= field['width'] <= 4:
            raise ValueError('GPU_COMPACTION_LAYOUT_INVALID')
        names.add(field['name'])
        if field['name'] == 'DataInstance.Alive':
            if field['kind'] != 'bool' or field['width'] != 1:
                raise ValueError('GPU_COMPACTION_ALIVE_TYPE_INVALID')
            alive = offset
    if alive is None:
        raise ValueError('GPU_COMPACTION_ALIVE_FIELD_REQUIRED')
    count = len(layout)
    shader = '\n'.join([
        '#version 450', 'layout(local_size_x=64) in;',
        'layout(set=0,binding=0,std430) readonly buffer Current {vec4 currentData[];};',
        'layout(set=0,binding=1,std430) readonly buffer Initial {vec4 initialData[];};',
        'layout(set=0,binding=2,std430) writeonly buffer Output {vec4 outputData[];};',
        'layout(set=0,binding=3,std140) uniform Invocation {',
        'uvec4 dispatch;vec4 positionDelta;vec4 ownerRows[16];} inputData;',
        'layout(set=0,binding=4,std430) buffer Counts {uint aliveCount;uint overflow;};',
        'layout(set=0,binding=5,std430) writeonly buffer InitialOutput {vec4 initialOutput[];};',
        'void main(){uint particle=gl_GlobalInvocationID.x;',
        'if(particle>=inputData.dispatch.x)return;',
        'if(inputData.dispatch.x>inputData.dispatch.w){atomicOr(overflow,1u);return;}',
        f'uint readBase=particle*{count}u;',
        f'if(currentData[readBase+{alive}u].x==0.0)return;',
        'uint writeIndex=atomicAdd(aliveCount,1u);',
        'if(writeIndex>=inputData.dispatch.w){atomicOr(overflow,2u);return;}',
        f'uint writeBase=writeIndex*{count}u;',
        f'for(uint field=0u;field<{count}u;field++){{',
        'outputData[writeBase+field]=currentData[readBase+field];',
        'initialOutput[writeBase+field]=initialData[readBase+field];}', '}', ''])
    return shader, {
        'schema': 'solum.source-gpu-alive-compaction/v1',
        'source_revision': SOURCE_REVISION,
        'source_script': source_schedule['source_script'],
        'generated_hlsl_sha256': source_schedule['generated_hlsl_sha256'],
        'shader_sha256': hashlib.sha256(shader.encode()).hexdigest(),
        'field_count': count, 'alive_offset_vec4': alive,
        'record_order_authority': 'UE scalar atomic AcquireIndex branch;wave/group allocation order parity UNVERIFIED',
        'host_obligations': ['complete source body publication before compaction',
            'validate source dispatch count <= resource capacity;dispatch.w=capacity',
            'reset count/overflow before dispatch;do not clear particle buffers every frame',
            'input/output current and initial allocations distinct;both outputs advance together',
            'GPU consumer barriers;no production per-frame blocking readback'],
        'gpu_executed': False, 'UE_parity': False,
    }
