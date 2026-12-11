"""Typed authored programme and legacy boundary checks;no GPU/AAA credit."""
import copy,hashlib,importlib.util,json,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/src'))
from ueassettool.gpu_particle_program import compile_authored_gpu_programme,cook_authored_gpu_programme,compile_gpu_particle_program,SOURCE_REVISION
LAB=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')

def verify_cold_jni_dependencies(receipt):
    # Old builder conservatively stamped every neighboring header. Reuse only
    # after actual current preprocessor closure matches retained hashes;never
    # drop a changed dependency merely because it looks unrelated.
    command=receipt['command'];compiler=command[0]
    sources=[arg for arg in command if arg.endswith('.cpp')]
    if len(sources)!=1 or Path(sources[0]).name!='SolumVfxMeshFacingJni.cpp':
        raise AssertionError('JNI_TRANSLATION_UNIT_NOT_DECLARED')
    flags=[];skip=False
    for arg in command[1:]:
        if skip:skip=False;continue
        if arg=='-o':skip=True;continue
        if arg not in sources and arg!='-shared':flags.append(arg)
    result=subprocess.run([compiler,*flags,'-MM','-MT','cold_jni',sources[0]],capture_output=True,text=True,timeout=15)
    if result.returncode:raise AssertionError('JNI_DEPENDENCIES_UNAVAILABLE:'+result.stderr[-1024:])
    text=result.stdout.replace('\\\n',' ')
    if not text.startswith('cold_jni:'):raise AssertionError('JNI_DEPENDENCIES_FORMAT')
    dependencies=text.split(':',1)[1].split()
    if not dependencies or any('\\'in name for name in dependencies):raise AssertionError('JNI_DEPENDENCIES_ESCAPE')
    recorded={str(Path(name).resolve()):digest for name,digest in receipt['inputs_sha256'].items()}
    dependencies=[str(Path(name).resolve()) for name in dependencies]
    for name in dependencies:
        if name not in recorded or hashlib.sha256(Path(name).read_bytes()).hexdigest()!=recorded[name]:
            raise AssertionError('JNI_USED_DEPENDENCY_CHANGED:'+name)
    unused_changed=[name for name,digest in recorded.items() if name not in dependencies
        and hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest]
    return dict(used=len(dependencies),unused_changed=unused_changed,compiler_preprocessor=True,flags=flags)

def instruction(op,kind='float',width=1,args=(),**fields):
    return dict(op=op,kind=kind,width=width,args=list(args),**fields)

def fixture():
    read=lambda name,kind='float',width=1:instruction('CURRENT_PARTICLE_FIELD',kind,width,source_field=name)
    constant=lambda value,kind='float':instruction('CONST',kind,values=[value])
    return dict(schema='solum.vfx.stage-programme/v1',id='typed_motion',units='SOLUM_Y_UP_METRES_SECONDS',
        attributes={'Particles.Position':dict(kind='float',width=3,initial=[0,0,0]),
            'Particles.Velocity':dict(kind='float',width=3,initial=[1,0,0]),
            'User.scale':dict(kind='float',width=1,initial=[1]),
            'User.enabled':dict(kind='bool',width=1,initial=[True]),
            'User.counter':dict(kind='int',width=1,initial=[8])},
        functions={'twice':dict(parameters=[dict(kind='float',width=1)],instructions=[
            instruction('ARG',parameter=0),constant(2),instruction('Numeric::Mul',args=[0,1])],result=2)},
        stages={
            'INITIALIZE':dict(instructions=[read('User.scale'),instruction('CALL',args=[0],function='twice')],fields={'User.scale':1}),
            'UPDATE':dict(instructions=[read('Particles.Position',width=3),read('Particles.Velocity',width=3),
                instruction('CURRENT_STEP_DELTA'),read('User.scale'),
                instruction('Numeric::Mul',width=3,args=[1,2]),instruction('Numeric::Mul',width=3,args=[4,3]),
                instruction('Numeric::Add',width=3,args=[0,5]),read('User.enabled','bool'),
                instruction('SELECT',width=3,args=[7,6,0]),read('User.counter','int'),constant(1,'int'),
                instruction('Numeric::Add','int',args=[9,10])],fields={'Particles.Position':8,'User.counter':11}),
            'EVENT':dict(instructions=[read('User.counter','int'),constant(2,'int'),instruction('Numeric::Mul','int',args=[0,1])],fields={'User.counter':2}),
            'OUTPUT':dict(instructions=[read('User.counter','int'),constant(3,'int'),instruction('Numeric::Add','int',args=[0,1])],fields={'User.counter':2})})

class ProgrammeTests(unittest.TestCase):
    def test_generic_cold_cli_uses_actual_source(self):
        commands=[sys.executable,'-B',str(ROOT/'tools/vfx_stage_compiler.py'),'--capacity','3']
        first=fixture();second=copy.deepcopy(first)
        second['functions']['twice']['instructions'][1]['values']=[3]
        packets=[]
        for source in (first,second):
            result=subprocess.run(commands,input=json.dumps(source).encode(),capture_output=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
            self.assertTrue(result.stdout.startswith(b'SVXSTG01'))
            packets.append(result.stdout)
        self.assertNotEqual(packets[0],packets[1])
        invalid=copy.deepcopy(first);invalid['stages']['UPDATE']['instructions'][0]['op']='GUESS_MISSING_OPERATION'
        result=subprocess.run(commands,input=json.dumps(invalid).encode(),capture_output=True,timeout=10)
        self.assertNotEqual(result.returncode,0);self.assertFalse(result.stdout)
        self.assertIn(b'NO_RUNTIME_PUBLICATION',result.stderr)
    def test_project_stage_base_carrier_and_shared_compiler_admission(self):
        jar=LAB/'target_integration/stage_project_java_04/classes.jar'
        receipt=json.loads((jar.parent/'compile_receipt.json').read_bytes())
        self.assertEqual(receipt['status'],'TARGETED_JAVA_COMPILE_PASS')
        self.assertEqual(hashlib.sha256(jar.read_bytes()).hexdigest(),receipt['artifact_sha256'])
        for file,digest in receipt['inputs_sha256'].items():self.assertEqual(hashlib.sha256(Path(file).read_bytes()).hexdigest(),digest,file)
        with tempfile.TemporaryDirectory(prefix='solum-stage-base-') as root:
            root=Path(root);packet=root/'stage.bin';document=fixture()
            document['ports']=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Particles.Position':'POSITION'},outputs={'POSITION':'Particles.Position'})
            packet.write_bytes(cook_authored_gpu_programme(document,3))
            source=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxStagePersistenceCheck.java'
            result=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',str(root),str(source)],capture_output=True,text=True,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx128m','-cp',str(root)+':'+str(jar),
                'com.solum.engine.vfx.SolumVfxStagePersistenceCheck','carrier',str(packet),str(root/'project')],capture_output=True,text=True,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('STAGE_COLD_DOCUMENT_carrier_PASS',result.stdout)
    def test_explicit_mesh_ports_are_source_bound_and_typed(self):
        source=fixture();original=compile_authored_gpu_programme(source)
        self.assertNotIn('ports',original['programme'])
        source['ports']=dict(domain='MESH_VERTICES',space='LOCAL',
            inputs={'Particles.Position':'POSITION'},outputs={'POSITION':'Particles.Position'})
        compiled=compile_authored_gpu_programme(source)
        self.assertEqual(compiled['programme']['ports'],source['ports'])
        self.assertNotEqual(compiled['programme_sha256'],original['programme_sha256'])
        for change in ('space','input_kind','output_kind','unknown','missing_position'):
            bad=copy.deepcopy(source)
            if change=='space':bad['ports']['space']='WORLD'
            elif change=='input_kind':bad['ports']['inputs']={'User.counter':'POSITION'}
            elif change=='output_kind':bad['ports']['outputs']['POSITION']='User.counter'
            elif change=='unknown':bad['ports']['outputs']['GUESS_ATTRIBUTE']='Particles.Position'
            else:bad['ports']['outputs']={}
            with self.assertRaisesRegex(ValueError,'AUTHORED_PROGRAM_PORT_'):compile_authored_gpu_programme(bad)
    def test_stage_v7_source_rgb_and_source_tint_survive_sterile_reopen(self):
        from test_vfx_semantic_plan import fixture as semantic_fixture
        jar=LAB/'target_integration/stage_admission_java_01/classes.jar'
        java=json.loads((jar.parent/'compile_receipt.json').read_bytes())
        native=LAB/'target_integration/construction_motion_jni_01'
        jni=json.loads((native/'build_receipt.json').read_bytes());library=native/'libsolum-vfx-facing.so'
        self.assertEqual(java['status'],'TARGETED_JAVA_COMPILE_PASS')
        self.assertEqual(hashlib.sha256(jar.read_bytes()).hexdigest(),java['artifact_sha256'])
        self.assertEqual(hashlib.sha256(library.read_bytes()).hexdigest(),jni['library_sha256'])
        for path,digest in java['inputs_sha256'].items():
            self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest,path)
        native_dependency_proof=verify_cold_jni_dependencies(jni)
        source=semantic_fixture()['program'];source['layers'][0]['id']='typed'
        source['scene']['duration']=1;source['phases'][0]['end']=1
        packet=cook_authored_gpu_programme(fixture(),3)
        with tempfile.TemporaryDirectory(prefix='solum-stage-source-',dir='/data/data/com.termux/files/usr/tmp') as folder:
            folder=Path(folder);(folder/'stage.bin').write_bytes(packet)
            (folder/'source.json').write_text(json.dumps(source))
            shutil.copyfile(library,folder/library.name)
            harnesses=[ROOT/'tools/java/com/solum/engine/vfx'/name for name in
                ('SolumVfxStagePersistenceCheck.java','SolumVfxStageSourceCheck.java')]
            run=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',str(folder),*map(str,harnesses)],
                capture_output=True,text=True,timeout=25)
            self.assertEqual(run.returncode,0,run.stderr)
            outcomes=[]
            for mode in ('create','reopen'):
                run=subprocess.run(['java','-Xmx128m','-Djava.library.path='+str(folder),'-cp',str(folder)+':'+str(jar),
                    'com.solum.engine.vfx.SolumVfxStageSourceCheck',mode,str(folder/'stage.bin'),str(folder/'source.json'),str(folder/'effect.svfx')],
                    capture_output=True,text=True,timeout=25)
                self.assertEqual(run.returncode,0,run.stderr)
                outcomes.append(run.stdout)
            (LAB/'evidence/f01_stage_source_checks.json').write_text(json.dumps(dict(status='PASS',
                scope='cold v7 source/RGB/source-tint/stage immutable/file/newJVM;no runtime/history execution acceptance',
                outcomes=outcomes,java_sha256=java['artifact_sha256'],native_sha256=jni['library_sha256'],
                native_dependency_proof=native_dependency_proof,
                rebind_without_source='REJECT',attempted_runtime_load='REJECT_PRESERVE_DOCUMENT_NOT_EXECUTION_PROOF',gpu=False),indent=2)+'\n')
    def test_stage_cache_requires_independent_source_compiler_admission(self):
        jar=LAB/'target_integration/stage_admission_java_01/classes.jar'
        receipt=json.loads((jar.parent/'compile_receipt.json').read_bytes())
        self.assertEqual(receipt['status'],'TARGETED_JAVA_COMPILE_PASS')
        self.assertEqual(hashlib.sha256(jar.read_bytes()).hexdigest(),receipt['artifact_sha256'])
        for path,digest in receipt['inputs_sha256'].items():
            self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest,path)
        source=fixture();cached=cook_authored_gpu_programme(source,3)
        fresh=cook_authored_gpu_programme(copy.deepcopy(source),3)
        self.assertEqual(cached,fresh,'pinned compiler output must be reproducible for exact cache admission')
        with tempfile.TemporaryDirectory(prefix='solum-stage-admission-') as folder:
            folder=Path(folder);(folder/'cached.bin').write_bytes(cached);(folder/'fresh.bin').write_bytes(fresh)
            harness=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxStageAdmissionCheck.java'
            run=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',str(folder),str(harness)],capture_output=True,text=True,timeout=25)
            self.assertEqual(run.returncode,0,run.stderr)
            run=subprocess.run(['java','-Xmx128m','-cp',str(folder)+':'+str(jar),
                'com.solum.engine.vfx.SolumVfxStageAdmissionCheck',str(folder/'cached.bin'),str(folder/'fresh.bin')],
                capture_output=True,text=True,timeout=25)
            self.assertEqual(run.returncode,0,run.stderr);self.assertIn('STAGE_TRUSTED_SOURCE_ADMISSION_PASS',run.stdout)
            (LAB/'evidence/f01_stage_admission_checks.json').write_text(json.dumps(dict(
                status='PASS',scope='independent pinned cold source recompilation/cache comparison,not native factory/runtime',
                jar_sha256=receipt['artifact_sha256'],packet_sha256=hashlib.sha256(cached).hexdigest(),
                stdout=run.stdout,default_no_compiler='REJECT',forged_layout='REJECT',forged_shader='REJECT',
                gpu=False,history_execution=False),indent=2)+'\n')
    def test_stage_packet_canonical_file_roundtrip_and_sterile_reopen(self):
        # Uses the newly compiled changed Java owners,not the stale old core jar.
        jar=LAB/'target_integration/stage_admission_java_01/classes.jar'
        recipe=json.loads((jar.parent/'compile_receipt.json').read_bytes())
        self.assertEqual(recipe['status'],'TARGETED_JAVA_COMPILE_PASS')
        self.assertEqual(hashlib.sha256(jar.read_bytes()).hexdigest(),recipe['artifact_sha256'])
        for path,digest in recipe['inputs_sha256'].items():
            self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest,path)
        packet=cook_authored_gpu_programme(fixture(),3)
        with tempfile.TemporaryDirectory(prefix='solum-stage-canonical-') as folder:
            folder=Path(folder);artifact=folder/'stage.bin';artifact.write_bytes(packet)
            source=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxStagePersistenceCheck.java'
            r=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',str(folder),str(source)],capture_output=True,text=True,timeout=25)
            self.assertEqual(r.returncode,0,r.stderr)
            for mode in ('create','reopen'):
                r=subprocess.run(['java','-Xmx128m','-cp',str(folder)+':'+str(jar),
                    'com.solum.engine.vfx.SolumVfxStagePersistenceCheck',mode,str(artifact),str(folder/'effect.svfx')],
                    capture_output=True,text=True,timeout=25)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertIn('STAGE_COLD_DOCUMENT_'+mode+'_PASS',r.stdout)

    def test_origin_units_stages_modules_and_layout_are_explicit(self):
        source=fixture();result=compile_authored_gpu_programme(source)
        self.assertEqual(result['origin'],'SOLUM_AUTHORED');self.assertFalse(result['runtime_admitted'])
        self.assertEqual(result['used_functions'],['twice'])
        self.assertEqual(result['stages']['UPDATE']['manifest']['ordered_stages'],['UPDATE','EVENT','OUTPUT'])
        self.assertEqual(result['stages']['INITIALIZE']['manifest']['field_layout'],result['stages']['UPDATE']['manifest']['field_layout'])
        shader=result['stages']['INITIALIZE']['shader']
        self.assertIn('binding=4',shader);self.assertIn('atomicOr(health.faultMask,1u)',shader)
        self.assertIn('initialData[base+',shader)
        self.assertIsNone(result['stages']['UPDATE']['manifest']['source_revision'])
        source['attributes']['User.scale']['initial'][0]=50
        self.assertEqual(result['programme']['attributes']['User.scale']['initial'],[1])

    def test_authored_bodies_compile_to_valid_spirv_with_installed_tools(self):
        compiler=shutil.which('glslc');validator=shutil.which('spirv-val')
        self.assertTrue(compiler and validator,'required existing tools unavailable')
        result=compile_authored_gpu_programme(fixture())
        with tempfile.TemporaryDirectory(prefix='solum-programme-') as folder:
            for name,stage in result['stages'].items():
                path=Path(folder)/(name+'.comp');path.write_text(stage['shader']);binary=path.with_suffix('.spv')
                p=subprocess.run([compiler,'--target-env=vulkan1.0','-O',str(path),'-o',str(binary)],capture_output=True,text=True,timeout=20)
                self.assertEqual(p.returncode,0,p.stderr)
                p=subprocess.run([validator,'--target-env','vulkan1.0',str(binary)],capture_output=True,text=True,timeout=20)
                self.assertEqual(p.returncode,0,p.stderr)

    def test_stage_read_after_write_is_ssa_not_previous_frame(self):
        shader=compile_authored_gpu_programme(fixture())['stages']['UPDATE']['shader']
        # All3stages read counter,only UPDATE loads it from current storage.
        offset=next(x['offset_vec4'] for x in compile_authored_gpu_programme(fixture())['stages']['UPDATE']['manifest']['field_layout'] if x['name']=='User.counter')
        self.assertEqual(shader.count('floatBitsToInt(currentData[base+'+str(offset)+'u].x)'),1)

    def test_no_authored_source_impersonation_or_implicit_initial_values(self):
        for key,value in [('units','UE_Z_UP_CM'),('sim_target','ENiagaraSimTarget::GPUComputeSim'),('origin','UE_SOURCE')]:
            d=fixture();d[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):compile_authored_gpu_programme(d)
        for name,values in [('User.enabled',[1]),('User.counter',[1.0]),('User.scale',[float('nan')])]:
            d=fixture();d['attributes'][name]['initial']=values
            with self.subTest(name=name),self.assertRaises(ValueError):compile_authored_gpu_programme(d)

    def test_module_recursion_unknown_field_forward_reference_and_wrong_type_reject(self):
        bad=[]
        d=fixture();d['functions']['twice']['instructions'][2]=instruction('CALL',args=[0],function='twice');bad.append(d)
        d=fixture();d['stages']['UPDATE']['instructions'][0]['source_field']='Missing';bad.append(d)
        d=fixture();d['stages']['UPDATE']['instructions'][4]['args']=[8,2];bad.append(d)
        d=fixture();d['stages']['UPDATE']['instructions'][9]['kind']='float';bad.append(d)
        d=fixture();d['stages']['INITIALIZE']['instructions'][0]['op']='INITIAL_PARTICLE_FIELD';bad.append(d)
        for d in bad:
            with self.assertRaises(ValueError):compile_authored_gpu_programme(d)

    def test_source_shader_and_manifest_remain_byte_identical_for_six_original_pairs(self):
        old=LAB.parent/'archive/f01_typed_programme_20261030/gpu_particle_program_before.py'
        spec=importlib.util.spec_from_file_location('solum_frozen_gpu_source',old)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        base=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior')
        packet=json.loads((base/'ultimate_chain_shield/import_pipeline/source_component_runtime_bundle.json').read_bytes())
        curves=json.loads((base/'source_native_curve_bindings.json').read_bytes());count=0
        for row in packet['particle_stage_preflight']['rows']:
            if not row['spawn']['sim_target'].endswith('::GPUComputeSim'):continue
            for stage in ('spawn','update'):
                self.assertEqual(compile_gpu_particle_program(row[stage],curves,source_revision=SOURCE_REVISION),
                    module.compile_gpu_particle_program(row[stage],curves,source_revision=SOURCE_REVISION));count+=1
        self.assertEqual(count,12)
        with self.assertRaisesRegex(ValueError,'SOURCE_VERSION_UNPROVEN'):
            compile_gpu_particle_program(row['spawn'],curves,source_revision='SOLUM_AUTHORED')

    def test_native_resource_profiles_compile_with_existing_filament(self):
        # Syntax/ABI admission only,not GPU execution or resource lifetime proof.
        recipe=json.loads((ROOT/'_work/vfx_compute_native_v1/manifest.json').read_bytes())
        flags=recipe['flags']
        fork=ROOT/'_work/filament_v1714_patchcheck'
        includes=['-I'+str(ROOT/'apps/engine/src/main/cpp')]
        includes+=['-I'+str(fork/d) for d in ('filament/src','filament/include',
            'libs/filabridge/include','libs/filaflat/include','libs/ibl/include','libs/geometry/include')]
        compiler='/data/data/com.termux/files/usr/bin/clang++'
        probe=ROOT/'tools/device_reality_lab/probes/SolumVfxComputeProbe.cpp'
        run=subprocess.run([compiler,*flags,*includes,'-fsyntax-only',str(probe)],capture_output=True,text=True,timeout=30)
        self.assertEqual(run.returncode,0,run.stderr)
        with tempfile.TemporaryDirectory(prefix='solum-resource-profile-') as folder:
            path=Path(folder)/'profile.cpp'
            path.write_text('#include "vfx/SolumVfxSourceGpuResources.h"\n'
                'void typedProfile(solum::vfx::SourceGpuBodyResources::Driver& d,void const* p) {'
                'solum::vfx::SourceGpuBodyResources r(d,p,20,p,20,1,1,'
                'solum::vfx::SourceGpuBodyResources::Profile::AUTHORED_HEALTH_V1);'
                'r.resetHealth();(void)r.buffer(4);}\n')
            run=subprocess.run([compiler,*flags,*includes,'-fsyntax-only',str(path)],capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

def prepare_native_fixture(output,*,staged=None,extra_expected=None,fault_source=None,native_producer=None,count=3,extra_update_expected=None):
    """Hand-computable whole-stage cases,not source UE or artistic fixtures."""
    import struct
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    good=copy.deepcopy(staged) if staged is not None else fixture()
    good['attributes']['User.snapshot']=dict(kind='int',width=1,initial=[-1])
    # Read INITIAL across repeated updates;must remain initialized8,not21/47.
    snapshot_register=len(good['stages']['UPDATE']['instructions'])
    good['stages']['UPDATE']['instructions'].append(instruction('INITIAL_PARTICLE_FIELD','int',source_field='User.counter'))
    good['stages']['UPDATE']['fields']['User.snapshot']=snapshot_register
    bad=fixture();bad['stages']['UPDATE']=dict(instructions=[instruction('CONST',values=[1]),
        instruction('CONST',values=[0]),instruction('Numeric::Div',args=[0,1])],fields={'User.scale':2})
    if fault_source is not None:bad=copy.deepcopy(fault_source)
    rows=[]
    for name,source,fault in [('staged',good,False),('nonfinite',bad,True)]:
        compiled=None;native=native_producer(source)if native_producer else None
        if native is None:compiled=compile_authored_gpu_programme(source)
        files={}
        for entry,stage in [('initialize','INITIALIZE'),('update','UPDATE')]:
            produced=(native or compiled)['stages'][stage]
            path=output/(name+'_'+entry+'.comp');path.write_text(produced['shader'])
            binary=path.with_suffix('.spv')
            if native is None:
                subprocess.run([shutil.which('glslc'),'--target-env=vulkan1.0','-O',str(path),'-o',str(binary)],check=True,timeout=20)
            else:
                words=produced['spirv_words'];binary.write_bytes(struct.pack('<'+'I'*len(words),*words))
            subprocess.run([shutil.which('spirv-val'),'--target-env','vulkan1.0',str(binary)],check=True,timeout=20)
            files[entry]=hashlib.sha256(binary.read_bytes()).hexdigest()
        layout=([{k:v for k,v in field.items()if k!='seed_bits'}for field in native['field_layout']]
            if native else compiled['stages']['UPDATE']['manifest']['field_layout'])
        if type(count)is not int or not 1<=count<=4096:raise ValueError('FIXTURE_PARTICLE_COUNT')
        seed=bytearray(count*len(layout)*16)
        for p in range(count):
            for field in layout:
                if native:
                    produced=native['field_layout'][field['offset_vec4']]
                    struct.pack_into('<4I',seed,(p*len(layout)+field['offset_vec4'])*16,*produced['seed_bits'])
                else:
                    for c,value in enumerate(source['attributes'][field['name']]['initial']):
                        struct.pack_into('<i' if field['kind']=='int' else '<f',seed,(p*len(layout)+field['offset_vec4'])*16+c*4,value)
        (output/(name+'_seed.bin')).write_bytes(seed);files['seed']=hashlib.sha256(seed).hexdigest()
        (output/(name+'_source.json')).write_text(json.dumps(source if native else compiled['programme'],sort_keys=True,indent=2))
        initialized={'User.scale':[2],'User.counter':[8],'Particles.Position':[0,0,0]}
        updates=[{'User.counter':[21],'Particles.Position':[.5,0,0],'User.snapshot':[8]},
                 {'User.counter':[47],'Particles.Position':[1,0,0],'User.snapshot':[8]}] if not fault else []
        if not fault:
            initialized.update(extra_expected or {})
            for step,expected in enumerate(updates):expected.update(extra_update_expected[step]if extra_update_expected else(extra_expected or {}))
        rows.append(dict(id=name,count=count,layout=layout,files=files,initialized=initialized,updates=updates,fault=fault,
            cold_producer='NATIVE_CPP_SHADERC'if native else'LEGACY_PYTHON_GLSLC'))
    (output/'manifest.json').write_text(json.dumps(dict(schema='solum.vfx.authored-native-fixture/v1',cases=rows),indent=2))
    print(json.dumps(dict(status='PREPARED_NOT_EXECUTED',path=str(output/'manifest.json'))))

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--prepare':prepare_native_fixture(sys.argv[2])
    else:unittest.main()
