"""Bounded output policy tests; synthetic files do not prove visual quality."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[3]
FINALIZER=ROOT/'tools/device_reality_lab/finalize_vfx_visual_proof.sh'


class ProofDeliveryTests(unittest.TestCase):
    def test_graphite_receiver_is_explicit_and_does_not_tune_particle_materials(self):
        owner=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        self.assertIn('ReviewReceiver extends SolumVfxReviewStage',owner)
        source=(ROOT/'tools/device_reality_lab/probes/SolumVfxReviewStage.java').read_text()
        self.assertIn('SOLUM_VFX_REVIEW_FLOOR_STYLE',source)
        self.assertIn('instance.setParameter("graphite",1f)',source)
        self.assertIn('REVIEW_FLOOR_STYLE_UNKNOWN',source)
        floor=(ROOT/'tools/device_reality_lab/probes/vfx_review_floor.mat').read_text()
        self.assertIn('name : graphite',floor)
        self.assertIn('materialParams.graphite',floor)
        self.assertIn('mod(floor(uv.x)+floor(uv.y),2.0)',floor)
        self.assertIn('fwidth(uv)',floor)
        self.assertIn('graphite?1024f:8f',source)
        self.assertIn('GRAPHITE_FIXTURE_CANNOT_REPLACE_EXISTING_ENVIRONMENT',source)
        self.assertIn('engine.destroyIndirectLight(graphiteFill)',source)

    def test_paced_capture_preserves_source_clock_and_square_projection(self):
        runner=(ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh').read_text()
        self.assertIn('package_recorded_vfx_overlay.py',runner)
        self.assertNotIn('(cd "$SOLUM_VFX_RECORDED_ASSETS" && zip -qr',runner)
        self.assertIn('SOLUM_VFX_CAPTURE_REST_MS:-100',runner)
        source=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        self.assertIn('time-previousTime',source)
        self.assertIn('Thread.sleep(captureRestMs)',source)
        self.assertIn('capture_wall_rest_ms',source)
        self.assertIn('PORTRAIT_CAPTURE?recordedCaptureSize()*9/16',source)
        self.assertIn('HIGHER_RASTER_PRESENTATION_NOT_PIXEL_PARITY',source)

    def test_presentation_camera_updates_current_inputs_and_restores_before_readback(self):
        source=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        body=source.split('private static void runRecordedSource(',1)[1]
        self.assertLess(body.index('applyPresentationCamera(camera,shot,time'),body.index('backend.beginFrame('))
        self.assertIn('camera.getForwardVector(forward)',body)
        self.assertIn('camera.getProjectionMatrix(projection)',body)
        self.assertLess(body.index('applyPresentationCamera(camera,shot,0,shotScratch);\n        int[] restored'),body.index('int restoreChanged='))
        self.assertIn('PRESENTATION_SCRIPT_NOT_SOURCE_MATCHED',body)
        self.assertIn('MOVING_CAMERA_BACKGROUND_INCLUDED_NOT_PARTICLE_VISIBILITY_PROOF',body)

    def test_recorded_components_reuse_native_tree_and_bounded_source_clock(self):
        runner=(ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh').read_text()
        self.assertIn('SolumVfxRecordedComponentProof.java',runner)
        core=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        self.assertIn('RECORDED_SELECTED_FRAMES_ORDER_OR_RANGE_INVALID',core)
        self.assertIn('sourceComponentAudits',core)
        self.assertIn('sourceComponents.close()',core)
        component=(ROOT/'tools/device_reality_lab/probes/SolumVfxRecordedComponentProof.java').read_text()
        self.assertIn('component.attachSourceDecalVolume',component)
        self.assertIn('recorded_shared_mid_fade_or_scalar_conflict',component)
        self.assertIn('firstMaterialMember[k]',component)
        self.assertIn('lastScalars[m][n]!=value',component)
        self.assertNotIn('decalFromWorld',component)

    def test_standalone_v1_nullable_owner_and_catalog_selector_remain_supported(self):
        provider=(ROOT/'tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java').read_text()
        self.assertNotIn('componentInstance.isEmpty()',provider)
        self.assertIn('selectedBindingPath()',provider)
        self.assertIn('name.contains("..")',provider)
        runner=(ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh').read_text()
        self.assertIn('RECORDED_BINDING=',runner)
        self.assertIn('RECORDED_BINDING_FILE_NAME_INVALID',runner)
        self.assertIn('CATALOG_STAGING_BINDING_NOT_ADMITTED',runner)
        self.assertIn('receiver_floor_only',(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text())

    def test_trim_from_actual_readback_and_idempotent_finalization(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);output=root/'proof';frames=output/'projectile_frames';frames.mkdir(parents=True)
            for index in range(10):(frames/('frame_%03d.png'%index)).write_bytes(bytes([index]))
            (output/'recorded_render_receipt.json').write_text(json.dumps(dict(mode='RECORDED_SOURCE_RENDER',
                source_selected_frames=None,rendered_frames=10,source_recorded_steps=10,last_changed_pixel_frame=2,
                frames=[dict(frame=0,time=0),dict(frame=1,time=.1)])))
            bin_dir=root/'bin';bin_dir.mkdir();fake=bin_dir/'ffmpeg'
            fake.write_text('#!/usr/bin/env python3\nimport pathlib,sys\npathlib.Path(sys.argv[-1]).write_bytes(b"synthetic-video")\n')
            fake.chmod(0o755);env=dict(os.environ,PATH=str(bin_dir)+os.pathsep+os.environ['PATH'],SOLUM_VFX_KEEP_FRAMES='0')
            result=subprocess.run(['bash',str(FINALIZER),str(output)],env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            manifest=output/'capture_manifest.tsv';before=manifest.read_bytes();row=manifest.read_text().splitlines()[1].split('\t')
            self.assertEqual(row[1],'7');self.assertEqual(row[6],'10');self.assertEqual(row[7],'ACTUAL_READBACK_LAST_CHANGED_PIXEL')
            self.assertFalse(frames.exists());self.assertEqual(len(list((output/'representative_png').glob('*.png'))),5)
            result=subprocess.run(['bash',str(FINALIZER),str(output)],env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0);self.assertEqual(manifest.read_bytes(),before)

    def test_one_frame_diagnosis_does_not_eagerly_create_other_effect_folders(self):
        source=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        self.assertNotIn('smokeFrames.mkdirs()',source)
        self.assertIn('if (!output.isDirectory() && !output.mkdirs())',source)

    def test_meadow_capture_reuses_single_scene_and_excludes_non_landscape(self):
        source=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        for token in ('SOLUM_VFX_MEADOW_TIME','meadowViewer.getScene()',
                      'setProbeAssetGeometryVisible(false)','SOLUM_Meadow_Landscape',
                      'MEADOW_ONLY_RENDERABLE_COUNT','meadowCore.release()'):
            self.assertTrue(token in source,token)
        runner=(ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh').read_text()
        self.assertIn('MEADOW_TIME=',runner)

    def test_capture_receipt_survives_unfinalized_process_tree(self):
        runner=(ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh').read_text()
        self.assertLess(runner.index('EXECUTION_NOT_FINALIZED'),
                        runner.index('/system/bin/app_process "${APP_PROCESS_VM_ARGS[@]}"'))
        self.assertIn('CHECK_PROCESS_AND_LOG_BEFORE_RETRY',runner)

    def test_unit_exposure_recorded_profile_cannot_silently_use_sunlight_default(self):
        runner=(ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh').read_text()
        self.assertIn('SOLUM_VFX_RECORDED_EXPOSURE:-}',runner)
        self.assertIn('SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX+x',runner)
        self.assertIn('export SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX=5',runner)
        self.assertLess(runner.index('export SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX=5'),runner.index('REVIEW_SCENE_LIGHT_LUX=${'))

    def test_capture_and_render_only_share_accepted_cloud_boundary(self):
        source=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        helper=source.split('private static void beginAcceptedCaptureFrame(',1)[1].split('private static void renderOnly(',1)[0]
        self.assertLess(helper.index('beginFrameForProof('),helper.index('renderEnvironmentInsideAcceptedFrame('))
        self.assertIn('setCloudPresentedFrameIdentity(',helper)
        for method in ('renderOnly','renderAndCapture'):
            body=source.split('private static '+('void' if method=='renderOnly' else 'int[]')+' '+method+'(',1)[1]
            self.assertLess(body.index('beginAcceptedCaptureFrame('),body.index('renderer.render(view)'))
        self.assertEqual(source.count('renderEnvironmentInsideAcceptedFrame(WIDTH,HEIGHT)'),1)

    def test_meadow_keeps_canonical_scene_policy_not_void_diagnostics(self):
        source=(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java').read_text()
        self.assertNotIn('applyCanonicalComparisonFixtureV1()',source)
        self.assertIn('SolumProjectScenePolicy.applyProjectEnvironment(controller)',source)
        self.assertIn('controller.getCelestialControls().applyPremiumProjectFirstRunDefaults();',source)
        self.assertIn('controller.getCelestialControls().p63IblEnabled=true;',source)
        self.assertIn('controller.getCelestialControls().cloudsEnabled=false;',source)
        self.assertIn('controller.getCelestialControls().analyticClouds=false;',source)
        self.assertIn('sourceViewProfile!=null && meadowCore==null',source)
        self.assertIn('exposureDiagnostic!=null && meadowCore==null',source)
        self.assertIn('if(meadowCore==null)renderer.setClearOptions(clear);',source)
        self.assertIn('meadowViewer.getView().setVisibleLayers(0xff,0x03);',source)
        self.assertIn('SOLUM_VFX_MEADOW_CLOCK',source)
        self.assertIn('MEADOW_UDS_CLOCK_OUT_OF_RANGE',source)
        self.assertIn('setCloudTemporalHistoryEnabled(true)',source)
        self.assertNotIn('setCloudTemporalHistoryEnabled(false)',source)
        self.assertLess(source.index('MEADOW_FINAL_CAMERA_WARMUP=64'),
                        source.index('RECORDED_BACKGROUND_STABILITY_CHANGED_PIXELS='))
        self.assertIn('backgroundSettleFrames<8',source)
        self.assertIn('require(backgroundChanged==0',source)
        self.assertIn('require(restoreChanged==0',source)
        self.assertLess(source.index('importedLayer.configureSourceCamera(camera,WIDTH,HEIGHT)'),
                        source.index('refreshMeadowCaptureView(camera);'))
        self.assertIn('"cloud_freshness"',source)


if __name__=='__main__':unittest.main()
