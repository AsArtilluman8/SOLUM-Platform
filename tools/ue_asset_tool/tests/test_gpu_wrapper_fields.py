import json
import copy
from pathlib import Path
import unittest
import test_gpu_composite_schedule as source_fixture
from ueassettool.gpu_composite_schedule import SOURCE_REVISION
from ueassettool.gpu_wrapper_fields import inspect_gpu_wrapper_fields, source_dataset_contract, load_source_gpu_scripts, load_source_scripts, source_particle_static_booleans, source_cpu_unique_id_contract

BASE=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline/gpu_programs')


class GpuWrapperFieldTests(unittest.TestCase):
    def test_retained_cpu_caller_ids_come_from_compiled_local_constants(self):
        from ueassettool.gpu_wrapper_fields import source_cpu_single_caller_id_contract
        root='/Game/Barbar/Particles/Impacts/PS_Impact_Small_Lava'
        scripts=load_source_scripts('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_current_programs_cache',root+'.'+root.rsplit('/',1)[-1])
        proofs=[]
        for component in ('sparks_2','sparks_b_3'):
            update=next(s for s in scripts if s['path'].endswith(':'+component+'.UpdateScript'))
            proof=source_cpu_single_caller_id_contract(update,source_revision=SOURCE_REVISION)
            self.assertEqual(proof['field'],'Translator.CallID')
            self.assertIs(type(proof['value']),int)
            self.assertFalse(proof['runtime_admitted']);proofs.append(proof)
            with self.assertRaisesRegex(ValueError,'VERSION_UNPROVEN'):
                source_cpu_single_caller_id_contract(update,source_revision='another version')
            stale=copy.deepcopy(update);stale['source_synchronized']=False
            with self.assertRaisesRegex(ValueError,'CURRENT_COMPILED_SOURCE_REQUIRED'):
                source_cpu_single_caller_id_contract(stale,source_revision=SOURCE_REVISION)
            multiple=copy.deepcopy(update)
            multiple['vm_fields']['LastHlslTranslation']+='\nfloat x=rand_float(a,b,c,d);'
            with self.assertRaisesRegex(ValueError,'PER_CALL_CORRESPONDENCE_REQUIRED'):
                source_cpu_single_caller_id_contract(multiple,source_revision=SOURCE_REVISION)
            wrong=copy.deepcopy(update)
            wrong['vm_fields']['LastHlslTranslation']=wrong['vm_fields']['LastHlslTranslation'].replace(
                'Context.Map.Particles.UniqueID, Constant22, Context.Map.Engine.Emitter.InstanceSeed',
                'Context.Map.Particles.UniqueID, Context.Map.Engine.System.TickCount, Context.Map.Engine.Emitter.InstanceSeed')
            with self.assertRaisesRegex(ValueError,'SIGNATURE_UNPROVEN'):
                source_cpu_single_caller_id_contract(wrong,source_revision=SOURCE_REVISION)
        self.assertEqual(proofs[0]['value'],882693397)
        self.assertNotEqual(proofs[0]['value'],proofs[1]['value'])

    @classmethod
    def setUpClass(cls):
        source_fixture.GpuCompositeScheduleTests.setUpClass();cls.scripts=source_fixture.GpuCompositeScheduleTests.scripts
        cls.programs=json.loads((BASE/'manifest.json').read_bytes())['programs']

    def test_all_original_output_fields_have_source_providers(self):
        for script in self.scripts:
            emitter=script['path'].split(':')[-1].replace('.GPUComputeScript','')
            program=next(x for x in self.programs if x['stage']=='update' and x['source_program'].endswith('.'+emitter))
            proof=inspect_gpu_wrapper_fields(script,program['field_layout'],source_revision=SOURCE_REVISION)
            represented={r['name'] for r in program['field_layout']}
            for name in ('Particles.UniqueID','Particles.Previous.Scale'):
                self.assertEqual(name in proof['missing_fields'],name not in represented)
            color=next(x for x in proof['requirements'] if x['field']=='Particles.Color')
            self.assertEqual(color['width'],4);self.assertTrue(color['represented_in_body_layout'])
            previous=next(x for x in proof['requirements'] if x['field']=='Particles.Previous.Scale')
            self.assertEqual(previous['provider']['bindings'],{'existing':'Particles.Scale','birth':'Particles.Scale'})
            self.assertFalse(proof['runtime_executed'])

    def test_source_dataset_includes_wrapper_velocity_and_exact_birth_zero(self):
        for script in self.scripts:
            contract=source_dataset_contract(script,source_revision=SOURCE_REVISION)
            self.assertEqual(contract['field_layout']['Particles.UniqueID'],('int',1))
            if 'Particles.Velocity' in contract['field_layout']:
                self.assertEqual(contract['field_layout']['Particles.Velocity'],('float',3))
                self.assertEqual(contract['birth_zero_fields']['Particles.Velocity'],('float',3))
            self.assertFalse(contract['runtime_admitted'])
            if 'Particles.Initial.Scale' in contract['field_layout']:
                self.assertEqual(contract['initial_snapshots']['Particles.Initial.Scale'],'Particles.Scale')

    def test_unknown_birth_initializer_is_not_inferred_as_zero(self):
        script=copy.deepcopy(self.scripts[0])
        script['vm_fields']['LastHlslTranslationGPU']=script['vm_fields']['LastHlslTranslationGPU'].replace(
            'Context.MapSpawn.Particles.Velocity.x = 0.0f;',
            'Context.MapSpawn.Particles.Velocity.x = 9.0f;')
        with self.assertRaisesRegex(ValueError,'BIRTH_INITIALIZER_UNPROVEN'):
            source_dataset_contract(script,source_revision=SOURCE_REVISION)

    def test_retained_initial_color_uses_complete_rgba_initializer(self):
        scripts=load_source_gpu_scripts(
            '/root/.local/state/solum-codex/644af050bc09e8fe/stage2_current_programs_cache',
            '/Game/Barbar/Particles/RockSmash/PS_BarBar_Chain_Snake_Single.PS_BarBar_Chain_Snake_Single')
        checked=0
        for script in scripts:
            if 'Upward_Stones_' not in script['path']:continue
            contract=source_dataset_contract(script,source_revision=SOURCE_REVISION)
            self.assertEqual(contract['birth_zero_fields']['Particles.Initial.Color'],('float',4))
            self.assertEqual(contract['initial_snapshots']['Particles.Initial.Color'],'Particles.Color')
            malformed=copy.deepcopy(script)
            malformed['vm_fields']['LastHlslTranslationGPU']=malformed['vm_fields']['LastHlslTranslationGPU'].replace(
                'Context.MapSpawn.Particles.Initial.Color.r = 0.0f;',
                'Context.MapSpawn.Particles.Initial.Color.x = 0.0f;')
            with self.assertRaisesRegex(ValueError,'BIRTH_INITIALIZER_UNPROVEN:Particles.Initial.Color'):
                source_dataset_contract(malformed,source_revision=SOURCE_REVISION)
            checked+=1
        self.assertEqual(checked,3)

    def test_half_storage_is_not_silently_promoted_without_conversion_contract(self):
        script=copy.deepcopy(self.scripts[0])
        script['vm_fields']['LastHlslTranslationGPU']=script['vm_fields']['LastHlslTranslationGPU'].replace(
            'OutputDataFloat(', 'OutputDataHalf(')
        with self.assertRaisesRegex(ValueError,'HALF_STORAGE_CONVERSION_UNIMPLEMENTED'):
            source_dataset_contract(script,source_revision=SOURCE_REVISION)

    def test_retained_static_particle_inputs_are_compile_truth_not_dataset_reads(self):
        cache='/root/.local/state/solum-codex/644af050bc09e8fe/stage2_current_programs_cache'
        checked=0
        for root in ('/Game/Barbar/Particles/RockSmash/PS_BarBar_Chain_Snake_Single',
                     '/Game/Barbar/Particles/Ultimate_ChainShield/PS_BarBar_Snake_Impact',
                     '/Game/Barbar/Particles/Impacts/PS_Impact_Small_Lava'):
            for script in load_source_scripts(cache,root+'.'+root.rsplit('/',1)[-1]):
                if 'Upward_Stones_' not in script['path'] or not script['path'].endswith(('.UpdateScript','.GPUComputeScript')):continue
                constants=source_particle_static_booleans(script,source_revision=SOURCE_REVISION)
                if not constants:
                    self.assertNotIn('// Compile Data> Static Variables Input:',script['vm_fields']['LastHlslTranslation'])
                    continue
                self.assertIs(constants['Particles.RotationalVelocityEnabled'],True)
                stale=copy.deepcopy(script);stale['source_synchronized']=False
                with self.assertRaisesRegex(ValueError,'COMPILED_SOURCE_REQUIRED'):
                    source_particle_static_booleans(stale,source_revision=SOURCE_REVISION)
                malformed=copy.deepcopy(script)
                key='LastHlslTranslationGPU' if script['path'].endswith('.GPUComputeScript') else 'LastHlslTranslation'
                malformed['vm_fields'][key]=malformed['vm_fields'][key].replace(
                    'Variable: Particles.RotationalVelocityEnabled(True)',
                    'Variable: Particles.RotationalVelocityEnabled(1)')
                with self.assertRaisesRegex(ValueError,'BOOLEAN_INPUT_UNPROVEN'):
                    source_particle_static_booleans(malformed,source_revision=SOURCE_REVISION)
                checked+=1
        self.assertEqual(checked,7)

    def test_retained_cpu_unique_id_is_wrapper_owned_not_zero_or_array_id(self):
        root='/Game/Barbar/Particles/Impacts/PS_Impact_Small_Lava'
        scripts=load_source_scripts('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_current_programs_cache',root+'.'+root.rsplit('/',1)[-1])
        for component in ('sparks_2','sparks_b_3'):
            spawn=next(s for s in scripts if s['path'].endswith(':'+component+'.SpawnScript'))
            update=next(s for s in scripts if s['path'].endswith(':'+component+'.UpdateScript'))
            proof=source_cpu_unique_id_contract(spawn,update,source_revision=SOURCE_REVISION)
            self.assertEqual((proof['kind'],proof['width']),('int',1))
            self.assertFalse(proof['runtime_admitted'])
            missing=copy.deepcopy(spawn)
            missing['vm_fields']['LastHlslTranslation']=missing['vm_fields']['LastHlslTranslation'].replace(
                'Engine_Emitter_TotalSpawnedParticles + ExecIndex()', '0')
            with self.assertRaisesRegex(ValueError,'BIRTH_PROVIDER_UNPROVEN'):
                source_cpu_unique_id_contract(missing,update,source_revision=SOURCE_REVISION)
        with self.assertRaisesRegex(ValueError,'OWNER_MISMATCH'):
            source_cpu_unique_id_contract(scripts[0],update,source_revision=SOURCE_REVISION)


if __name__=='__main__':unittest.main()
