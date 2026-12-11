"""Cheap guards/fixture tests, never launches Android or a GPU process."""
import contextlib
import io
import json
from pathlib import Path
import fcntl
import struct
import tempfile
import types
import unittest
from unittest import mock
import zlib
import hashlib
import zipfile

try:
    from . import run_vfx_authoring_gpu_proof as runner
except ImportError:
    import run_vfx_authoring_gpu_proof as runner


class GpuRunnerTests(unittest.TestCase):
    def test_missing_temperature_exception_is_opt_in_and_keeps_known_value(self):
        with mock.patch.object(runner.subprocess,'run',side_effect=TypeError('test')):
            # Unexpected coding failures must not become a sensor bypass.
            with self.assertRaises(TypeError):runner.battery(True)
        with mock.patch.object(runner.subprocess,'run',side_effect=runner.subprocess.TimeoutExpired('sensor',2)):
            with self.assertRaises(runner.subprocess.TimeoutExpired):runner.battery()
            self.assertIsNone(runner.battery(True)['battery_temperature_c'])
        with mock.patch.object(runner.subprocess,'run',return_value=types.SimpleNamespace(stdout='{"temperature":48}')):
            self.assertEqual(runner.battery(True)['battery_temperature_c'],48)

    def test_function_geometry_filename_accepts_flat_packet_rejects_escape(self):
        spec=dict(source_sha256='a'*64,layer_ids=['layer'],packet=[0,3,0,0,0],
            geometry_files=[dict(layer=0,path='paths_0.svxf',sha256='b'*64)])
        row=dict(id='GEOMETRY',effect='smoke',view='FRONT',frames=44,construction_timeline=spec)
        self.assertEqual(runner.studio_samples(json.dumps([row])),[row])
        for name in ('../paths_0.svxf','nested/paths_0.svxf','paths_0Xsvxf'):
            bad=dict(row,construction_timeline=dict(spec,geometry_files=[dict(spec['geometry_files'][0],path=name)]))
            with self.subTest(name=name),self.assertRaises(ValueError):runner.studio_samples(json.dumps([bad]))

    def test_construction_timeline_packet_is_bounded_and_explicit(self):
        row=dict(id='TIMELINE',effect='smoke',view='FRONT',frames=10,
            construction_timeline=dict(source_sha256='a'*64,layer_ids=['layer'],packet=[0,1,0,0,0]))
        self.assertEqual(runner.studio_samples(json.dumps([row])),[row])
        for key,value in [('source_sha256','bad'),('layer_ids',['layer','layer']),('packet',[0,1,0,True,0]),('packet',[0,1,0,float('nan'),0])]:
            bad=dict(row,construction_timeline=dict(row['construction_timeline'],**{key:value}))
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'CONSTRUCTION_TIMELINE_SCHEMA'):
                runner.studio_samples(json.dumps([bad]))

    def test_dynamic_defaults_requires_real_zero_disable_undo_and_reopen_pixels(self):
        row=dict(status='DYNAMIC_DEFAULT_ZERO_NATIVE_PROVEN',zero_to_empty_pixels=0,
            dithering_control='NONE_ALL_STATES_DIAGNOSTIC_ONLY',source_repeat_pixels=0,
            disabled_to_zero_pixels=100,zero_undo_pixels=0,base_undo_pixels=0,
            absent_to_disabled_pixels=0,reopen_to_base_pixels=0,same_presenter=True)
        runner.validate_studio_dynamic_defaults(row)
        for key in row:
            bad=dict(row);bad[key]=False if key=='same_presenter' else 'NO' if key=='status' else 0 if key=='disabled_to_zero_pixels' else 1
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'DYNAMIC_DEFAULTS'):
                runner.validate_studio_dynamic_defaults(bad)

    def test_dynamic_diversity_requires_distinct_vectors_inside_each_span(self):
        scope='INDEXED_UPLOAD_DYNAMIC0_NOT_PARTICLE_IDS_OR_GPU_READBACK'
        vectors=[[.02,.5,1.4,1],[.06,.5,1.4,1],[.12,.5,1.4,1]]
        row=dict(authored_dynamic0=dict(scope=scope,spans=[dict(draw_binding=2,vectors=vectors)]))
        proof=dict(examples=[row],restore_changed_pixels=0,environment_restored=True)
        self.assertEqual(runner.validate_studio_dynamic_diversity(proof),dict(spans=1,vectors=3))
        for bad in ([vectors[0]]*3,[vectors[0]],[[float('nan'),0,0,0]],[],[[True,0,0,0]]):
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'DYNAMIC_DIVERSITY'):
                runner.validate_studio_dynamic_diversity(dict(proof,examples=[dict(
                    authored_dynamic0=dict(scope=scope,spans=[dict(draw_binding=2,vectors=bad)]))]))
        for rows in ([],[dict(authored_dynamic0=dict(scope=scope,spans=[]))]):
            with self.assertRaisesRegex(ValueError,'DYNAMIC_DIVERSITY'):
                runner.validate_studio_dynamic_diversity(dict(proof,examples=rows))

    def test_view_profile_is_explicit_still_diagnostic_not_implicit_source_parity(self):
        self.assertEqual(runner.studio_view_profile(None, False), 'FILAMENT_DEFAULT')
        self.assertEqual(runner.studio_view_profile('UE51_CONSTRUCTOR', True), 'UE51_CONSTRUCTOR')
        for value, studio, motion in [('UE51_CONSTRUCTOR', False, False),
                                      ('UE51_CONSTRUCTOR', True, True),
                                      ('unknown', True, False)]:
            with self.assertRaisesRegex(ValueError, 'STUDIO_VIEW_PROFILE'):
                runner.studio_view_profile(value, studio, motion)

    def test_cold_collection_budget_allows_one_full_size_png_but_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);texture=root/'raw.png'
            with texture.open('wb') as file:file.truncate(16*1024*1024+30000)
            document=root/'effect.svfx';document.write_text('fixture')
            self.assertEqual(set(runner.studio_input_files(root)),{texture,document})
            with texture.open('r+b') as file:file.truncate(runner.STUDIO_PROJECT_MAX_BYTES+1)
            with self.assertRaisesRegex(ValueError,'STUDIO_PROJECT_BYTE_BUDGET'):
                runner.studio_input_files(root)
            texture.unlink();(root/'alias').symlink_to(document)
            with self.assertRaisesRegex(ValueError,'STUDIO_PROJECT_FILE_BUDGET_OR_SYMLINK'):
                runner.studio_input_files(root)

    def test_review_resolution_is_explicit_and_bounded(self):
        self.assertEqual(runner.studio_review_size(None),[384,384])
        self.assertEqual(runner.studio_review_size([768,768]),[768,768])
        for value in ([],[384],[383,384],[1280,1280],[True,768],[10000,10000]):
            with self.assertRaisesRegex(ValueError,'STUDIO_REVIEW_VIEWPORT_RANGE'):runner.studio_review_size(value)

    def test_project_origin_is_explicit_bounded_and_independently_received(self):
        self.assertEqual(runner.studio_origins(dict(examples=[dict(id='smoke')])),{})
        self.assertEqual(runner.studio_origins(dict(examples=[dict(id='smoke',origin=[0,.05,-1.4])])),
                         dict(smoke=[0,.05,-1.4]))
        for origin in (None,[],[0,0],[0,True,0],[0,float('nan'),0],[0,101,0]):
            with self.assertRaisesRegex(ValueError,'STUDIO_PROJECT_ORIGIN_RANGE'):
                runner.studio_origins(dict(examples=[dict(id='smoke',origin=origin)]))
        sample=dict(id='TEST',effect='smoke',view='FRONT',frames=1)
        row=dict(capture_id='TEST',id='smoke',view='FRONT',frame_count=1,component_age_seconds=0,
                 request_origin=[0,.050000001,-1.39999998])
        runner.validate_studio_samples(dict(examples=[row]),[sample],dict(smoke=[0,.05,-1.4]))
        for origin in (None,[0,1.05,0],[0,False,0]):
            with self.assertRaisesRegex(ValueError,'STUDIO_SAMPLES_NATIVE_REQUEST_ORIGIN_MISMATCH'):
                runner.validate_studio_samples(dict(examples=[dict(row,request_origin=origin)]),
                                              [sample],dict(smoke=[0,.05,-1.4]))

    def test_native_ui_source_not_duplicated_when_current_jar_already_owns_it(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'SolumVfxNativeStudio.java';source.write_text('bridge')
            jar=root/'classes.jar'
            with zipfile.ZipFile(jar,'w'):pass
            self.assertTrue(runner.needs_native_ui_support(jar,{},source))
            with zipfile.ZipFile(jar,'w') as archive:
                archive.writestr('com/solum/engine/vfx/SolumVfxNativeStudio.class',b'compiled')
            with self.assertRaisesRegex(ValueError,'COMPILED_NATIVE_UI_SOURCE_PROVENANCE'):
                runner.needs_native_ui_support(jar,{},source)
            build=dict(inputs_sha256={str(source):runner.digest(source)})
            self.assertFalse(runner.needs_native_ui_support(jar,build,source))
            source.write_text('new bridge')
            with self.assertRaisesRegex(ValueError,'COMPILED_NATIVE_UI_SOURCE_PROVENANCE'):
                runner.needs_native_ui_support(jar,build,source)

    def test_control_capture_manifest_never_requires_spatial_stills(self):
        samples=[dict(id='01_SMOKE_FRONT')]
        self.assertEqual(runner.studio_capture_names(samples,control=True),('00_BASELINE.png','control_frame.png','CONTROL_RESTORE.png'))
        self.assertEqual(runner.studio_capture_names(samples),('00_BASELINE.png','01_SMOKE_FRONT.png','10_RESTORE.png'))
        self.assertNotIn('01_SMOKE_FRONT.png',runner.studio_capture_names(samples,warm=True))
        self.assertEqual(len(runner.studio_capture_names(samples,record=True)),2)
    def test_warm_component_receipt_requires_parity_undo_and_bounded_owners(self):
        rows=[dict(update=i,document_sha256=('1' if i in (1,3) else '2')*64,
            textures=7,components=1,actual_age_seconds=.14) for i in range(68)]
        proof=dict(status='WARM_COMPONENT_REPLACEMENT_PROVEN',source_component_parity_pixels_gt8=0,
            color_edit_pixels_gt8=500,undo_pixels_gt8=0,invalid_candidate_kept_document=True,
            soak_iterations=64,max_concurrent_components=2,texture_count=7,components_after_close=0,
            textures_after_backend_release=0,scene_restore_pixels_gt8=0,updates=rows)
        runner.validate_warm_preview(proof)
        for key,value in [('source_component_parity_pixels_gt8',1),('undo_pixels_gt8',1),
                          ('textures_after_backend_release',1),('soak_iterations',3)]:
            with self.assertRaisesRegex(ValueError,'STUDIO_WARM_'):runner.validate_warm_preview(dict(proof,**{key:value}))
        active=dict(proof,steps_per_snapshot=30,reopen_pixels_gt8=0,redo_undo_document_roundtrip=True,
            updates=[dict(row,actual_age_seconds=1.015) for row in rows])
        runner.validate_warm_preview(active)
        for key,value in [('steps_per_snapshot',True),('steps_per_snapshot',121),
                          ('reopen_pixels_gt8',1),('redo_undo_document_roundtrip',False),('updates',rows)]:
            with self.assertRaisesRegex(ValueError,'STUDIO_WARM_'):
                runner.validate_warm_preview(dict(active,**{key:value}))

    def test_record_effect_selection_is_bounded_and_explicit(self):
        self.assertEqual(runner.studio_record_effects(None),['smoke','fire','slash'])
        self.assertEqual(runner.studio_record_effects(['smoke']),['smoke'])
        for items in ([],['smoke','smoke'],['unknown'],['smoke','fire','slash','fire'],[['smoke']]):
            with self.assertRaisesRegex(ValueError,'STUDIO_RECORD_'):runner.studio_record_effects(items)

    def test_canonical_movie_verification_keeps_full_declared_clock(self):
        with tempfile.TemporaryDirectory() as temporary:
            movie=Path(temporary)/'clip.mp4';movie.write_bytes(b'not decoded in this mocked boundary test')
            stream=dict(width=384,height=384,nb_read_frames='241',r_frame_rate='60/1',duration=str(241/60))
            result=types.SimpleNamespace(stdout=json.dumps(dict(streams=[stream])))
            with mock.patch.object(runner.subprocess,'run',return_value=result) as run:
                row=runner.verify_studio_movie(movie,241)
                self.assertEqual(row['full_decode'],'PASS');self.assertEqual(run.call_count,2)
                with self.assertRaisesRegex(ValueError,'STUDIO_RECORD_MOVIE_FRAME_OR_CLOCK_MISMATCH'):
                    runner.verify_studio_movie(movie)
            for frames in [True,0,602,2.5,None]:
                with self.assertRaisesRegex(ValueError,'STUDIO_RECORD_EXPECTED_FRAME_BUDGET'):
                    runner.verify_studio_movie(movie,frames)

    def test_studio_record_admission_reuses_exact_project_and_native_views(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);project=root/'current';identity=dict(compiled_artifact_sha256='jar',apk_sha256='apk',native_sha256='native',expected_energy_sha256='material',studio_environment_control=dict(ambient_lux=0))
            evidence=[]
            for effect in ('smoke','fire','slash'):
                folder=project/effect;folder.mkdir(parents=True);(folder/'effect.svfx').write_text(effect)
                old=root/(effect+'-proof');old.mkdir();captures={};views=[]
                for view in ('FRONT','SIDE','BACK'):
                    name=effect.upper()+'_'+view;(old/(name+'.png')).write_bytes(runner.png([255,0,0,255]))
                    captures[name+'.png']=runner.digest(old/(name+'.png'))
                    views.append(dict(id=effect,view=view,capture_id=name,native_assignments=1))
                proof=dict(status='STUDIO_SPATIAL_REVIEW_CAPTURED',restore_changed_pixels=0,environment_restored=True,examples=views)
                (old/'project_gpu_receipt.json').write_text(json.dumps(proof))
                receipt=dict(identity,status=proof['status'],gpu_executed=True,proof_sha256=runner.digest(old/'project_gpu_receipt.json'),
                    captures_sha256=captures,studio_inputs_sha256={str(root/'prior'/effect/'effect.svfx'):runner.digest(folder/'effect.svfx')})
                (old/'run_receipt.json').write_text(json.dumps(receipt));evidence.append(old)
            admitted=runner.admit_studio_recording(project,evidence,identity)
            self.assertEqual([r['effect'] for r in admitted],['smoke','fire','slash'])
            # Native construction has no legacy span assignments. Require all
            # real stages accepted a GPU sequence, not declared counts alone.
            old=evidence[-1];proof=json.loads((old/'project_gpu_receipt.json').read_text())
            receipt=json.loads((old/'run_receipt.json').read_text())
            def publish_native(accepted,sequence,executed):
                for view in proof['examples']:
                    view.update(native_assignments=0,native_execution=dict(native_gpu_stages=6,
                        native_gpu_accepted_stages=accepted,minimum_accepted_sequence=sequence,
                        native_gpu_stage_executed=executed))
                (old/'project_gpu_receipt.json').write_text(json.dumps(proof))
                receipt['proof_sha256']=runner.digest(old/'project_gpu_receipt.json')
                (old/'run_receipt.json').write_text(json.dumps(receipt))
            publish_native(6,3,True)
            self.assertEqual(len(runner.admit_studio_recording(project,evidence,identity)),3)
            for accepted,sequence,executed in ((5,3,True),(6,0,True),(6,3,False)):
                publish_native(accepted,sequence,executed)
                with self.assertRaisesRegex(ValueError,'THREE_NATIVE_VIEWS_REQUIRED'):
                    runner.admit_studio_recording(project,evidence,identity)
            publish_native(6,3,True)
            with self.assertRaisesRegex(ValueError,'STUDIO_RECORD_NATIVE_EVIDENCE_IDENTITY'):
                runner.admit_studio_recording(project,evidence,dict(identity,studio_environment_control=dict(ambient_lux=60000)))
            (project/'slash/effect.svfx').write_text('changed')
            with self.assertRaisesRegex(ValueError,'STUDIO_RECORD_'):runner.admit_studio_recording(project,evidence,identity)

    def test_phase_samples_bound_clock_views_and_output_names(self):
        default=runner.studio_samples(None)
        self.assertEqual(len(default),9)
        self.assertEqual(default[-1],dict(id='09_SLASH_BACK',effect='slash',view='BACK',frames=12))
        row=dict(id='01_SLASH_ONSET',effect='slash',view='FRONT',frames=2)
        self.assertEqual(runner.studio_samples(json.dumps([row])),[row])
        for rows in ([],[row]*2,[dict(row,id='../bad')],[dict(row,id='10_RESTORE')],
                     [dict(row,frames=True)],[dict(row,frames=0)],[dict(row,frames=121)],
                     [dict(row,view='SCREEN')],[dict(row,extra=1)]):
            with self.assertRaisesRegex(ValueError,'STUDIO_SAMPLES_'):
                runner.studio_samples(json.dumps(rows))

    def test_phase_receipts_require_matching_identity_and_actual_clock(self):
        sample=dict(id='PEAK',effect='slash',view='FRONT',frames=5)
        row=dict(capture_id='PEAK',id='slash',view='FRONT',frame_count=5,component_age_seconds=.14)
        runner.validate_studio_samples(dict(examples=[row]),[sample])
        for key,value in [('capture_id','WRONG'),('frame_count',6),('view','BACK'),('component_age_seconds',0)]:
            with self.assertRaisesRegex(ValueError,'STUDIO_SAMPLES_'):
                runner.validate_studio_samples(dict(examples=[dict(row,**{key:value})]),[sample])

    def test_long_tail_receipts_reject_implicit_presenter_retrigger(self):
        # Actual old native ages after duration1.2 + legacy0.42 reset.
        # Long layers must retain component time even beyond recipe duration;
        # a new burst is an explicit event/reset, not a renderer decision.
        samples=[dict(id=name,effect='smoke',view='FRONT',frames=frames)
                 for name,frames in [('SMOKE',49),('TAIL',79),('END',115)]]
        rows=[dict(capture_id=s['id'],id=s['effect'],view=s['view'],
                   frame_count=s['frames'],component_age_seconds=(s['frames']-1)*.035)
              for s in samples]
        runner.validate_studio_samples(dict(examples=rows),samples)
        for i,old_age in enumerate((.035,1.085,.7)):
            reset_rows=[dict(row) for row in rows]
            reset_rows[i]['component_age_seconds']=old_age
            with self.subTest(capture=samples[i]['id']),self.assertRaisesRegex(
                    ValueError,'STUDIO_SAMPLES_NATIVE_IDENTITY_OR_CLOCK_MISMATCH'):
                runner.validate_studio_samples(dict(examples=reset_rows),samples)


    def test_studio_environment_controls_are_bounded_and_opt_in(self):
        self.assertIsNone(runner.studio_environment(None,False,0))
        self.assertEqual(runner.studio_environment(Path('fixture'),True,18000),
            dict(receiver='SCENE_LIT',ambient_lux=18000.0,sun_lux=100000.0,sh_bands=1,sh_rgb=[1.0,1.0,1.0]))
        for value in (-1,100001,float('nan'),float('inf'),True):
            with self.assertRaisesRegex(ValueError,'STUDIO_ENVIRONMENT_'):
                runner.studio_environment(Path('fixture'),True,value)
        with self.assertRaisesRegex(ValueError,'STUDIO_ENVIRONMENT_'):
            runner.studio_environment(None,True,0)

    def test_environment_proof_requires_actual_binding_and_restoration(self):
        expected=runner.studio_environment(Path('fixture'),True,18000)
        proof=dict(receiver_scene_lit=True,ambient_lux=18000,ambient_installed=True,environment_restored=True)
        runner.validate_studio_environment_control(proof,expected)
        for key,value in [('receiver_scene_lit',False),('ambient_lux',0),('ambient_installed',False),('environment_restored',False)]:
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError,'STUDIO_ENVIRONMENT_'):
                    runner.validate_studio_environment_control(dict(proof,**{key:value}),expected)
        with self.assertRaisesRegex(ValueError,'STUDIO_ENVIRONMENT_'):
            runner.validate_studio_environment_control({},expected)

    def test_each_studio_project_opens_its_declared_pack_before_load(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'emission.svfxpack').write_text('fixture')
            self.assertEqual(runner.studio_dependency_commands(root,dict(resource_pack='emission.svfxpack')),
                [dict(op='pack.open',path='emission.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='dependencies')])
            self.assertEqual(runner.studio_dependency_commands(root,dict(resource_pack=None)),
                [dict(op='load',path='effect.svfx'),dict(op='dependencies')])
            for value in ('../escape.svfxpack','/absolute.svfxpack','missing.svfxpack',''):
                with self.assertRaisesRegex(ValueError,'STUDIO_PACK_'):
                    runner.studio_dependency_commands(root,dict(resource_pack=value))

    def test_surface_evidence_requires_physical_branch_exclusivity_and_decal(self):
        import copy
        proof=dict(surface_proof=dict(status='SURFACE_DECAL_MECHANICS_PASS',decal_uncertified_pixels=0,
                                     decal_certified_pixels=12,restore_pixels=0))
        windows={
            '09_SURFACE_STONE':{'stone_chips':dict(max_quads=2)},
            '09_SURFACE_METAL':{'metal_sparks':dict(max_quads=3)},
            '09_SURFACE_WATER':{'water_ripple':dict(max_quads=4),'water_droplets':dict(max_quads=5)},
            '11_DECAL_CERTIFIED':{'impact_surface_decal':dict(max_quads=1)}}
        runner.validate_surface_evidence(proof,windows)
        wrong=copy.deepcopy(windows);wrong['09_SURFACE_WATER']['stone_chips']=dict(max_quads=1)
        with self.assertRaisesRegex(ValueError,'SURFACE_BRANCH_EXECUTION_MISMATCH'):
            runner.validate_surface_evidence(proof,wrong)
        wrong=copy.deepcopy(windows);wrong['11_DECAL_CERTIFIED']={}
        with self.assertRaisesRegex(ValueError,'CERTIFIED_DECAL_DOWNSTREAM_MISSING'):
            runner.validate_surface_evidence(proof,wrong)
        with self.assertRaisesRegex(ValueError,'SURFACE_PROOF_NOT_COMPLETE'):
            runner.validate_surface_evidence({},windows)

    def test_overlay_contains_entire_validated_dependency_map(self):
        self.assertTrue(hasattr(runner,'write_asset_overlay'),'complete overlay publisher missing')
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);image=root/'extra.png';image.write_bytes(runner.png([255,0,0,255]))
            destination=root/'assets.zip';name='env/p63/vfx/hero/extra.png'
            runner.write_asset_overlay(destination,dict(artifacts=[]),{name:image})
            with zipfile.ZipFile(destination) as archive:
                self.assertEqual(archive.read('assets/'+name),image.read_bytes())
                self.assertEqual(archive.testzip(),None)

    def test_dependency_payload_batch_collects_missing_and_changed_before_gpu(self):
        self.assertTrue(hasattr(runner,'verified_example_payloads'),'catalog dependency admission missing')
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);folder=root/'env/p63/vfx/hero';folder.mkdir(parents=True)
            image=runner.png([255,0,0,255]);(folder/'color.png').write_bytes(image)
            row=dict(id='color',storage='PACKAGED',packaged_path='env/p63/vfx/hero/color.png',
                     bytes=len(image),sha256=hashlib.sha256(image).hexdigest())
            self.assertEqual(len(runner.verified_example_payloads(root,[row])),1)
            bad=dict(row,id='changed',sha256='0'*64)
            missing=dict(row,id='missing',packaged_path='env/p63/vfx/hero/missing.png')
            with self.assertRaises(ValueError) as rejection:runner.verified_example_payloads(root,[bad,missing])
            self.assertIn('changed',str(rejection.exception));self.assertIn('missing',str(rejection.exception))
            escape=dict(row,packaged_path='../secret.png')
            with self.assertRaises(ValueError):runner.verified_example_payloads(root,[escape])

    def test_fixture_rows_and_frame_boundaries(self):
        encoded = runner.png([255,0,0,255],[0,255,0,255])
        self.assertEqual(struct.unpack_from('>II', encoded, 16), (64,32))
        offset, compressed = 8, bytearray()
        while offset < len(encoded):
            length = struct.unpack_from('>I', encoded, offset)[0]
            if encoded[offset+4:offset+8] == b'IDAT':
                compressed.extend(encoded[offset+8:offset+8+length])
            offset += length + 12
        pixels = zlib.decompress(compressed)
        self.assertEqual(pixels[:5], bytes([0,255,0,0,255]))
        self.assertEqual(pixels[1+31*4:1+33*4], bytes([255,0,0,255,0,255,0,255]))

    def test_busy_owner_cannot_overwrite_receipt(self):
        with tempfile.TemporaryDirectory(prefix='solum-vfx-lock-test-') as temporary:
            root = Path(temporary)
            (root / '_work').mkdir()
            output = root / 'output'; output.mkdir()
            receipt = output / 'run_receipt.json'
            original = '{"active_writer":"preserve"}\n'
            receipt.write_text(original)
            with (root / '_work/vfx_authoring_gpu.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                text = io.StringIO()
                with mock.patch.object(runner, 'ROOT', root), mock.patch('sys.argv',
                        ['run', '--compiled', str(root / 'unused'), '--output', str(output)]), contextlib.redirect_stdout(text):
                    self.assertEqual(runner.main(), 1)
                self.assertEqual(json.loads(text.getvalue())['reason'], 'AUTHORING_GPU_OWNER_LOCK_BUSY')
                self.assertEqual(receipt.read_text(), original)

    def test_existing_device_renderer_is_rejected(self):
        live = types.SimpleNamespace(stdout='PID ARGS\n123 /system/bin/app_process com.solum.engine.vfx.SolumReelRecorder\n')
        with mock.patch.object(runner.subprocess, 'run', return_value=live):
            with self.assertRaisesRegex(ValueError, 'EXISTING_GPU_TEST_OWNER:123'):
                runner.no_gpu_owner()

    def test_cpu_authoring_cli_is_not_an_android_gpu_owner(self):
        live=types.SimpleNamespace(stdout='PID ARGS\n31506 java -cp classes com.solum.engine.vfx.SolumVfxAuthoringCli project\n')
        with mock.patch.object(runner.subprocess,'run',return_value=live):
            try:runner.no_gpu_owner()
            except ValueError as error:self.fail('CPU-only authoring falsely blocked GPU: '+str(error))


if __name__ == '__main__':
    unittest.main()
