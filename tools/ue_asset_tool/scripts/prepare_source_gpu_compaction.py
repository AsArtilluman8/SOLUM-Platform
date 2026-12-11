#!/usr/bin/env python3
"""Prepare source-certified compaction beside existing GPU body artifacts."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from prepare_source_gpu_programs import atomic, digest
from ueassettool.gpu_particle_compaction import compile_gpu_particle_compaction


def prepare(root):
    root = Path(root)
    body_bytes = (root/'manifest.json').read_bytes()
    schedule_bytes = (root/'source_composite_schedule.json').read_bytes()
    bodies, schedules = json.loads(body_bytes), json.loads(schedule_bytes)
    code = Path(__file__).parents[1]/'src/ueassettool'
    if bodies['status'] != 'COMPILE_PASS' or schedules['compiler_sha256'] != digest((code/'gpu_composite_schedule.py').read_bytes()):
        raise ValueError('GPU_COMPACTION_SOURCE_ARTIFACT_STALE')
    compiler, validator = shutil.which('glslc'), shutil.which('spirv-val')
    if not compiler or not validator: raise ValueError('GPU_COMPACTION_EXISTING_TOOLS_REQUIRED')
    output = []
    with tempfile.TemporaryDirectory(prefix='solum-source-compaction-') as scratch:
        for body in bodies['programs']:
            if body['stage'] != 'update': continue
            if digest((root/body['spirv_filename']).read_bytes()) != body['spirv_sha256']:
                raise ValueError('GPU_COMPACTION_BODY_CHANGED')
            emitter = body['source_program'].rsplit('.',1)[1]
            matches = [s for s in schedules['programs'] if s['source_script'].endswith(':'+emitter+'.GPUComputeScript')]
            if len(matches) != 1: raise ValueError('GPU_COMPACTION_SOURCE_SCHEDULE_MISSING_OR_AMBIGUOUS')
            shader, receipt = compile_gpu_particle_compaction(body['field_layout'],matches[0])
            name = body['source_filename'].replace('_update.comp','_compact')
            path = Path(scratch)/(name+'.comp');path.write_text(shader);spv = path.with_suffix('.spv')
            subprocess.run([compiler,'--target-env=vulkan1.0','-O',str(path),'-o',str(spv)],check=True,timeout=60)
            subprocess.run([validator,'--target-env','vulkan1.0',str(spv)],check=True,timeout=30)
            bytecode = spv.read_bytes()
            receipt.update(source_program=body['source_program'],field_layout=body['field_layout'],
                source_filename=name+'.comp',spirv_filename=name+'.spv',spirv_sha256=digest(bytecode))
            output.append((receipt,shader.encode(),bytecode))
    if len(output) != bodies['gpu_emitters_required'] or len(output) != schedules['certified']:
        raise ValueError('GPU_COMPACTION_BATCH_INCOMPLETE')
    if (root/'manifest.json').read_bytes() != body_bytes or (root/'source_composite_schedule.json').read_bytes() != schedule_bytes:
        raise ValueError('GPU_COMPACTION_SOURCE_CHANGED_DURING_COMPILE')
    for receipt,shader,spv in output:
        atomic(root/receipt['source_filename'],shader);atomic(root/receipt['spirv_filename'],spv)
    result = {'schema':'solum.source-gpu-compaction-batch/v1','status':'COMPILE_PASS',
        'body_manifest_sha256':digest(body_bytes),'schedule_sha256':digest(schedule_bytes),
        'compiler_sha256':digest((code/'gpu_particle_compaction.py').read_bytes()),
        'programs':[r for r,_,_ in output],'gpu_executed':False,'UE_parity':False}
    atomic(root/'compaction_manifest.json',(json.dumps(result,sort_keys=True,indent=2)+'\n').encode())
    return {'status':result['status'],'programs_compiled':len(output),'gpu_executed':False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('root')
    print(json.dumps(prepare(parser.parse_args().root)))
