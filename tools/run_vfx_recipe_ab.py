"""Bounded canonical recipe/GPU capture;shared existing runtime,not Blender."""
import argparse,json,os,subprocess,time,zipfile,shutil
from pathlib import Path
from run_vfx_b1_app import ROOT,LAB,SDK,sha,need
def main():
    p=argparse.ArgumentParser();p.add_argument('--attempt',required=True);p.add_argument('--fixture',default='fixture_02');p.add_argument('--finish-only',action='store_true');p.add_argument('--presentation',type=Path);p.add_argument('--flash-gain',type=float,default=1);a=p.parse_args();need(a.attempt.isdigit()and a.fixture.startswith('fixture_')and a.fixture[8:].isdigit(),'OUTPUT_SCOPE');need(0<=a.flash_gain<=64,'AUTHORED_FLASH_GAIN_BOUND')
    out=ROOT/('_work/vfx_r1_ab_20261109/run_'+a.attempt);fixture=out.parent/a.fixture
    if a.finish_only:
        result=json.loads((out/'run.json').read_bytes());native=json.loads((out/'native.json').read_bytes())
        need(native['status']=='SOURCE_RECIPE_NATIVE_GPU_CAPTURE_PARTIAL_LIGHTING_PARITY'and native['frames']==117 and native['release_completed'],'COMPLETED_NATIVE_CAPTURE_REQUIRED')
        need(result['process_exit']==result['video_exit']==result['ab_exit']==0,'COMPLETED_VIDEO_REQUIRED')
        for f,h in result['runtime_inputs_sha256'].items():need(sha(f)==h,'CAPTURE_INPUT_DRIFT:'+f)
        for movie,width in [('solum_r1.mp4',320),('blender_left_solum_right.mp4',640)]:
            meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_entries','stream=width,height,nb_read_frames,avg_frame_rate','-of','json',str(out/movie)]))['streams'][0]
            need(meta['width']==width and meta['height']==180 and int(meta['nb_read_frames'])==117 and meta['avg_frame_rate']=='24/1','VIDEO_METADATA')
            subprocess.run(['ffmpeg','-v','error','-i',str(out/movie),'-f','null','-'],check=True,timeout=30)
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(out/'blender_left_solum_right.mp4'),'-vf',"select='eq(n,3)+eq(n,12)+eq(n,24)+eq(n,43)+eq(n,60)+eq(n,96)',tile=2x3",'-frames:v','1','-threads','1','-filter_threads','1',str(out/'ab_contact.png')],check=True,timeout=30)
        result.update(status=native['status'],gpu_executed=True,post_capture_recovery='GPU and both videos completed before DISK_FLOOR;hashes+full decode verified,no GPU rerun',output_sha256={f.name:sha(f)for f in out.iterdir()if f.suffix in('.png','.mp4','.svfx')});(out/'run.json').write_text(json.dumps(result,indent=2)+'\n');print('COMPLETED_CAPTURE_RECOVERED_NO_GPU_RERUN');return 0
    out.mkdir(exist_ok=False)
    result=dict(OWNER='SOURCE_RECIPE_CANONICAL_GPU_CAPTURE',status='RUNNING',gpu_executed=False)
    def save():(out/'run.json').write_text(json.dumps(result,indent=2)+'\n')
    def run(name,cmd,timeout=100,**kw):
        start=time.monotonic();r=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=timeout,**kw);(out/(name+'.log')).write_text(r.stdout+r.stderr);result[name+'_exit']=r.returncode;result[name+'_seconds']=time.monotonic()-start;save();need(r.returncode==0,name+':'+r.stderr[-2500:]);return r
    save()
    try:
        data=json.loads((fixture/'manifest.json').read_bytes())
        for n,h in data['files'].items():need(sha(fixture/n)==h,'FIXTURE_DRIFT:'+n)
        for n,h in data['source_hashes'].items():need(sha(n)==h,'SOURCE_DRIFT:'+n)
        for n,h in data.get('external_resource_files',{}).items():need(sha(n)==h,'REUSED_RESOURCE_DRIFT:'+n)
        check=ROOT/'_work/vfx_b3_sprite_20261108/compile_01';compiled=json.loads((check/'receipt.json').read_bytes())
        material_source=ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxMaterialProgram.java'
        # This mission owns the explicit material-contract decoder delta.The
        # current source is freshly compiled below,not accepted as old bytecode.
        # Every unrelated production input MUST still match the B3 baseline.
        for n,h in compiled['inputs_sha256'].items():
            if Path(n)==material_source:
                result['owned_material_decoder_delta']=dict(before_sha256=h,current_sha256=sha(n),proof='FRESH_JAVAC_AND_D8_BELOW_NOT_BASELINE_PASS')
            else:need(sha(n)==h,'CURRENT_PRODUCTION_DRIFT:'+n)
        bases=[ROOT/'_work/vfx_b3_sprite_20261108/presenter_03',ROOT/'_work/vfx_b2_material_20261108/presenter_05',ROOT/'_work/vfx_b1_app_20261108/presenter_15']
        for d in bases:
            r=json.loads((d/'run.json').read_bytes());need(sha(d/'classes.jar')==r['prepared_classes_jar_sha256']and sha(d/'overlay.zip')==r['overlay_sha256'],'DEX_BASE_DRIFT')
        facing=LAB/'target_integration/construction_motion_jni_01';fr=json.loads((facing/'build_receipt.json').read_bytes());need(sha(facing/'libsolum-vfx-facing.so')==fr['library_sha256'],'FACING_BINARY')
        # The old receipt over-pins every VFX header. Prove the ACTUAL dependency
        # closure;only unrelated unreachable headers may differ,no SHA bypass.
        source=ROOT/'apps/engine/src/main/cpp/vfx';dep=run('facing_dependencies',['/data/data/com.termux/files/usr/bin/clang++','-std=c++17','-MM','-I'+str(source),'-I'+str(ROOT/'_work/filament_v1714_patchcheck/libs/math/include'),'-I'+str(ROOT/'_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'),'-I/data/data/com.termux/files/usr/lib/jvm/java-21-openjdk/include','-I/data/data/com.termux/files/usr/lib/jvm/java-21-openjdk/include/linux',source/'SolumVfxMeshFacingJni.cpp'])
        dependencies=dep.stdout.replace('\\\n',' ').split(':',1)[1].split();pins={str(Path(n).resolve()):h for n,h in fr['inputs_sha256'].items()};actual={}
        for n in dependencies:
            path=Path(n);key=str(path.resolve());need(key in pins and sha(path)==pins[key],'FACING_ACTIVE_SOURCE_DRIFT:'+n);actual[n]=sha(path)
        result['facing_actual_dependency_closure']=actual
        classes=out/'classes';classes.mkdir();android=SDK/'platforms/android-34/android.jar';core=LAB/'target_integration/stage_project_java_04/classes.jar';filament=ROOT/'_work/device_twin_java_prereq/filament/classes.jar';probe=ROOT/'tools/device_reality_lab/probes/SolumVfxRecipeAbCapture.java'
        cp=[check/'classes',core,filament,*[d/'classes.jar'for d in bases],android]
        supports=[ROOT/'tools/device_reality_lab/probes'/n for n in('SolumVfxReviewStage.java','SolumVfxDiagnosticLight.java')]
        snapshots=out/'source_snapshots';snapshots.mkdir();result['source_snapshots']={}
        for path in [probe,*supports,material_source,Path(__file__)]:
            dest=snapshots/path.name;shutil.copyfile(path,dest);result['source_snapshots'][str(path)]=dict(sha256=sha(path),snapshot=str(dest))
        run('javac',['javac','-J-Xmx128m','-J-XX:ActiveProcessorCount=1','-source','8','-target','8','-proc:none','-sourcepath','','-cp',':'.join(map(str,cp)),'-d',classes,probe,*supports,material_source])
        bundle=out/'classes.jar'
        with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED)as z:
            for f in classes.rglob('*.class'):z.write(f,f.relative_to(classes).as_posix())
        overlay=out/'overlay.zip';run('d8',[SDK/'build-tools/35.0.0/d8','-JXmx128M','-JXX:ActiveProcessorCount=1','--debug','--min-api','26','--lib',android,*[v for d in bases for v in('--classpath',d/'classes.jar')],'--output',overlay,bundle])
        lib=out/'lib';lib.mkdir();old=ROOT/'_work/vfx_b1_20261108/scene_08/lib';native=ROOT/'_work/vfx_programme_native_b1_app_02';nm=json.loads((native/'manifest.json').read_bytes());need(sha(native/'libfilament-jni.so')==nm['native_sha256'],'CURRENT_NATIVE_BINARY')
        for n in('libc++_shared.so','libfilament-utils-jni.so','libgltfio-jni.so','libsolum_engine.so','libshaderc_shared.so','libglslang.so'):(lib/n).symlink_to(old/n)
        (lib/'libfilament-jni.so').symlink_to(native/'libfilament-jni.so');cold=ROOT/'_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so';(lib/cold.name).symlink_to(cold);shutil.copyfile(facing/'libsolum-vfx-facing.so',lib/'libsolum-vfx-facing.so')
        assets=ROOT/'_work/vfx_programme_native_presenter_core_p1_01/assets.zip';grid_assets=out/'grid_assets.zip';floor=ROOT/'apps/engine/src/main/assets/env/p63/vfx/hero/vfx_review_floor.filamat'
        with zipfile.ZipFile(grid_assets,'w',zipfile.ZIP_DEFLATED)as z:z.write(floor,'assets/env/p63/vfx/hero/vfx_review_floor.filamat')
        result['runtime_inputs_sha256']={str(f):sha(f)for f in(probe,*supports,material_source,floor,grid_assets,fixture/'manifest.json',bundle,overlay,cold,assets,native/'libfilament-jni.so',lib/'libsolum-vfx-facing.so',*[d/'overlay.zip'for d in bases])};save()
        result['runtime_inputs_sha256'].update(data.get('external_resource_files',{}));save()
        presentation_args=[]
        if a.presentation:
            need(a.presentation.resolve().parent==out.parent.resolve(),'PRESENTATION_SCOPE')
            metadata=json.loads(a.presentation.read_bytes());need(metadata['source_manifest_sha256']==sha(fixture/'manifest.json'),'PRESENTATION_SOURCE_DRIFT')
            result['runtime_inputs_sha256'][str(a.presentation)]=sha(a.presentation);shutil.copyfile(a.presentation,snapshots/a.presentation.name);save()
            presentation_args=[a.presentation,sha(a.presentation),str(a.flash_gain)];result['authored_flash_gain']=a.flash_gain;save()
        env=dict(os.environ,CLASSPATH=':'.join(map(str,[overlay,*[d/'overlay.zip'for d in bases]])),LD_LIBRARY_PATH=str(lib)+':/system/lib64:/vendor/lib64',SOLUM_VFX_REVIEW_FLOOR_STYLE='GRAPHITE',SOLUM_VFX_REVIEW_FLOOR_ONLY='1')
        run('process',['/system/bin/app_process','-Xmx96m','/system/bin','com.solum.engine.vfx.SolumVfxRecipeAbCapture',fixture,out,assets,grid_assets,*presentation_args],timeout=120,env=env)
        native_result=json.loads((out/'native.json').read_bytes());need(native_result['status']=='SOURCE_RECIPE_NATIVE_GPU_CAPTURE_PARTIAL_LIGHTING_PARITY','NATIVE_CAPTURE_FAILED')
        run('video',['ffmpeg','-v','error','-y','-framerate','24','-i',out/'frame_%03d.png','-c:v','libx264','-crf','18','-preset','ultrafast','-pix_fmt','yuv420p','-threads','1','-movflags','+faststart',out/'solum_r1.mp4'])
        reference=LAB/'renders/R1_IMPACT_PROTOTYPE_20261024.mp4';need(sha(reference)=='9bec0d84ed5588e2c391fb36b79096593d8e0d09efc43aecdd4c8f046e0ce117','REFERENCE_DRIFT')
        run('ab',['ffmpeg','-v','error','-y','-i',reference,'-i',out/'solum_r1.mp4','-filter_complex','[0:v][1:v]hstack=inputs=2:shortest=1[v]','-map','[v]','-c:v','libx264','-crf','18','-preset','ultrafast','-pix_fmt','yuv420p','-threads','1','-filter_complex_threads','1',out/'blender_left_solum_right.mp4'])
        run('contact',['ffmpeg','-v','error','-y','-i',out/'blender_left_solum_right.mp4','-vf',"select='eq(n,3)+eq(n,12)+eq(n,24)+eq(n,43)+eq(n,60)+eq(n,96)',tile=2x3",'-frames:v','1','-threads','1','-filter_threads','1',out/'ab_contact.png'])
        for f,h in result['runtime_inputs_sha256'].items():need(sha(f)==h,'CAPTURE_INPUT_DRIFT:'+f)
        result.update(status=native_result['status'],gpu_executed=True,reference_sha256=sha(reference),output_sha256={f.name:sha(f)for f in out.iterdir()if f.suffix in('.png','.mp4','.svfx')});save()
    except Exception as error:result.update(status='INCOMPLETE',reason=str(error)[-3000:],ACTION_TAKEN='PRESERVE_FAILURE_NO_FALSE_RENDER_OR_AB_CLAIM');save();print(result['reason']);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
