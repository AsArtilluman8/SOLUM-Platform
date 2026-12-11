"""Aggregate SOURCE population packet over all retained independent GPU pairs.

No new asset extraction,world/clock,CPU particle simulation or visual credit.
Only changed Spawn kernels are compiled;unchanged Update/compaction are reused
after exact layout/hash/source identity checks. Run under existing guard.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent/'ue_asset_tool/src'))
from ueassettool.gpu_particle_program import compile_gpu_particle_program,SOURCE_REVISION

ROOT=Path(__file__).resolve().parents[1]
LAB=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')
BASE=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior')
OUT=ROOT/'_work/vfx_source_population_fixture_01'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def need(value,reason):
    if not value:raise ValueError(reason)

def linked_cold():
    """One collect-all cold contract check;never grants runtime acceptance."""
    import copy
    from test_vfx_programme import fixture,instruction
    compiler=ROOT/'_work/vfx_stage_compiler_native_25/solum-vfx-stage-compiler'
    source=fixture();source['particle_input']=dict(stride_fields=8,capacity=8,fields={})
    code=[instruction('CONST','int',values=[0])];outputs={}
    shapes=[('float',1),('float',2),('float',3),('float',4),('int',1),('bool',1)]
    for i,(kind,width)in enumerate(shapes):
        name='Particles.Linked'+str(i);target='User.linked'+str(i)
        source['particle_input']['fields'][name]=dict(kind=kind,width=width,slot=i)
        source['attributes'][target]=dict(kind=kind,width=width,initial=[False if kind=='bool'else 0]*width)
        code.append(instruction('LINKED_PARTICLE_FIELD',kind,width,args=[0],source_field=name))
        outputs[target]=len(code)-1
    source['stages']['UPDATE']=dict(instructions=code,fields=outputs)
    results=[]
    def check(name,document,reason=None):
        response=subprocess.run([str(compiler),'--spirv'],input=json.dumps(document),text=True,
            capture_output=True,timeout=20)
        if reason:
            ok=response.returncode==2 and reason in response.stderr
        else:
            ok=response.returncode==0
            if ok:
                cooked=json.loads(response.stdout);shader=cooked['stages']['UPDATE']['shader']
                ok=('particleLink' in shader and 'readonly buffer LinkedParticles' in shader
                    and 'floatBitsToInt(linkedParticles' in shader)
        results.append(dict(name=name,status='PASS'if ok else'FAIL',expected=reason or'TYPED_SPIRV_COMPILE',
            actual=response.stderr[-800:]if response.returncode else'compiled',whole_group_credit=0))
    check('typed_float1_to4_int_bool',source)
    resource=copy.deepcopy(source);resource['resources']={'User.Values':dict(type='ARRAY',kind='float',width=1,
        scope='EMITTER',semantics='NATIVE',sync='NONE',capacity=2,maximum_capacity=2,initial=[[1]],default=[0])}
    check('shared_resource_and_particle_bindings',resource)
    for name,mutate,reason in[
        ('missing_input',lambda s:s.pop('particle_input'),'AUTHORED_LINKED_PARTICLE_BINDING_TYPE'),
        ('field_unbound',lambda s:s['stages']['UPDATE']['instructions'][1].update(source_field='Particles.Missing'),'AUTHORED_LINKED_PARTICLE_BINDING_TYPE'),
        ('wrong_type',lambda s:s['stages']['UPDATE']['instructions'][1].update(kind='int'),'AUTHORED_LINKED_PARTICLE_BINDING_TYPE'),
        ('wrong_index',lambda s:s['stages']['UPDATE']['instructions'][0].update(kind='float'),'AUTHORED_LINKED_PARTICLE_BINDING_TYPE'),
        ('missing_index',lambda s:s['stages']['UPDATE']['instructions'][1].update(args=[]),'AUTHORED_LINKED_PARTICLE_BINDING_TYPE'),
        ('duplicate_slot',lambda s:s['particle_input']['fields']['Particles.Linked1'].update(slot=0),'AUTHORED_LINKED_PARTICLE_FIELD_SLOT'),
        ('slot_outside_stride',lambda s:s['particle_input']['fields']['Particles.Linked1'].update(slot=8),'AUTHORED_LINKED_PARTICLE_FIELD_SLOT'),
        ('zero_capacity',lambda s:s['particle_input'].update(capacity=0),'AUTHORED_LINKED_PARTICLE_LAYOUT'),
        ('oversized_stride',lambda s:s['particle_input'].update(stride_fields=257),'AUTHORED_LINKED_PARTICLE_LAYOUT')]:
        document=copy.deepcopy(source);mutate(document);check(name,document,reason)
    receipt=dict(status='COLD_PASS_NOT_RUNTIME'if all(r['status']=='PASS'for r in results)else'FAIL',
        compiler_sha256=sha(compiler),results=results,whole_group_credit=0,
        remaining='Native binding build/GPU consumer plus ordinary component/cache transport;not full sprite/mesh/ribbon parity')
    target=LAB/'evidence/core_c4_linked_particle_cold_01.json'
    target.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
    need(receipt['status']=='COLD_PASS_NOT_RUNTIME','LINKED_PARTICLE_COLD_INDEPENDENT_FAILURES')

def linked_prepare():
    """Reuse six source pairs;compile only the new read-only GPU consumers."""
    import copy,struct
    from test_vfx_programme import fixture,instruction
    old=ROOT/'_work/vfx_source_population_fixture_02';manifest=old/'manifest.json'
    data=json.loads(manifest.read_bytes());need(data['status']=='COMPILE_PASS','LINKED_SOURCE_FIXTURE_REQUIRED')
    compiler=ROOT/'_work/vfx_stage_compiler_native_25/solum-vfx-stage-compiler'
    for path,pin in data['inputs_sha256'].items():need(sha(path)==pin,'LINKED_SOURCE_INPUT_CHANGED:'+path)
    out=ROOT/'_work/vfx_source_population_fixture_linked_01';need(not out.exists(),'LINKED_FIXTURE_ALREADY_EXISTS');out.mkdir()
    data=copy.deepcopy(data);rejects=[]
    for number,pair in enumerate(data['pairs']):
        try:
            for phase in('spawn','update','compact'):
                entry=pair[phase];need(sha(old/entry['file'])==entry['sha256'],'LINKED_SOURCE_KERNEL_CHANGED')
                shutil.copyfile(old/entry['file'],out/entry['file'])
            source=fixture();source['id']='linked_particle_consumer_'+str(number)
            layout=pair['field_layout'];source['attributes']['User.SourceRow']=dict(kind='int',width=1,initial=[0])
            source['particle_input']=dict(stride_fields=len(layout),capacity=8,fields={
                f['name']:dict(kind=f['kind'],width=f['width'],slot=f['offset_vec4'])for f in layout})
            code=[instruction('CURRENT_PARTICLE_FIELD','int',source_field='User.SourceRow')];outputs={}
            for i,field in enumerate(layout):
                target='User.Copy%03d'%i
                source['attributes'][target]=dict(kind=field['kind'],width=field['width'],initial=[False if field['kind']=='bool'else 0]*field['width'])
                code.append(instruction('LINKED_PARTICLE_FIELD',field['kind'],field['width'],args=[0],source_field=field['name']))
                outputs[target]=len(code)-1
            source['stages']['UPDATE']=dict(instructions=code,fields=outputs)
            response=subprocess.run([str(compiler),'--spirv'],input=json.dumps(source),text=True,capture_output=True,timeout=25)
            need(response.returncode==0,'LINKED_CONSUMER_COMPILE:'+response.stderr[-600:]);cooked=json.loads(response.stdout)
            fields=cooked['field_layout'];offsets={f['name']:f['offset_vec4']for f in fields}
            record=b''.join(struct.pack('<4I',*f['seed_bits'])for f in fields);seed=bytearray(record*3)
            for row in range(3):struct.pack_into('<i',seed,row*len(record)+offsets['User.SourceRow']*16,row)
            consumer=dict(fields=len(fields),position_field=offsets['Particles.Position'],copies=[
                dict(name=f['name'],source_offset=f['offset_vec4']*16,consumer_offset=offsets['User.Copy%03d'%i]*16,width=f['width'])for i,f in enumerate(layout)])
            for name in('initialize','update','seed'):
                payload=seed if name=='seed'else struct.pack('<'+'I'*len(cooked['stages'][name.upper()]['spirv_words']),*cooked['stages'][name.upper()]['spirv_words'])
                path=out/(str(number)+'_linked_'+name+'.bin');path.write_bytes(payload)
                consumer[name]=dict(file=path.name,sha256=sha(path))
            sourcepath=out/(str(number)+'_linked_source.json');sourcepath.write_text(json.dumps(source,sort_keys=True)+'\n')
            consumer['source']=dict(file=sourcepath.name,sha256=sha(sourcepath))
            pair['linked_consumer']=consumer
        except (ValueError,KeyError,subprocess.TimeoutExpired)as error:
            rejects.append(dict(OWNER='LINKED_PARTICLE_CONSUMER_PREPARATION',REASON_CODE=str(error),
                INPUT_STATE=pair['source_program'],EXPECTED='typed source lanes and retained kernels',ACTUAL='not prepared',
                ACTION_TAKEN='continue independent source pairs;no runtime credit'))
    data.update(status='FAIL'if rejects else'COMPILE_PASS',rejects=rejects,rebound_from=str(manifest),
        rebound_manifest_sha256=sha(manifest),source_shader_compiles=0,linked_consumer_compiles=len(data['pairs'])-len(rejects),
        scope='READ_ONLY_TYPED_SOURCE_TO_EXISTING_GPU_PROGRAMME_AND_VERTEX_PORT;not sprite/mesh/ribbon construction or ordinary component admission',
        source_code_sha256={str(p):sha(p)for p in(
            ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h',ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxGpuProgramme.h',
            ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h',compiler,Path(__file__).resolve())})
    (out/'manifest.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(dict(status=data['status'],pairs=len(data['pairs']),rejects=rejects,output=str(out))))
    need(not rejects,'LINKED_CONSUMER_BATCH_PREPARATION_FAILED')

def rebind():
    """New owner revision,not a recompilation or overwrite of retained proof."""
    destination=ROOT/'_work/vfx_source_population_fixture_02'
    old=OUT/'manifest.json';data=json.loads(old.read_bytes())
    need(data['status']=='COMPILE_PASS'and len(data['pairs'])==6 and not data['rejects'],
        'SOURCE_POPULATION_REBIND_COMPLETE_INPUT_REQUIRED')
    compiler=ROOT/'tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py'
    need(sha(compiler)==data['source_code_sha256'][str(compiler)],'SOURCE_POPULATION_REBIND_SHADER_COMPILER_CHANGED')
    for path,digest in data['inputs_sha256'].items():need(sha(path)==digest,'SOURCE_POPULATION_REBIND_SOURCE_CHANGED:'+path)
    need(not destination.exists(),'SOURCE_POPULATION_REBIND_OUTPUT_EXISTS')
    for pair in data['pairs']:
        for phase in('spawn','update','compact'):
            entry=pair[phase];need(sha(OUT/entry['file'])==entry['sha256'],'SOURCE_POPULATION_REBIND_KERNEL_CHANGED')
    destination.mkdir()
    for pair in data['pairs']:
        for phase in('spawn','update','compact'):
            entry=pair[phase];shutil.copyfile(OUT/entry['file'],destination/entry['file'])
    data.update(rebound_from=str(old),rebound_manifest_sha256=sha(old),shader_compiles_this_revision=0,
        owner_revision_reason='Previously written native view/count-clear/cold-lifetime/input-rejection packet;new execution required',
        source_code_sha256={str(p):sha(p)for p in(compiler,
            ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h',Path(__file__).resolve())})
    (destination/'manifest.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(dict(status='COMPILE_PASS',pairs=6,reused_kernels=18,shader_compiles=0,output=str(destination))))

def prepare():
    packet=BASE/'ultimate_chain_shield/import_pipeline/source_component_runtime_bundle.json'
    retained=packet.parent/'gpu_programs'
    paths=[packet,BASE/'source_native_curve_bindings.json',retained/'manifest.json',retained/'compaction_manifest.json']
    hashes={str(p):sha(p)for p in paths}
    document,curves,old,compact=[json.loads(p.read_bytes())for p in paths]
    need(old['status']==compact['status']=='COMPILE_PASS','SOURCE_POPULATION_RETAINED_COMPILE_REQUIRED')
    need(compact['body_manifest_sha256']==sha(paths[2]),'SOURCE_POPULATION_COMPACTION_IDENTITY')
    rows=[r for r in document['particle_stage_preflight']['rows']if r['spawn']['sim_target']=='ENiagaraSimTarget::GPUComputeSim']
    need(len(rows)==6,'SOURCE_POPULATION_SIX_PAIR_BASELINE')
    need(not OUT.exists(),'SOURCE_POPULATION_FIXTURE_ALREADY_EXISTS')
    OUT.mkdir()
    results=[];pairs=[];rejects=[]
    for index,row in enumerate(rows):
        # Collect every independent pair failure,not only the first one.
        try:
            stages={s:next(p for p in old['programs']if p['source_program']==row['emitter']and p['stage']==s)for s in('spawn','update')}
            capture=next(p for p in compact['programs']if p['source_program']==row['emitter'])
            layout=stages['spawn']['field_layout']
            need(layout==stages['update']['field_layout']==capture['field_layout'],'SOURCE_POPULATION_PAIR_LAYOUT_MISMATCH')
            for stage in stages.values():
                for key,hashkey in(('source_filename','shader_sha256'),('spirv_filename','spirv_sha256')):
                    name=retained/stage[key];need(sha(name)==stage[hashkey],'SOURCE_POPULATION_RETAINED_BODY_CHANGED');hashes[str(name)]=sha(name)
            need(stages['spawn']['required_inputs']=={'current':[],'initial':[]},'SOURCE_POPULATION_UNBOUND_NEWBORN_INPUT')
            contract=row['source_dataset_contract'];shapes={f['name']:(f['kind'],f['width'])for f in layout}
            options=dict(source_revision=SOURCE_REVISION,field_layout=shapes,
                previous_snapshots=contract['previous_snapshots']['birth'],birth_zero_fields=contract['birth_zero_fields'],
                initial_snapshots=contract['initial_snapshots'],source_unique_id=True,source_spawn_schedule=True)
            unchanged,baseline=compile_gpu_particle_program(row['spawn'],curves,**options)
            need(hashlib.sha256(unchanged.encode()).hexdigest()==stages['spawn']['shader_sha256'],
                'SOURCE_POPULATION_RETAINED_SPAWN_SEMANTICS_CHANGED')
            shader,manifest=compile_gpu_particle_program(row['spawn'],curves,capture_birth_initial=True,**options)
            need(manifest['field_layout']==layout,'SOURCE_POPULATION_CAPTURE_CHANGED_LAYOUT')
            source=OUT/(str(index)+'_spawn.comp');source.write_text(shader)
            binary=source.with_suffix('.spv')
            for command in([
                shutil.which('glslc'),'--target-env=vulkan1.0','-O',str(source),'-o',str(binary)],
                [shutil.which('spirv-val'),'--target-env','vulkan1.0',str(binary)]):
                need(command[0],'SOURCE_POPULATION_EXISTING_SHADER_TOOLS_REQUIRED')
                r=subprocess.run(command,capture_output=True,text=True,timeout=18)
                need(r.returncode==0,'SOURCE_POPULATION_SHADER_COMPILE:'+r.stderr[-1200:])
            files={'spawn':dict(file=binary.name,sha256=sha(binary))}
            for name,entry in(('update',stages['update']),('compact',capture)):
                source=retained/entry['spirv_filename'];need(sha(source)==entry['spirv_sha256'],'SOURCE_POPULATION_RETAINED_SPIRV_CHANGED')
                hashes[str(source)]=sha(source);target=OUT/(str(index)+'_'+name+'.spv');shutil.copyfile(source,target)
                files[name]=dict(file=target.name,sha256=sha(target))
            pairs.append(dict(source_program=row['emitter'],field_layout=layout,**files))
            results.append(dict(source_program=row['emitter'],status='PASS',changed_spawn_compiled=True,
                unchanged_update_and_compaction_reused=True,initial_capture_contract=manifest['initial_capture_contract']))
        except (ValueError,KeyError,StopIteration,subprocess.TimeoutExpired)as error:
            rejects.append(dict(OWNER='SOURCE_GPU_POPULATION_ADMISSION',REASON_CODE=str(error),INPUT_STATE=row['emitter'],
                EXPECTED='retained source pair/layout plus birth capture',ACTUAL='not admitted',ACTION_TAKEN='CONTINUE_INDEPENDENT_PAIRS'))
    need(all(sha(p)==digest for p,digest in hashes.items()),'SOURCE_POPULATION_INPUT_CHANGED_DURING_PREPARATION')
    result=dict(schema='solum.source-gpu-population-fixture/v1',status='FAIL'if rejects else'COMPILE_PASS',
        source_revision=SOURCE_REVISION,pairs=pairs,results=results,rejects=rejects,inputs_sha256=hashes,
        source_code_sha256={str(p):sha(p)for p in(ROOT/'tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py',
            ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h',Path(__file__).resolve())},
        gpu_executed=False,whole_group_credit=0,main_renderer_connected=False)
    (OUT/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],pairs=len(pairs),rejects=rejects)))
    need(not rejects,'SOURCE_POPULATION_BATCH_INCOMPLETE')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','rebind','linked-cold','linked-prepare']);args=p.parse_args()
    {'prepare':prepare,'rebind':rebind,'linked-cold':linked_cold,'linked-prepare':linked_prepare}[args.action]()
