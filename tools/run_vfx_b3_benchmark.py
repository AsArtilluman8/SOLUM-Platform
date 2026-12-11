"""Bounded ordinary Android/Vulkan benchmark;reuses accepted native sprite DEX."""
import argparse,hashlib,json,os,subprocess,time,zipfile
from pathlib import Path
from run_vfx_b1_app import ROOT,LAB,SDK,sha,need
def main():
    p=argparse.ArgumentParser();p.add_argument('--attempt',required=True);p.add_argument('--contact-only',action='store_true');a=p.parse_args();need(a.attempt.isdigit(),'ATTEMPT')
    if a.contact_only:
        d=ROOT/('_work/vfx_b3_benchmark_20261108/run_'+a.attempt);frames=sorted(d.glob('frame_*.png'));need(len(frames)in(6,48),'CONTACT_FRAME_SET_REQUIRED')
        partial=len(frames)==6;name='partial_contact_sheet' if partial else'contact_sheet';indices=list(range(6)) if partial else[1,3,5,8,12,15,18,24]
        select='+'.join('eq(n,'+str(i)+')'for i in indices)
        filters="select='"+select+"',scale=256:256:flags=lanczos,tile="+('3x2'if partial else'4x2')
        subprocess.run(['ffmpeg','-v','error','-y','-framerate','24','-i',str(d/'frame_%03d.png'),'-vf',filters,'-frames:v','1','-threads','1','-filter_threads','1',str(d/(name+'.png'))],check=True,timeout=30)
        (d/(name+'.json')).write_text(json.dumps(dict(status='PARTIAL_CAPTURE_ONLY_NOT_BENCHMARK_PASS' if partial else'CONTACT_SHEET_FROM_NATIVE_FRAMES_NOT_ADDITIONAL_GPU_PROOF',frames={frames[i].name:sha(frames[i])for i in indices},sheet_sha256=sha(d/(name+'.png')),layout='row-major,indices='+str(indices)+',24fps timestamps;full512px originals retained'),indent=2)+'\n');return 0
    out=ROOT/('_work/vfx_b3_benchmark_20261108/run_'+a.attempt);out.mkdir(parents=True,exist_ok=False)
    result=dict(owner='SOLUM_B3_BENCHMARK_RUNNER',status='RUNNING',gpu_executed=False)
    def save():(out/'run.json').write_text(json.dumps(result,indent=2)+'\n')
    def run(name,cmd,timeout=100,**kw):
        t=time.monotonic();r=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=timeout,**kw)
        (out/(name+'.log')).write_text(r.stdout+r.stderr);result[name+'_exit']=r.returncode;result[name+'_seconds']=time.monotonic()-t;save();need(r.returncode==0,name+':'+r.stderr[-2000:])
    save()
    try:
        check=ROOT/'_work/vfx_b3_sprite_20261108/compile_01';compiled=json.loads((check/'receipt.json').read_bytes())
        need(compiled['status']=='CURRENT_APP_LINK_COMPILE_PASS_NOT_RUNTIME','COMPILE_REQUIRED')
        for f,h in compiled['inputs_sha256'].items():need(sha(f)==h,'SOURCE_CHANGED:'+f)
        revision=os.environ.get('SOLUM_B3_BENCHMARK_FIXTURE','fixture');need(revision=='fixture' or revision.startswith('fixture_') and revision[8:].isdigit(),'FIXTURE_SCOPE')
        fixture=ROOT/('_work/vfx_b3_benchmark_20261108/'+revision);data=json.loads((fixture/'manifest.json').read_bytes())
        for n,h in data['files'].items():need(sha(fixture/n)==h,'FIXTURE_CHANGED:'+n)
        for f,h in data['provenance'].items():need(sha(f)==h,'PROVENANCE_CHANGED:'+f)
        bases=[ROOT/'_work/vfx_b3_sprite_20261108/presenter_03',ROOT/'_work/vfx_b2_material_20261108/presenter_05',ROOT/'_work/vfx_b1_app_20261108/presenter_15']
        accepted=json.loads((bases[0]/'run.json').read_bytes());proof=json.loads((bases[0]/'native.json').read_bytes())
        need(accepted['status']=='COMPONENT_TREE_MECHANICS_PASS' and proof.get('native_sprite_camera_90deg_proven'),'SPRITE_NOT_ACCEPTED')
        result['runtime_inputs_sha256']={}
        for d in bases:
            r=json.loads((d/'run.json').read_bytes());need(r.get('d8_exit')==0 and sha(d/'classes.jar')==r['prepared_classes_jar_sha256'] and sha(d/'overlay.zip')==r['overlay_sha256'],'DEX_BASE_HASH')
            for n in ('run.json','classes.jar','overlay.zip'):result['runtime_inputs_sha256'][str(d/n)]=sha(d/n)
        native=ROOT/'_work/vfx_programme_native_b1_app_02';module=json.loads((native/'manifest.json').read_bytes());need(sha(native/'libfilament-jni.so')==module['native_sha256'],'NATIVE_HASH')
        android=SDK/'platforms/android-34/android.jar';core=LAB/'target_integration/stage_project_java_04/classes.jar';filament=ROOT/'_work/device_twin_java_prereq/filament/classes.jar'
        classes=out/'classes';classes.mkdir();source=ROOT/'tools/device_reality_lab/probes/SolumVfxB3Benchmark.java';result['benchmark_source_sha256']=sha(source)
        cp=[check/'classes',core,filament,*[d/'classes.jar' for d in bases],android]
        run('javac',['javac','-J-Xmx128m','-J-XX:ActiveProcessorCount=1','-source','8','-target','8','-proc:none','-sourcepath','','-cp',':'.join(map(str,cp)),'-d',classes,source])
        bundle=out/'classes.jar'
        with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED)as z:
            for f in classes.rglob('*.class'):z.write(f,f.relative_to(classes).as_posix())
        overlay=out/'overlay.zip'
        run('d8',[SDK/'build-tools/35.0.0/d8','-JXmx128M','-JXX:ActiveProcessorCount=1','--debug','--min-api','26','--lib',android,
            *[v for d in bases for v in ('--classpath',d/'classes.jar')],'--output',overlay,bundle])
        lib=out/'lib';lib.mkdir();old=ROOT/'_work/vfx_b1_20261108/scene_08/lib'
        for n in ('libc++_shared.so','libfilament-utils-jni.so','libgltfio-jni.so','libsolum_engine.so','libshaderc_shared.so','libglslang.so'):(lib/n).symlink_to(old/n)
        (lib/'libfilament-jni.so').symlink_to(native/'libfilament-jni.so')
        cold=ROOT/'_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so';(lib/cold.name).symlink_to(cold)
        assets=ROOT/'_work/vfx_programme_native_presenter_core_p1_01/assets.zip'
        for f in (overlay,bundle,core,filament,cold,assets,native/'libfilament-jni.so',fixture/'manifest.json'):result['runtime_inputs_sha256'][str(f)]=sha(f)
        env=dict(os.environ,CLASSPATH=':'.join(map(str,[overlay,*[d/'overlay.zip'for d in bases]])),LD_LIBRARY_PATH=str(lib)+':/system/lib64:/vendor/lib64')
        run('process',['/system/bin/app_process','-Xmx96m','/system/bin','com.solum.engine.vfx.SolumVfxB3Benchmark',fixture,out,assets],timeout=90,env=env)
        actual=json.loads((out/'native.json').read_bytes());need(actual['status']=='THREE_LAYER_BENCHMARK_RUNTIME_PASS_NOT_ARTISTIC_ACCEPTANCE','BENCHMARK_NOT_PASSED')
        run('video',['ffmpeg','-v','error','-y','-framerate','24','-i',out/'frame_%03d.png','-c:v','libx264','-preset','ultrafast','-crf','20','-pix_fmt','yuv420p','-threads','1','-movflags','+faststart',out/'impact.mp4'])
        for f,h in result['runtime_inputs_sha256'].items():need(sha(f)==h,'RUNTIME_CHANGED:'+f)
        for f,h in compiled['inputs_sha256'].items():need(sha(f)==h,'SOURCE_CHANGED_DURING_CAPTURE:'+f)
        need(sha(source)==result['benchmark_source_sha256'],'BENCHMARK_SOURCE_CHANGED')
        result.update(status=actual['status'],gpu_executed=True,output_sha256={f.name:sha(f)for f in out.iterdir()if f.suffix in ('.png','.mp4')});save();return 0
    except Exception as e:result.update(status='INCOMPLETE',reason=str(e)[-3000:],action='PRESERVE_CAUSE_NO_VISUAL_CLAIM');save();print(result['reason']);return 1
if __name__=='__main__':raise SystemExit(main())
