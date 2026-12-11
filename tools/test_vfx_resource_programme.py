"""One aggregate typed resource compiler/cache packet; not whole-group credit.

Runtime checks use these same source fixtures through the existing factory.
No asset-name checks, host particle evaluator, or guessed resource providers.
"""
import argparse,copy,hashlib,json,subprocess,tempfile
from pathlib import Path
from test_vfx_programme import ROOT,LAB,fixture,instruction as ins

COMPILER=ROOT/'_work/vfx_stage_compiler_native_23'
CORE=LAB/'target_integration/core_resource_java_04'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def declaration(kind='int',width=1,type='ARRAY',initial=None,capacity=3,scope='EMITTER',semantics='UE51_GPU'):
    zero=False if kind=='bool'else 0
    return dict(type=type,kind=kind,width=width,scope=scope,semantics=semantics,sync='NONE',capacity=capacity,
                maximum_capacity=capacity,initial=initial if initial is not None else [[zero]*width],default=[zero]*width)
def source_fixture():
    s=fixture();s['id']='resource_shared_packet';s['execution_profile']='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1'
    s['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0])
    s['resources']={'Counter':declaration(type='COUNTER',capacity=1,initial=[[2147483646]],scope='SYSTEM')}
    for name,kind,width,value in [('Int','int',1,[11]),('Float','float',1,[1.25]),('Vector2','float',2,[1.25,2.5]),
                                  ('Vector3','float',3,[1.25,2.5,3.75]),('Color','float',4,[.25,.5,.75,1]),
                                  ('Bool','bool',1,[True]),('Position','position',3,[125,250,375])]:
        s['resources'][name]=declaration(kind,width,initial=[value]*3)
    for phase in ('INITIALIZE','UPDATE'):
        stage=s['stages'][phase];code=stage['instructions']
        def add(n):code.append(n);return len(code)-1
        def output(name,kind,width,node):
            s['attributes'][name]=dict(kind=kind,width=width,initial=[False if kind=='bool'else 0]*width)
            stage['fields'][name]=node
        true=add(ins('CONST','bool',values=[True]));false=add(ins('CONST','bool',values=[False]))
        amount=add(ins('CONST','int',values=[7]));index=add(ins('Util::ExecIndex','int'))
        for op,args,width in [('CounterGet',[],1),('CounterExchange',[false,amount],1),('CounterAdd',[true,amount],2),
                              ('CounterIncrement',[false],2),('CounterDecrement',[false],2)]:
            r=add(ins('Resource::'+op,'int',width,args=args,resource='Counter'));output('User.'+op,'int',width,r)
        for name,d in s['resources'].items():
            if name=='Counter':continue
            kind,width=d['kind'],d['width'];value=add(ins('CONST',kind,width,values=d['initial'][0]))
            for op,args,outkind,outwidth in [('ArrayLength',[],'int',1),('ArrayLastIndex',[],'int',1),
                     ('ArrayIsValidIndex',[index],'bool',1),('ArrayGet',[index],kind,width),
                     ('ArraySet',[false,index,value],'bool',1),('ArrayAdd',[true,value],'bool',1)]:
                r=add(ins('Resource::'+op,outkind,outwidth,args=args,resource=name));output('User.'+name+op,outkind,outwidth,r)
            if name=='Int':
                for op in ('ArrayAtomicAdd','ArrayAtomicMin','ArrayAtomicMax'):
                    r=add(ins('Resource::'+op,'int',2,args=[false,index,amount],resource=name));output('User.'+op,'int',2,r)
    return s
def pop_fixture():
    s=fixture();s['resources']={'Values':declaration(initial=[[4],[4],[4]],semantics='NATIVE')}
    s['attributes'].update({'User.pop':dict(kind='int',width=1,initial=[0]),'User.valid':dict(kind='bool',width=1,initial=[False])})
    for phase in ('INITIALIZE','UPDATE'):
        stage=s['stages'][phase];code=stage['instructions'];skip=len(code);code.append(ins('CONST','bool',values=[phase=='UPDATE']))
        r=len(code);code.append(ins('Resource::ArrayPop','int',args=[skip],resource='Values'))
        stage['fields']['User.pop']=r;stage['fields']['User.valid']=len(code);code.append(ins('Resource::OperationValid','bool',args=[r]))
    return s
def cold():
    from test_vfx_stage_native_compiler import identity
    identity(COMPILER);out=LAB/'evidence/core_c4_resource_programme_cold_01.json'
    if out.exists():raise RuntimeError('IMMUTABLE_RESOURCE_COLD_RECEIPT')
    results=[];base=source_fixture()
    def check(name,s,reason=None):
        p=subprocess.run([str(COMPILER/'solum-vfx-stage-compiler'),'--spirv'],input=json.dumps(s).encode(),capture_output=True,timeout=18)
        error=p.stderr.decode(errors='replace')[-800:]
        ok=p.returncode==0 if reason is None else p.returncode==2 and not p.stdout and reason in error
        results.append(dict(name=name,status='PASS'if ok and reason is None else'EXPECTED_REJECT'if ok else'FAIL',reason=error,
                            source_sha256=hashlib.sha256(json.dumps(s,sort_keys=True,separators=(',',':')).encode()).hexdigest()))
    check('all_counter_and_array_types_and_operations',base)
    pop=pop_fixture();check('native_pop_paired_status_single_mutation',pop)
    called=copy.deepcopy(base);called['functions']['readCounter']=dict(parameters=[],effects=['RESOURCE_ACCESS'],
        instructions=[ins('Resource::CounterGet','int',resource='Counter')],result=0)
    stage=called['stages']['UPDATE'];stage['fields']['User.CounterGet']=len(stage['instructions']);stage['instructions'].append(ins('CALL','int',function='readCounter'))
    check('effectful_resource_call',called)
    for name,change,reason in [
        ('unmarked_effect',lambda s:s['functions']['readCounter'].pop('effects'),'AUTHORED_FUNCTION_EFFECTS_REQUIRED'),
        ('missing_resource',lambda s:s['resources'].pop('Counter'),'AUTHORED_RESOURCE_BINDING_MISSING'),
        ('counter_vector',lambda s:s['resources']['Counter'].update(width=2,initial=[[1,2]],default=[0,0]),'AUTHORED_RESOURCE_SHAPE'),
        ('source_cpu',lambda s:s['resources']['Counter'].update(semantics='UE51_CPU'),'RESOURCE_CPU_EXECUTION_NOT_BOUND'),
        ('unbound_sync',lambda s:s['resources']['Counter'].update(sync='BOTH'),'RESOURCE_CPU_GPU_SYNC_NOT_BOUND'),
        ('position_missing_frame',lambda s:s.pop('position_frame'),'AUTHORED_POSITION_FRAME_REQUIRED'),
        ('insufficient_capacity',lambda s:s['resources']['Int'].update(maximum_capacity=1),'RESOURCE_DECLARATION_CAPACITY_INVALID'),
    ]:
        bad=copy.deepcopy(called);change(bad);check(name,bad,reason)
    bad=copy.deepcopy(pop);bad['resources']['Values']['semantics']='UE51_GPU'
    check('source_undefined_pop_slot_not_guessed',bad,'RESOURCE_UE51_GPU_POP_UNDEFINED_SLOT_UNAVAILABLE')
    for op in ('ArrayClear','ArrayResize'):
        bad=copy.deepcopy(pop);bad['stages']['INITIALIZE']['instructions'][-2]['op']='Resource::'+op
        check('system_emitter_only_'+op,bad,'AUTHORED_PROGRAM_OPERATION_UNAVAILABLE')
    folder=ROOT/'_work/vfx_resource_cold_packet_01';folder.mkdir(exist_ok=False)
    for name,s in [('all',base),('pop',pop),('call',called)]:
        (folder/(name+'.json')).write_text(json.dumps(s,sort_keys=True,separators=(',',':')))
    result=dict(status='RESOURCE_SOURCE_COLD_PASS_NOT_GPU'if all(r['status']!='FAIL'for r in results)else'RESOURCE_SOURCE_COLD_FAILED',
        results=results,whole_group_credit=0,compiler_sha256=sha(COMPILER/'solum-vfx-stage-compiler'),
        inputs_sha256={str(ROOT/p):sha(ROOT/p)for p in('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','apps/engine/src/main/cpp/vfx/SolumVfxResourceData.h',
            'tools/test_vfx_resource_programme.py')},fixtures=str(folder))
    out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
    if result['status']=='RESOURCE_SOURCE_COLD_FAILED':raise SystemExit(1)
def jni():
    out=LAB/'evidence/core_c4_resource_programme_jni_01.json';folder=ROOT/'_work/vfx_resource_cold_packet_01'
    if out.exists():raise RuntimeError('IMMUTABLE_RESOURCE_JNI_RECEIPT')
    jar=CORE/'classes.jar';stamp=json.loads((CORE/'compile_receipt.json').read_bytes())
    if stamp['status']!='TARGETED_JAVA_COMPILE_PASS'or sha(jar)!=stamp['artifact_sha256']:raise RuntimeError('RESOURCE_CORE_JAR')
    for path,digest in stamp['inputs_sha256'].items():
        if sha(path)!=digest:raise RuntimeError('RESOURCE_JAVA_SOURCE_DRIFT:'+path)
    results=[]
    with tempfile.TemporaryDirectory(prefix='solum-resource-jni-')as temp:
        helper=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxResourceProgrammeCheck.java'
        commands=[['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',temp,str(helper)],
                  ['java','-Xmx128m','-Djava.library.path='+str(COMPILER),'-cp',temp+':'+str(jar),
                   'com.solum.engine.vfx.SolumVfxResourceProgrammeCheck',str(folder),str(ROOT/'_work/vfx_vertex_fixture_frame_bundle_01')]]
        for command in commands:
            p=subprocess.run(command,capture_output=True,text=True,timeout=30)
            results.append(dict(command=command,returncode=p.returncode,stdout=p.stdout[-2000:],stderr=p.stderr[-2000:]))
            if p.returncode:break
    result=dict(status='RESOURCE_COMPILER_JNI_PASS_NOT_GPU'if len(results)==2 and not any(r['returncode']for r in results)else'FAIL',
        results=results,compiler_module_sha256=sha(COMPILER/'libsolum-vfx-stage-compiler.so'),whole_group_credit=0)
    out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
    if result['status']=='FAIL':raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('cold','jni'));a=p.parse_args()
    (cold if a.action=='cold'else jni)()
