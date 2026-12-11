"""Local contracts only. These tests do NOT claim remote UE compile/runtime PASS."""
import importlib.util
from pathlib import Path
import sys
import unittest

SCRIPTS=Path(__file__).parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
from submit_ue_runtime_capture_v1 import bundle,EDITOR,LOOP,retry_context
from ue_runtime_capture_native_v1 import CPP
import ue_vulkan_environment_probe as environment
from unittest import mock
import tempfile
import collect_ue_runtime_capture as collector
from collect_ue_runtime_capture import output_relative_path
import io
import json
from ue_runtime_capture_stream import iter_native_frames
from recover_ue_runtime_capture import recover_root,recovery_bundle
from ue_runtime_crash_receipt import publish_crash_receipt

class RuntimeCaptureContracts(unittest.TestCase):
    def test_empty_completed_tail_does_not_invalidate_saved_archive(self):
        self.assertIn('CompletedEmptyTail',CPP)
        self.assertIn('final_chunk_valid',CPP)
        self.assertIn('cache_archive_valid',CPP)
        self.assertIn('!FinalChunkHadFrames',CPP)
        self.assertIn('CacheChunk>0 && Component->IsComplete() && Failures.IsEmpty()',CPP)

    def test_batch_keeps_partial_evidence_and_bounds_same_shared_crash(self):
        self.assertIn('partial_frames.jsonl.gz',LOOP)
        self.assertIn('shared_texture_failures>=2',LOOP)
        self.assertIn('REPEATED_SHARED_SYSTEM_TEXTURE_CRASH',LOOP)
        self.assertIn("result['layer_audit']=audit_frames",EDITOR)
        self.assertIn("e.get('cache_emitter_name',e['emitter_name'])",EDITOR)
        index=Path('/root/.local/state/solum-codex/644af050bc09e8fe/ue_runtime_capture_v5_result/runtime_capture_index.json')
        source,receipt=bundle(index)
        compile(source,'fixed_batch','exec')
        self.assertEqual(receipt['slug'],'illuman8/solum-vfx50-render-synchronized-capture')
        self.assertEqual(len(receipt['retry_context']['retained']),32)
        self.assertEqual(receipt['diagnostic_limit'],0)

    def test_real_scene_render_initializes_textures_before_offline_gpu_flush(self):
        loop=CPP.split('for (int32 Step=0;',1)[1]
        self.assertLess(loop.index('Camera->GetCaptureComponent2D()->CaptureScene()'),loop.index('->FlushAndWait_GameThread()'))
        self.assertLess(loop.index('Camera->GetCaptureComponent2D()->CaptureScene()'),loop.index('if ((Step%4)==0)'))
        root=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Source/Runtime/Renderer/Private')
        renderer=(root/'DeferredShadingRenderer.cpp').read_text()
        self.assertIn('GSystemTextures.InitializeTextures(GraphBuilder.RHICmdList, FeatureLevel)',renderer)
        system=(root/'SystemTextures.cpp').read_text()
        self.assertIn('SystemTextures.StencilDummySRV = GraphBuilder.CreateSRV',system)

    def test_source_attribute_layout_is_explicit_and_interleaved(self):
        self.assertIn('PARTICLE_AOS_V2',CPP)
        self.assertIn('SolumRuntimeCapture::Interleave(Floats, Count, Variable.FloatCount)',CPP)
        self.assertIn('SolumRuntimeCapture::Interleave(Halfs, Count, Variable.HalfCount)',CPP)
        self.assertIn('SolumRuntimeCapture::Interleave(Ints, Count, Variable.Int32Count)',CPP)
        self.assertIn('cache_emitter_name',CPP)
        self.assertIn('GetUniqueInstanceName()',CPP)

    def test_v5_retry_retains_new_capture_and_bounds_diagnostic_launch(self):
        index=Path('/root/.local/state/solum-codex/644af050bc09e8fe/ue_runtime_capture_v5_result/runtime_capture_index.json')
        context=retry_context(index)
        self.assertEqual(len(context['retained']),32)
        self.assertEqual(len(context['missing']),18)
        new=[r for r in context['retained'] if r['status']=='STATE_RETAINED_NATIVE_SUMMARY_AVAILABLE']
        self.assertEqual(len(new),1)
        self.assertEqual(new[0]['particle_samples'],640575)
        self.assertNotIn(new[0]['asset_path'],context['missing'])
        source,receipt=bundle(index,diagnostic_limit=1)
        compile(source,'bounded_capture','exec')
        self.assertEqual(receipt['diagnostic_limit'],1)
        self.assertEqual(receipt['slug'],'illuman8/solum-vfx50-runtime-crash-boundary')
        self.assertIn('BLOCKED_DIAGNOSTIC_NOT_LAUNCHED',source)
        self.assertIn('roots=roots[:DIAGNOSTIC_ROOT_LIMIT]',source)
        self.assertIn('DIAGNOSTIC_ROOT_LIMIT = 1',source)
        with self.assertRaisesRegex(ValueError,'DIAGNOSTIC_LIMIT'):
            bundle(diagnostic_limit=1)

    def test_crash_receipt_excludes_previous_crashes_and_private_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);crashes=base/'crashes';crashes.mkdir()
            old=crashes/'crashinfo-old';old.mkdir()
            new=crashes/'crashinfo-new';new.mkdir()
            (new/'CrashContext.runtime-xml').write_text('<root><RuntimeProperties>'
                '<ErrorMessage>Native SIGSEGV</ErrorMessage><CallStack>NiagaraSimCache::BeginWrite\nhttps://private/UserID=x</CallStack>'
                '<LoginId>private-id</LoginId><CommandLine>private-args</CommandLine>'
                '</RuntimeProperties></root>')
            result=publish_crash_receipt(crashes,{'crashinfo-old'},base/'result')
            self.assertEqual(len(result['crashes']),1)
            fields=result['crashes'][0]['fields']
            self.assertEqual(fields['CallStack'],'NiagaraSimCache::BeginWrite')
            self.assertEqual(fields['ErrorMessage'],'Native SIGSEGV')
            self.assertNotIn('private',json.dumps(result))
            (new/'CrashContext.runtime-xml').write_text('<broken')
            result=publish_crash_receipt(crashes,{'crashinfo-old'},base/'result')
            self.assertEqual(result['crashes'][0]['reason'],'CRASH_CONTEXT_XML_INVALID')
            result=publish_crash_receipt(crashes,{'crashinfo-old','crashinfo-new'},base/'result')
            self.assertEqual(result['status'],'NO_NEW_CRASH_CONTEXT')

    def test_capture_phase_survives_native_crash(self):
        self.assertIn('capture_phase.json', CPP)
        for phase in ('WORLD_CREATE', 'COMPONENT_ACTIVATE', 'CACHE_BEGIN_WRITE', 'RENDERER_METADATA',
                      'WORLD_TICK', 'GPU_FLUSH', 'CACHE_WRITE_FRAME', 'ATTRIBUTE_READBACK', 'SCENE_CAPTURE'):
            self.assertIn('Phase(TEXT("'+phase+'")', CPP)
        self.assertLess(CPP.index('Phase(TEXT("COMPONENT_ACTIVATE")'), CPP.index('Component->Activate(true)'))
        self.assertLess(CPP.index('Phase(TEXT("CACHE_BEGIN_WRITE")'), CPP.index('Cache->BeginWrite(Parameters, Component)'))
        self.assertIn('-abslog=', LOOP)
        self.assertNotIn("log=PUBLISHED/'UnrealEditor-Cmd.log'", LOOP)
        self.assertIn('publish_crash_receipt', LOOP)

    def test_gpu_queue_is_submitted_before_wait_and_results_are_published(self):
        self.assertIn('NiagaraModule.ProcessShaderCompilationQueue()',CPP)
        self.assertLess(CPP.index('NiagaraModule.ProcessShaderCompilationQueue()'),CPP.index('System->WaitForCompilationComplete(true, false)'))
        self.assertLess(CPP.index('System->WaitForCompilationComplete(true, false)'),CPP.index('GNiagaraShaderCompilationManager.ProcessAsyncResults()'))
        self.assertLess(CPP.index('GNiagaraShaderCompilationManager.ProcessAsyncResults()'),CPP.index('auto ReadinessAfterGPUWait'))
        source,receipt=bundle()
        self.assertIn('"NiagaraShader"',source)
        root=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Source')
        shared=(root/'NiagaraShader/Private/NiagaraShared.cpp').read_text()
        begin=shared[shared.index('// Queue hlsl generation and shader compilation'):]
        self.assertLess(begin.index('OutstandingCompileShaderMapIds.AddUnique'),begin.index('FNiagaraCompilationQueue::Get()->Queue'))
        queue=(root/'NiagaraEditor/Private/NiagaraHlslTranslator.cpp').read_text().split('void FNiagaraShaderQueueTickable::ProcessQueue()',1)[1].split('void FNiagaraShaderQueueTickable::Tick',1)[0]
        self.assertIn('NewShaderMap->Compile',queue)
        self.assertIn('GetQueue().Empty()',queue)
        manager=(root/'NiagaraShader/Private/NiagaraShaderCompilationManager.cpp').read_text()
        self.assertIn('Script->SetGameThreadShaderMap',manager)
        self.assertIn('Script->NotifyCompilationFinished()',manager)

    def test_retry_keeps_31_and_executes_only_19_verified_missing_roots(self):
        index=Path('/root/.local/state/solum-codex/644af050bc09e8fe/ue_runtime_capture_v3_result/runtime_capture_index.json')
        context=retry_context(index)
        self.assertEqual(len(context['retained']),31)
        self.assertEqual(len(context['missing']),19)
        self.assertFalse(set(context['missing'])&{r['asset_path'] for r in context['retained']})
        source,receipt=bundle(index)
        compile(source,'retry_source','exec')
        self.assertIn('roots=[r for r in roots if',source)
        self.assertEqual(receipt['retry_context'],context)
        with tempfile.TemporaryDirectory() as directory:
            bad=Path(directory)/'index.json';bad.write_text('{}')
            with self.assertRaisesRegex(ValueError,'NOT_VERIFIED'):
                retry_context(bad)

    def test_readiness_is_durable_before_gpu_wait_and_after(self):
        self.assertLess(CPP.index('WaitForCompilationComplete(false, false)'),CPP.index('readiness_before_gpu_wait.json'))
        self.assertLess(CPP.index('readiness_before_gpu_wait.json'),CPP.index('WaitForCompilationComplete(true, false)'))
        self.assertLess(CPP.index('WaitForCompilationComplete(true, false)'),CPP.index('readiness_after_gpu_wait.json'))
        for field in ('SYSTEM_DATASET_ATTRIBUTES_MISMATCH','EMITTER_COMPILED_DATA_COUNT_MISMATCH','including_gpu_pending','compilation_succeeded'):
            self.assertIn(field,CPP)
        # Asset-specific not-ready is not a shared driver/world failure.
        self.assertIn("rows[-1].get('reason')=='WORLD_FX_COMPUTE_DISPATCH_UNAVAILABLE'",LOOP)

    def test_recovery_uses_original_states_not_simulated_substitutes(self):
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'source';source.mkdir();target=Path(directory)/'result'
            frames=[dict(step=i,cache_frame_accepted=True,world_time=i/60,emitters=[dict(emitter_index=0,instances=2,attributes=[])]) for i in range(2)]
            (source/'frames.jsonl').write_text('\n'.join(json.dumps(f,indent=2) for f in frames))
            result=recover_root(source,target)
            self.assertEqual(result['particle_samples'],4)
            self.assertEqual(result['frames'],2)
            self.assertEqual(result['parity'],'NOT_TESTED')
            self.assertEqual(result['native_final_summary'],'UNAVAILABLE_IN_V3_POSTPROCESS_FAILURE')
            import gzip
            with gzip.open(target/'frames.jsonl.gz','rt') as stream:
                self.assertEqual([json.loads(line) for line in stream],frames)
            self.assertTrue((source/'frames.jsonl').exists())
        recovery=recovery_bundle()
        compile(recovery,'recovery','exec')
        self.assertIn("rglob('runtime_capture_index.json')",recovery)
        self.assertIn('MOUNTED_CAPTURE_INDEX_NOT_EXACT_V3',recovery)
    def test_native_pretty_frame_stream_not_jsonl_is_recovered(self):
        records=[dict(step=0,text='brace } and quote "',emitters=[]),dict(step=1,emitters=[dict(instances=2)])]
        raw='\n'.join(json.dumps(r,indent=2) for r in records)+'\n'
        self.assertEqual(list(iter_native_frames(io.StringIO(raw))),records)
        self.assertEqual(list(iter_native_frames(io.StringIO('\n'.join(json.dumps(r) for r in records)))),records)
        with self.assertRaisesRegex(ValueError,'TRUNCATED_OR_INVALID'):
            list(iter_native_frames(io.StringIO(raw+'{"step":')))
    def test_native_summary_is_durable_before_postprocessing(self):
        self.assertLess(EDITOR.index("out/'capture_native_result.json'"),EDITOR.index("for frame in iter_native_frames"))
        self.assertIn('TCondensedJsonPrintPolicy',CPP)
    def test_remote_output_inventory_follows_pagination(self):
        responses=[io.BytesIO(json.dumps(dict(files=[dict(fileName='first.json')],nextPageToken='next',hasNextPageToken=True,log='[]')).encode()),io.BytesIO(json.dumps(dict(files=[dict(fileName='runtime_capture_index.json')],hasNextPageToken=False)).encode())]
        with mock.patch.object(collector.urllib.request,'urlopen',side_effect=responses):
            remote=collector.list_outputs('solum-fixture',{})
        self.assertEqual([f['fileName'] for f in remote['files']],['first.json','runtime_capture_index.json'])
    def test_commandlet_world_has_real_fx_dispatch_before_activation(self):
        self.assertIn('World->FXSystem = FFXSystemInterface::Create',CPP)
        self.assertLess(CPP.index('World->FXSystem = FFXSystemInterface::Create'),CPP.index('Component->Activate(true)'))
        self.assertIn('FNiagaraGpuComputeDispatchInterface::Get(World)',CPP)
        self.assertNotIn('World->GetFeatureLevel()',CPP)
        self.assertIn('CACHE_BEGINWRITE_FAILED',CPP)
        self.assertIn('initialization',CPP)
        self.assertIn("elif result.get('particle_samples'",EDITOR)
        self.assertIn('CAPTURE_INITIALIZATION_FAILED',EDITOR)
        self.assertIn('SHARED_CAPTURE_INITIALIZATION_FAILURE',LOOP)

    def test_offline_gpu_ticks_complete_before_state_readback(self):
        self.assertLess(CPP.index('->FlushAndWait_GameThread()'),CPP.index('Cache->WriteFrame(Component)'))
        self.assertIn('outside a view context',CPP)

    def test_pinned_source_proves_commandlet_world_omits_fx_system(self):
        root=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine')
        world=(root/'Source/Runtime/Engine/Private/World.cpp').read_text()
        guard=world.split('void UWorld::CreateFXSystem()',1)[1].split('\n}',1)[0]
        self.assertIn('!IsRunningCommandlet()',guard)
        self.assertIn('FXSystem = NULL',guard)
        factory=(root/'Source/Runtime/Engine/Private/Particles/FXSystem.cpp').read_text().split('FFXSystemInterface* FFXSystemInterface::Create',1)[1].split('void FFXSystemInterface::QueueDestroy',1)[0]
        self.assertIn('Scene->SetFXSystem(Set)',factory)
        self.assertIn('CreateCustomFXDelegates',factory)
        self.assertIn('FFXSystemInterface::Destroy( FXSystem )',world)
        scene=(root/'Source/Runtime/Engine/Public/SceneInterface.h').read_text()
        self.assertIn('GetFeatureLevel() const',scene)
    def test_small_capture_collection_accepts_nested_json_not_traversal(self):
        self.assertEqual(output_relative_path('runtime_capture/abc/capture.json'),Path('runtime_capture/abc/capture.json'))
        for name in ('../capture.json','/capture.json','runtime_capture/../capture.json','runtime_capture/abc/editor.log'):
            with self.assertRaises(ValueError):output_relative_path(name)
    def test_editor_hash_roundtrip_is_python39_compatible(self):
        self.assertNotIn('hashlib.file_digest',EDITOR)
    def test_headless_provider_is_egl_not_failed_glx(self):
        self.assertEqual(environment.NVIDIA_LIBRARY.name,'libEGL_nvidia.so.0')
    def test_loader_present_but_incompatible_device_is_not_pass(self):
        vk=mock.MagicMock()
        vk.vkCreateInstance.return_value=-9
        driver=mock.Mock(returncode=0,stdout='fixture GPU')
        with mock.patch.object(environment.C,'CDLL',return_value=vk),mock.patch.object(environment.subprocess,'run',return_value=driver):
            result=environment.probe()
        self.assertEqual(result['status'],'VULKAN_DEVICE_UNAVAILABLE')
        self.assertEqual(result['create_instance'],-9)

    def test_failed_device_enumeration_is_not_pass(self):
        vk=mock.MagicMock()
        vk.vkCreateInstance.return_value=0
        def enumerate_devices(instance,count,values):
            count._obj.value=1
            return -3
        vk.vkEnumeratePhysicalDevices.side_effect=enumerate_devices
        driver=mock.Mock(returncode=0,stdout='fixture GPU')
        with mock.patch.object(environment.C,'CDLL',return_value=vk),mock.patch.object(environment.subprocess,'run',return_value=driver):
            result=environment.probe()
        self.assertEqual(result['status'],'VULKAN_DEVICE_UNAVAILABLE')

    def test_existing_nvidia_icd_configuration_requires_real_file(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(environment,'NVIDIA_LIBRARY',Path(directory)/'missing.so'):
                with self.assertRaisesRegex(RuntimeError,'NVIDIA_GRAPHICS_LIBRARY_UNAVAILABLE'):
                    environment.prepare_existing_nvidia_icd(Path(directory))

    def test_existing_nvidia_icd_uses_available_library_no_install(self):
        with tempfile.TemporaryDirectory() as directory:
            library=Path(directory)/'libGLX_nvidia.so.0';library.write_bytes(b'fixture')
            with mock.patch.object(environment,'NVIDIA_LIBRARY',library):
                path=environment.prepare_existing_nvidia_icd(Path(directory))
            import json
            result=json.loads(path.read_text())
            self.assertEqual(result['ICD']['library_path'],str(library))
            self.assertEqual(result['file_format_version'],'1.0.0')
    def test_bundle_syntax_and_no_nullrhi(self):
        source,receipt=bundle()
        compile(source,'capture_bundle','exec')
        self.assertNotIn('-nullrhi',source)
        self.assertIn('-AllowCommandletRendering',source)
        self.assertIn('-vulkan',source)
        self.assertEqual(receipt['engine_source_commit'],'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b')
        self.assertIn('VULKAN_DEVICE_PREFLIGHT_FAILED_BEFORE_EDITOR_RESTORE',source)
        self.assertIn('STOP_REPEATED_ROOT_LAUNCHES',source)

    def test_public_source_apis(self):
        p=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Source/Niagara')
        header=(p/'Classes/NiagaraSimCache.h').read_text()
        for name in ('BeginWrite','WriteFrame','EndWrite','ReadAttribute','ForEachEmitterAttribute','GetEmitterNumInstances'):
            self.assertIn(name,header)
        impl=(p/'Private/NiagaraSimCacheHelper.h').read_text()
        self.assertIn('ImmediateReadback(&EmitterInstance)',impl)
        self.assertIn('ENiagaraSimCacheAttributeCaptureMode::All',CPP)

    def test_bounded_cache_and_final_chunk(self):
        self.assertIn('Written%30',CPP)
        self.assertIn('FinalChunkValid && FinalChunkHadFrames && !SaveChunk()',CPP)
        self.assertIn('FSavePackageArgs',CPP)
        self.assertIn('shape_valid',CPP)

    def test_missing_inputs_not_silently_certified(self):
        self.assertIn('NO_PARTICLES_OBSERVED_NOT_A_PASS',EDITOR)
        self.assertIn('array index NOT persistent ID',CPP)
        self.assertIn('UNAVAILABLE',CPP)
        self.assertIn('NOT_TESTED',LOOP)
        self.assertIn('except Exception as exc',LOOP)
        self.assertIn('runtime_capture_index.json',LOOP)

if __name__=='__main__':unittest.main()
