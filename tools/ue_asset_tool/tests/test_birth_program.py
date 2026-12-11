"""Source selected Initialize -> actual canonical Java executor, no GPU claim."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from ueassettool.birth_program import Builder, compile_initialize_birth, compile_spawn_birth, compile_spawn_graph_birth, compile_update_graph_step, compile_spawn_rate_step, compile_emitter_state_step, compile_system_state_step, field_bounds, ordered_spawn_calls, verified_particle_stage_graph
from ueassettool.semantic_adapter import evaluate_initialize_birth, diagnose_particle_setup

ROOT = Path(__file__).resolve().parents[3]
DONORS = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior')
JAVA = ROOT / 'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java'
OPS = {'Numeric::Add':'ADD', 'Numeric::Subtract':'SUBTRACT', 'Numeric::Mul':'MUL',
       'Numeric::Div':'DIV', 'Numeric::Rand':'RAND', 'Numeric::Rand Float':'RAND_FLOAT',
       'Numeric::Rand Integer':'RAND_INT', 'Numeric::SeededRand':'SEEDED_RAND',
       'Numeric::SeededRand Float':'SEEDED_RAND_FLOAT', 'Numeric::SeededRand Integer':'SEEDED_RAND_INT'}


def literal(v):
    return str(int(v)) if type(v) is bool else repr(v)


def java_program(p):
    lines=[]
    for r in p['instructions']:
        args=','.join(map(str,r['args'])); vals=','.join(literal(v) for v in r.get('values',[]))
        component='Field.source('+json.dumps(r['source_field'])+').ordinal()' if r['op'] in ('CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD') else str(r.get('component',0))
        curve=','+json.dumps(r['curve_receiver'])+','+json.dumps(r['curve_source_sha256']) if r['op']=='NATIVE_CURVE' else ''
        lines.append('new Instruction(Op.%s,Kind.%s,%d,new int[]{%s},new double[]{%s},%s%s)' %
            (OPS.get(r['op'],r['op']),r['kind'].upper(),r['width'],args,vals,component,curve))
    return 'new SolumVfxBirthProgram(%s,%s,%s,%s,new Instruction[]{%s},new Field[]{%s},new int[]{%s},%s,%s)' % (
        str(p['sim_target'].endswith('::GPUComputeSim')).lower(),str(p['local_space']).lower(),
        json.dumps(p['source_sha256']),json.dumps(p['source_version']),','.join(lines),
        ','.join('Field.source('+json.dumps(k)+')' for k in p['fields']),
        ','.join(map(str,p['fields'].values())),str(p.get('update_program',False)).lower(),
        json.dumps(p.get('source_identity')))


class BirthProgramTests(unittest.TestCase):
    def test_recorded_snapshot_admission_is_exclusive_typed_and_resettable(self):
        fixture='''package com.solum.engine.vfx;
import java.nio.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class RecordedConsumerTest {public static void main(String[] args){
State[] current={new State(),new State()},initial={new State(),new State()};
SolumVfxRuntime.SourceParticleStep pool=new SolumVfxRuntime.SourceParticleStep(17,current,initial,0,2);
pool.bindRecordedSource("fixture.EmitterUpdateScript");
ByteBuffer b=ByteBuffer.allocate(32).order(ByteOrder.LITTLE_ENDIAN);
b.putFloat(0,12).putFloat(4,34).putFloat(8,56).putInt(16,0x4b800001);
SolumVfxRuntime.SourceParticleStep.RecordedFrame r=new SolumVfxRuntime.SourceParticleStep.RecordedFrame(
"fixture.EmitterUpdateScript",0,new Field[]{Field.POSITION,Field.UNIQUE_ID},new int[]{0,1},32,
b.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),1);
try{pool.stepRecorded(18,0,r);throw new AssertionError("foreign");}catch(IllegalStateException expected){}
pool.stepRecorded(17,0,r);
if(pool.aliveCount()!=1||!pool.alive(0)||pool.uniqueId(0)!=0x4b800001||current[0].get(Field.POSITION,1)!=34)
throw new AssertionError("recorded source not admitted");
if(initial[0].has(Field.POSITION)||pool.totalSpawned()!=0)throw new AssertionError("invented birth history");
pool.stepRecorded(17,1,r); // same capture tick at a faster render cadence is legal
try{pool.stepRecorded(17,1,r);throw new AssertionError("duplicate render frame");}catch(IllegalStateException expected){}
try{pool.step(17,2,.1f,null,false,null);throw new AssertionError("CPU duplicate");}catch(IllegalStateException expected){}
try{pool.bindGpuExecutor("fixture.EmitterUpdateScript",null);throw new AssertionError("GPU duplicate");}catch(IllegalStateException expected){}
SolumVfxRuntime.SourceParticleStep.RecordedFrame empty=new SolumVfxRuntime.SourceParticleStep.RecordedFrame(
"fixture.EmitterUpdateScript",1,new Field[]{Field.POSITION},new int[]{0},16,
ByteBuffer.allocate(0).asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),0);
pool.stepRecorded(17,2,empty);if(pool.aliveCount()!=0)throw new AssertionError("dead rows retained");
try{pool.stepRecorded(17,3,r);throw new AssertionError("capture time regressed");}catch(IllegalStateException expected){}
pool.reset();pool.stepRecorded(17,0,r);
b.putFloat(4,Float.NaN);
SolumVfxRuntime.SourceParticleStep.RecordedFrame bad=new SolumVfxRuntime.SourceParticleStep.RecordedFrame(
"fixture.EmitterUpdateScript",1,new Field[]{Field.POSITION},new int[]{0},32,
b.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),1);
try{pool.stepRecorded(17,1,bad);throw new AssertionError("NaN admitted");}catch(IllegalArgumentException expected){}
if(pool.alive(0)||pool.aliveCount()!=0)throw new AssertionError("failed frame still visible");
System.out.println("RECORDED_SOURCE_HOST_ADMISSION_NOT_DEVICE_PROOF");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-recorded-consumer-') as directory:
            path=Path(directory);source=path/'RecordedConsumerTest.java';source.write_text(fixture)
            classes=ROOT/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            result=subprocess.run(['javac','-cp',str(classes),'-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-Xprefer:source','-d',str(path),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(path)+':'+str(classes),'com.solum.engine.vfx.RecordedConsumerTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_degree_trig_composition_executes_existing_cpu_gpu_mode_kernel(self):
        import math
        programs=[];expected=[]
        for target in ('CPUSim','GPUComputeSim'):
            for op,fn in (('Numeric::Sine(Degrees)',math.sin),('Numeric::Cosine(Degrees)',math.cos),
                    ('Numeric::RadiansToDegrees',None)):
                b=Builder('ENiagaraSimTarget::'+target)
                value=b.operator(op,{'A':math.pi if fn is None else (-90.,0.,90.,180.)})
                field='Particles.SpriteRotation' if fn is None else 'Particles.Color'
                programs.append(b.finish({'fields':{field:value},
                    'source_identity':'CONTROLLED_SOURCE_DEGREE_TRIG','source_sha256':'a'*64,
                    'source_version':None,'context':{'local_space':False}}))
                programs[-1]['update_program']=True
                expected.append([180.] if fn is None else [fn(math.pi/180.0*v) for v in (-90.,0.,90.,180.)])
        code='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class DegreeTrigTest{public static void main(String[]a){SolumVfxBirthProgram[] ps={%s};
double[][] expected={%s};for(int i=0;i<ps.length;i++){Context c=new Context();c.available=true;c.gpu=i>=3;
State s=new State();c.currentParticleState=s;ps[i].execute(c,new Workspace(),s);
for(int k=0;k<expected[i].length;k++)if(Math.abs(s.get(i%%3==2?Field.SPRITE_ROTATION:Field.COLOR,k)-expected[i][k])>1e-5)
throw new AssertionError("source degree trig lane "+i+":"+k);}}}
'''%(','.join(java_program(p) for p in programs),','.join('new double[]{'+','.join(map(repr,values))+'}' for values in expected))
        with tempfile.TemporaryDirectory(prefix='solum-degree-trig-') as directory:
            root=Path(directory);source=root/'DegreeTrigTest.java';source.write_text(code)
            check=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(check.returncode,0,check.stderr)
            check=subprocess.run(['java','-cp',str(root),'DegreeTrigTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(check.returncode,0,check.stderr)

    def test_integer_select_existing_executor_cpu_gpu_typed_defaults(self):
        from ueassettool.module_eval import _integer_select_outputs
        fields={'Particles.Color':('/Script/CoreUObject.LinearColor',(0.2,0.3,0.4,0.5),(1.,1.,1.,1.)),
                'Particles.MeshOrientation':('/Script/CoreUObject.Quat4f',(1.,0.,0.,0.),(0.,0.,0.,1.)),
                'Particles.CameraOffset':('/Script/Niagara.NiagaraFloat',4.,0.)}
        checks=[]
        for target in ('ENiagaraSimTarget::CPUSim','ENiagaraSimTarget::GPUComputeSim'):
            for selector in (-1,0,1,2,2147483647,-2147483648):
                b=Builder(target)
                outputs=[dict(id=name,type={'object':value[0]}) for name,value in fields.items()]
                inputs=[dict(id=f'{case}:{o["id"]}',type=o['type']) for case in range(2) for o in outputs]
                inputs.append(dict(id='selector',name='Selector',type={'object':'/Script/Niagara.NiagaraInt32'}))
                def read(node,pin):
                    return b.ref(selector) if pin['id']=='selector' else fields[pin['id'].split(':',1)[1]][1]
                selected=_integer_select_outputs({'source_properties':{'NumOptionsPerVariable':2}},inputs,outputs,read)
                program=b.finish(dict(fields={p['id']:value for p,value in selected},source_sha256='a'*64,
                    source_version=None,source_identity='CONTROLLED_SOURCE_INTEGER_SELECT',context={'local_space':False}))
                program['update_program']=True
                checks.append('{SolumVfxBirthProgram p='+java_program(program)+';c.gpu=p.gpu;State s=new State();p.execute(c,new Workspace(),s);')
                for name,(_,matched,default) in fields.items():
                    values=matched if selector in (0,1) else default
                    if not isinstance(values,tuple):values=(values,)
                    for axis,value in enumerate(values):
                        checks.append('if(Math.abs(s.get(Field.source('+json.dumps(name)+'),'+str(axis)+')-'+str(value)
                            +')>1e-6)throw new AssertionError("typed default/case '+str(selector)+'");')
                checks.append('}')
        code='package com.solum.engine.vfx;import com.solum.engine.vfx.SolumVfxBirthProgram.*;public class IntegerSelectTest{public static void main(String[]args){Context c=new Context();c.available=true;c.currentParticleState=new State();'+''.join(checks)+'}}'
        with tempfile.TemporaryDirectory(prefix='solum-integer-select-') as temporary:
            root=Path(temporary);source=root/'IntegerSelectTest.java';source.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx96m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            run=subprocess.run(['java','-Xmx64m','-cp',str(root),'com.solum.engine.vfx.IntegerSelectTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)

    def test_selected_source_extra_fields_execute_and_keep_typed_snapshot_copy(self):
        b=Builder('ENiagaraSimTarget::CPUSim')
        values={'Particles.RotationalVelocityEnabled':True,'Particles.RotationalInertia':.25,
            'Particles.SpriteAlignment':(1.,0.,0.),'Particles.SpriteFacing':(0.,0.,1.),
            'Particles.CameraOffset':.75}
        program=b.finish(dict(fields=values,source_identity='CONTROLLED_SELECTED_FIELD_STORAGE',
            source_sha256='a'*64,source_version=None,context={'local_space':False}))
        program['update_program']=True
        code='''package com.solum.engine.vfx;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SelectedFieldsTest {public static void main(String[]args){
SolumVfxBirthProgram p=%s;Context c=new Context();c.available=true;
State state=new State(),copy=new State();c.currentParticleState=state;p.execute(c,new Workspace(),state);copy.copyFrom(state);
Field[] fields={Field.ROTATIONAL_VELOCITY_ENABLED,Field.ROTATIONAL_INERTIA,
Field.SPRITE_ALIGNMENT,Field.SPRITE_FACING,Field.CAMERA_OFFSET};
for(int i=0;i<fields.length;i++){
if(fields[i].ordinal()!=Field.ENGINE_SYSTEM_TICK_COUNT.ordinal()+1+i)throw new AssertionError("ordinal shift");
if(!copy.has(fields[i]))throw new AssertionError("copy lost field");}
if(copy.get(Field.ROTATIONAL_VELOCITY_ENABLED,0)!=1 || copy.get(Field.ROTATIONAL_INERTIA,0)!=.25f
||copy.get(Field.SPRITE_FACING,2)!=1 ||copy.get(Field.SPRITE_ALIGNMENT,0)!=1
||copy.get(Field.CAMERA_OFFSET,0)!=.75f)throw new AssertionError("source values");
java.nio.ByteBuffer payload=java.nio.ByteBuffer.allocate(80).order(java.nio.ByteOrder.LITTLE_ENDIAN);
for(int i=0;i<fields.length;i++)for(int k=0;k<fields[i].width;k++)payload.putFloat(i*16+k*4,copy.get(fields[i],k));
State mirror=new State();mirror.publishNativeParticleSnapshot(fields,new int[]{0,1,2,3,4},
payload.asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN),0);
for(Field f:fields)for(int k=0;k<f.width;k++)if(mirror.get(f,k)!=copy.get(f,k))throw new AssertionError("native mirror");
payload.putFloat(0,.5f);
try{mirror.publishNativeParticleSnapshot(fields,new int[]{0,1,2,3,4},
payload.asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN),0);throw new AssertionError("invalid bool accepted");}
catch(IllegalArgumentException expected){}
if(mirror.get(Field.ROTATIONAL_VELOCITY_ENABLED,0)!=1)throw new AssertionError("partial publication");
mirror.beginSourceBirth();for(Field f:fields)if(mirror.has(f))throw new AssertionError("stale generation field");
Field[] ribbonFields={Field.RIBBON_ID,Field.LIGHT_ENABLED};
java.nio.ByteBuffer typed=java.nio.ByteBuffer.allocate(32).order(java.nio.ByteOrder.LITTLE_ENDIAN);
typed.putInt(0,16777217);typed.putInt(4,Integer.MIN_VALUE);typed.putInt(16,-1);
mirror.publishNativeParticleSnapshot(ribbonFields,new int[]{0,1},typed.asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN),0);
if(mirror.getInt(Field.RIBBON_ID,0)!=16777217 || mirror.getInt(Field.RIBBON_ID,1)!=Integer.MIN_VALUE
||mirror.get(Field.LIGHT_ENABLED,0)!=1)throw new AssertionError("typed ribbon/light transport");
typed.putInt(16,2);
try{mirror.publishNativeParticleSnapshot(ribbonFields,new int[]{0,1},typed.asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN),0);
throw new AssertionError("arbitrary bool accepted");}catch(IllegalArgumentException expected){}
if(mirror.getInt(Field.RIBBON_ID,0)!=16777217 || mirror.get(Field.LIGHT_ENABLED,0)!=1)throw new AssertionError("partial typed publication");
}}
'''%java_program(program)
        with tempfile.TemporaryDirectory(prefix='solum-selected-fields-') as temporary:
            root=Path(temporary);source=root/'SelectedFieldsTest.java';source.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx96m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            run=subprocess.run(['java','-Xmx64m','-cp',str(root),'com.solum.engine.vfx.SelectedFieldsTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)

    def test_cpu_seeded_scalar_uses_source_common_pcg_not_vm_stream(self):
        from ueassettool.module_eval import _gpu_random
        b=Builder('ENiagaraSimTarget::CPUSim')
        reference={'source_release':'UE5.1.1','sim_target':'ENiagaraSimTarget::GPUComputeSim',
            'deterministic_counter':0,'nondeterministic_counter':0}
        seeds=(12345,882693397,-2147483648)
        args={'Max':1.2,'Seed 1':seeds[0],'Seed 2':seeds[1],'Seed 3':seeds[2]}
        outputs=[];expected=[]
        for _ in range(4):
            outputs.append(b.random('Numeric::SeededRand Float',args))
            expected.append(_gpu_random('Numeric::SeededRand Float',args,{'Niagara.GpuRandom':reference}))
        p=b.finish({'fields':{'Particles.Color':b.emit('PACK',outputs,width=4)},
            'source_identity':'fixture.SourceCommonSeededScalar','source_sha256':'a'*64,
            'source_version':None,'context':{'local_space':False}});p['update_program']=True
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class CpuSeededTest{public static void main(String[]args){
SolumVfxBirthProgram p=%s;float[] expected={%s};
for(int lane=0;lane<4;lane++){Context c=new Context();c.available=true;c.gpu=false;c.cpuLane=lane;c.cpuSeed=lane*7919;
State s=new State();c.currentParticleState=s;Workspace w=new Workspace();p.execute(c,w,s);
for(int i=0;i<4;i++)if(Float.floatToIntBits(s.get(Field.COLOR,i))!=Float.floatToIntBits(expected[i]))throw new AssertionError("source PCG mismatch "+i);}
}}
''' % (java_program(p),','.join(str(v)+'f' for v in expected))
        with tempfile.TemporaryDirectory(prefix='solum-seeded-scalar-') as directory:
            root=Path(directory);source=root/'CpuSeededTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-J-Xmx96m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx96m','-cp',str(root),'CpuSeededTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
        with self.assertRaisesRegex(ValueError,'CPU_RNG_UNLOWERED'):
            Builder('ENiagaraSimTarget::CPUSim').random('Numeric::SeededRand Float',{**args,'Max':(1.,2.)})

    def test_engine_rng_inputs_require_current_typed_publication(self):
        names=('Engine.Emitter.InstanceSeed','Engine.Emitter.RandomSeed',
               'Engine.System.RandomSeed','Engine.System.TickCount')
        programs=[]
        for name in names:
            b=Builder('ENiagaraSimTarget::CPUSim')
            read=b.current_particle_field(name,1,'int')
            p=b.finish({'fields':{'Particles.UniqueID':read},'source_identity':'fixture.CurrentInput',
                'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}})
            p['update_program']=True;programs.append(java_program(p))
        seed=Builder('ENiagaraSimTarget::CPUSim').finish({'fields':dict(zip(names,(-2147483648,2147483647,-1,12345))),
            'source_identity':'fixture.ExplicitInputs','source_sha256':'a'*64,'source_version':None,
            'context':{'local_space':False}})
        seed['update_program']=True
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class EngineInputsTest {public static void main(String[] args){
Context c=new Context();c.available=true;c.gpu=false;Workspace w=new Workspace();
SolumVfxBirthProgram[] reads={%s};SolumVfxBirthProgram seed=%s;
int[] expected={Integer.MIN_VALUE,Integer.MAX_VALUE,-1,12345};
for(int i=0;i<4;i++){State s=new State();c.currentParticleState=s;
try{reads[i].execute(c,w,s);throw new AssertionError("missing input accepted");}
catch(IllegalArgumentException e){if(!e.getMessage().contains("CURRENT_PARTICLE_FIELD_UNAVAILABLE:Engine."))throw e;}
seed.execute(c,w,s);reads[i].execute(c,w,s);
if(s.getInt(Field.UNIQUE_ID)!=expected[i])throw new AssertionError("int bits");}
}}
''' % (','.join(programs),java_program(seed))
        with tempfile.TemporaryDirectory(prefix='solum-engine-inputs-') as directory:
            root=Path(directory);source=root/'EngineInputsTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'EngineInputsTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_full_graph_constant_reuse_preserves_types_and_signed_zero(self):
        b=Builder('ENiagaraSimTarget::GPUComputeSim',reuse_constants=True)
        first=b.ref((1.,2.))
        for _ in range(600):self.assertIs(b.ref((1.,2.)),first)
        self.assertEqual(len(b.instructions),1)
        self.assertNotEqual(b.ref(0.).register,b.ref(-0.).register)
        self.assertNotEqual(b.ref(1).register,b.ref(1.).register)
        self.assertNotEqual(b.ref(True).register,b.ref(1).register)
        self.assertNotEqual(b.emit('CURRENT_STEP_DELTA').register,b.emit('CURRENT_STEP_DELTA').register)
        old=Builder('ENiagaraSimTarget::GPUComputeSim')
        self.assertNotEqual(old.ref(1.).register,old.ref(1.).register)

    def test_full_graph_pure_ssa_reuse_does_not_merge_live_or_random_calls(self):
        b=Builder('ENiagaraSimTarget::GPUComputeSim',reuse_constants=True,reuse_expressions=True)
        a=b.ref(2.);value=b.operator('Numeric::Mul',{'A':a,'B':3.})
        for _ in range(600):
            self.assertIs(b.operator('Numeric::Mul',{'A':a,'B':3.}),value)
        self.assertEqual(len(b.instructions),3)
        self.assertNotEqual(b.emit('OWNER_POSITION',width=3).register,b.emit('OWNER_POSITION',width=3).register)
        self.assertNotEqual(b.random('Numeric::Rand',{'Max':1.}).register,b.random('Numeric::Rand',{'Max':1.}).register)
        self.assertNotEqual(b.operator('Numeric::Div',{'A':a,'B':3.}).register,value.register)
        other=Builder('ENiagaraSimTarget::GPUComputeSim')
        with self.assertRaisesRegex(ValueError,'MIXED_OWNERS'):b.operator('Numeric::Add',{'A':a,'B':other.ref(2.)})

    def test_source_cpu_integer_rng_consumes_one_scalar_fraction(self):
        import struct
        builder=Builder('ENiagaraSimTarget::CPUSim')
        result=builder.random('Numeric::Rand Integer',{'Max':17})
        program=builder.finish(dict(fields={'Emitter.Module.SpawnOutputInfo.Count':result},
            source_identity='fixture.ScalarRandomNotEmitterSchedule',source_sha256='a'*64,
            source_version=None,context={'local_space':False}));program['update_program']=True
        seed=823;values=[];seeds=[]
        for _ in range(8):
            seed=(seed*196314165+907633515)&0xffffffff
            fraction=struct.unpack('<f',struct.pack('<I',0x3f800000|(seed>>9)))[0]-1.
            values.append(int(struct.unpack('<f',struct.pack('<f',fraction*17))[0]))
            seeds.append(seed if seed<2**31 else seed-2**32)
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class ScalarRandomTest{public static void main(String[]args){
SolumVfxBirthProgram p=%s;int[] values={%s},seeds={%s};
for(int lane=0;lane<4;lane++){Context c=new Context();c.available=true;c.gpu=false;c.cpuSeed=823;c.cpuLane=lane;
State s=new State();c.currentParticleState=s;Workspace w=new Workspace();
for(int i=0;i<values.length;i++){p.execute(c,w,s);
if(s.get(Field.EMITTER_SPAWN_COUNT,0)!=values[i]||c.cpuSeed!=seeds[i])
throw new AssertionError("scalar stream/lane "+lane+" "+i);}}
System.out.println("SCALAR_CPU_RANDOM_PASS_NOT_DISPATCH_PARITY");}}
'''%(java_program(program),','.join(map(str,values)),','.join(map(str,seeds)))
        with tempfile.TemporaryDirectory(prefix='solum-scalar-random-') as directory:
            root=Path(directory);source=root/'ScalarRandomTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'ScalarRandomTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_source_simulation_position_uses_local_zero_or_same_current_owner_port(self):
        from ueassettool.birth_program import _particle_graph_inputs
        for local in (True,False):
            motion=dict(source_engine='5.1.1-23901901 ++UE5+Release-5.1',
                emitter_local_spaces={'E':local},emitter_sim_targets={'E':'ENiagaraSimTarget::CPUSim'},
                emitter_random_contexts={})
            _,builder,parameters=_particle_graph_inputs(motion,'E',{'usage':'ENiagaraScriptUsage::ParticleSpawnScript'})
            position=parameters['Engine.Emitter.SimulationPosition']
            if local:self.assertEqual(position,(0.,0.,0.))
            else:self.assertIs(position,parameters['Engine.Owner.Position'])
            self.assertIs(parameters['InputMap']['Engine.Emitter.SimulationPosition'],position)
            motion['source_engine']='UNKNOWN'
            _,_,parameters=_particle_graph_inputs(motion,'E',{'usage':'ENiagaraScriptUsage::ParticleSpawnScript'})
            self.assertNotIn('Engine.Emitter.SimulationPosition',parameters)

    def test_source_acos_current_cpu_executor_and_domain(self):
        import math
        from ueassettool.module_eval import _operator
        programs=[]
        for value in (-1.,0.,1.,1.25):
            builder=Builder('ENiagaraSimTarget::CPUSim')
            result=builder.operator('Numeric::ArcCosine(Radians)',{'A':value})
            program=builder.finish({'fields':{'Particles.SpriteRotation':result},
                'source_identity':'fixture.Acos','source_sha256':'a'*64,
                'source_version':None,'context':{'local_space':False}})
            program['update_program']=True;programs.append(java_program(program))
            if value<=1.:self.assertEqual(_operator('Numeric::ArcCosine(Radians)',{'A':value}),math.acos(value))
        with self.assertRaises(ValueError):_operator('Numeric::ArcCosine(Radians)',{'A':1.25})
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class AcosTest{public static void main(String[]args){
Context c=new Context();c.available=true;c.gpu=false;Workspace w=new Workspace();
SolumVfxBirthProgram[] p={%s};double[] v={-1,0,1};
for(int i=0;i<3;i++){State s=new State();c.currentParticleState=s;p[i].execute(c,w,s);
if(Math.abs(s.get(Field.SPRITE_ROTATION,0)-Math.acos(v[i]))>1e-6)throw new AssertionError("acos");}
try{State s=new State();c.currentParticleState=s;p[3].execute(c,w,s);throw new AssertionError("clamped");}
catch(IllegalArgumentException expected){}
System.out.println("ACOS_CPU_PASS_NOT_MALI_PARITY");}}
''' % ','.join(programs)
        with tempfile.TemporaryDirectory(prefix='solum-source-acos-') as directory:
            root=Path(directory);source=root/'AcosTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'AcosTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_precise_fmod_uses_current_executor_not_fast_remainder(self):
        import math
        cases=[(5.5,2.),(-5.5,2.),(5.5,-2.),(-5.5,-2.),(0.,2.),(4.,2.)]
        programs=[]
        for a,b in cases:
            builder=Builder('ENiagaraSimTarget::CPUSim')
            value=builder.operator('Numeric::FMod',{'A':a,'B':b})
            program=builder.finish({'fields':{'Particles.SpriteRotation':value},
                'source_identity':'fixture.PreciseModulo','source_sha256':'a'*64,
                'source_version':None,'context':{'local_space':False}})
            program['update_program']=True
            self.assertNotIn('FMOD',[row['op'] for row in program['instructions']])
            programs.append(java_program(program))
        builder=Builder('ENiagaraSimTarget::CPUSim')
        self.assertEqual(builder.operator('Numeric::FMod',{'A':(5.5,-5.5),'B':2.}).width,2)
        for args in ({'A':1.,'B':True},{'A':1,'B':2},{'A':(1.,2.),'B':(1.,2.,3.)},{'A':1.}):
            with self.assertRaises(ValueError):Builder('ENiagaraSimTarget::CPUSim').operator('Numeric::FMod',args)
        expected=','.join(repr(a-b*math.trunc(a/b)) for a,b in cases)
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class PreciseModuloTest {public static void main(String[] args){
Context c=new Context();c.available=true;c.gpu=false;Workspace w=new Workspace();
SolumVfxBirthProgram[] programs={%s};double[] expected={%s};
for(int i=0;i<programs.length;i++){State s=new State();c.currentParticleState=s;
programs[i].execute(c,w,s);if(s.get(Field.SPRITE_ROTATION,0)!=expected[i])
throw new AssertionError("modulo "+i);}
System.out.println("PRECISE_MODULO_CPU_PASS_NOT_UE_PARITY");}}
''' % (','.join(programs),expected)
        with tempfile.TemporaryDirectory(prefix='solum-precise-modulo-') as directory:
            root=Path(directory);source=root/'PreciseModuloTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'PreciseModuloTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_pi_and_degrees_keep_source_scalar_types(self):
        import math
        from ueassettool.module_eval import _operator
        self.assertEqual(_operator('Numeric::PI',{}),math.pi)
        self.assertEqual(_operator('Numeric::TWO_PI',{}),2*math.pi)
        with self.assertRaises(ValueError):_operator('Numeric::PI',{'A':1.})
        for value in (-360.,-180.,0.,90.,180.,360.):
            builder=Builder('ENiagaraSimTarget::CPUSim')
            result=builder.operator('Numeric::DegreesToRadians',{'A':value})
            instruction=builder.instructions[result.register]
            self.assertEqual(instruction['op'],'Numeric::Mul')
            a,b=(builder.instructions[i]['values'][0] for i in instruction['args'])
            self.assertAlmostEqual(a*b,_operator('Numeric::DegreesToRadians',{'A':value}))
        for args in ({},{'B':1.},{'A':True},{'A':1},{'A':(1.,2.)}):
            with self.assertRaises(ValueError):Builder('ENiagaraSimTarget::CPUSim').operator('Numeric::DegreesToRadians',args)

    def test_boolean_added_inputs_match_source_reduction(self):
        import itertools
        from ueassettool.module_eval import _operator
        for count in (2,3,4,8):
            names=[chr(ord('A')+i) for i in range(count)]
            for values in itertools.product((False,True),repeat=count):
                args=dict(zip(names,values))
                for op,expected in (('Boolean::LogicAnd',all(values)),('Boolean::LogicOr',any(values))):
                    self.assertEqual(_operator(op,args),expected)
                    builder=Builder('ENiagaraSimTarget::CPUSim')
                    result=builder.operator(op,args)
                    registers=[]
                    for instruction in builder.instructions:
                        if instruction['op']=='CONST':registers.append(instruction['values'][0])
                        else:
                            self.assertEqual(instruction['op'],'SELECT')
                            condition,left,right=(registers[i] for i in instruction['args'])
                            registers.append(left if condition else right)
                    self.assertEqual(bool(registers[result.register]),expected)
        for op in ('Boolean::LogicAnd','Boolean::LogicOr'):
            self.assertEqual(_operator(op,{'B':True,'A':False}),op=='Boolean::LogicOr')
            for args in ({'A':True},{'A':True,'B':False,'D':1}):
                with self.assertRaises(ValueError):Builder('ENiagaraSimTarget::CPUSim').operator(op,args)
                with self.assertRaises(ValueError):_operator(op,args)

    def test_logic_not_dynamic_input_runs_in_current_canonical_executor(self):
        builder=Builder('ENiagaraSimTarget::CPUSim')
        value=builder.current_particle_field('DataInstance.Alive',1,'bool')
        value=builder.operator('Boolean::LogicNot',{'A':value})
        step=builder.finish({'fields':{'DataInstance.Alive':value},
            'source_identity':'fixture.Not','source_sha256':'a'*64,
            'source_version':None,'context':{'local_space':False}})
        step['update_program']=True
        seeds=[]
        for value in (False,True):
            seed=Builder('ENiagaraSimTarget::CPUSim').finish({'fields':{'DataInstance.Alive':value},
                'source_identity':'fixture.Seed','source_sha256':'a'*64,
                'source_version':None,'context':{'local_space':False}})
            seed['update_program']=True
            seeds.append(java_program(seed))
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class NotTest {public static void main(String[] args){
Context c=new Context();c.available=true;c.gpu=false;Workspace w=new Workspace();
SolumVfxBirthProgram step=%s;SolumVfxBirthProgram[] seeds={%s};
for(int i=0;i<2;i++){State s=new State();c.currentParticleState=s;seeds[i].execute(c,w,s);
step.execute(c,w,s);if(s.get(Field.ALIVE,0)!=(i==0?1:0))throw new AssertionError("not");
step.execute(c,w,s);if(s.get(Field.ALIVE,0)!=i)throw new AssertionError("stale input");
c.currentParticleState=null;}
System.out.println("LOGIC_NOT_CURRENT_CPU_EXECUTOR_PASS_NOT_MALI_PARITY");}}
''' % (java_program(step),','.join(seeds))
        with tempfile.TemporaryDirectory(prefix='solum-logic-not-') as directory:
            root=Path(directory);source=root/'NotTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'NotTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_logic_not_uses_existing_typed_select_and_rejects_wrong_inputs(self):
        for value in (False,True):
            builder=Builder('ENiagaraSimTarget::CPUSim')
            result=builder.operator('Boolean::LogicNot',{'A':value})
            program=builder.finish({'fields':{'Emitter.Result':result},
                'source_identity':'fixture.Not','source_sha256':'a'*64,
                'source_version':None,'context':{'local_space':False}})
            instruction=program['instructions'][program['fields']['Emitter.Result']]
            self.assertEqual(instruction['op'],'SELECT')
            self.assertEqual(instruction['kind'],'bool')
            condition,left,right=(program['instructions'][i]['values'][0] for i in instruction['args'])
            self.assertEqual(left if condition else right,not value)
        for args,reason in (({},'ARITY'),({'B':True},'ARITY'),({'A':True,'B':False},'ARITY'),
                            ({'A':1},'TYPE'),({'A':1.0},'TYPE'),({'A':(1.,2.)},'TYPE')):
            with self.subTest(args=args):
                with self.assertRaisesRegex(ValueError,'BIRTH_LOGIC_NOT_'+reason+'_INVALID'):
                    Builder('ENiagaraSimTarget::CPUSim').operator('Boolean::LogicNot',args)

    def test_gpu_particle_consumer_rejects_stale_foreign_and_cpu_duplicate(self):
        program=Builder('ENiagaraSimTarget::CPUSim').finish({'fields':{'Emitter.ExecutionState':0},
            'source_identity':'fixture.EmitterUpdateScript','source_sha256':'a'*64,
            'source_version':None,'context':{'local_space':False}})
        program['update_program']=True
        fixture='''package com.solum.engine.vfx;
import java.nio.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class GpuConsumerTest {public static void main(String[] args){
SolumVfxBirthProgram p=%s;
SolumVfxRuntime.SourceEmitterStep e=new SolumVfxRuntime.SourceEmitterStep(17,new SolumVfxBirthProgram[]{p},
(entity,frame,dt,state,context)->context.available=true);
State[] current={new State(),new State()},initial={new State(),new State()};
SolumVfxRuntime.SourceParticleStep pool=new SolumVfxRuntime.SourceParticleStep(17,current,initial,0,2);
ByteBuffer bytes=ByteBuffer.allocate(48).order(ByteOrder.LITTLE_ENDIAN);
bytes.putFloat(0,1).putInt(16,0x4b800001).putFloat(32,12).putFloat(36,34).putFloat(40,56);
int[] calls={0,0,0};
pool.bindGpuExecutor("fixture.EmitterUpdateScript",new SolumVfxRuntime.SourceParticleStep.GpuExecutor(){
public SolumVfxRuntime.SourceParticleStep.GpuFrame step(int entity,long frame,float dt,
SolumVfxRuntime.SourceEmitterStep emission,int capacity,int priorCount,long priorTotal){
calls[0]++;return new SolumVfxRuntime.SourceParticleStep.GpuFrame(entity,frame,"fixture.EmitterUpdateScript",
new Field[]{Field.ALIVE,Field.UNIQUE_ID,Field.POSITION},new int[]{0,1,2},48,
bytes.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),1,1,2);}
public void reset(){calls[1]++;}public void close(){calls[2]++;}});
e.step(17,0,.1f);
try{pool.stepGpu(18,0,.1f,e);throw new AssertionError("foreign owner");}catch(IllegalStateException expected){}
if(calls[0]!=0)throw new AssertionError("foreign executed");
pool.stepGpu(17,0,.1f,e);
if(pool.aliveCount()!=1||pool.uniqueId(0)!=0x4b800001||current[0].get(Field.POSITION,1)!=34)
throw new AssertionError("native frame did not reach presenter storage");
try{pool.stepGpu(17,0,.1f,e);throw new AssertionError("duplicate");}catch(IllegalStateException expected){}
try{pool.step(17,1,.1f,e,false,null);throw new AssertionError("CPU on GPU pool");}catch(IllegalStateException expected){}
if(calls[0]!=1)throw new AssertionError("duplicate native dispatch");
e.step(17,1,.1f);bytes.putFloat(36,Float.NaN);
try{pool.stepGpu(17,1,.1f,e);throw new AssertionError("nonfinite");}catch(IllegalArgumentException expected){}
if(pool.alive(0))throw new AssertionError("partly failed native frame presented as healthy");
pool.reset();if(calls[1]!=1||pool.aliveCount()!=0)throw new AssertionError("reset lost native owner");
pool.closeGpuExecutor();if(calls[2]!=1)throw new AssertionError("native resource leak");
try{pool.reset();throw new AssertionError("disposed GPU owner reopened as CPU");}catch(IllegalStateException expected){}
System.out.println("GPU_PRESENTATION_CONSUMER_HOST_CONTRACT_NOT_DEVICE_PROOF");}}
'''%java_program(program)
        with tempfile.TemporaryDirectory(prefix='solum-gpu-consumer-') as directory:
            path=Path(directory);source=path/'GpuConsumerTest.java';source.write_text(fixture)
            classes=ROOT/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            result=subprocess.run(['javac','-cp',str(classes),'-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-Xprefer:source','-d',str(path),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(path)+':'+str(classes),'com.solum.engine.vfx.GpuConsumerTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_native_particle_snapshot_is_typed_atomic_and_readonly(self):
        fixture='''package com.solum.engine.vfx;
import java.nio.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class NativeSnapshotTest {public static void main(String[] args){
State s=new State();Field[] fields={Field.POSITION,Field.UNIQUE_ID,Field.COLOR};int[] offsets={0,1,2};
ByteBuffer bytes=ByteBuffer.allocate(48).order(ByteOrder.LITTLE_ENDIAN);
bytes.putFloat(0,12).putFloat(4,34).putFloat(8,56).putInt(16,0x4b800001);
for(int i=0;i<4;i++)bytes.putFloat(32+i*4,1);
s.publishNativeParticleSnapshot(fields,offsets,bytes.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),0);
if(s.get(Field.POSITION,1)!=34||s.getInt(Field.UNIQUE_ID)!=0x4b800001)throw new AssertionError("typed receipt mismatch");
bytes.putFloat(0,99).putFloat(36,Float.NaN);
try{s.publishNativeParticleSnapshot(fields,offsets,bytes.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),0);throw new AssertionError("bad receipt admitted");}catch(IllegalArgumentException expected){}
if(s.get(Field.POSITION,0)!=12)throw new AssertionError("invalid receipt partly published");
try{s.publishNativeParticleSnapshot(fields,offsets,bytes,0);throw new AssertionError("mutable receipt admitted");}catch(IllegalArgumentException expected){}
System.out.println("NATIVE_RENDER_MIRROR_CONTRACT_PASS_NOT_GPU_PROOF");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-native-mirror-') as directory:
            path=Path(directory);source=path/'NativeSnapshotTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(path),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(path),'com.solum.engine.vfx.NativeSnapshotTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
    def test_source_state_presence_mask_crosses_64_fields_without_aliasing(self):
        builder=Builder('ENiagaraSimTarget::CPUSim')
        program=builder.finish({'fields':{'Particles.Position':(1.,2.,3.),'Particles.Color':(1.,1.,1.,1.),
            'Particles.Lifetime':2.,'Emitter.CurrentLoopDelay':.375},'source_identity':'CONTROLLED_MASK_BOUNDARY',
            'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}})
        only=Builder('ENiagaraSimTarget::CPUSim').finish({'fields':{'Emitter.CurrentLoopDelay':.125},
            'source_identity':'CONTROLLED_MASK_ONLY','source_sha256':'b'*64,'source_version':None,
            'context':{'local_space':False}});only['update_program']=True
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class MaskBoundaryTest{public static void main(String[]args){
Context c=new Context();c.available=true;Workspace w=new Workspace();State state=new State(),copy=new State();
SolumVfxBirthProgram p=%s,only=%s;p.execute(c,w,state);copy.copyFrom(state);
if(Field.EMITTER_LOOP_DELAY.ordinal()<64 || state.get(Field.POSITION,0)!=1
|| state.get(Field.EMITTER_LOOP_DELAY,0)!=.375f || copy.get(Field.EMITTER_LOOP_DELAY,0)!=.375f)
throw new AssertionError("extended field mask/copy");
State empty=new State();c.currentParticleState=empty;only.execute(c,w,empty);
if(empty.has(Field.POSITION)||!empty.has(Field.EMITTER_LOOP_DELAY))throw new AssertionError("ordinal64 aliases ordinal0");
copy.copyFrom(empty);if(copy.has(Field.POSITION)||copy.get(Field.EMITTER_LOOP_DELAY,0)!=.125f)
throw new AssertionError("old mask word retained");
}}'''%(java_program(program),java_program(only))
        with tempfile.TemporaryDirectory(prefix='solum-field-mask-') as temp:
            root=Path(temp);source=root/'MaskBoundaryTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(root),str(source)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'MaskBoundaryTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_all_enabled_ultimate_particle_bodies_execute_existing_host_owner(self):
        base=DONORS/'ultimate_chain_shield/import_pipeline'
        packet=json.loads((base/'component_control_preparation.json').read_bytes())
        rows=packet['particle_stage_preflight']['rows']
        self.assertEqual([r['emitter'] for r in rows],packet['emitter_binding_order'])
        self.assertEqual(len(rows),12)
        self.assertTrue(all(r['status']=='STAGES_LOWERED' for r in rows))
        native=json.loads((DONORS/'source_native_curve_bindings.json').read_bytes())
        resources={}
        for row in rows:
            for instruction in row['update']['instructions']:
                if instruction['op']!='NATIVE_CURVE':continue
                receiver=instruction['curve_receiver']
                matches=[native['lookup_resources'][b['lookup_ref']] for b in native['bindings'] if b['receiver']==receiver]
                self.assertTrue(matches,'missing original curve receiver '+receiver)
                self.assertTrue(all(r==matches[0] for r in matches))
                self.assertEqual(matches[0]['source_sha256'],instruction['curve_source_sha256'])
                resources[receiver]=matches[0]
        methods=[];resolver=[]
        for i,(receiver,resource) in enumerate(resources.items()):
            methods.append('static NativeLookup curve%d(){return new NativeLookup(new float[]{%s},%d,%sf,%sf,%d,%s);}'%(
                i,','.join(repr(v)+'f' for v in resource['values']),resource['channels'],resource['minimum'],
                resource['inverse'],resource['intervals'],json.dumps(resource['source_sha256'])))
            resolver.append('if(receiver.equals(%s))return curves[%d];'%(json.dumps(receiver),i))
        for i,row in enumerate(rows):
            wrapped_spawn=copy.deepcopy(row['spawn'])
            # Seed only source wrapper fields NOT written by this Spawn body.
            # Written fields are published by original Spawn atomically (a
            # standalone zero lifetime is intentionally not a valid particle).
            for name,(kind,width) in row.get('source_dataset_contract',{}).get('birth_zero_fields',{}).items():
                if name in row['spawn']['fields']:continue
                wrapped_spawn['fields'][name]=len(wrapped_spawn['instructions'])
                wrapped_spawn['instructions'].append(dict(op='CONST',kind=kind,width=width,args=[],values=[0]*width))
            for phase in ('spawn','update'):
                methods.append('static SolumVfxBirthProgram %s%d(){return %s;}'%(phase,i,
                    java_program(wrapped_spawn if phase=='spawn' else row[phase])))
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup;
public class UltimateBodiesTest{
%s
public static void main(String[]args){NativeLookup[]curves={%s};
SolumVfxBirthProgram[]births={%s},updates={%s};Field[][]outputs={%s};
for(int emitter=0;emitter<births.length;emitter++){
Context c=new Context();c.available=true;c.gpu=births[emitter].gpu;
c.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
// Explicit host fixture lane/seed; not source emitter dispatch or UE RNG parity.
c.threadId=7;c.tickCounter=13;c.cpuSeed=823;c.cpuLane=0;
c.currentCurveResolver=receiver->{%s return null;};
Workspace w=new Workspace();State state=new State(),initial=new State();
c.currentParticleState=state;
births[emitter].execute(c,w,state);initial.copyFrom(state);
c.currentParticleState=state;c.initialParticleState=initial;c.currentStepDeltaSeconds=.05f;
for(int frame=0;frame<40;frame++){updates[emitter].execute(c,w,state);c.tickCounter++;}
for(Field field:outputs[emitter])for(int channel=0;channel<field.width;channel++)
if(!Float.isFinite(state.get(field,channel)))throw new AssertionError("nonfinite emitter "+emitter+" "+field);
System.out.println("HOST_BODY_EXECUTED emitter="+emitter+" age="+state.get(Field.AGE,0)
+" lifetime="+state.get(Field.LIFETIME,0)+" alive="+state.get(Field.ALIVE,0));
}}}
'''%('\n'.join(methods),','.join('curve%d()'%i for i in range(len(resources))),
        ','.join('spawn%d()'%i for i in range(12)),','.join('update%d()'%i for i in range(12)),
        ','.join('new Field[]{'+','.join('Field.source('+json.dumps(name)+')' for name in r['update']['fields'])+'}' for r in rows),
        ''.join(resolver))
        with tempfile.TemporaryDirectory(prefix='solum-ultimate-bodies-') as temp:
            root=Path(temp);source=root/'UltimateBodiesTest.java';source.write_text(fixture)
            classes=[JAVA,JAVA.with_name('SolumNiagaraRandom.java'),
                ROOT/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java']
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),*map(str,classes),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'UltimateBodiesTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(result.stdout.count('HOST_BODY_EXECUTED'),12,result.stdout)

    def test_complete_particle_graph_preserves_source_localspace_and_rejects_missing(self):
        from ueassettool.birth_program import _particle_graph_inputs
        motion=json.loads((DONORS/'ultimate_chain_shield/import_pipeline/motion_bindings.json').read_bytes())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('.NiagaraEmitter_9'))
        identity=motion['emitter_stage_scripts'][emitter]['spawn']
        stage=next(s for s in motion['stages'] if s['script']==identity)
        context,_,parameters=_particle_graph_inputs(motion,emitter,stage)
        self.assertIs(parameters['Emitter.Localspace'],motion['emitter_local_spaces'][emitter])
        self.assertIs(parameters['InputMap']['Emitter.Localspace'],context['local_space'])
        invalid=copy.deepcopy(motion);invalid['emitter_local_spaces'].pop(emitter)
        with self.assertRaisesRegex(ValueError,'PARTICLE_GRAPH_EMITTER_LOCALSPACE_UNVERIFIED'):
            _particle_graph_inputs(invalid,emitter,stage)

    def test_source_spawninfo_consumer_updates_before_birth_and_removes_analytic_clock(self):
        base=DONORS/'slash_heavy_proj/import_pipeline'
        packet=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())
        rate=packet['source_rate_program']
        b=Builder('ENiagaraSimTarget::CPUSim')
        seed=b.finish({'fields':{'Emitter.LoopedAge':0.,'Emitter.Module.SpawnRemainder':0.,
            'Engine.Emitter.SpawnCountScale':1.,'Emitter.ExecutionState':0},
            'source_identity':'CONTROLLED_EMITTER_INPUTS','source_sha256':'a'*64,
            'source_version':None,'context':{'local_space':False}});seed['update_program']=True
        b=Builder('ENiagaraSimTarget::CPUSim')
        inactive=b.finish({'fields':{'Emitter.ExecutionState':1},'source_identity':'CONTROLLED_INACTIVE',
            'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}});inactive['update_program']=True
        def particle(alive):
            b=Builder('ENiagaraSimTarget::CPUSim');p=b.finish({'fields':{'DataInstance.Alive':alive,
                'Particles.Age':0.,'Particles.NormalizedAge':0.},'source_identity':'CONTROLLED_PARTICLE_CALLBACK',
                'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}})
            p['update_program']=True;return p
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SourceConsumerTest{public static void main(String[]a){
SolumVfxBirthProgram rate=%s,seed=%s,inactive=%s,born=%s,dead=%s;
Workspace w=new Workspace();Context c=new Context();c.available=true;c.gpu=false;
SolumVfxRuntime.SourceEmitterStep emitter=new SolumVfxRuntime.SourceEmitterStep(17,
new SolumVfxBirthProgram[]{rate},(entity,frame,delta,state,context)->{
context.available=true;if(frame==0)seed.execute(context,w,state);if(frame==3)inactive.execute(context,w,state);
state.publishExternalVector(Field.ENGINE_OWNER_VELOCITY,frame*2.,0,0);});
State[] current={new State(),new State()},initial={new State(),new State()};
SolumVfxRuntime.SourceParticleStep particles=new SolumVfxRuntime.SourceParticleStep(17,current,initial,0,2);
StringBuilder order=new StringBuilder();
SolumVfxRuntime.SourceParticleStep.Executor executor=new SolumVfxRuntime.SourceParticleStep.Executor(){
public void update(int slot,int index,int count,float delta,State state,State initial){
order.append("U");if(count!=1||index!=0)throw new AssertionError("original update count");
c.currentParticleState=state;dead.execute(c,w,state);}
public void spawn(int slot,int index,int count,long before,float interval,float start,int group,State state,State initial){
order.append("S");if(index!=0||count!=1)throw new AssertionError("source original-count clipping");
c.currentParticleState=state;born.execute(c,w,state);}};
emitter.step(17,0,.1f);particles.step(17,0,.1f,emitter,false,executor);
if(!order.toString().equals("S")||particles.totalSpawned()!=1||particles.uniqueId(0)!=0)
throw new AssertionError("newborn incorrectly updated on spawn frame");
emitter.publishParticleInputs(17,0,current[0]);
if(current[0].get(Field.ALIVE,0)!=1 || current[0].get(Field.ENGINE_EMITTER_SPAWN_SCALE,0)!=1)
throw new AssertionError("controller publication overwrote particle or lost current Engine input");
emitter.publishParticleInputs(17,0,current[1]);
if(current[1].has(Field.ALIVE))throw new AssertionError("controller publication fabricated particle fields");
try{emitter.publishParticleInputs(18,0,current[0]);throw new AssertionError("foreign controller accepted");}
catch(IllegalStateException expected){}
try{emitter.publishParticleInputs(17,1,current[0]);throw new AssertionError("future controller accepted");}
catch(IllegalStateException expected){}
emitter.publishInterpolatedParticleInputs(17,0,.5f,new Field[]{Field.ENGINE_OWNER_VELOCITY},current[0]);
if(current[0].get(Field.ENGINE_OWNER_VELOCITY,0)!=0||current[0].get(Field.ALIVE,0)!=1)
throw new AssertionError("first previous parameters not primed to current");
order.setLength(0);emitter.step(17,1,.1f);particles.step(17,1,.1f,emitter,false,executor);
if(!order.toString().equals("US")||particles.totalSpawned()!=2||particles.uniqueId(0)!=1)
throw new AssertionError("update/spawn ordering");
emitter.publishInterpolatedParticleInputs(17,1,.25f,new Field[]{Field.ENGINE_OWNER_VELOCITY},current[0]);
if(current[0].get(Field.ENGINE_OWNER_VELOCITY,0)!=.5f)
throw new AssertionError("previous/current controller interpolation");
try{emitter.publishInterpolatedParticleInputs(17,1,.25f,new Field[]{Field.ENGINE_EMITTER_SPAWN_SCALE},current[0]);
throw new AssertionError("reserved parameter interpolated");}catch(IllegalArgumentException expected){}
order.setLength(0);emitter.step(17,2,.5f);particles.step(17,2,.5f,emitter,false,executor);
if(!order.toString().equals("US")||particles.totalSpawned()!=3)throw new AssertionError("allocation ignores original count");
try{particles.step(17,2,.5f,emitter,false,executor);throw new AssertionError("duplicate consumed");}
catch(IllegalStateException expected){}
order.setLength(0);emitter.step(17,3,.1f);particles.step(17,3,.1f,emitter,false,executor);
if(!order.toString().equals("U")||particles.aliveCount()!=0||particles.totalSpawned()!=3)
throw new AssertionError("inactive fabricated births");
particles.reset();if(particles.totalSpawned()!=0||particles.aliveCount()!=0)throw new AssertionError("reset");
try{particles.step(17,3,.1f,emitter,true,executor);throw new AssertionError("unsupported interpolation silently admitted");}
catch(IllegalStateException expected){}
SolumVfxRuntime.SourceEmitterStep interpolationEmitter=new SolumVfxRuntime.SourceEmitterStep(17,
new SolumVfxBirthProgram[]{rate},(entity,frame,delta,state,context)->{context.available=true;seed.execute(context,w,state);});
SolumVfxRuntime.SourceParticleStep.Executor interpolationExecutor=new SolumVfxRuntime.SourceParticleStep.Executor(){
public boolean supportsInterpolatedSpawn(){return true;}
public void update(int slot,int index,int count,float delta,State state,State initial){executor.update(slot,index,count,delta,state,initial);}
public void spawn(int slot,int index,int count,long before,float interval,float start,int group,State state,State initial){
throw new AssertionError("interpolated dispatch reached ordinary birth");}
public void spawnInterpolated(int slot,int index,int count,long before,float interval,float start,int group,
float delta,float spawnTime,float updateTime,State state,State initial){
if(spawnTime!=start+interval*index||updateTime!=delta-spawnTime)throw new AssertionError("source interpolation timing");
executor.spawn(slot,index,count,before,interval,start,group,state,initial);initial.copyFrom(state);
executor.update(slot,index,count,updateTime,state,initial);
if(initial.get(Field.ALIVE,0)!=1||state.get(Field.ALIVE,0)!=0)throw new AssertionError("initial snapshot overwritten");}};
order.setLength(0);interpolationEmitter.step(17,0,.1f);
particles.step(17,0,.1f,interpolationEmitter,true,interpolationExecutor);
if(!order.toString().equals("SU")||particles.aliveCount()!=0||particles.totalSpawned()!=1)
throw new AssertionError("interpolated newborn residual Update missing");
System.out.println("SOURCE_SPAWNINFO_CONSUMER_MECHANICS_NOT_ORIGINAL_PARTICLE_OR_MALI");}}
'''%(java_program(rate),java_program(seed),java_program(inactive),java_program(particle(True)),java_program(particle(False)))
        with tempfile.TemporaryDirectory(prefix='solum-source-consumer-') as directory:
            r=Path(directory);source=r/'SourceConsumerTest.java';source.write_text(fixture)
            classes=ROOT/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            check=subprocess.run(['javac','-cp',str(classes),'-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-Xprefer:source','-d',str(r),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(check.returncode,0,check.stderr)
            check=subprocess.run(['java','-cp',str(r)+':'+str(classes),'SourceConsumerTest'],
                capture_output=True,text=True,timeout=30);self.assertEqual(check.returncode,0,check.stderr)

    def test_source_pow_lowers_float_broadcast_and_rejects_unverified_types(self):
        b=Builder('ENiagaraSimTarget::GPUComputeSim')
        result=b.operator('Numeric::Pow',{'A':(2.,3.,4.),'B':2.})
        self.assertEqual((result.kind,result.width),('float',3))
        self.assertEqual(b.instructions[-1]['op'],'POW')
        with self.assertRaisesRegex(ValueError,'POW_ARITY'):
            b.operator('Numeric::Pow',{'B':2.,'A':3.})
        with self.assertRaisesRegex(ValueError,'POW_TYPE'):
            b.operator('Numeric::Pow',{'A':2,'B':3})
        with self.assertRaisesRegex(ValueError,'POW_TYPE'):
            b.operator('Numeric::Pow',{'A':(2.,3.),'B':(2.,3.,4.)})

    def test_source_pow_executes_selected_cpu_gpu_policy_in_existing_executor(self):
        programs=[]
        for target in ('CPUSim','GPUComputeSim'):
            b=Builder('ENiagaraSimTarget::'+target)
            value=b.operator('Numeric::Pow',{'A':(-2.,1.e-10,4.),'B':0.})
            programs.append(b.finish({'fields':{'Particles.Presolve.PhysicsForce':value},
                'source_identity':'CONTROLLED_SOURCE_POW_POLICY','source_sha256':'a'*64,
                'source_version':None,'context':{'local_space':False}}))
            programs[-1]['update_program']=True
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class PowTest{public static void main(String[]a){SolumVfxBirthProgram[] ps={%s,%s};
for(int i=0;i<2;i++){Context c=new Context();c.available=true;c.gpu=i==1;
State s=new State();c.currentParticleState=s;ps[i].execute(c,new Workspace(),s);
if(s.get(Field.PRESOLVE_FORCE,0)!=(i==0?0:1)||s.get(Field.PRESOLVE_FORCE,1)!=(i==0?0:1)
||s.get(Field.PRESOLVE_FORCE,2)!=1)throw new AssertionError("source pow backend/domain/broadcast");}}}
'''%tuple(java_program(p) for p in programs)
        with tempfile.TemporaryDirectory(prefix='solum-pow-') as directory:
            root=Path(directory);source=root/'PowTest.java';source.write_text(fixture)
            check=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(check.returncode,0,check.stderr)
            check=subprocess.run(['java','-cp',str(root),'PowTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(check.returncode,0,check.stderr)

    def test_source_float_negate_preserves_signed_zero_and_vector(self):
        from ueassettool.module_eval import _operator
        import math
        self.assertEqual(math.copysign(1,_operator('Numeric::Negate',{'A':0.})),-1)
        with self.assertRaisesRegex(ValueError,'INTEGER_OVERFLOW'):
            _operator('Numeric::Negate',{'A':-(2**31)})
        b=Builder('ENiagaraSimTarget::CPUSim')
        zero=b.current_particle_field('System.Age',1)
        vector=b.current_particle_field('Engine.Owner.Velocity',3)
        result=b.finish({'fields':{'Emitter.LoopedAge':b.operator('Numeric::Negate',{'A':zero}),
            'Particles.Presolve.PhysicsForce':b.operator('Numeric::Negate',{'A':vector})},
            'source_identity':'CONTROLLED_NEGATE','source_sha256':'a'*64,'source_version':None,
            'context':{'local_space':False}});result['update_program']=True
        a=Builder('ENiagaraSimTarget::CPUSim')
        absolute=a.finish({'fields':{'Emitter.LoopedAge':a.operator('Numeric::Abs',{'A':a.current_particle_field('System.Age',1)}),
            'Particles.Presolve.PhysicsForce':a.operator('Numeric::Abs',{'A':a.current_particle_field('Engine.Owner.Velocity',3)})},
            'source_identity':'CONTROLLED_ABS_FLOAT_ONLY','source_sha256':'a'*64,'source_version':None,
            'context':{'local_space':False}});absolute['update_program']=True
        with self.assertRaises(ValueError):Builder('ENiagaraSimTarget::CPUSim').operator('Numeric::Abs',{'A':-2})
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class NegateTest{public static void main(String[]a){SolumVfxBirthProgram p=%s;
State s=new State();s.publishExternalScalar(Field.SYSTEM_AGE,0);
s.publishExternalVector(Field.ENGINE_OWNER_VELOCITY,0,2,-3);
Context c=new Context();c.available=true;c.gpu=false;c.currentParticleState=s;p.execute(c,new Workspace(),s);
if(Float.floatToRawIntBits(s.get(Field.EMITTER_LOOPED_AGE,0))!=0x80000000)
throw new AssertionError("negate lost signed zero");
if(s.get(Field.PRESOLVE_FORCE,1)!=-2||s.get(Field.PRESOLVE_FORCE,2)!=3)
throw new AssertionError("negate vector");
s.publishExternalScalar(Field.SYSTEM_AGE,-0.0f);SolumVfxBirthProgram absolute=%s;
absolute.execute(c,new Workspace(),s);
if(Float.floatToRawIntBits(s.get(Field.EMITTER_LOOPED_AGE,0))!=0
||s.get(Field.PRESOLVE_FORCE,1)!=2||s.get(Field.PRESOLVE_FORCE,2)!=3)
throw new AssertionError("abs signed zero/vector");}}
'''%(java_program(result),java_program(absolute))
        with tempfile.TemporaryDirectory(prefix='solum-negate-') as directory:
            root=Path(directory);source=root/'NegateTest.java';source.write_text(fixture)
            check=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(check.returncode,0,check.stderr)
            check=subprocess.run(['java','-cp',str(root),'NegateTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(check.returncode,0,check.stderr)

    def test_unused_current_ports_pruned_without_removing_random_calls(self):
        builder=Builder('ENiagaraSimTarget::CPUSim')
        builder.current_particle_field('System.Age',1)
        builder.emit('Numeric::Rand',(builder.ref(1.),))
        output=builder.current_particle_field('Emitter.Age',1)
        program=builder.finish({'fields':{'Emitter.Age':output},'source_identity':'CONTROLLED_LOAD_LIVENESS',
            'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}})
        self.assertEqual([r['op'] for r in program['instructions']],['CONST','Numeric::Rand','CURRENT_PARTICLE_FIELD'])
        self.assertEqual(program['fields']['Emitter.Age'],2)
        self.assertEqual(program['instructions'][1]['args'],[0])

    def test_original_system_state_body_current_history_and_owner_precedence(self):
        base=DONORS/'slash_heavy_proj/import_pipeline'
        motion=json.loads((base/'motion_bindings.json').read_bytes())
        graph=json.loads((base/'module_graphs/source_system_state_module.json').read_bytes())
        child=json.loads((base/'module_graphs/source_system_change_state_module.json').read_bytes())
        motion['source_module_graphs'][child['source_identity']+'|None']=child
        root=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())['program']['source_sha256']
        program=compile_system_state_step(motion,graph,graph['source_sha256'],root)
        initial=compile_system_state_step(motion,graph,graph['source_sha256'],root,initial_step=True)
        self.assertEqual(initial['initial_history'],'SOURCE_MAP_GET_DEFAULTS')
        self.assertFalse(any(r['op']=='CURRENT_PARTICLE_FIELD' and r.get('source_field','').startswith('System.')
            for r in initial['instructions']))
        self.assertEqual(program['execution_scope'],'SOURCE_SYSTEM_STATE_ONLY_NOT_SYSTEM_SCHEDULER')
        values={'System.Age':.2,'System.LoopedAge':.2,'System.CurrentLoopDuration':4.,
            'System.CurrentLoopDelay':0.,'System.LoopCount':0.,'System.ExecutionState':0,
            'System.ExecutionStateSource':0,'Engine.Owner.ExecutionState':0,
            'Engine.System.NumEmittersAlive':8,'Transient.ScalabilityExecutionState':0}
        b=Builder('ENiagaraSimTarget::CPUSim')
        seed=b.finish({'fields':values,'source_identity':'CONTROLLED_SYSTEM_HISTORY',
            'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}})
        seed['update_program']=True
        b=Builder('ENiagaraSimTarget::CPUSim')
        firstInputs=b.finish({'fields':{k:v for k,v in values.items() if not k.startswith('System.')},
            'source_identity':'CONTROLLED_SYSTEM_CURRENT_INPUTS','source_sha256':'a'*64,
            'source_version':None,'context':{'local_space':False}});firstInputs['update_program']=True
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SourceSystemTest{public static void main(String[]a){
SolumVfxBirthProgram seed=%s,step=%s,first=%s,firstInputs=%s;Context c=new Context();c.available=true;c.gpu=false;
Workspace w=new Workspace();State s=new State();c.currentParticleState=s;seed.execute(c,w,s);
State fresh=new State();fresh.publishExternalScalar(Field.ENGINE_OWNER_EXECUTION_STATE,0);
fresh.publishExternalScalar(Field.ENGINE_SYSTEM_EMITTERS_ALIVE,8);
c.currentParticleState=fresh;firstInputs.execute(c,w,fresh);
if(fresh.has(Field.SYSTEM_AGE))throw new AssertionError("initial fixture injected System history");
c.currentStepDeltaSeconds=.1f;first.execute(c,w,fresh);
if(Math.abs(fresh.get(Field.SYSTEM_AGE,0)-.1)>1e-6||fresh.getInt(Field.SYSTEM_EXECUTION_STATE)!=0)
throw new AssertionError("source System defaults initialization");
SolumVfxRuntime.SourceSystemStep initialized=new SolumVfxRuntime.SourceSystemStep(19,
new SolumVfxBirthProgram[]{step},new SolumVfxBirthProgram[]{first},
(entity,frame,delta,destination,context)->{context.available=true;firstInputs.execute(context,w,destination);});
initialized.step(19,0,.1f);initialized.step(19,1,.1f);
if(Math.abs(initialized.read(Field.SYSTEM_AGE,0)-.2)>1e-6)
throw new AssertionError("initial body repeated instead of preserving history");
c.currentParticleState=s;
c.currentStepDeltaSeconds=.1f;step.execute(c,w,s);
if(Math.abs(s.get(Field.SYSTEM_AGE,0)-.3f)>1e-6||Math.abs(s.get(Field.SYSTEM_LOOPED_AGE,0)-.3f)>1e-6)
throw new AssertionError("original system history");
if(Math.abs(s.get(Field.SYSTEM_NORMALIZED_LOOP_AGE,0)-.075f)>1e-6)
throw new AssertionError("original normalized loop");
if(s.get(Field.SYSTEM_COMPLETE_ON_INACTIVE,0)!=1)throw new AssertionError("source inactive response");
s.publishExternalScalar(Field.ENGINE_OWNER_EXECUTION_STATE,1);step.execute(c,w,s);
if(s.get(Field.SYSTEM_EXECUTION_STATE,0)!=1||s.get(Field.SYSTEM_EXECUTION_SOURCE,0)!=2)
throw new AssertionError("owner state precedence");
float age=s.get(Field.SYSTEM_AGE,0);c.currentStepDeltaSeconds=Float.NaN;
try{step.execute(c,w,s);throw new AssertionError("missing delta");}catch(IllegalArgumentException expected){}
if(s.get(Field.SYSTEM_AGE,0)!=age)throw new AssertionError("failed state changed");
c.currentStepDeltaSeconds=.1f;c.currentParticleState=new State();
try{step.execute(c,w,s);throw new AssertionError("missing system history");}catch(IllegalArgumentException expected){}
if(s.get(Field.SYSTEM_AGE,0)!=age)throw new AssertionError("failed input changed state");
SolumVfxRuntime.SourceEmitterStep.CurrentInputs publisher=(entity,frame,delta,destination,context)->{
context.available=true;if(frame==0)seed.execute(context,w,destination);};
SolumVfxRuntime.SourceSystemStep x=new SolumVfxRuntime.SourceSystemStep(17,new SolumVfxBirthProgram[]{step},publisher);
SolumVfxRuntime.SourceSystemStep y=new SolumVfxRuntime.SourceSystemStep(18,new SolumVfxBirthProgram[]{step},publisher);
x.step(17,0,.1f);y.step(18,0,.2f);
if(Math.abs(x.read(Field.SYSTEM_AGE,0)-.3f)>1e-6||Math.abs(y.read(Field.SYSTEM_AGE,0)-.4f)>1e-6)
throw new AssertionError("system component alias");
State emitterInputs=new State();emitterInputs.publishExternalScalar(Field.ENGINE_EMITTER_PARTICLE_COUNT,27);
x.publishSystemInputs(17,0,emitterInputs);
if(Math.abs(emitterInputs.get(Field.SYSTEM_AGE,0)-.3f)>1e-6||emitterInputs.get(Field.ENGINE_EMITTER_PARTICLE_COUNT,0)!=27)
throw new AssertionError("system/emitter map publication");
try{x.publishSystemInputs(18,0,emitterInputs);throw new AssertionError("foreign system publication");}catch(IllegalStateException expected){}
try{x.publishSystemInputs(17,1,emitterInputs);throw new AssertionError("stale system publication");}catch(IllegalStateException expected){}
try{x.step(18,1,.1f);throw new AssertionError("foreign system component");}catch(IllegalStateException expected){}
try{x.step(17,0,.1f);throw new AssertionError("duplicate system frame");}catch(IllegalStateException expected){}
float unrelated=y.read(Field.SYSTEM_EXECUTION_STATE,0);
try{x.requestLifecycleExecutionState(18,false);throw new AssertionError("foreign lifecycle request");}
catch(IllegalStateException expected){}
x.requestLifecycleExecutionState(17,false);x.step(17,1,.1f);
if(x.read(Field.SYSTEM_EXECUTION_STATE,0)!=1 || x.read(Field.ENGINE_OWNER_EXECUTION_STATE,0)!=1)
throw new AssertionError("lifecycle request did not reach original SystemState body");
if(y.read(Field.SYSTEM_EXECUTION_STATE,0)!=unrelated)
throw new AssertionError("lifecycle request leaked to another instance");
x.publishSystemInputs(17,1,emitterInputs);
if(emitterInputs.get(Field.SYSTEM_EXECUTION_STATE,0)!=1 || emitterInputs.get(Field.ENGINE_OWNER_EXECUTION_STATE,0)!=1)
throw new AssertionError("lifecycle request did not reach current emitter inputs");
final int[] publicationCalls={0};
SolumVfxRuntime.SourceEmitterStep.CurrentInputs joined=x.currentEmitterInputs(
(entity,frame,delta,destination,context)->{
publicationCalls[0]++;context.available=true;
destination.publishExternalScalar(Field.SYSTEM_EXECUTION_STATE,99);
destination.publishExternalScalar(Field.ENGINE_EMITTER_PARTICLE_COUNT,27);});
State joinedInputs=new State();joined.publish(17,1,.1f,joinedInputs,new Context());
if(publicationCalls[0]!=1 || joinedInputs.getInt(Field.SYSTEM_EXECUTION_STATE)!=1
|| joinedInputs.getInt(Field.ENGINE_EMITTER_PARTICLE_COUNT)!=27)
throw new AssertionError("component System authority did not override external stale System value");
try{joined.publish(17,2,.1f,joinedInputs,new Context());throw new AssertionError("stale joined publication");}
catch(IllegalStateException expected){}
try{joined.publish(18,1,.1f,joinedInputs,new Context());throw new AssertionError("foreign joined publication");}
catch(IllegalStateException expected){}
if(publicationCalls[0]!=1)throw new AssertionError("invalid join called external publisher");
try{x.currentEmitterInputs(null);throw new AssertionError("missing external emitter publisher");}
catch(IllegalArgumentException expected){}
if(x.read(Field.SYSTEM_AGE,0)<=.3f)
throw new AssertionError("graceful request stopped simulation instead of source policy");
final boolean[] foreignThreadRejected={false};
Thread other=new Thread(()->{try{x.requestLifecycleExecutionState(17,true);}
catch(IllegalStateException expected){foreignThreadRejected[0]=true;}});
other.start();try{other.join();}catch(InterruptedException failure){throw new AssertionError(failure);}
if(!foreignThreadRejected[0])throw new AssertionError("foreign thread lifecycle request accepted");
initialized.requestLifecycleExecutionState(19,false);initialized.reset(19);initialized.step(19,2,.1f);
if(initialized.read(Field.ENGINE_OWNER_EXECUTION_STATE,0)!=0 || initialized.read(Field.SYSTEM_EXECUTION_STATE,0)!=0)
throw new AssertionError("reset inherited stale inactive request instead of current external input");
try{new SolumVfxRuntime.SourceEmitterStep(17,new SolumVfxBirthProgram[]{step},publisher);
throw new AssertionError("system stage admitted as emitter");}catch(IllegalArgumentException expected){}
System.out.println("ORIGINAL_SYSTEM_STATE_BODY_NOT_SYSTEM_SCHEDULER_OR_MALI");}}
'''%(java_program(seed),java_program(program),java_program(initial),java_program(firstInputs))
        with tempfile.TemporaryDirectory(prefix='solum-source-system-') as directory:
            r=Path(directory);source=r/'SourceSystemTest.java';source.write_text(fixture)
            classes=ROOT/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            result=subprocess.run(['javac','-cp',str(classes),'-Xprefer:source',
                '-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(r),str(source)],
                capture_output=True,text=True,timeout=30);self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(r)+':'+str(classes),'SourceSystemTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
        wrong=copy.deepcopy(graph);wrong['source_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'IDENTITY_OR_REVISION'):
            compile_system_state_step(motion,wrong,graph['source_sha256'],root)
        bad=copy.deepcopy(motion);bad['source_engine']='5.0'
        with self.assertRaisesRegex(ValueError,'STAGE_UNVERIFIED'):
            compile_system_state_step(bad,graph,graph['source_sha256'],root)

    def test_external_current_publisher_is_typed_atomic_and_not_particle_writer(self):
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class CurrentPublisherTest{public static void main(String[]a){State s=new State();
s.publishExternalScalar(Field.SYSTEM_EXECUTION_STATE,0);
s.publishExternalVector(Field.ENGINE_OWNER_VELOCITY,1,2,3);
s.publishExternalScalar(Field.TRANSIENT_SYSTEM_STATE,0);
if(s.get(Field.TRANSIENT_SYSTEM_STATE,0)!=0)throw new AssertionError("current scalability unavailable");
try{s.publishExternalScalar(Field.TRANSIENT_EMITTER_STATE,0);throw new AssertionError("module transient overwritten");}
catch(IllegalArgumentException expected){}
try{s.publishExternalScalar(Field.SYSTEM_EXECUTION_STATE,1.5);throw new AssertionError("fractional enum");}
catch(IllegalArgumentException expected){}
try{s.publishExternalVector(Field.ENGINE_OWNER_VELOCITY,4,5,Double.NaN);throw new AssertionError("nan vector");}
catch(IllegalArgumentException expected){}
if(s.get(Field.SYSTEM_EXECUTION_STATE,0)!=0||s.get(Field.ENGINE_OWNER_VELOCITY,0)!=1)
throw new AssertionError("partial publication");
try{s.publishExternalScalar(Field.EMITTER_AGE,1);throw new AssertionError("source output overwritten");}
catch(IllegalArgumentException expected){}
try{s.publishExternalVector(Field.POSITION,1,2,3);throw new AssertionError("particle overwritten");}
catch(IllegalArgumentException expected){}
}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-current-publisher-') as directory:
            r=Path(directory);source=r/'CurrentPublisherTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(r),str(source)],
                capture_output=True,text=True,timeout=30);self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(r),'CurrentPublisherTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_emitter_component_transaction_and_isolation(self):
        base=DONORS/'slash_heavy_proj/import_pipeline'
        packet=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())
        state=packet['source_state_program'];rate=packet['source_rate_program']
        values=dict(packet['source_state_controlled_inputs'])
        values['Emitter.Module.SpawnRemainder']=0.
        values['Engine.Emitter.SpawnCountScale']=1.
        # Current world values in this unit are explicitly controlled, NOT a
        # production current-input publisher or source controller admission.
        b=Builder('ENiagaraSimTarget::CPUSim')
        seed=b.finish({'fields':values,'source_identity':'CONTROLLED_COMPONENT_CURRENT_INPUTS',
            'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}})
        seed['update_program']=True
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class EmitterTransactionTest{public static void main(String[]a){
SolumVfxBirthProgram seed=%s,state=%s,rate=%s;
Workspace inputWork=new Workspace();boolean[] fail={false};
SolumVfxRuntime.SourceEmitterStep.CurrentInputs inputs=(entity,frame,delta,s,c)->{
c.available=true;if(frame==0)seed.execute(c,inputWork,s);
if(fail[0])c.currentStepDeltaSeconds=Float.NaN;};
SolumVfxRuntime.SourceEmitterStep x=new SolumVfxRuntime.SourceEmitterStep(17,new SolumVfxBirthProgram[]{state,rate},inputs);
SolumVfxRuntime.SourceEmitterStep y=new SolumVfxRuntime.SourceEmitterStep(18,new SolumVfxBirthProgram[]{state,rate},inputs);
x.step(17,0,.03f);y.step(18,0,.07f);
if(Math.abs(x.read(Field.EMITTER_AGE,0)-.13f)>1e-6||Math.abs(y.read(Field.EMITTER_AGE,0)-.17f)>1e-6)
throw new AssertionError("component alias");
try{x.step(18,1,.04f);throw new AssertionError("foreign component");}catch(IllegalStateException expected){}
try{x.step(17,0,.04f);throw new AssertionError("duplicate frame");}catch(IllegalStateException expected){}
float age=x.read(Field.EMITTER_AGE,0);fail[0]=true;
try{x.step(17,1,.04f);throw new AssertionError("invalid input");}catch(IllegalStateException expected){}
if(x.committedFrame()!=0||x.read(Field.EMITTER_AGE,0)!=age)throw new AssertionError("failed commit");
fail[0]=false;x.step(17,1,.04f);x.step(17,2,.031f);
if(x.read(Field.EMITTER_SPAWN_COUNT,0)!=1||y.committedFrame()!=0)throw new AssertionError("ordered source emission");
System.out.println("ORIGINAL_EMITTER_COMPONENT_TRANSACTION_NOT_WORLD_OR_MALI");}}
'''%(java_program(seed),java_program(state),java_program(rate))
        with tempfile.TemporaryDirectory(prefix='solum-emitter-transaction-') as directory:
            r=Path(directory);source=r/'EmitterTransactionTest.java';source.write_text(fixture)
            classes=ROOT/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            result=subprocess.run(['javac','-cp',str(classes),'-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-Xprefer:source','-d',str(r),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(r)+':'+str(classes),'EmitterTransactionTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_emitter_state_runs_in_same_typed_executor(self):
        base=DONORS/'slash_heavy_proj/import_pipeline';path=base/'module_graphs/source_emitter_dispatch_bundle.json'
        if not path.exists():self.skipTest('source emitter bundle unavailable')
        motion=json.loads((base/'motion_bindings.json').read_bytes());bundle=json.loads(path.read_bytes())
        motion['source_module_graphs'].update(bundle['graphs'])
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        graph=bundle['graphs']['/Niagara/Modules/Emitter/EmitterState.EmitterState|None']
        root=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())['program']['source_sha256']
        stateProgram=compile_emitter_state_step(motion,emitter,graph,graph['source_sha256'],root)
        initialProgram=compile_emitter_state_step(motion,emitter,graph,graph['source_sha256'],root,initial_step=True)
        self.assertEqual(initialProgram['initial_history'],'SOURCE_MAP_GET_DEFAULTS')
        self.assertEqual(len(initialProgram['initialization_sha256']),64)
        bad_initial=copy.deepcopy(motion)
        spawn_id=motion['emitter_stage_scripts'][emitter]['emitter_spawn']
        next(s for s in bad_initial['stages'] if s['script']==spawn_id)['typed_assignments']=[{'unknown':True}]
        with self.assertRaisesRegex(ValueError,'SOURCE_INITIALIZATION_NOT_PASSTHROUGH'):
            compile_emitter_state_step(bad_initial,emitter,graph,graph['source_sha256'],root,initial_step=True)
        self.assertIn('Emitter.CurrentLoopDelay',{i.get('source_field') for i in stateProgram['instructions']})
        values={'Emitter.Age':.1,'Emitter.CurrentLoopDuration':1.,'Emitter.CurrentLoopDelay':0.,'Emitter.DistanceTraveled':0.,
            'Emitter.ExecutionState':0,'Emitter.ExecutionStateSource':0,'Emitter.LoopCount':0.,'Emitter.LoopedAge':.1,
            'Engine.Emitter.NumParticles':0,'Engine.Owner.LODDistanceFraction':0.,'Engine.Owner.Velocity':(0.,0.,0.),
            'System.ExecutionState':0,'System.ExecutionStateSource':0}
        def inputProgram(values):
            b=Builder('ENiagaraSimTarget::CPUSim');p=b.finish({'fields':values,
                'source_identity':'CONTROLLED_COMPONENT_CURRENT_INPUTS','source_sha256':'a'*64,
                'source_version':None,'context':{'local_space':False}});p['update_program']=True;return p
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SourceEmitterTest{public static void main(String[]a){
SolumVfxBirthProgram seed=%s,step=%s,complete=%s,first=%s,firstInputs=%s;Context c=new Context();c.available=true;c.gpu=false;
Workspace w=new Workspace();State s=new State();c.currentParticleState=s;seed.execute(c,w,s);
State fresh=new State();c.currentParticleState=fresh;firstInputs.execute(c,w,fresh);c.currentStepDeltaSeconds=.1f;
if(fresh.has(Field.EMITTER_AGE))throw new AssertionError("initial fixture injected emitter history");
first.execute(c,w,fresh);
if(Math.abs(fresh.get(Field.EMITTER_AGE,0)-.1)>1e-6||fresh.getInt(Field.EMITTER_EXECUTION_STATE)!=0)
throw new AssertionError("source MapGet defaults did not initialize emitter");
c.currentParticleState=s;
c.currentStepDeltaSeconds=.1f;step.execute(c,w,s);
if(Math.abs(s.get(Field.EMITTER_AGE,0)-.2)>1e-6||Math.abs(s.get(Field.EMITTER_LOOPED_AGE,0)-.2)>1e-6)
throw new AssertionError("source emitter age");
if(s.get(Field.EMITTER_EXECUTION_STATE,0)!=0)throw new AssertionError("active emitter changed unexpectedly");
complete.execute(c,w,s);step.execute(c,w,s);
if(s.get(Field.EMITTER_EXECUTION_STATE,0)!=3)throw new AssertionError("system complete not propagated "+s.get(Field.EMITTER_EXECUTION_STATE,0));
Workspace currentWork=new Workspace();
SolumVfxRuntime.SourceEmitterStep controller=new SolumVfxRuntime.SourceEmitterStep(17,
new SolumVfxBirthProgram[]{step},new SolumVfxBirthProgram[]{first},(entity,frame,dt,output,context)->{
context.available=true;firstInputs.execute(context,currentWork,output);});
controller.step(17,10,.1f);controller.step(17,11,.1f);
if(Math.abs(controller.read(Field.EMITTER_AGE,0)-.2f)>1e-6)throw new AssertionError("controller history");
try{controller.reset(18);throw new AssertionError("foreign reset accepted");}catch(IllegalStateException expected){}
if(controller.committedFrame()!=11)throw new AssertionError("foreign reset mutated history");
controller.reset(17);
try{controller.read(Field.EMITTER_AGE,0);throw new AssertionError("old receipt survived reset");}catch(IllegalStateException expected){}
try{controller.step(17,11,.1f);throw new AssertionError("reset admitted stale frame");}catch(IllegalStateException expected){}
controller.step(17,12,.1f);
if(Math.abs(controller.read(Field.EMITTER_AGE,0)-.1f)>1e-6)throw new AssertionError("reset reused old initial history");
System.out.println("ORIGINAL_EMITTER_STATE_TYPED_NOT_CURRENT_CONTROLLER_OR_MALI");}}
'''%(java_program(inputProgram(values)),java_program(stateProgram),
    java_program(inputProgram({'System.ExecutionState':3,'System.ExecutionStateSource':2})),
    java_program(initialProgram),java_program(inputProgram({k:v for k,v in values.items() if not k.startswith('Emitter.')})))
        with tempfile.TemporaryDirectory(prefix='solum-source-emitter-') as directory:
            r=Path(directory);source=r/'SourceEmitterTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(r),str(source)],
                capture_output=True,text=True,timeout=30);self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(r),'SourceEmitterTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_spawn_rate_runs_in_same_typed_executor(self):
        base=DONORS/'slash_heavy_proj/import_pipeline'
        path=base/'module_graphs/source_emitter_dispatch_bundle.json'
        if not path.exists():self.skipTest('source emitter bundle unavailable')
        motion=json.loads((base/'motion_bindings.json').read_bytes());bundle=json.loads(path.read_bytes())
        motion['source_module_graphs'].update(bundle['graphs'])
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        graph=bundle['graphs']['/Niagara/Modules/Emitter/SpawnRate.SpawnRate|None']
        root=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())['program']['source_sha256']
        rate=compile_spawn_rate_step(motion,emitter,graph,graph['source_sha256'],root)
        b=Builder('ENiagaraSimTarget::CPUSim');seed=b.finish({'fields':{
            'Emitter.LoopedAge':0.,'Emitter.Module.SpawnRemainder':0.,'Engine.Emitter.SpawnCountScale':1.},
            'source_identity':'CONTROLLED_COMPONENT_CURRENT_INPUTS','source_version':None,
            'source_sha256':'a'*64,'context':{'local_space':False}});seed['update_program']=True
        b=Builder('ENiagaraSimTarget::CPUSim')
        age=b.current_particle_field('Emitter.LoopedAge',1);delta=b.emit('CURRENT_STEP_DELTA')
        inputs=b.finish({'fields':{'Emitter.LoopedAge':b.operator('Numeric::Add',{'A':age,'B':delta})},
            'source_identity':'CONTROLLED_COMPONENT_CURRENT_DELTA','source_version':None,
            'source_sha256':'a'*64,'context':{'local_space':False}});inputs['update_program']=True
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SourceRateTest{public static void main(String[]a){
SolumVfxBirthProgram seed=%s,inputs=%s,rate=%s;Context c=new Context();c.available=true;c.gpu=false;
Workspace w=new Workspace();State s=new State();c.currentParticleState=s;seed.execute(c,w,s);
// Deliberately outside the rounding/fusion-sensitive exact boundary. UE VM
// Madd fusion must be checked with the later runtime reference capture.
float[] dt={.03f,.04f,.031f};int[] expected={0,0,1};
for(int i=0;i<dt.length;i++){c.currentStepDeltaSeconds=dt[i];inputs.execute(c,w,s);rate.execute(c,w,s);
if(s.get(Field.EMITTER_SPAWN_COUNT,0)!=expected[i])throw new AssertionError("source count "+i);
if(Math.abs(s.get(Field.EMITTER_SPAWN_INTERVAL,0)-.1)>1e-6)throw new AssertionError("source interval");}
if(Math.abs(s.get(Field.EMITTER_SPAWN_REMAINDER,0)-.01)>1e-5)throw new AssertionError("source remainder");
float old=s.get(Field.EMITTER_SPAWN_REMAINDER,0);c.currentStepDeltaSeconds=Float.NaN;
try{rate.execute(c,w,s);throw new AssertionError("missing current delta accepted");}catch(IllegalArgumentException expectedFailure){}
if(s.get(Field.EMITTER_SPAWN_REMAINDER,0)!=old)throw new AssertionError("failed emission partially published");
System.out.println("ORIGINAL_SPAWN_RATE_TYPED_EXECUTOR_NOT_FULL_EMITTER_OR_MALI");}}
'''%(java_program(seed),java_program(inputs),java_program(rate))
        with tempfile.TemporaryDirectory(prefix='solum-source-rate-') as directory:
            r=Path(directory);source=r/'SourceRateTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(r),str(source)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(r),'SourceRateTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_lava_full_update_executes_source_curves_force_and_scale(self):
        import sys
        from ueassettool.binding_plan import plan_native_curve_bindings
        sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/scripts'))
        from ue_stage2_emitter_sample_curve_packet import load_di_rows
        donors=DONORS.parents[1]
        ledger=json.loads((donors/'translated/three_pack_source_behavior_requirements.json').read_bytes())
        bindings=plan_native_curve_bindings(ledger,load_di_rows(ledger,
            donors/'editor_native_export_v1/stage2_di_only_v1/stage2_final_acquisition.tar.gz'),
            pack='Warrior',source_version='5.1.1-23901901 ++UE5+Release-5.1')
        base=DONORS/'slash_heavy_proj/import_pipeline'
        motion=json.loads((base/'motion_bindings.json').read_bytes())
        graph=json.loads((base/'module_graphs/source_update_lava_local.json').read_bytes())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        ports={};resources={}
        for row in bindings['bindings']:
            if 'Lava_SplashesLocal_7.UpdateScript@' not in row['script']:continue
            resource=bindings['lookup_resources'][row['lookup_ref']]
            ports[row['compiled_owner'].removeprefix('Emitter.')]=dict(
                schema='solum.native-curve-current-receiver/v1',receiver=row['receiver'],
                **{k:resource[k] for k in ('channels','minimum','inverse','intervals','source_sha256')})
            resources[row['receiver']]=resource
        current={name:(width,'float') for name,width in (
            ('Particles.Position',3),('Particles.Color',4),('Particles.Lifetime',1),('Particles.Scale',3),
            ('Particles.Mass',1),('Particles.MaterialRandom',1),('Particles.InitialRotation',4),
            ('Particles.MeshOrientation',4),('Particles.Velocity',3),('Particles.RotationalVelocity',3),
            ('Particles.Age',1),('Particles.NormalizedAge',1),('Particles.DistanceTraveled',1),
            ('Particles.DynamicMaterialParameter',4))}
        current['DataInstance.Alive']=(1,'bool')
        program=compile_update_graph_step(motion,emitter,graph,graph['source_sha256'],current_fields=current,
            initial_fields={'Particles.Initial.Scale':(3,'float')},curve_ports=ports)
        self.assertTrue(program['update_program']);self.assertNotIn('Particles.Initial.Scale',program['fields'])
        self.assertEqual(program['fields']['Particles.Previous.Position'],next(
            i for i,r in enumerate(program['instructions'])
            if r.get('source_field')=='Particles.Position'))
        captured=compile_update_graph_step(motion,emitter,graph,graph['source_sha256'],current_fields=current,
            initial_fields={'Particles.Initial.Scale':(3,'float')},curve_ports=ports,
            previous_fields={'Particles.Previous.Velocity':'Particles.Velocity'})
        self.assertEqual(captured['fields']['Particles.Previous.Velocity'],next(
            i for i,r in enumerate(captured['instructions']) if r.get('source_field')=='Particles.Velocity'))
        with self.assertRaisesRegex(ValueError,'UPDATE_PREVIOUS_SOURCE_BINDING_UNPROVEN'):
            compile_update_graph_step(motion,emitter,graph,graph['source_sha256'],current_fields=current,
                previous_fields={'Particles.Previous.Velocity':'Particles.Unknown'})
        with self.assertRaisesRegex(ValueError,'UPDATE_PREVIOUS_FIELD_IS_DATASET_ENTRY_DERIVED'):
            compile_update_graph_step(motion,emitter,graph,graph['source_sha256'],
                current_fields={**current,'Particles.Previous.Position':(3,'float')},
                initial_fields={'Particles.Initial.Scale':(3,'float')},curve_ports=ports)
        self.assertEqual(sum(r['op']=='NATIVE_CURVE' for r in program['instructions']),2)
        spawnGraph=json.loads((base/'module_graphs/source_spawn_lava_local.json').read_bytes())
        originalBirth=compile_spawn_graph_birth(motion,emitter,spawnGraph,spawnGraph['source_sha256'],
            dataset_fields=current)
        # Unit dispatch state is explicit; not original emitter birth/admission.
        context={'local_space':True};builder=Builder(program['sim_target'])
        seed=builder.finish({'fields':{'Particles.Position':(1000.,2000.,3000.),'Particles.Color':(25.,1.4,0.,1.),
            'Particles.Lifetime':.5,'Particles.Scale':(100.,100.,100.),'Particles.Mass':1.,
            'Particles.MaterialRandom':.1,'Particles.InitialRotation':(0.,0.,0.,1.),
            'Particles.MeshOrientation':(0.,0.,0.,1.),'Particles.Velocity':(100.,0.,300.),
            'Particles.RotationalVelocity':(0.,0.,0.),'Particles.Age':.2,'Particles.NormalizedAge':.4,
            'Particles.DistanceTraveled':0.,'Particles.DynamicMaterialParameter':(0.,0.,0.,0.),'DataInstance.Alive':True},
            'source_identity':'CONTROLLED_UNIT_DISPATCH_INPUT','source_sha256':'a'*64,'source_version':None,'context':context})
        declarations=[];resolver=[]
        for i,(receiver,resource) in enumerate(resources.items()):
            declarations.append('NativeLookup lut%d=new NativeLookup(new float[]{%s},%d,%sf,%sf,%d,%s);'%(
                i,','.join(repr(v)+'f' for v in resource['values']),resource['channels'],resource['minimum'],
                resource['inverse'],resource['intervals'],json.dumps(resource['source_sha256'])))
            resolver.append('if(receiver.equals(%s))return lut%d;'%(json.dumps(receiver),i))
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup;
public class FullSourceUpdateTest{public static void main(String[]args){
SolumVfxBirthProgram seed=%s,step=%s;Context c=new Context();c.available=true;c.gpu=seed.gpu;
c.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
%s c.currentCurveResolver=receiver->{%s return null;};Workspace w=new Workspace();State s=new State(),initial=new State();
seed.execute(c,w,s);initial.copyFrom(s);c.currentParticleState=s;c.initialParticleState=initial;
c.currentStepDeltaSeconds=.1f;step.execute(c,w,s);
if(Math.abs(s.get(Field.AGE,0)-.3)>1e-5||Math.abs(s.get(Field.NORMALIZED_AGE,0)-.6)>1e-5)
throw new AssertionError("source lifecycle");
if(Math.abs(s.get(Field.SCALE,0)-60)>1e-3||Math.abs(s.get(Field.SCALE,2)-60)>1e-3)
throw new AssertionError("source curve/initial scale="+s.get(Field.SCALE,0)+" currentAge="+s.get(Field.AGE,0));
if(!(s.get(Field.VELOCITY,2)<300)||!(s.get(Field.POSITION,2)>3000))throw new AssertionError("source force/solver");
// Original source computes length(Position-Previous.Position)*0.3333.
// Previous.Position comes from UE's dataset-entry parent assignment.
double expectedDistance=Math.sqrt(10*10+20.2*20.2)*.3333;
if(Math.abs(s.get(Field.DISTANCE_TRAVELED,0)-expectedDistance)>1e-3)
throw new AssertionError("source previous-position history="+s.get(Field.DISTANCE_TRAVELED,0));
if(!s.has(Field.PRESOLVE_POSITION)||!s.has(Field.PRESOLVE_FORCE)||!s.has(Field.DYNAMIC_MATERIAL))
throw new AssertionError("source intermediate outputs lost");
c.currentStepDeltaSeconds=.05f;step.execute(c,w,s);
expectedDistance+=Math.sqrt(5*5+7.65*7.65)*.3333;
if(Math.abs(s.get(Field.DISTANCE_TRAVELED,0)-expectedDistance)>1e-3)
throw new AssertionError("previous position did not advance at dataset entry");
if(Math.abs(s.get(Field.SCALE,0)-70)>1e-3||initial.get(Field.SCALE,0)!=100)
throw new AssertionError("scale compounded instead of initial snapshot");
float age=s.get(Field.AGE,0);c.currentCurveResolver=null;
try{step.execute(c,w,s);throw new AssertionError("missing current DI accepted");}
catch(IllegalArgumentException e){if(!e.getMessage().contains("RECEIVER_UNAVAILABLE"))throw e;}
if(s.get(Field.AGE,0)!=age)throw new AssertionError("failed full stage partially published");
// Original birth with UE base-dataset initialization, not the unit seed above.
SolumVfxBirthProgram originalBirth=%s;c.currentParticleState=null;c.initialParticleState=null;
c.threadId=7;c.tickCounter=13;c.cpuSeed=823;c.deterministicCounter=0;c.nondeterministicCounter=0;
State real=new State(),realInitial=new State();originalBirth.execute(c,w,real);
if(real.get(Field.AGE,0)!=0||real.get(Field.ALIVE,0)!=1||real.get(Field.DISTANCE_TRAVELED,0)!=0)
throw new AssertionError("source dataset initialization missing");
realInitial.copyFrom(real);c.currentParticleState=real;c.initialParticleState=realInitial;
c.currentCurveResolver=receiver->{%s return null;};c.currentStepDeltaSeconds=.01f;
step.execute(c,w,real);
if(Math.abs(real.get(Field.AGE,0)-.01)>1e-6||!Float.isFinite(real.get(Field.DYNAMIC_MATERIAL,0)))
throw new AssertionError("original birth-to-update boundary failed");
System.out.println("ORIGINAL_FULL_UPDATE_JAVA_CONTROLLED_DISPATCH_NOT_LIVE_MALI");}}
'''%(java_program(seed),java_program(program),''.join(declarations),''.join(resolver),
     java_program(originalBirth),''.join(resolver))
        with tempfile.TemporaryDirectory(prefix='solum-full-source-update-') as directory:
            root=Path(directory);source=root/'FullSourceUpdateTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'FullSourceUpdateTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_particle_state_update_preserves_birth_fields_and_marks_death(self):
        from ueassettool.module_eval import bind_callsite_parameters,resolve_callsite_static_switches,resolve_compiler_static_switches,evaluate_graph,source_system_parameters
        motion=json.loads((DONORS/'slash_heavy_proj/import_pipeline/motion_bindings.json').read_bytes())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        stage=next(s for s in motion['stages'] if s['script']==motion['emitter_stage_scripts'][emitter]['update'])
        call=next(c for c in stage['function_calls'] if c['display_name']=='ParticleState')
        graph=motion['source_module_graphs'][call['function_script']+'|'+str(call.get('selected_script_version'))]
        context={'usage':stage['usage'],'sim_target':motion['emitter_sim_targets'][emitter],
            'local_space':motion['emitter_local_spaces'][emitter],'determinism':motion['emitter_random_contexts'][emitter]['deterministic']}
        builder=Builder(context['sim_target']);parameters=source_system_parameters(motion,emitter)
        parameters['Engine.DeltaTime']=builder.emit('CURRENT_STEP_DELTA')
        for field,kind in (('Particles.Age','float'),('Particles.Lifetime','float'),('DataInstance.Alive','bool')):
            parameters[field]=builder.current_particle_field(field,1,kind)
        parameters['InputMap']=dict(parameters)
        bound=bind_callsite_parameters(stage,call,parameters,defer_unresolved=True,
            assignment_graphs=motion['source_module_graphs'],compiler_context=context,intrinsics={'Solum.BirthLowering':builder})
        switches=resolve_callsite_static_switches(graph,call,graph['source_enum_root'])
        switches.update(resolve_compiler_static_switches(graph,**context))
        output=evaluate_graph(graph,bound,switches,function_graphs=motion['source_module_graphs'],
            compiler_context=context,intrinsics={'Solum.BirthLowering':builder,'Solum.SourceEngine':motion['source_engine']})
        fields={name:output[name] for name in ('DataInstance.Alive','Particles.Age','Particles.NormalizedAge','Particles.Lifetime')}
        program=builder.finish({'fields':fields,'source_identity':graph['source_identity'],
            'source_sha256':graph['source_sha256'],'source_version':graph['selected_version'],'context':context})
        program['update_program']=True
        seedBuilder=Builder(context['sim_target'])
        seed=seedBuilder.finish({'fields':{'DataInstance.Alive':True,'Particles.Age':.2,'Particles.Lifetime':.5,
            'Particles.Color':(.2,.4,.6,1.),'Particles.Position':(10.,20.,30.),'Particles.Scale':(100.,100.,100.)},
            'source_identity':'CONTROLLED_UNIT_INPUT','source_sha256':'a'*64,'source_version':None,'context':context})
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SourceParticleStateTest{public static void main(String[]args){
SolumVfxBirthProgram seed=%s,step=%s;Context c=new Context();c.available=true;c.gpu=seed.gpu;
Workspace w=new Workspace();State s=new State(),initial=new State();seed.execute(c,w,s);initial.copyFrom(s);
c.initialParticleState=initial;c.currentParticleState=s;c.currentStepDeltaSeconds=.1f;step.execute(c,w,s);
if(Math.abs(s.get(Field.AGE,0)-.3)>1e-5||Math.abs(s.get(Field.NORMALIZED_AGE,0)-.6)>1e-5
||s.get(Field.ALIVE,0)!=1)throw new AssertionError("original age/normalization");
c.currentStepDeltaSeconds=.3f;step.execute(c,w,s);
// Source Transient.FirstFrame = prior Age <= current DeltaTime protects
// this large-delta step; do not replace the source lifecycle with age>=life.
if(Math.abs(s.get(Field.AGE,0)-.6)>1e-5||s.get(Field.NORMALIZED_AGE,0)!=1||s.get(Field.ALIVE,0)!=1)
throw new AssertionError("original death/current step age="+s.get(Field.AGE,0)+" normalized="+s.get(Field.NORMALIZED_AGE,0)+" alive="+s.get(Field.ALIVE,0));
c.currentStepDeltaSeconds=.01f;step.execute(c,w,s);
if(Math.abs(s.get(Field.AGE,0)-.61)>1e-5||s.get(Field.ALIVE,0)!=0)throw new AssertionError("original death not retained");
if(s.get(Field.POSITION,2)!=30||Math.abs(s.get(Field.COLOR,1)-.4)>1e-5||s.get(Field.SCALE,0)!=100
||Math.abs(initial.get(Field.AGE,0)-.2)>1e-5)throw new AssertionError("birth fields/snapshot destroyed");
c.initialParticleState=s;try{step.execute(c,w,s);throw new AssertionError("aliased initial admitted");}
catch(IllegalArgumentException e){if(!e.getMessage().contains("INITIAL_PARTICLE_STATE_ALIASED"))throw e;}
if(Math.abs(s.get(Field.AGE,0)-.61)>1e-5)throw new AssertionError("failed update mutated state");
System.out.println("ORIGINAL_PARTICLE_STATE_JAVA_NOT_FULL_EFFECT_OR_MALI");}}
'''%(java_program(seed),java_program(program))
        with tempfile.TemporaryDirectory(prefix='solum-source-particle-state-') as directory:
            root=Path(directory);source=root/'SourceParticleStateTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'SourceParticleStateTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_vector_curve_current_index_uses_editor_receiver_lut(self):
        import sys
        from ueassettool.module_eval import evaluate_graph
        from ueassettool.binding_plan import plan_native_curve_bindings
        sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/scripts'))
        from ue_stage2_emitter_sample_curve_packet import load_di_rows
        donors=DONORS.parents[1]
        ledger=json.loads((donors/'translated/three_pack_source_behavior_requirements.json').read_bytes())
        rows=load_di_rows(ledger,donors/'editor_native_export_v1/stage2_di_only_v1/stage2_final_acquisition.tar.gz')
        bindings=plan_native_curve_bindings(ledger,rows,pack='Warrior',
            source_version='5.1.1-23901901 ++UE5+Release-5.1')
        binding=next(r for r in bindings['bindings'] if 'Lava_SplashesLocal_7.Update' in r['script']
            and r['compiled_owner']=='Emitter.VectorFromCurve.VectorCurve')
        resource=bindings['lookup_resources'][binding['lookup_ref']]
        motion=json.loads((DONORS/'slash_heavy_proj/import_pipeline/motion_bindings.json').read_bytes())
        graph=next(g for g in motion['source_module_graphs'].values() if '/VectorFromCurve.' in g['source_identity'])
        builder=Builder('ENiagaraSimTarget::CPUSim')
        # Explicit unit-controlled CurveIndex, deliberately NOT particle age.
        index=builder.emit('CURRENT_STEP_DELTA')
        receiver={'schema':'solum.native-curve-current-receiver/v1','receiver':binding['receiver'],
            'source_sha256':resource['source_sha256'],'channels':resource['channels'],
            **{k:resource[k] for k in ('minimum','inverse','intervals')}}
        parameters={'Module.VectorCurve':receiver,'Module.CurveIndex':index,'Module.Scale Curve':(2.,3.,4.),
            'Particles.NormalizedAge':.9,'Emitter.NormalizedLoopAge':.7,'Engine.System.Age':.6}
        parameters['InputMap']=dict(parameters)
        context={'usage':'ENiagaraScriptUsage::ParticleUpdateScript','sim_target':builder.sim_target,
            'local_space':True,'determinism':False}
        output=evaluate_graph(graph,parameters,compiler_context=context,
            intrinsics={'Solum.BirthLowering':builder,'Solum.SourceEngine':motion['source_engine']})
        program=builder.finish({'fields':{'Particles.Position':output['Value'],
            'Particles.Lifetime':.5,'Particles.Color':(1.,1.,1.,1.)},
            'source_identity':graph['source_identity'],'source_sha256':graph['source_sha256'],
            'source_version':graph['selected_version'],'context':context})
        curve_calls=[r for r in program['instructions'] if r['op']=='NATIVE_CURVE']
        self.assertEqual(len(curve_calls),1)
        self.assertEqual(curve_calls[0]['curve_receiver'],binding['receiver'])
        values=','.join(repr(v)+'f' for v in resource['values'])
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup;
public class SourceCurveTest{public static void main(String[]args){
SolumVfxBirthProgram p=%s;NativeLookup lut=new NativeLookup(new float[]{%s},%d,%sf,%sf,%d,%s);
Context c=new Context();c.available=true;c.gpu=false;Workspace w=new Workspace();State s=new State();
c.currentCurveResolver=receiver->receiver.equals(%s)?lut:null;
c.currentStepDeltaSeconds=.125f;p.execute(c,w,s);
if(Math.abs(s.get(Field.POSITION,0)-.25f)>1e-5||Math.abs(s.get(Field.POSITION,2)-.5f)>1e-5)
throw new AssertionError("source curve current index/scale");
c.currentStepDeltaSeconds=.875f;p.execute(c,w,s);
if(Math.abs(s.get(Field.POSITION,1)-2.625f)>1e-5)throw new AssertionError("index frozen/age substituted");
c.currentCurveResolver=null;try{p.execute(c,w,s);throw new AssertionError("missing receiver accepted");}
catch(IllegalArgumentException e){if(!e.getMessage().contains("CURRENT_NATIVE_CURVE_RECEIVER_UNAVAILABLE"))throw e;}
NativeLookup changed=new NativeLookup(new float[]{0,0,0,1,1,1},3,0,1,1,"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
c.currentCurveResolver=receiver->changed;try{p.execute(c,w,s);throw new AssertionError("wrong source accepted");}
catch(IllegalArgumentException e){if(!e.getMessage().contains("REVISION_MISMATCH"))throw e;}
NativeLookup changedDomain=new NativeLookup(new float[]{%s},%d,1,%sf,%d,%s);
c.currentCurveResolver=receiver->changedDomain;try{p.execute(c,w,s);throw new AssertionError("wrong domain accepted");}
catch(IllegalArgumentException e){if(!e.getMessage().contains("LAYOUT_MISMATCH"))throw e;}
if(Math.abs(s.get(Field.POSITION,1)-2.625f)>1e-5)throw new AssertionError("failed curve mutated state");
System.out.println("ORIGINAL_CURVE_GRAPH_EDITOR_LUT_CURRENT_INDEX_JAVA_NOT_LIVE_ADMISSION");}}
'''%(java_program(program),values,resource['channels'],resource['minimum'],resource['inverse'],
            resource['intervals'],json.dumps(resource['source_sha256']),json.dumps(binding['receiver']),
            values,resource['channels'],resource['inverse'],resource['intervals'],json.dumps(resource['source_sha256']))
        with tempfile.TemporaryDirectory(prefix='solum-source-curve-') as directory:
            root=Path(directory);source=root/'SourceCurveTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'SourceCurveTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_solver_reads_current_particle_state_not_owner_origin(self):
        from ueassettool.module_eval import bind_callsite_parameters,resolve_callsite_static_switches,resolve_compiler_static_switches,evaluate_graph
        path=DONORS/'slash_heavy_proj/import_pipeline/motion_bindings.json'
        if not path.exists():self.skipTest('verified original source cache unavailable')
        motion=json.loads(path.read_text())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        stage=next(s for s in motion['stages'] if s['script']==motion['emitter_stage_scripts'][emitter]['update'])
        call=next(c for c in stage['function_calls'] if c['display_name']=='SolveForcesAndVelocity')
        key=call['function_script']+'|'+str(call.get('selected_script_version'))
        graph=motion['source_module_graphs'][key]
        self.assertEqual(graph['source_sha256'],
            'c1180938e566ee0f7439bf89e91263e20a490b4da662c4fd9fe4fe0ed142d924')
        self.assertEqual(graph['selected_version'].replace('-','').upper(),
            '8EF4C26B47CEBD77E13A6C922A3D9E13')
        context={'usage':stage['usage'],'sim_target':motion['emitter_sim_targets'][emitter],
            'local_space':motion['emitter_local_spaces'][emitter],
            'determinism':motion['emitter_random_contexts'][emitter]['deterministic']}
        builder=Builder(context['sim_target'])
        parameters={'Engine.DeltaTime':builder.emit('CURRENT_STEP_DELTA'),
            'Transient.PhysicsForce':(0.,0.,-1960.),'Transient.PhysicsDrag':0.}
        for field,width in (('Particles.Position',3),('Particles.Velocity',3),('Particles.Mass',1),
                            ('Particles.DistanceTraveled',1)):
            parameters[field]=builder.current_particle_field(field,width)
        # Match compile_update_graph_step's existing dataset-entry snapshot:
        # Previous.Position is captured from Position, not a persistent input.
        parameters['Particles.Previous.Position']=parameters['Particles.Position']
        parameters['InputMap']=dict(parameters)
        bound=bind_callsite_parameters(stage,call,parameters,defer_unresolved=True,
            assignment_graphs=motion['source_module_graphs'],compiler_context=context,intrinsics={'Solum.BirthLowering':builder})
        switches=resolve_callsite_static_switches(graph,call,graph['source_enum_root'])
        switches.update(resolve_compiler_static_switches(graph,**context))
        output=evaluate_graph(graph,bound,switches=switches,function_graphs=motion['source_module_graphs'],
            compiler_context=context,intrinsics={'Solum.BirthLowering':builder,'Solum.SourceEngine':motion['source_engine']})
        # This fixture proves only the original solver residual. Life/color are
        # explicit fixture inputs, NOT replacements in an imported effect.
        fields={name:output[name] for name in ('Particles.Position','Particles.Velocity','Particles.Mass',
            'Particles.DistanceTraveled','Particles.Presolve.Position','Particles.Presolve.Velocity',
            'Particles.Presolve.PhysicsForce')}
        fields.update({'Particles.Lifetime':.5,'Particles.Color':(1.,1.,1.,1.)})
        p=builder.finish({'fields':fields,'source_identity':graph['source_identity'],
            'source_sha256':graph['source_sha256'],'source_version':graph['selected_version'],'context':context})
        p['update_program']=True
        initial=Builder(context['sim_target'])
        seed=initial.finish({'fields':{'Particles.Position':(1000.,2000.,3000.),'Particles.Velocity':(100.,200.,300.),
            'Particles.Mass':2.,'Particles.DistanceTraveled':0.,'Particles.Lifetime':.5,'Particles.Color':(1.,1.,1.,1.)},
            'source_identity':'CONTROLLED_UNIT_INPUT','source_sha256':'a'*64,'source_version':None,'context':context})
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class CurrentSolverTest{public static void main(String[] args){
SolumVfxBirthProgram seed=%s,step=%s;Context c=new Context();c.available=true;c.gpu=seed.gpu;
Workspace w=new Workspace();State state=new State();seed.execute(c,w,state);c.currentParticleState=state;c.currentStepDeltaSeconds=.1f;
c.ownerX=-999;c.ownerY=-999;c.ownerZ=-999;step.execute(c,w,state);
if(Math.abs(state.get(Field.POSITION,0)-1010)>1e-3||Math.abs(state.get(Field.POSITION,2)-3020.2)>1e-3
||Math.abs(state.get(Field.VELOCITY,2)-202)>1e-3)throw new AssertionError("original solver step");
if(state.get(Field.PRESOLVE_POSITION,0)!=1000||state.get(Field.PRESOLVE_POSITION,2)!=3000
||state.get(Field.PRESOLVE_VELOCITY,2)!=300||state.get(Field.PRESOLVE_FORCE,2)!=-1960)
throw new AssertionError("source presolve captured postsolve state");
float distance=state.get(Field.DISTANCE_TRAVELED,0);
// Original solver node109 multiplies Length by serialized B=0.333300.
if(Math.abs(distance-(float)Math.sqrt(100+400+408.04)*.3333f)>1e-3)
throw new AssertionError("source distance first step actual="+distance);
c.currentStepDeltaSeconds=.05f;step.execute(c,w,state);if(Math.abs(state.get(Field.VELOCITY,2)-153)>1e-3
||Math.abs(state.get(Field.POSITION,2)-3027.85)>1e-3)throw new AssertionError("current state/delta not retained");
if(state.get(Field.PRESOLVE_POSITION,0)!=1010||Math.abs(state.get(Field.PRESOLVE_POSITION,2)-3020.2)>1e-3
||Math.abs(state.get(Field.PRESOLVE_VELOCITY,2)-202)>1e-3)
throw new AssertionError("source presolve history stale");
if(Math.abs(state.get(Field.DISTANCE_TRAVELED,0)-distance-(float)Math.sqrt(25+100+58.5225)*.3333f)>1e-3)
throw new AssertionError("source distance history reset");
c.currentStepDeltaSeconds=Float.NaN;try{step.execute(c,w,state);throw new AssertionError("missing delta substituted");}
catch(IllegalArgumentException expected){if(!expected.getMessage().contains("CURRENT_STEP_DELTA_UNAVAILABLE_OR_INVALID"))throw expected;}
c.currentStepDeltaSeconds=.1f;
c.currentParticleState=null;try{step.execute(c,w,state);throw new AssertionError("missing state substituted");}
catch(IllegalArgumentException expected){if(!expected.getMessage().contains("CURRENT_PARTICLE_STATE_UNAVAILABLE"))throw expected;}
if(Math.abs(state.get(Field.VELOCITY,2)-153)>1e-3)throw new AssertionError("failed step mutated state");
System.out.println("ORIGINAL_SOLVER_CURRENT_STATE_JAVA_ONLY_NOT_FULL_UPDATE_OR_MALI");}}
''' % (java_program(seed),java_program(p))
        with tempfile.TemporaryDirectory(prefix='solum-current-solver-') as directory:
            root=Path(directory);source=root/'CurrentSolverTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'CurrentSolverTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_source_solver_arithmetic_composes_existing_typed_executor(self):
        b=Builder('ENiagaraSimTarget::GPUComputeSim')
        owner=b.emit('OWNER_POSITION',width=3)
        cross=b.operator('Vector3::Cross',{'A':owner,'B':(0.,1.,0.)})
        wrapped=b.operator('Numeric::FModFast',{'A':cross,'B':2.})
        x=b.emit('COMPONENT',(owner,),component=0)
        clamped=b.operator('Numeric::Clamp',{'A':x,'Min':0.,'Max':1.})
        condition=b.operator('Numeric::CmpNEQ',{'A':clamped,'B':0.})
        either=b.operator('Boolean::LogicOr',{'A':False,'B':condition,'C':False})
        both=b.operator('Boolean::LogicAnd',{'A':True,'B':either,'C':True})
        scaled=b.operator('Numeric::Madd',{'A':(1.,2.,3.,4.),'B':.5,'C':.25})
        color=b.select(both,scaled,(0.,0.,0.,0.));life=b.ref(.5)
        program={'instructions':b.instructions,'fields':{'Particles.Lifetime':life.register,
            'Particles.Position':wrapped.register,'Particles.Color':color.register},
            'sim_target':b.sim_target,'local_space':False,'source_sha256':'a'*64,'source_version':None}
        with self.assertRaisesRegex(ValueError,'BIRTH_CROSS_TYPE_INVALID'):
            b.operator('Vector3::Cross',{'A':(1.,2.),'B':(0.,1.)})
        with self.assertRaisesRegex(ValueError,'BIRTH_LOGIC_TYPE_INVALID'):
            b.operator('Boolean::LogicOr',{'A':1,'B':True})
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SolverArithmeticTest{public static void main(String[] args){
SolumVfxBirthProgram p=%s;Context c=new Context();c.available=true;c.gpu=true;
Workspace w=new Workspace();State s=new State();c.ownerX=2;c.ownerZ=3;p.execute(c,w,s);
if(s.get(Field.POSITION,0)!=-1||s.get(Field.POSITION,2)!=0)throw new AssertionError("cross/signed fmod");
for(int k=0;k<4;k++)if(s.get(Field.COLOR,k)!=(k+1)*.5f+.25f)throw new AssertionError("madd/logic");
c.ownerX=-2;p.execute(c,w,s);for(int k=0;k<4;k++)if(s.get(Field.COLOR,k)!=0)throw new AssertionError("clamp/logic");
System.out.println("SOURCE_SOLVER_ARITHMETIC_ONLY_NOT_SOLVER_ADMISSION");}}
''' % java_program(program)
        with tempfile.TemporaryDirectory(prefix='solum-solver-arithmetic-') as directory:
            root=Path(directory);source=root/'SolverArithmeticTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'SolverArithmeticTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_update_projection_requires_own_identity_and_output(self):
        root=DONORS/'slash_heavy_proj/import_pipeline'
        path=root/'module_graphs/source_update_lava_local.json'
        if not path.exists():self.skipTest('verified original update cache unavailable')
        motion=json.loads((root/'motion_bindings.json').read_text())
        graph=json.loads(path.read_text())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        stage,selected=verified_particle_stage_graph(motion,emitter,'update',graph,graph['source_sha256'])
        self.assertTrue(stage['usage'].endswith('::ParticleUpdateScript'))
        expected={n['export_index'] for n in stage['nodes'] if n['class']=='NiagaraNodeOutput'}
        actual={n['id'] for n in selected['nodes'] if n['kind']=='NiagaraNodeOutput'}
        self.assertEqual(actual,expected)
        self.assertLess(len(selected['nodes']),len(graph['nodes']))
        with self.assertRaisesRegex(ValueError,'SPAWN_GRAPH_SOURCE_IDENTITY_OR_HASH_INVALID'):
            verified_particle_stage_graph(motion,emitter,'spawn',graph,graph['source_sha256'])
        broken=copy.deepcopy(graph)
        broken['nodes']=[n for n in graph['nodes'] if n['id'] not in expected]
        with self.assertRaisesRegex(ValueError,'UPDATE_GRAPH_OUTPUT_IDENTITY_UNVERIFIED'):
            verified_particle_stage_graph(motion,emitter,'update',broken,graph['source_sha256'])

    def test_original_lava_whole_spawn_reaches_all_typed_outputs(self):
        root=DONORS/'slash_heavy_proj/import_pipeline'
        path=root/'module_graphs/source_spawn_lava_local.json'
        if not path.exists():self.skipTest('verified original stage cache unavailable')
        motion=json.loads((root/'motion_bindings.json').read_text())
        graph=json.loads(path.read_text())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        program=compile_spawn_graph_birth(motion,emitter,graph,graph['source_sha256'])
        self.assertFalse(program['full_spawn_admitted'])
        self.assertIn('Particles.Velocity',program['fields'])
        self.assertIn('Particles.RotationalVelocity',program['fields'])
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class LavaSpawnTest {public static void main(String[] args){
SolumVfxBirthProgram p=%s;Context c=new Context();c.available=true;c.gpu=p.gpu;
c.threadId=7;c.tickCounter=13;c.cpuSeed=823;
c.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,1,2,3,1});
Workspace w=new Workspace();State s=new State();p.execute(c,w,s);
for(Field f:new Field[]{%s}){if(!s.has(f))throw new AssertionError("field dropped "+f);
for(int k=0;k<f.width;k++)if(!Float.isFinite(s.get(f,k)))throw new AssertionError("nonfinite "+f);}
float previous=s.get(Field.VELOCITY,0);c.ownerMatricesAvailable=false;
try{p.execute(c,w,s);throw new AssertionError("missing current matrices accepted");}
catch(IllegalArgumentException expected){}
if(s.get(Field.VELOCITY,0)!=previous)throw new AssertionError("failed spawn mutated velocity");
System.out.println("ORIGINAL_LAVA_SPAWN_TYPED_ONLY_NOT_UPDATE_OR_MALI_PASS");}}
''' % (java_program(program),','.join('Field.source('+json.dumps(k)+')' for k in program['fields']))
        with tempfile.TemporaryDirectory(prefix='solum-lava-spawn-') as directory:
            root=Path(directory);source=root/'LavaSpawnTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'LavaSpawnTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_source_reciprocal_select_discards_nonfinite_but_cannot_publish_it(self):
        b=Builder('ENiagaraSimTarget::GPUComputeSim');position=b.emit('OWNER_POSITION',width=3)
        dot=b.operator('Numeric::Dot',{'A':position,'B':position})
        tiny=b.operator('Numeric::CmpLT',{'A':dot,'B':1e-6})
        inverse=b.operator('Numeric::RSqrt',{'A':dot})
        normal=b.operator('Numeric::Mul',{'A':position,'B':inverse})
        selected=b.select(tiny,(0.,0.,0.),normal);life=b.ref(.5);color=b.ref((1.,1.,1.,1.))
        def program(output):
            return java_program({'instructions':b.instructions,'fields':{'Particles.Lifetime':life.register,
                'Particles.Color':color.register,'Particles.Position':output.register},'sim_target':b.sim_target,
                'local_space':False,'source_sha256':'a'*64,'source_version':None})
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class IeeeBirthTest{public static void main(String[] args){
SolumVfxBirthProgram good=%s,bad=%s;Context c=new Context();c.available=true;c.gpu=true;
Workspace w=new Workspace();State s=new State();good.execute(c,w,s);
for(int k=0;k<3;k++)if(s.get(Field.POSITION,k)!=0)throw new AssertionError("source zero branch");
c.ownerX=2;good.execute(c,w,s);if(s.get(Field.POSITION,0)!=1)throw new AssertionError("normal branch");
c.ownerX=0;try{bad.execute(c,w,s);throw new AssertionError("nonfinite published");}
catch(IllegalArgumentException expected){if(!expected.getMessage().contains("OUTPUT_NONFINITE"))throw expected;}
if(s.get(Field.POSITION,0)!=1)throw new AssertionError("failed publication mutated state");
good.execute(c,w,s);if(s.get(Field.POSITION,0)!=0)throw new AssertionError("stale domain flag");
System.out.println("SOURCE_IEEE_SELECT_FINITE_PUBLICATION_PASS");}}
''' % (program(selected),program(normal))
        with tempfile.TemporaryDirectory(prefix='solum-ieee-birth-') as directory:
            root=Path(directory);source=root/'IeeeBirthTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'IeeeBirthTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_cpu_vector_random_scalarizes_three_vm_registers_without_gpu_alias(self):
        from ueassettool.module_eval import _cpu_vector_vm_random
        b=Builder('ENiagaraSimTarget::CPUSim');draw=b.random('Numeric::Rand',{'Max':(1.,2.,3.)})
        life=b.ref(.5);color=b.ref((1.,1.,1.,1.))
        p={'instructions':b.instructions,'fields':{'Particles.Lifetime':life.register,
            'Particles.Position':draw.register,'Particles.Color':color.register},'sim_target':b.sim_target,
            'local_space':False,'source_sha256':'a'*64,'source_version':None}
        self.assertEqual(sum(i['op']=='Numeric::Rand Float' for i in p['instructions']),3)
        expected=[];seeds=[]
        for lane in range(4):
            vm={'source_release':'UE5.1.1','sim_target':b.sim_target,'current_seed':823,'lane_index':lane}
            expected.append([_cpu_vector_vm_random('Numeric::Rand Float',{'Max':value},
                {'Niagara.CpuVectorVmRandom':vm}) for value in (1.,2.,3.)]);seeds.append(vm['current_seed'])
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class CpuVectorBirthTest{public static void main(String[] args){
SolumVfxBirthProgram p=%s;double[][] expected={%s};long[] seeds={%s};
Context c=new Context();c.available=true;c.gpu=false;Workspace w=new Workspace();State s=new State();
for(int lane=0;lane<4;lane++){c.cpuSeed=823;c.cpuLane=lane;p.execute(c,w,s);
for(int k=0;k<3;k++)if(Math.abs(s.get(Field.POSITION,k)-expected[lane][k])>1e-6)throw new AssertionError("VM scalar component");
if(Integer.toUnsignedLong(c.cpuSeed)!=seeds[lane])throw new AssertionError("VM register draw count");}
System.out.println("CPU_VECTOR_VM_REGISTER_LOWERING_ONLY_NOT_SCHEDULER_PARITY");}}
''' % (java_program(p),','.join('{'+','.join(map(repr,row))+'}' for row in expected),','.join(str(v)+'L' for v in seeds))
        with tempfile.TemporaryDirectory(prefix='solum-cpu-vector-birth-') as directory:
            root=Path(directory);source=root/'CpuVectorBirthTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'CpuVectorBirthTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_whole_spawn_graph_excludes_update_inputs_and_rejects_missing_spawn_source(self):
        root=DONORS/'slash_heavy_proj/import_pipeline'
        path=root/'module_graphs/source_spawn_lava_local.json'
        if not path.exists():self.skipTest('verified original stage cache unavailable')
        m=json.loads((root/'motion_bindings.json').read_text());g=json.loads(path.read_text())
        e=next(e for e in m['emitter_stage_scripts'] if e.endswith('Lava_SplashesLocal_7'))
        self.assertTrue(any(n['kind']=='NiagaraNodeParameterMapSet' for n in g['nodes']))
        with self.assertRaisesRegex(ValueError,'SPAWN_GRAPH_SOURCE_IDENTITY_OR_HASH_INVALID'):
            compile_spawn_graph_birth(m,e,g,'0'*64)
        m=copy.deepcopy(m)
        for key in list(m['source_module_graphs']):
            if 'AddVelocity.AddVelocity' in key:del m['source_module_graphs'][key]
        with self.assertRaisesRegex(ValueError,'MODULE_EVAL_FUNCTION_SOURCE_MISSING:/Niagara/Modules/Spawn/Velocity/AddVelocity.AddVelocity'):
            compile_spawn_graph_birth(m,e,g,g['source_sha256'])

    def test_find_quaternion_java_zero_opposite_and_orthogonal(self):
        programs=[]
        for source,target in [((0.,0.,0.),(1.,0.,0.)),((1.,0.,0.),(0.,1.,0.)),
                              ((1.,0.,0.),(-1.,0.,0.)),((0.,1.,0.),(0.,-1.,0.))]:
            b=Builder('ENiagaraSimTarget::GPUComputeSim')
            q=b.emit('FIND_QUAT_BETWEEN',(source,target),width=4)
            life=b.ref(.5);position=b.ref((0.,0.,0.))
            programs.append(java_program({'instructions':b.instructions,'fields':{
                'Particles.Lifetime':life.register,'Particles.Position':position.register,'Particles.Color':q.register},
                'sim_target':b.sim_target,'local_space':False,'source_sha256':'a'*64,'source_version':None}))
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class FindQuatTest{public static void main(String[] args){
SolumVfxBirthProgram[] ps={%s};Context c=new Context();c.available=true;c.gpu=true;
Workspace w=new Workspace();State s=new State();double h=Math.sqrt(.5);
double[][] expected={{0,0,0,1},{0,0,h,h},{0,0,1,0},{0,0,1,0}};
for(int i=0;i<ps.length;i++){ps[i].execute(c,w,s);for(int k=0;k<4;k++)
if(Math.abs(s.get(Field.COLOR,k)-expected[i][k])>1e-6)throw new AssertionError("find quaternion="+i+":"+k);}
System.out.println("FIND_QUAT_SOURCE_BRANCHES_PASS");}}
''' % ','.join(programs)
        with tempfile.TemporaryDirectory(prefix='solum-find-quat-') as directory:
            root=Path(directory);source=root/'FindQuatTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'FindQuatTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_native_matrix_quaternion_java_trace_and_diagonal_branches(self):
        builder=Builder('ENiagaraSimTarget::GPUComputeSim')
        rows=[builder.emit('OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW',width=4,component=i) for i in range(4)]
        quat=builder.emit('MATRIX_TO_QUAT',rows,width=4)
        life=builder.ref(.5)
        position=builder.ref((0.,0.,0.))
        program={'instructions':builder.instructions,'fields':{'Particles.Lifetime':life.register,
            'Particles.Position':position.register,'Particles.Color':quat.register,'Particles.MeshOrientation':quat.register},'sim_target':builder.sim_target,'local_space':False,
            'source_sha256':'a'*64,'source_version':None}
        cpu_program=copy.deepcopy(program);cpu_program['sim_target']='ENiagaraSimTarget::CPUSim'
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class QuaternionBirthTest { public static void main(String[] args) {
SolumVfxBirthProgram[] programs={%s,%s};
for(int backend=0;backend<2;backend++){
SolumVfxBirthProgram p=programs[backend];Context c=new Context();c.available=true;c.gpu=backend==1;c.ownerMatricesAvailable=true;
Workspace w=new Workspace();State s=new State();
double[][] cases={{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1},
{0,1,0,0,-1,0,0,0,0,0,1,0,0,0,0,1},
{1,0,0,0,0,-1,0,0,0,0,-1,0,0,0,0,1},
{-1,0,0,0,0,1,0,0,0,0,-1,0,0,0,0,1},
{-1,0,0,0,0,-1,0,0,0,0,1,0,0,0,0,1},
{0,-1,0,0,-1,0,0,0,0,0,-1,0,0,0,0,1},
{0,0,-1,0,0,-1,0,0,-1,0,0,0,0,0,0,1},
{-1,0,0,0,0,0,-1,0,0,-1,0,0,0,0,0,1}};
double h=Math.sqrt(.5);double[][] expected={{0,0,0,1},{0,0,h,h},{1,0,0,0},{0,1,0,0},{0,0,1,0}};
double[][] ties={{h,-h,0,0},{h,0,-h,0},{0,h,-h,0}};
for(int i=0;i<cases.length;i++){System.arraycopy(cases[i],0,c.ownerLocalToWorldNoScale,0,16);p.execute(c,w,s);
for(int k=0;k<4;k++){double wanted=i<5?expected[i][k]:ties[i-5][k]*(backend==0?1:-1);
if(Math.abs(s.get(Field.COLOR,k)-wanted)>1e-6)throw new AssertionError("quaternion backend="+backend+" case="+i+" axis="+k);}
float[] mapped=new float[9];s.writeMappedMeshOrientation(mapped);
for(int a=0;a<3;a++)for(int b=0;b<3;b++){double dot=0;for(int k=0;k<3;k++)dot+=mapped[a*3+k]*mapped[b*3+k];
if(Math.abs(dot-(a==b?1:0))>1e-6)throw new AssertionError("basis not orthonormal");}
if(i==1 && (Math.abs(mapped[2]-1)>1e-6||Math.abs(mapped[4]-1)>1e-6||Math.abs(mapped[6]+1)>1e-6))
throw new AssertionError("UE-to-SOLUM orientation convention");}}
System.out.println("SOURCE_MATRIX_QUATERNION_BRANCHES_PASS");}}
''' % (java_program(cpu_program),java_program(program))
        with tempfile.TemporaryDirectory(prefix='solum-quaternion-birth-') as directory:
            root=Path(directory);source=root/'QuaternionBirthTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'QuaternionBirthTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_live_owner_matrix_lowering_and_java_missing_input_rejection(self):
        builder=Builder('ENiagaraSimTarget::GPUComputeSim')
        rows=[builder.emit('OWNER_LOCAL_TO_WORLD_ROW',width=4,component=i) for i in range(4)]
        position=builder.matrix_transform('Matrix::TransformPosition',rows,(1.,2.,3.))
        life=builder.ref(.5)
        color=builder.ref((1.,1.,1.,1.))
        program={'instructions':builder.instructions,'fields':{'Particles.Lifetime':life.register,
            'Particles.Position':position.register,'Particles.Color':color.register},'sim_target':builder.sim_target,'local_space':False,
            'source_sha256':'a'*64,'source_version':None}
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class MatrixBirthTest { public static void main(String[] args) {
SolumVfxBirthProgram p=%s;Context c=new Context();c.available=true;c.gpu=true;
Workspace w=new Workspace();State s=new State();
try {p.execute(c,w,s);throw new AssertionError("missing matrix accepted");}
catch(IllegalArgumentException expected) {if(!expected.getMessage().contains("LIVE_OWNER_MATRIX_UNAVAILABLE"))throw expected;}
double[] m={0,1,0,0,-2,0,0,0,0,0,3,0,10,20,30,1};
System.arraycopy(m,0,c.ownerLocalToWorld,0,16);c.ownerMatricesAvailable=true;p.execute(c,w,s);
if(s.get(Field.POSITION,0)!=6 || s.get(Field.POSITION,1)!=21 || s.get(Field.POSITION,2)!=39)throw new AssertionError("wrong convention");
float[] filament={2,0,0,0,0,3,0,0,0,0,4,0,1,2,3,1};
c.setCurrentOwnerFilamentTransform(filament);
if(c.ownerX!=-300 || c.ownerY!=100 || c.ownerZ!=200 || c.ownerLocalToWorld[0]!=4
|| c.ownerLocalToWorld[5]!=2 || c.ownerLocalToWorld[10]!=3 || c.ownerLocalToWorldNoScale[0]!=1)
throw new AssertionError("basis/scale/units lost");
for(int row=0;row<4;row++)for(int col=0;col<4;col++){
double v=0;for(int k=0;k<4;k++)v+=c.ownerLocalToWorld[row*4+k]*c.ownerWorldToLocal[k*4+col];
if(Math.abs(v-(row==col?1:0))>1e-8)throw new AssertionError("inverse mismatch");}
filament[0]=0;try{c.setCurrentOwnerFilamentTransform(filament);throw new AssertionError("singular admitted");}
catch(IllegalArgumentException expected){} if(c.ownerMatricesAvailable)throw new AssertionError("stale matrix available");
System.out.println("LIVE_SOURCE_MATRIX_OPERAND_PASS_NOT_COMPONENT_PUBLICATION");}}
''' % java_program(program)
        with tempfile.TemporaryDirectory(prefix='solum-matrix-birth-') as directory:
            root=Path(directory);source=root/'MatrixBirthTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'MatrixBirthTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_emitter_order_accepts_only_consumed_literal_module_overrides(self):
        path=DONORS/'ultimate_chain_shield/import_pipeline/motion_bindings.json'
        if not path.exists(): self.skipTest('source cache unavailable')
        motion=json.loads(path.read_text())
        stage=next(s for s in motion['stages']
            if s['script'].endswith('Shockwave_Soft_Implode_a_5.EmitterUpdateScript'))
        ordered=ordered_spawn_calls(stage,allow_literal_module_overrides=True)
        self.assertEqual([c['display_name'] for c in ordered],['EmitterState','SpawnBurst_Instantaneous'])
        with self.assertRaisesRegex(ValueError,'MAP_OPERATOR_UNLOWERED'):
            ordered_spawn_calls(stage)
        # A plain emitter-state mutation is NOT a compile-time module input.
        bad=copy.deepcopy(stage)
        for n in bad['nodes']:
            if n['class']=='NiagaraNodeParameterMapSet':
                p=next(p for p in n['pins'] if p.get('name')=='EmitterState.Delay First Loop Only')
                p['name']='Emitter.ExecutionState'
        with self.assertRaisesRegex(ValueError,'MAP_OVERRIDE_NOT_BOUND'):
            ordered_spawn_calls(bad,allow_literal_module_overrides=True)
        bad=copy.deepcopy(stage);bad['typed_assignments'].pop()
        with self.assertRaisesRegex(ValueError,'MAP_OVERRIDE_NOT_BOUND'):
            ordered_spawn_calls(bad,allow_literal_module_overrides=True)

    def test_spawn_order_uses_links_not_export_order(self):
        path=DONORS/'firewall_slash/import_pipeline/motion_bindings.json'
        if not path.exists(): self.skipTest('source cache unavailable')
        motion=json.loads(path.read_text())
        stage=next(s for s in motion['stages'] if s['script'].endswith('.SpawnScript'))
        expected=['InitializeParticle','InitialMeshOrientation','SystemLocation']
        self.assertEqual([c['display_name'] for c in ordered_spawn_calls(stage)],expected)
        shuffled=copy.deepcopy(stage)
        shuffled['nodes'].reverse();shuffled['edges'].reverse();shuffled['function_calls'].reverse()
        self.assertEqual([c['display_name'] for c in ordered_spawn_calls(shuffled)],expected)
        broken=copy.deepcopy(stage);broken['edges'].pop()
        with self.assertRaisesRegex(ValueError,'SPAWN_CHAIN_LINK_MISSING'):
            ordered_spawn_calls(broken)
        duplicate=copy.deepcopy(stage);duplicate['edges'].append(duplicate['edges'][0])
        with self.assertRaisesRegex(ValueError,'SPAWN_CHAIN_AMBIGUOUS_INPUT'):
            ordered_spawn_calls(duplicate)

    def test_spawn_consumes_verified_linked_module_inputs_not_state_writes(self):
        from ueassettool.module_graph import reuse_source_policy_graphs
        base=DONORS/'ultimate_chain_shield/import_pipeline'
        motion=json.loads((base/'motion_bindings.json').read_bytes())
        reuse_source_policy_graphs(motion,[json.loads(
            (DONORS/'slash_heavy_proj/import_pipeline/motion_bindings.json').read_bytes())])
        stage=next(s for s in motion['stages'] if s['script'].endswith('NiagaraEmitter_9.SpawnScript'))
        emitter=stage['script'].rsplit('.',1)[0]
        ordered=ordered_spawn_calls(stage,allow_literal_module_overrides=True,
            lower_linked_function_inputs=True)
        self.assertEqual([c['display_name'] for c in ordered],
            ['InitializeParticle','AddVelocity','ApplyInitialForces','InitialMeshOrientation'])
        # Binding now reaches the real nested source dependency rather than
        # rejecting the MapSet shape. That dependency is absent from retained
        # source data; it must still block the whole birth program, not vanish.
        with self.assertRaisesRegex(ValueError,
                'SPAWN_MODULE_LOWERING_FAILED:.*NormalizeDistanceRange'):
            compile_spawn_birth(motion,emitter)
        dependencies=[json.loads((base/'module_graphs'/name).read_bytes()) for name in (
            'source_normalize_distance_range_module.json','source_direction_length_normalize_dependency.json')]
        complete=copy.deepcopy(motion)
        reuse_source_policy_graphs(complete,[{'source_engine':motion['source_engine'],
            'source_module_graphs':{g['source_identity']+'|'+str(g['selected_version']):g
                                  for g in dependencies}}])
        prepared=compile_spawn_birth(complete,emitter)
        self.assertTrue(any(i['op']=='POW' for i in prepared['instructions']))
        self.assertFalse(prepared['full_spawn_admitted'])
        relabeled=copy.deepcopy(complete)
        renamed=0
        for graph in relabeled['source_module_graphs'].values():
            for item in graph.get('nodes',[]):
                if item.get('op')=='Numeric::Pow':
                    for pin in item.get('pins',[]):
                        if pin.get('direction')=='input':pin['name']='duplicate editable label'
                    renamed+=1
        self.assertGreater(renamed,0)
        self.assertEqual(compile_spawn_birth(relabeled,emitter)['instructions'],prepared['instructions'])
        # A linked particle-state mutation must not masquerade as a consumed
        # source module input merely because its producer is a known function.
        bad=copy.deepcopy(motion)
        badstage=next(s for s in bad['stages'] if s['script']==stage['script'])
        node=next(n for n in badstage['nodes'] if n['export_index']==537)
        pin=next(p for p in node['pins'] if p['name']=='InitialMeshOrientation.Rotation')
        pin['name']='Particles.Position'
        with self.assertRaisesRegex(ValueError,'MAP_OVERRIDE_NOT_BOUND'):
            compile_spawn_birth(bad,emitter)
        missing=copy.deepcopy(motion)
        for key in list(missing['source_module_graphs']):
            if '/RandomRangeVector.' in key:del missing['source_module_graphs'][key]
        with self.assertRaisesRegex(ValueError,'SPAWN_MODULE_LOWERING_FAILED'):
            compile_spawn_birth(missing,emitter)

    def test_full_source_spawn_reaches_typed_java_executor_not_renderer_admission(self):
        path=DONORS/'firewall_slash/import_pipeline/motion_bindings.json'
        if not path.exists(): self.skipTest('source cache unavailable')
        motion=json.loads(path.read_text());emitter=next(iter(motion['emitter_stage_scripts']))
        program=compile_spawn_birth(motion,emitter)
        fixture='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class FullSpawnTest { public static void main(String[] args) {
SolumVfxBirthProgram p=%s;Context c=new Context();c.available=true;c.gpu=p.gpu;
c.threadId=7;c.tickCounter=13;c.cpuSeed=823;
c.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,1,2,3,1});
Workspace w=new Workspace();State s=new State();p.execute(c,w,s);
if(!s.has(Field.MESH_ORIENTATION)||!s.has(Field.INITIAL_ROTATION))throw new AssertionError("orientation dropped");
double norm=0;for(int k=0;k<4;k++){double q=s.get(Field.MESH_ORIENTATION,k);norm+=q*q;}
if(Math.abs(norm-1)>1e-5)throw new AssertionError("orientation not unit quaternion");
if(!p.localSpace)throw new AssertionError("fixture source space changed");
float x=s.get(Field.POSITION,0),y=s.get(Field.POSITION,1),z=s.get(Field.POSITION,2);
c.deterministicCounter=0;c.nondeterministicCounter=0;c.cpuSeed=823;
c.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,11,22,33,1});p.execute(c,w,s);
if(s.get(Field.POSITION,0)!=x||s.get(Field.POSITION,1)!=y||s.get(Field.POSITION,2)!=z)
throw new AssertionError("local source position contaminated by owner translation");
System.out.println("FULL_SOURCE_SPAWN_JAVA_ONLY_NOT_RENDERER_PARITY");}}
''' % java_program(program)
        with tempfile.TemporaryDirectory(prefix='solum-full-spawn-') as directory:
            root=Path(directory);source=root/'FullSpawnTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'FullSpawnTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_spawn_cannot_hide_orientation_and_current_matrix_dependency(self):
        path=DONORS/'firewall_slash/import_pipeline/motion_bindings.json'
        if not path.exists(): self.skipTest('source cache unavailable')
        motion=json.loads(path.read_text());emitter=next(iter(motion['emitter_stage_scripts']))
        partial=compile_initialize_birth(motion,emitter)
        self.assertEqual([c['function_script'].split('.')[-1]
                          for c in partial['unexecuted_spawn_modules']],
                         ['InitialMeshOrientation','SystemLocation'])
        self.assertFalse(partial['full_spawn_admitted'])
        complete=compile_spawn_birth(motion,emitter)
        self.assertIn('Particles.MeshOrientation',complete['fields'])
        self.assertIn('Particles.Position',complete['fields'])
        self.assertEqual(len(complete['source_module_order']),3)
        self.assertFalse(complete['full_spawn_admitted'])
        missing=copy.deepcopy(motion)
        for key in list(missing['source_module_graphs']):
            if 'AxisAngleToQuaternion' in key:
                del missing['source_module_graphs'][key]
        with self.assertRaisesRegex(ValueError,
                'SPAWN_MODULE_LOWERING_FAILED:.*InitialMeshOrientation.*MODULE_EVAL_FUNCTION_SOURCE_MISSING:.*AxisAngleToQuaternion'):
            compile_spawn_birth(missing,emitter)

    def test_current_pair_emission_envelopes_not_sampled_outputs(self):
        for name, expected in [('slash_heavy_proj',7),('ultimate_chain_shield',9)]:
            path=DONORS/name/'import_pipeline'
            if not (path/'motion_bindings.json').exists(): self.skipTest('source cache unavailable')
            motion=json.loads((path/'motion_bindings.json').read_text())
            plan=json.loads((path/'effect_plan.json').read_text()); ready=0
            for row in plan['nodes']:
                if row['consumer'] not in ('MESH','SPRITE'): continue
                emitter=row['owner'].rsplit('.',1)[0]
                setup=diagnose_particle_setup(motion,emitter,row['consumer'])
                if setup['status']=='UNSUPPORTED':
                    self.assertEqual(setup['reason'],'BIRTH_RATE_VALUE_UNAVAILABLE')
                    continue
                ready+=1
                self.assertEqual(setup['status'],'SOURCE_BIRTH_PROGRAM_DIAGNOSTIC')
                self.assertFalse(setup['full_initialization'])
                program=setup['birth_program']
                self.assertNotIn('color_rgba',setup)  # no frozen sampled color
                self.assertEqual(list(field_bounds(program,'Particles.Lifetime')[0]),
                                 setup['lifetime_seconds'])
                with self.assertRaisesRegex(ValueError,'BIRTH_FIELD_BOUND_UNPROVEN'):
                    if not program['local_space']:
                        field_bounds(program,'Particles.Position')
                    else:
                        field_bounds({'instructions':[dict(op='OWNER_POSITION',args=[],width=3)],
                                      'fields':{'Particles.Position':0}},'Particles.Position')
            self.assertEqual(ready,expected)

    def test_envelope_union_and_unbounded_division_reject(self):
        code=[dict(op='CONST',args=[],width=1,values=[-2]),
              dict(op='CONST',args=[],width=1,values=[3]),
              dict(op='SELECT',args=[99,0,1],width=1)]
        program={'instructions':code,'fields':{'value':2}}
        self.assertEqual(field_bounds(program,'value'),[(-2.,3.)])
        code.append(dict(op='Numeric::Div',args=[1,2],width=1))
        program['fields']['value']=3
        with self.assertRaisesRegex(ValueError,'BIRTH_BOUND_DIVISION_ZERO'):
            field_bounds(program,'value')

    def test_current_pair_source_to_java_births_and_atomic_failure(self):
        programs=[]; expectations=[]; invocations=[]
        for name in ('slash_heavy_proj','ultimate_chain_shield'):
            path=DONORS/name/'import_pipeline'
            if not (path/'motion_bindings.json').exists(): self.skipTest('source cache unavailable')
            motion=json.loads((path/'motion_bindings.json').read_text())
            plan=json.loads((path/'effect_plan.json').read_text())
            for row in plan['nodes']:
                emitter=row['owner'].rsplit('.',1)[0]
                program=compile_initialize_birth(motion,emitter)
                self.assertFalse(program['full_spawn_admitted'])
                # Contains live operations, never host example outputs.
                self.assertTrue(any('Rand' in i['op'] for i in program['instructions']))
                pi=len(programs); programs.append(java_program(program))
                for sample in range(4):
                    gpu=program['sim_target'].endswith('::GPUComputeSim')
                    state=dict(source_release='UE5.1.1',sim_target=program['sim_target'])
                    if gpu:
                        state.update(linear_thread_id=7+sample*391,
                                     emitter_tick_counter=13+sample*7,
                                     deterministic_counter=sample*11,nondeterministic_counter=-1-sample*31)
                        intrinsics={'Niagara.GpuRandom':state}
                    else:
                        state.update(current_seed=823+sample*177,lane_index=sample)
                        intrinsics={'Niagara.CpuVectorVmRandom':state}
                    position=(173.25+sample,231.5-sample*9,389.75+sample*23)
                    host=evaluate_initialize_birth(motion,emitter,
                        engine_parameters={'Engine.Owner.Position':position},
                        vm_intrinsics=intrinsics)
                    expectations.append((host['fields'],copy.deepcopy(next(iter(intrinsics.values())))))
                    invocations.append('run(p%d,%d,%d,%d,%d,%d,%d,%s,%s,%s);' %
                        (pi,7+sample*391,13+sample*7,sample*11,-1-sample*31,823+sample*177,sample,*position))
        main=''.join('SolumVfxBirthProgram p%d=%s;\n'%(i,p) for i,p in enumerate(programs))
        harness='''import com.solum.engine.vfx.SolumVfxBirthProgram;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class BirthHarness {
 static void run(SolumVfxBirthProgram p,int thread,int tick,int dc,int nc,int seed,int lane,
                 double x,double y,double z) {
  Context c=new Context(); c.available=true;c.gpu=p.gpu;c.threadId=thread;c.tickCounter=tick;
  c.deterministicCounter=dc;c.nondeterministicCounter=nc;c.cpuSeed=seed;c.cpuLane=lane;
  c.ownerX=x;c.ownerY=y;c.ownerZ=z;
  State s=new State(); Workspace w=new Workspace();p.execute(c,w,s);
  for(Field f:Field.values()) if(s.has(f)) { System.out.print(f.sourceName+"=");
   for(int k=0;k<f.width;k++) System.out.print(s.get(f,k)+","); System.out.print(";"); }
  System.out.println("rng="+c.deterministicCounter+","+c.nondeterministicCounter+","+Integer.toUnsignedLong(c.cpuSeed));
  float life=s.get(Field.LIFETIME,0);int before=c.nondeterministicCounter;
  c.available=false; boolean rejected=false;
  try {p.execute(c,w,s);} catch(IllegalArgumentException expected) {rejected=true;}
  if(!rejected || c.nondeterministicCounter!=before || s.get(Field.LIFETIME,0)!=life)
   throw new AssertionError("birth failed transaction mutated state");
  c.available=true;c.gpu=!p.gpu;rejected=false;
  try {p.execute(c,w,s);} catch(IllegalArgumentException expected) {rejected=true;}
  if(!rejected) throw new AssertionError("wrong backend admitted");
  c.gpu=p.gpu;
  if(!p.localSpace) {
   c.ownerX=1e100;int oldCpu=c.cpuSeed;rejected=false;
   try {p.execute(c,w,s);} catch(IllegalArgumentException expected) {rejected=true;}
   if(!rejected || c.nondeterministicCounter!=before || c.cpuSeed!=oldCpu
      || s.get(Field.LIFETIME,0)!=life) throw new AssertionError("late failure not atomic");
  }
 }
 public static void main(String[] args) { '''+main+''.join(invocations)+''' }
}'''
        with tempfile.TemporaryDirectory(prefix='solum_birth_') as tmp:
            harness_path=Path(tmp)/'BirthHarness.java';harness_path.write_text(harness)
            subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',tmp,str(JAVA),
                            str(JAVA.with_name('SolumNiagaraRandom.java')),str(harness_path)],check=True)
            result=subprocess.run(['java','-Xmx128m','-cp',tmp,'BirthHarness'],text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
        lines=result.stdout.splitlines();self.assertEqual(len(lines),80)
        for line,(fields,state) in zip(lines,expectations):
            actual={k:[float(v) for v in vs.rstrip(',').split(',')]
                    for k,vs in (item.split('=') for item in line.split(';'))}
            for field,expected in fields.items():
                expected=list(expected) if isinstance(expected,(list,tuple)) else [expected]
                self.assertEqual(len(actual[field]),len(expected),field)
                for a,b in zip(actual[field],expected):
                    self.assertAlmostEqual(a,b,delta=max(2e-6,abs(b)*2e-7),msg=field)
            if 'current_seed' in state:
                self.assertEqual(actual['rng'][2],state['current_seed'])
            else:
                self.assertEqual(actual['rng'][:2],[state['deterministic_counter'],state['nondeterministic_counter']])


class EmitterBatchTests(unittest.TestCase):
    def test_composed_dependency_ids_are_local_to_emitter_stage(self):
        from unittest.mock import patch
        from ueassettool.birth_program import inspect_source_emitter_batch
        state='/Niagara/Modules/Emitter/EmitterState.EmitterState'
        motion={'emitter_stage_scripts':{e:{'emitter_update':e+'.Update'} for e in ('a','b')},
            'source_module_graphs':{state+'|None':{}},
            'stages':[{'script':e+'.Update','function_calls':
                ([{'node':1,'function_script':state}] if e=='a' else [])+
                [{'node':3,'function_script':'/Unknown.Operation'}]} for e in ('a','b')]}
        with patch('ueassettool.birth_program.compile_emitter_state_step',
                   return_value={'instructions':[1],'source_dependency_calls':[{'source_call':3}]}):
            result=inspect_source_emitter_batch(motion,'a'*64)
        calls={r['emitter']:r for r in result['findings'] if r.get('call')==3}
        self.assertEqual(calls['a']['status'],'COMPOSED_BODY_LOWERED')
        self.assertEqual(calls['b']['status'],'UNASSESSED')
        self.assertEqual(calls['b']['reason'],'BODY_HANDLER_NOT_ASSESSED')
        self.assertFalse(result['runtime_admitted'])

    def test_empty_spawn_info_keeps_unused_ieee_timing_but_rejects_active_nonfinite(self):
        def program(count,geometry=False):
            b=Builder('ENiagaraSimTarget::CPUSim')
            infinity=b.operator('Numeric::Rcp',{'A':0.})
            fields={'Emitter.ExecutionState':0,'Emitter.Module.SpawnOutputInfo.Count':count,
                'Emitter.Module.SpawnOutputInfo.IntervalDt':infinity,
                'Emitter.Module.SpawnOutputInfo.InterpStartDt':infinity,
                'Emitter.Module.SpawnOutputInfo.SpawnGroup':0}
            if geometry:fields['Particles.Position']=b.operator('Numeric::Mul',{'A':(1.,2.,3.),'B':infinity})
            p=b.finish({'fields':fields,'source_identity':'/source.fixture.EmitterUpdateScript',
                'source_version':None,'source_sha256':'a'*64,'context':{'local_space':False}})
            p['update_program']=True;return p
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class EmptyInfoTest{public static void main(String[]a){
SolumVfxBirthProgram empty=%s,active=%s,geometry=%s;
Context c=new Context();c.available=true;c.currentParticleState=new State();Workspace w=new Workspace();
empty.execute(c,w,c.currentParticleState);
if(!Float.isInfinite(c.currentParticleState.get(Field.EMITTER_SPAWN_INTERVAL,0)))throw new AssertionError("source IEEE replaced");
for(SolumVfxBirthProgram bad:new SolumVfxBirthProgram[]{active,geometry}){
try{bad.execute(c,w,c.currentParticleState);throw new AssertionError("active nonfinite accepted");}
catch(IllegalArgumentException expected){if(!expected.getMessage().contains("OUTPUT_NONFINITE"))throw expected;}}
SolumVfxRuntime.SourceEmitterStep emission=new SolumVfxRuntime.SourceEmitterStep(7,
new SolumVfxBirthProgram[]{empty},(entity,frame,delta,state,context)->context.available=true);
emission.step(7,1,.1f);
SolumVfxRuntime.SourceParticleStep pool=new SolumVfxRuntime.SourceParticleStep(7,new State[]{new State()},new State[]{new State()},0,1);
pool.step(7,1,.1f,emission,false,new SolumVfxRuntime.SourceParticleStep.Executor(){
public void update(int s,int e,int n,float d,State x,State y){throw new AssertionError("empty update");}
public void spawn(int s,int e,int n,long b,float d,float t,int g,State x,State y){throw new AssertionError("empty spawn");}
});
}}
'''%tuple(java_program(p) for p in (program(0),program(1),program(0,True)))
        with tempfile.TemporaryDirectory(prefix='solum-empty-spawn-info-') as directory:
            root=Path(directory);path=root/'EmptyInfoTest.java';path.write_text(fixture)
            result=subprocess.run(['javac','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(root),str(path)],
                capture_output=True,text=True,timeout=40);self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'EmptyInfoTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_spawn_rate_first_step_uses_source_default_not_unpublished_history(self):
        base=DONORS/'slash_heavy_proj/import_pipeline'
        path=base/'module_graphs/source_emitter_dispatch_bundle.json'
        if not path.exists():self.skipTest('exact source emission graphs unavailable')
        bundle=json.loads(path.read_bytes());motion=json.loads((base/'motion_bindings.json').read_bytes())
        motion['source_module_graphs'].update(bundle['graphs'])
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('.Smoke_Thick_L_2'))
        graph=bundle['graphs']['/Niagara/Modules/Emitter/SpawnRate.SpawnRate|None']
        root=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())['program']['source_sha256']
        normal=compile_spawn_rate_step(motion,emitter,graph,graph['source_sha256'],root)
        initial=compile_spawn_rate_step(motion,emitter,graph,graph['source_sha256'],root,initial_step=True)
        reads=lambda p:{i.get('source_field') for i in p['instructions'] if i['op']=='CURRENT_PARTICLE_FIELD'}
        self.assertIn('Emitter.Module.SpawnRemainder',reads(normal))
        self.assertNotIn('Emitter.Module.SpawnRemainder',reads(initial))
        self.assertEqual(initial['initial_history'],'SOURCE_MAP_GET_DEFAULTS')
        self.assertEqual(set(initial['fields']),set(normal['fields']))
        bad=copy.deepcopy(motion)
        identity=bad['emitter_stage_scripts'][emitter]['emitter_spawn']
        stage=next(s for s in bad['stages'] if s['script']==identity)
        stage['typed_assignments']=[{'unproven':'initializer'}]
        with self.assertRaisesRegex(ValueError,'SOURCE_INITIALIZATION_NOT_PASSTHROUGH'):
            compile_spawn_rate_step(bad,emitter,graph,graph['source_sha256'],root,initial_step=True)

    def test_per_call_spawn_info_snapshot_commit_and_failed_batch_is_atomic(self):
        from ueassettool.birth_program import compile_spawn_burst_step
        base=DONORS/'slash_heavy_proj/import_pipeline'
        path=base/'module_graphs/source_spawn_burst_module.json'
        if not path.exists():self.skipTest('original source burst graph unavailable')
        motion=json.loads((base/'motion_bindings.json').read_bytes())
        bundle=json.loads((base/'module_graphs/source_emitter_dispatch_bundle.json').read_bytes())
        motion['source_module_graphs'].update(bundle['graphs'])
        graph=json.loads(path.read_bytes())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('.Smoke_Thick_L_2'))
        root=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())['program']['source_sha256']
        burst=compile_spawn_burst_step(motion,emitter,graph,graph['source_sha256'],root)
        rateGraph=bundle['graphs']['/Niagara/Modules/Emitter/SpawnRate.SpawnRate|None']
        rate=compile_spawn_rate_step(motion,emitter,rateGraph,rateGraph['source_sha256'],root)
        seeds=[]
        for age,valid in ((.1,True),(.2,False)):
            b=Builder('ENiagaraSimTarget::CPUSim');fields={'Emitter.LoopedAge':age,
                'Emitter.LoopCount':0.,'Engine.Emitter.SpawnCountScale':1.}
            if valid:fields['Emitter.Module.SpawnRemainder']=0.
            seed=b.finish({'fields':fields,'source_identity':'CONTROLLED_CURRENT_INPUTS',
                'source_version':None,'source_sha256':'a'*64,'context':{'local_space':False}})
            seed['update_program']=True;seeds.append(seed)
        exactBuilder=Builder('ENiagaraSimTarget::CPUSim')
        exact=exactBuilder.finish({'fields':{'Emitter.Module.SpawnOutputInfo.Count':16777217,
            'Emitter.Module.SpawnOutputInfo.IntervalDt':0.,'Emitter.Module.SpawnOutputInfo.InterpStartDt':0.,
            'Emitter.Module.SpawnOutputInfo.SpawnGroup':2147483647},
            'source_identity':emitter+'.EmitterUpdateScript','source_version':None,
            'source_sha256':root,'context':{'local_space':False}})
        exact['update_program']=True
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
import com.solum.engine.vfx.SolumVfxRuntime.SourceEmitterStep;
public class SourceInfoTest{public static void main(String[]a){
SolumVfxBirthProgram[] seed={%s,%s};State empty=new State();Workspace w=new Workspace();
SourceEmitterStep step=new SourceEmitterStep(7,new SolumVfxBirthProgram[]{%s,%s},
(entity,frame,dt,state,c)->{c.available=true;if(frame==2)state.copyFrom(empty);seed[frame==1?0:1].execute(c,w,state);});
step.step(7,1,.1f);
float burst=step.readSpawnInfo(7,1,0,SourceEmitterStep.SpawnInfoField.COUNT);
float rate=step.readSpawnInfo(7,1,1,SourceEmitterStep.SpawnInfoField.COUNT);
if(burst!=1)throw new AssertionError("separate source burst");
try{step.step(7,2,.1f);throw new AssertionError("missing rate remainder accepted");}
catch(IllegalArgumentException expected){}
if(step.committedFrame()!=1||step.readSpawnInfo(7,1,0,SourceEmitterStep.SpawnInfoField.COUNT)!=burst
||step.readSpawnInfo(7,1,1,SourceEmitterStep.SpawnInfoField.COUNT)!=rate)
throw new AssertionError("partial emission snapshot published");
try{step.readSpawnInfo(7,2,0,SourceEmitterStep.SpawnInfoField.COUNT);throw new AssertionError("wrong frame accepted");}
catch(IllegalStateException expected){}
try{step.readSpawnInfo(8,1,0,SourceEmitterStep.SpawnInfoField.COUNT);throw new AssertionError("wrong owner accepted");}
catch(IllegalStateException expected){}
try{new SourceEmitterStep(7,new SolumVfxBirthProgram[]{%s,%s},
(entity,frame,dt,state,c)->{c.available=true;});throw new AssertionError("aliased rate histories accepted");}
catch(IllegalArgumentException expected){if(!expected.getMessage().contains("rate_history_namespace_unmapped"))throw expected;}
SourceEmitterStep exact=new SourceEmitterStep(7,new SolumVfxBirthProgram[]{%s},
(entity,frame,dt,state,c)->{c.available=true;});exact.step(7,1,.1f);
if(exact.readSpawnInfoInt(7,1,0,SourceEmitterStep.SpawnInfoField.COUNT)!=16777217
||exact.readSpawnInfoInt(7,1,0,SourceEmitterStep.SpawnInfoField.SPAWN_GROUP)!=Integer.MAX_VALUE)
throw new AssertionError("int32 source info rounded through float");
try{exact.readSpawnInfoInt(7,1,0,SourceEmitterStep.SpawnInfoField.INTERVAL_DT);
throw new AssertionError("float timing accepted as int");}catch(IllegalArgumentException expected){}
System.out.println("SOURCE_PER_CALL_SPAWNINFO_TRANSACTION_ONLY_NOT_NATIVE_ADMISSION");}}
'''%(java_program(seeds[0]),java_program(seeds[1]),java_program(burst),java_program(rate),java_program(rate),java_program(rate),java_program(exact))
        with tempfile.TemporaryDirectory(prefix='solum-source-info-') as directory:
            r=Path(directory);source=r/'SourceInfoTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(r),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx128m','-cp',str(r),'SourceInfoTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_dynamic_emitter_curve_rate_uses_current_normalized_clock(self):
        path=DONORS/'ultimate_chain_shield/import_pipeline/source_emission_curve_binding.json'
        if not path.exists():self.skipTest('source compiled Curve DI binding unavailable')
        packet=json.loads(path.read_bytes());program=packet['program'];resource=packet['lookup']
        self.assertEqual(sum(r['op']=='NATIVE_CURVE' for r in program['instructions']),1)
        self.assertIn('Emitter.NormalizedLoopAge', {r.get('source_field') for r in program['instructions']})
        self.assertNotIn('Particles.NormalizedAge', {r.get('source_field') for r in program['instructions']})
        seeds=[]
        for age in (.3,.8):
            b=Builder('ENiagaraSimTarget::CPUSim');p=b.finish({'fields':{
                'Emitter.LoopedAge':1.,'Emitter.NormalizedLoopAge':age,
                'Emitter.Module.SpawnRemainder':0.,'Engine.Emitter.SpawnCountScale':1.},
                'source_identity':'CONTROLLED_COMPONENT_CLOCK','source_version':None,
                'source_sha256':'a'*64,'context':{'local_space':False}});p['update_program']=True;seeds.append(p)
        values=','.join(repr(v)+'f' for v in resource['values'])
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup;
public class SourceCurveRateTest{public static void main(String[]a){
SolumVfxBirthProgram rate=%s;SolumVfxBirthProgram[] seeds={%s,%s};
NativeLookup lut=new NativeLookup(new float[]{%s},%d,%sf,%sf,%d,%s);
Context c=new Context();c.available=true;c.gpu=false;c.currentStepDeltaSeconds=.1f;
State s=new State();c.currentParticleState=s;Workspace w=new Workspace();c.currentCurveResolver=id->lut;
int[] expected={1,9};for(int i=0;i<2;i++){seeds[i].execute(c,w,s);rate.execute(c,w,s);
if(s.get(Field.EMITTER_SPAWN_COUNT,0)!=expected[i])throw new AssertionError("source emitter curve rate "+i);}
float count=s.get(Field.EMITTER_SPAWN_COUNT,0);c.currentCurveResolver=null;
try{rate.execute(c,w,s);throw new AssertionError("missing source DI accepted");}catch(IllegalArgumentException expectedFailure){}
if(s.get(Field.EMITTER_SPAWN_COUNT,0)!=count)throw new AssertionError("failed curve partially published");
System.out.println("ORIGINAL_CURVE_RATE_CONTROLLED_CURRENT_CLOCK_NOT_WORLD_SCHEDULER");}}
'''%(java_program(program),java_program(seeds[0]),java_program(seeds[1]),values,
        resource['channels'],resource['minimum'],resource['inverse'],resource['intervals'],
        json.dumps(resource['source_sha256']))
        with tempfile.TemporaryDirectory(prefix='solum-source-curve-rate-') as directory:
            r=Path(directory);source=r/'SourceCurveRateTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(r),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx128m','-cp',str(r),'SourceCurveRateTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_original_burst_current_clock_in_existing_java_executor(self):
        from ueassettool.birth_program import compile_spawn_burst_step
        base=DONORS/'slash_heavy_proj/import_pipeline'
        path=base/'module_graphs/source_spawn_burst_module.json'
        if not path.exists():self.skipTest('selected original Burst graph unavailable')
        motion=json.loads((base/'motion_bindings.json').read_bytes())
        graph=json.loads(path.read_bytes())
        root=json.loads((base/'source_lava_update_controlled_proof.json').read_bytes())['program']['source_sha256']
        emitters=[e for e in motion['emitter_stage_scripts'] if any(
            s['script']==motion['emitter_stage_scripts'][e]['emitter_update'] and any(
                c.get('function_script')==graph['source_identity'] for c in s['function_calls'])
            for s in motion['stages'])]
        self.assertEqual(len(emitters),2)
        programs=[compile_spawn_burst_step(motion,e,graph,graph['source_sha256'],root) for e in emitters]
        self.assertTrue(all(len(p['instructions'])==28 for p in programs))
        seeds=[]
        for age in (.1,.2):
            b=Builder('ENiagaraSimTarget::CPUSim')
            seed=b.finish({'fields':{'Emitter.LoopedAge':age,'Emitter.LoopCount':0.,
                'Engine.Emitter.SpawnCountScale':1.},'source_identity':'CONTROLLED_CURRENT_INPUTS',
                'source_version':None,'source_sha256':'a'*64,'context':{'local_space':False}})
            seed['update_program']=True;seeds.append(seed)
        fixture='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SourceBurstTest{public static void main(String[]a){
SolumVfxBirthProgram[] burst={%s,%s},seed={%s,%s};
for(SolumVfxBirthProgram p:burst){Context c=new Context();c.available=true;c.gpu=false;
Workspace w=new Workspace();State s=new State();c.currentParticleState=s;c.currentStepDeltaSeconds=.1f;
for(int i=0;i<2;i++){seed[i].execute(c,w,s);p.execute(c,w,s);
if(s.get(Field.EMITTER_BURST_COUNT,0)!=(i==0?1:0))throw new AssertionError("source burst current clock");
if(s.get(Field.EMITTER_BURST_SPAWNED,0)!=(i==0?1:0))throw new AssertionError("source burst phase");}
c.currentStepDeltaSeconds=Float.NaN;float old=s.get(Field.EMITTER_BURST_COUNT,0);
try{p.execute(c,w,s);throw new AssertionError("missing delta accepted");}catch(IllegalArgumentException expected){}
if(s.get(Field.EMITTER_BURST_COUNT,0)!=old)throw new AssertionError("partial commit");}
System.out.println("TWO_ORIGINAL_BURST_BODIES_PASS_NOT_SCHEDULER_OR_MALI");}}
''' % tuple(java_program(p) for p in (*programs,*seeds))
        with tempfile.TemporaryDirectory(prefix='solum-source-burst-') as directory:
            r=Path(directory);source=r/'SourceBurstTest.java';source.write_text(fixture)
            result=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(r),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx128m','-cp',str(r),'SourceBurstTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_curve_module_override_dispatch_requires_composed_source_receipt(self):
        from ueassettool.birth_program import inspect_saved_emitter_batch, ordered_emitter_dispatch_programs
        path=DONORS/'ultimate_chain_shield/import_pipeline/motion_bindings.json'
        if not path.is_file(): self.skipTest('saved source fixture unavailable')
        motion=json.loads(path.read_bytes())
        emitter=next(e for e in motion['emitter_stage_scripts'] if e.endswith('.Chain_Shield_Glow_1'))
        inspection=inspect_saved_emitter_batch(DONORS,include_programs=True)['results']['ultimate_chain_shield']
        packet=ordered_emitter_dispatch_programs(motion,inspection,emitter)
        self.assertEqual([p['source_module_identity'] for p in packet['programs']], [
            '/Niagara/Modules/Emitter/EmitterState.EmitterState',
            '/Niagara/Modules/Emitter/SpawnRate.SpawnRate'])
        self.assertFalse(packet['runtime_admitted'])
        self.assertEqual(len(packet['programs'][1]['source_dependency_calls']),1)
        bad=copy.deepcopy(inspection)
        row=next(r for r in bad['findings'] if r['emitter']==emitter and r['module'].endswith('SpawnRate.SpawnRate'))
        row['program']['source_dependency_calls']=[]
        with self.assertRaisesRegex(ValueError,'MAP_OVERRIDE_NOT_BOUND'):
            ordered_emitter_dispatch_programs(motion,bad,emitter)

    def test_source_dispatch_uses_map_order_and_rejects_missing_body(self):
        from ueassettool.birth_program import inspect_saved_emitter_batch, ordered_emitter_dispatch_programs
        path = DONORS/'firewall_slash/import_pipeline/motion_bindings.json'
        if not path.is_file(): self.skipTest('saved source fixture unavailable')
        motion = json.loads(path.read_bytes())
        emitter = next(iter(motion['emitter_stage_scripts']))
        inspection = inspect_saved_emitter_batch(DONORS, include_programs=True)['results']['firewall_slash']
        packet = ordered_emitter_dispatch_programs(motion, inspection, emitter)
        self.assertFalse(packet['runtime_admitted'])
        self.assertEqual([p['source_module_identity'] for p in packet['programs']], [
            '/Niagara/Modules/Emitter/EmitterState.EmitterState',
            '/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous'])
        self.assertEqual(packet['initial_programs'][0]['initial_history'], 'SOURCE_MAP_GET_DEFAULTS')
        reordered = copy.deepcopy(inspection)
        reordered['findings'].reverse()
        self.assertEqual(packet, ordered_emitter_dispatch_programs(motion, reordered, emitter))
        bad = copy.deepcopy(inspection)
        bad['findings'].pop()
        with self.assertRaisesRegex(ValueError, 'SOURCE_DISPATCH_CALL_BODY_MISMATCH'):
            ordered_emitter_dispatch_programs(motion, bad, emitter)
        bad = copy.deepcopy(inspection)
        bad['findings'][0]['program']['source_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'SOURCE_DISPATCH_PROGRAM_OWNER_MISMATCH'):
            ordered_emitter_dispatch_programs(motion, bad, emitter)

    def test_failure_does_not_hide_independent_calls_and_unknowns(self):
        from unittest.mock import patch
        from ueassettool.birth_program import inspect_source_emitter_batch
        state='/Niagara/Modules/Emitter/EmitterState.EmitterState'
        rate='/Niagara/Modules/Emitter/SpawnRate.SpawnRate'
        motion={'emitter_stage_scripts':{'a':{'emitter_update':'a.Update'},
                'b':{'emitter_update':'b.Update'}},
                'source_module_graphs':{state+'|None':{}, rate+'|None':{}},
                'stages':[{'script':e+'.Update','function_calls':[
                    {'node':1,'function_script':state},
                    {'node':2,'function_script':rate},
                    {'node':3,'function_script':'/Unknown.Operation'}]} for e in ('a','b')]}
        with patch('ueassettool.birth_program.compile_emitter_state_step',
                   side_effect=ValueError('COMMON_GAP:source-detail')) as failed, \
                patch('ueassettool.birth_program.compile_spawn_rate_step',
                      return_value={'instructions':[1,2]}) as passed:
            result=inspect_source_emitter_batch(motion,'a'*64,include_programs=True)
        # Successful bodies are also prepared for the initial step; failures
        # stop that call only, not independent emitters or their initial steps.
        self.assertEqual((failed.call_count,passed.call_count),(2,4))
        self.assertEqual([c.kwargs.get('initial_step',False) for c in passed.call_args_list],
                         [False,True,False,True])
        self.assertEqual(len(result['findings']),6)
        self.assertEqual(len(result['shared_causes']['CONFIRMED_GAP|COMMON_GAP']),2)
        self.assertEqual(len(result['shared_causes']['UNASSESSED|BODY_HANDLER_NOT_ASSESSED']),2)
        self.assertFalse(result['runtime_admitted'])
        self.assertTrue(all(r['initial_status']=='PREPARED_NOT_RUNTIME_ADMISSION'
                            and r['initial_program']['instructions']==[1,2]
                            for r in result['findings'] if r['status']=='BODY_LOWERED'))
        self.assertTrue(all(r['program']['instructions']==[1,2] for r in result['findings']
            if r['status']=='BODY_LOWERED'))


if __name__=='__main__': unittest.main()
