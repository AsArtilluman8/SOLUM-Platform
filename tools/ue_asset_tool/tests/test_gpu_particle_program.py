"""Real source residual compile gate. No GPU/runtime/visual credit."""
import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from ueassettool.gpu_particle_program import compile_gpu_particle_program, SOURCE_REVISION

BASE=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior')


class GpuParticleProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet=json.loads((BASE/'ultimate_chain_shield/import_pipeline/source_component_runtime_bundle.json').read_bytes())
        cls.curves=json.loads((BASE/'source_native_curve_bindings.json').read_bytes())
        cls.rows=[r for r in cls.packet['particle_stage_preflight']['rows'] if r['spawn']['sim_target'].endswith('::GPUComputeSim')]

    def compile(self, program, curves=None, **options):
        return compile_gpu_particle_program(program,curves or self.curves,source_revision=SOURCE_REVISION,**options)

    def test_all_original_gpu_stage_pairs_compile_to_valid_spirv(self):
        compiler=shutil.which('glslc');validator=shutil.which('spirv-val')
        if not compiler or not validator:self.skipTest('Existing shader tools unavailable;not compile PASS')
        self.assertEqual(len(self.rows),6)
        with tempfile.TemporaryDirectory(prefix='solum-source-gpu-') as temporary:
            for index,row in enumerate(self.rows):
                layout={}
                for stage in ('spawn','update'):
                    _,manifest=self.compile(row[stage])
                    for field in manifest['field_layout']:
                        shape=(field['kind'],field['width'])
                        self.assertEqual(layout.get(field['name'],shape),shape)
                        layout[field['name']]=shape
                for stage in ('spawn','update'):
                    shader,manifest=self.compile(row[stage],field_layout=layout)
                    path=Path(temporary)/f'{index}_{stage}.comp'
                    path.write_text(shader)
                    bytecode=path.with_suffix('.spv')
                    compiled=subprocess.run([compiler,'--target-env=vulkan1.0','-O',str(path),'-o',str(bytecode)],capture_output=True,text=True)
                    self.assertEqual(compiled.returncode,0,f'{row["emitter"]}:{stage}\n{compiled.stderr}')
                    validated=subprocess.run([validator,'--target-env','vulkan1.0',str(bytecode)],capture_output=True,text=True)
                    self.assertEqual(validated.returncode,0,validated.stderr)
                    self.assertFalse(manifest['gpu_executed'])
                    self.assertEqual(len(manifest['field_layout']),len(layout))

    def test_source_acos_floor_negate_compile_with_existing_gpu_consumer(self):
        program=copy.deepcopy(self.rows[0]['spawn'])
        register=len(program['instructions'])
        program['instructions'].append({'op':'CONST','kind':'float','width':1,'args':[],'values':[0.5]})
        for op in ('ACOS','ABS','FLOOR','NEGATE'):
            program['instructions'].append({'op':op,'kind':'float','width':1,'args':[register]})
            register+=1
        shader,manifest=self.compile(program)
        for text in ('acos(', 'abs(', 'floor(', '(-('):self.assertIn(text,shader)
        self.assertFalse(manifest['gpu_executed'])
        compiler=shutil.which('glslc');validator=shutil.which('spirv-val')
        if not compiler or not validator:self.skipTest('Existing shader tools unavailable;not compile PASS')
        with tempfile.TemporaryDirectory(prefix='solum-source-unary-') as temporary:
            path=Path(temporary)/'unary.comp';path.write_text(shader);bytecode=path.with_suffix('.spv')
            result=subprocess.run([compiler,'--target-env=vulkan1.0',str(path),'-o',str(bytecode)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([validator,'--target-env','vulkan1.0',str(bytecode)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_source_version_cpu_and_unknown_operation_reject(self):
        p=copy.deepcopy(self.rows[0]['spawn'])
        with self.assertRaisesRegex(ValueError,'VERSION_UNPROVEN'):
            compile_gpu_particle_program(p,self.curves,source_revision='UE5.0')
        p['sim_target']='ENiagaraSimTarget::CPUSim'
        with self.assertRaisesRegex(ValueError,'TARGET_REQUIRED'):self.compile(p)
        p=copy.deepcopy(self.rows[0]['spawn']);p['instructions'][-1]['op']='CustomUnknown'
        with self.assertRaisesRegex(ValueError,'OPERATION_UNLOWERED'):self.compile(p)

    def test_curve_revision_and_missing_current_field_are_not_faked(self):
        p=copy.deepcopy(self.rows[0]['update'])
        shader,manifest=self.compile(p)
        self.assertIn('Particles.Age',manifest['required_inputs']['current'])
        self.assertIn('0xffffffffu',shader)  # UE nondeterministic initial counter -1.
        for instruction in p['instructions']:
            if instruction['op']=='NATIVE_CURVE':
                instruction['curve_source_sha256']='0'*64;break
        with self.assertRaisesRegex(ValueError,'CURVE_RECEIVER_IDENTITY'):self.compile(p)

    def test_shared_field_layout_type_conflicts_and_forward_reads_reject(self):
        p=copy.deepcopy(self.rows[0]['update'])
        with self.assertRaisesRegex(ValueError,'TYPE_CONFLICT'):
            self.compile(p,field_layout={'Particles.Age':('bool',1)})
        p['instructions'][0]['args']=[0]
        with self.assertRaisesRegex(ValueError,'OPERAND_ORDER_INVALID'):self.compile(p)

    def test_source_wrapper_previous_fields_compile_for_all_six_pairs(self):
        from test_gpu_composite_schedule import GpuCompositeScheduleTests
        from ueassettool.gpu_wrapper_fields import source_dataset_contract
        GpuCompositeScheduleTests.setUpClass()
        compiler=shutil.which('glslc');validator=shutil.which('spirv-val')
        if not compiler or not validator:self.skipTest('Existing shader tools unavailable')
        with tempfile.TemporaryDirectory(prefix='solum-source-previous-') as temporary:
            for index,row in enumerate(self.rows):
                emitter=row['emitter'].rsplit('.',1)[1]
                script=next(x for x in GpuCompositeScheduleTests.scripts if x['path'].endswith(':'+emitter+'.GPUComputeScript'))
                contract=source_dataset_contract(script,source_revision=SOURCE_REVISION)
                bindings=contract['previous_snapshots'];layout=dict(contract['field_layout'])
                for stage,phase in [('spawn','birth'),('update','existing')]:
                    _,m=self.compile(row[stage],field_layout=layout,previous_snapshots=bindings[phase],
                        birth_zero_fields=contract['birth_zero_fields'] if stage=='spawn' else None)
                    for field in m['field_layout']:layout[field['name']]=(field['kind'],field['width'])
                for stage,phase in [('spawn','birth'),('update','existing')]:
                    shader,m=self.compile(row[stage],field_layout=layout,previous_snapshots=bindings[phase],
                        birth_zero_fields=contract['birth_zero_fields'] if stage=='spawn' else None,
                        initial_snapshots=contract['initial_snapshots'],source_unique_id=True)
                    self.assertIn('Particles.Previous.Scale',m['published_outputs'])
                    self.assertEqual(m['source_previous_snapshots'],bindings[phase])
                    self.assertTrue(m['source_unique_id'])
                    if stage=='spawn':self.assertIn('uintBitsToFloat(inputData.dispatch.w+particle)',shader)
                    path=Path(temporary)/f'{index}_{stage}.comp';path.write_text(shader)
                    p=subprocess.run([compiler,'--target-env=vulkan1.0','-O',str(path),'-o',str(path.with_suffix('.spv'))],capture_output=True,text=True)
                    self.assertEqual(p.returncode,0,p.stderr)

                    p=subprocess.run([validator,'--target-env','vulkan1.0',str(path.with_suffix('.spv'))],capture_output=True,text=True)
                    self.assertEqual(p.returncode,0,p.stderr)

    def test_previous_update_reads_current_source_not_stale_previous_lane(self):
        p=copy.deepcopy(self.rows[0]['update'])
        p['instructions']=[{'op':'CURRENT_PARTICLE_FIELD','kind':'float','width':3,'args':[],
                            'source_field':'Particles.Previous.Velocity'}]
        p['fields']={'Particles.Velocity':0}
        shader,m=self.compile(p,previous_snapshots={'Particles.Previous.Velocity':'Particles.Velocity'})
        offset=next(f['offset_vec4'] for f in m['field_layout'] if f['name']=='Particles.Velocity')
        self.assertIn(f'vec3 r0=vec3(currentData[base+{offset}u].xyz);',shader)
        self.assertNotIn('Particles.Previous.Velocity',m['required_inputs']['current'])

    def test_integer_fields_use_bitcast_not_lossy_numeric_float(self):
        p=copy.deepcopy(self.rows[0]['update'])
        p['instructions']=[{'op':'CURRENT_PARTICLE_FIELD','kind':'int','width':1,'args':[],
                            'source_field':'Particles.UniqueID'}]
        p['fields']={'Particles.UniqueID':0}
        shader,m=self.compile(p)
        self.assertIn('floatBitsToInt(currentData[',shader)
        self.assertIn('intBitsToFloat(r0)',shader)
        self.assertEqual(m['integer_storage'],'INT32_BITS_IN_VEC4_NOT_NUMERIC_FLOAT')

    def test_source_spawn_schedule_preserves_existing_and_updates_newborn_fraction(self):
        compiler=shutil.which('glslc');validator=shutil.which('spirv-val')
        if not compiler or not validator:self.skipTest('Existing shader tools unavailable')
        for row in self.rows:
            for stage in ('spawn','update'):
                shader,m=self.compile(row[stage],source_spawn_schedule=True)
                self.assertEqual(m['invocation_bytes'],480)
                self.assertIn('sourceExecIndex=relative-floatBitsToUint(inputData.spawnGroups[group].w)',shader)
                if stage=='spawn':
                    self.assertIn('if(particle<inputData.spawnHeader.x)return;',shader)
                    self.assertIn('mix(inputData.previousOwner.xyz,inputData.positionDelta.xyz,spawnAlpha)',shader)
                else:self.assertIn('sourceDelta-=spawnTime;',shader)
                with tempfile.TemporaryDirectory(prefix='solum-scheduled-gpu-') as temporary:
                    path=Path(temporary)/'source.comp';path.write_text(shader)
                    result=subprocess.run([compiler,'--target-env=vulkan1.0','-O',str(path),'-o',str(path.with_suffix('.spv'))],capture_output=True,text=True)
                    self.assertEqual(result.returncode,0,result.stderr)

                    result=subprocess.run([validator,'--target-env','vulkan1.0',str(path.with_suffix('.spv'))],capture_output=True,text=True)
                    self.assertEqual(result.returncode,0,result.stderr)

    def test_certified_initial_capture_is_read_from_gpu_persisted_dataset(self):
        p=copy.deepcopy(self.rows[0]['update'])
        p['instructions']=[{'op':'INITIAL_PARTICLE_FIELD','kind':'float','width':3,'args':[],
                            'source_field':'Particles.Scale'}]
        p['fields']={'Particles.Scale':0}
        shader,m=self.compile(p,source_spawn_schedule=True,
            initial_snapshots={'Particles.Initial.Scale':'Particles.Scale'})
        offset=next(f['offset_vec4'] for f in m['field_layout'] if f['name']=='Particles.Initial.Scale')
        self.assertIn(f'vec3 r0=vec3(currentData[base+{offset}u].xyz);',shader)
        self.assertEqual(m['required_inputs']['initial'],[])
        self.assertIn('Particles.Initial.Scale',m['required_inputs']['current'])

    def test_native_birth_capture_requires_source_scheduled_spawn(self):
        with self.assertRaisesRegex(ValueError,'GPU_BIRTH_CAPTURE_SOURCE_SPAWN_SCHEDULE_REQUIRED'):
            self.compile(self.rows[0]['spawn'],capture_birth_initial=True)
        with self.assertRaisesRegex(ValueError,'GPU_BIRTH_CAPTURE_SOURCE_SPAWN_SCHEDULE_REQUIRED'):
            self.compile(self.rows[0]['update'],capture_birth_initial=True,source_spawn_schedule=True)
        for row in self.rows:
            shader,manifest=self.compile(row['spawn'],capture_birth_initial=True,source_spawn_schedule=True)
            self.assertEqual(manifest['initial_capture_contract'],'FINAL_NEWBORN_SPAWN_BEFORE_RESIDUAL_UPDATE_V1')
            self.assertIn('buffer Initial {vec4 initialData[];}',shader)
            self.assertIn('initialData[base+i]=outputData[base+i]',shader)
            self.assertLess(shader.index('if(particle<inputData.spawnHeader.x)return;'),
                shader.index('initialData[base+i]=outputData[base+i]'))
if __name__=='__main__':unittest.main()
