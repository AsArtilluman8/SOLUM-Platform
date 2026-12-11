#!/usr/bin/env python3
"""Compile a whole source GPU batch, retain fixed compact outputs. NO execution.

All independent programs are assessed before publishing; incomplete batch emits
causal rejects instead of a partially admitted runtime or a guessed shader.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from ueassettool.gpu_particle_program import compile_gpu_particle_program, SOURCE_REVISION


def digest(data):return hashlib.sha256(data).hexdigest()


def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    descriptor,temporary=tempfile.mkstemp(prefix='.gpu-program-',dir=path.parent)
    try:
        with os.fdopen(descriptor,'wb') as stream:stream.write(data)
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)


def prepare(packet_path,source_path,curves_path,authority_root):
    paths=list(map(Path,(packet_path,source_path,curves_path)))
    snapshots=[p.read_bytes() for p in paths]
    packet,source,curves=map(json.loads,snapshots)
    if source['source']['engine']!='5.1.1-23901901 ++UE5+Release-5.1':
        raise ValueError('GPU_BATCH_EXACT_ENGINE_REQUIRED')
    preflight=packet['particle_stage_preflight']
    if packet['schema']!='solum.source-component-runtime-bundle/v1' \
            or packet['source']['sha256']!=source['source']['sha256'] \
            or preflight['source_root_sha256']!=source['source']['sha256'] \
            or preflight['native_curve_sha256']!=digest(snapshots[2]):
        raise ValueError('GPU_BATCH_SOURCE_IDENTITY_MISMATCH')
    rows=preflight['rows']
    if [r['emitter'] for r in rows]!=packet['emitter_binding_order'] \
            or len(rows)!=preflight['required_enabled_emitters']:
        raise ValueError('GPU_BATCH_SOURCE_ORDER_OR_COVERAGE_MISMATCH')
    authority=Path(authority_root)/'Engine/Plugins/FX/Niagara/Shaders/Private'
    source_files=['NiagaraEmitterInstanceShader.usf','NiagaraDataInterfaceCurveTemplate.ush']
    if Path(authority_root).name!=SOURCE_REVISION:
        raise ValueError('GPU_BATCH_AUTHORITY_REVISION_MISMATCH')
    provenance={name:digest((authority/name).read_bytes()) for name in source_files}
    compiler=shutil.which('glslc');validator=shutil.which('spirv-val')
    if not compiler or not validator:raise ValueError('GPU_BATCH_EXISTING_SHADER_TOOLS_REQUIRED')
    outputs=[];rejects=[];gpu_count=0
    with tempfile.TemporaryDirectory(prefix='solum-gpu-batch-') as scratch:
        for row_index,row in enumerate(rows):
            if row['spawn']['sim_target']!='ENiagaraSimTarget::GPUComputeSim':continue
            gpu_count+=1;layout={}
            try:
                contract=row.get('source_dataset_contract')
                if not contract or not contract['source_script'].endswith(':'+row['emitter'].rsplit('.',1)[1]+'.GPUComputeScript'):
                    raise ValueError('GPU_SOURCE_WRAPPER_DATASET_CONTRACT_REQUIRED')
                layout={name:tuple(shape) for name,shape in contract['field_layout'].items()}
                for stage in ('spawn','update'):
                    if row[stage]['source_identity'] != row['emitter']+('.SpawnScript' if stage=='spawn' else '.UpdateScript'):
                        raise ValueError('GPU_STAGE_CALLER_IDENTITY_MISMATCH')
                    _,m=compile_gpu_particle_program(row[stage],curves,source_revision=SOURCE_REVISION)
                    for field in m['field_layout']:
                        shape=(field['kind'],field['width'])
                        if field['name'] in layout and layout[field['name']]!=shape:
                            raise ValueError('GPU_PAIR_SHARED_LAYOUT_TYPE_CONFLICT')
                        layout[field['name']]=shape
            except (ValueError,KeyError,TypeError) as failure:
                rejects.append({'OWNER':'GPU_BATCH_PAIR_LAYOUT','INPUT_STATE':row['emitter'],
                    'REASON_CODE':str(failure),'EXPECTED':'complete source pair','ACTUAL':'pair rejected','ACTION_TAKEN':'CONTINUE_INDEPENDENT_PAIRS'})
                continue
            for stage in ('spawn','update'):
                try:
                    shader,manifest=compile_gpu_particle_program(row[stage],curves,source_revision=SOURCE_REVISION,field_layout=layout,
                        previous_snapshots=contract['previous_snapshots']['birth' if stage=='spawn' else 'existing'],
                        birth_zero_fields=contract['birth_zero_fields'] if stage=='spawn' else None,
                        initial_snapshots=contract['initial_snapshots'],source_unique_id=True,source_spawn_schedule=True)
                    name=f'{row_index:02d}_{stage}'
                    path=Path(scratch)/(name+'.comp');path.write_text(shader)
                    spv=path.with_suffix('.spv')
                    compiled=subprocess.run([compiler,'--target-env=vulkan1.0','-O',str(path),'-o',str(spv)],capture_output=True,text=True,timeout=60)
                    if compiled.returncode:raise ValueError('GPU_SHADER_COMPILE:'+compiled.stderr[:1500])
                    validated=subprocess.run([validator,'--target-env','vulkan1.0',str(spv)],capture_output=True,text=True,timeout=30)
                    if validated.returncode:raise ValueError('GPU_SPIRV_VALIDATE:'+validated.stderr[:1500])
                    bytecode=spv.read_bytes();manifest.update(source_program=row['emitter'],stage=stage,
                        source_filename=name+'.comp',spirv_filename=name+'.spv',spirv_sha256=digest(bytecode),spirv_bytes=len(bytecode))
                    outputs.append((manifest,shader.encode(),bytecode))
                except (ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as failure:
                    rejects.append({'OWNER':'GPU_SOURCE_SHADER_LOWERING','INPUT_STATE':row['emitter']+':'+stage,
                        'REASON_CODE':str(failure),'EXPECTED':'validated original residual SPIRV','ACTUAL':'stage rejected','ACTION_TAKEN':'NO_RUNTIME_ADMISSION_CONTINUE_INDEPENDENT_STAGES'})
    if any(p.read_bytes()!=b for p,b in zip(paths,snapshots)):
        raise ValueError('GPU_BATCH_INPUT_CHANGED_DURING_COMPILE')
    receipt={'schema':'solum.source-gpu-program-batch/v1','status':'FAIL' if rejects else 'COMPILE_PASS',
        'input_identities':{str(p):digest(b) for p,b in zip(paths,snapshots)},
        'source_revision':SOURCE_REVISION,'source_authority':provenance,
        'compiler_source_sha256':digest(Path(__file__).parents[1].joinpath('src/ueassettool/gpu_particle_program.py').read_bytes()),
        'gpu_emitters_required':gpu_count,'programs_compiled':len(outputs),'programs_required':2*gpu_count,
        'programs':[m for m,_,_ in outputs],'rejects':rejects,'gpu_executed':False,'runtime_admitted':False,'UE_parity':False,
        'NEXT_EXACT_ACTION':'Revalidate six existing native GPU pairs with wrapper fields/Previous/Initial/UniqueID int bits;then source scheduler and parent consumers. Compilation is not physical or visual parity.'}
    if not gpu_count:raise ValueError('GPU_BATCH_EMPTY')
    destination=paths[0].parent/'gpu_programs'
    if not rejects:
        for manifest,shader,bytecode in outputs:
            atomic(destination/manifest['source_filename'],shader)
            atomic(destination/manifest['spirv_filename'],bytecode)
    atomic(destination/'manifest.json',(json.dumps(receipt,sort_keys=True,indent=2)+'\n').encode())
    return {k:v for k,v in receipt.items() if k not in ('programs','source_authority','input_identities')}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('packet','source','curves','authority_root'):parser.add_argument(name)
    args=parser.parse_args()
    result=prepare(args.packet,args.source,args.curves,args.authority_root)
    print(json.dumps(result,separators=(',',':')))
    raise SystemExit(0 if result['status']=='COMPILE_PASS' else 1)
