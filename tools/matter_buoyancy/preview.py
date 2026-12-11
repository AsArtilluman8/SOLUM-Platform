#!/usr/bin/env python3
from pathlib import Path
import json,os,subprocess,sys,time,signal,hashlib,argparse
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_buoyancy_20261107';SDK=Path('/data/data/com.termux/files/home/android-sdk')
def main():
    global BASE
    child=None
    parser=argparse.ArgumentParser();parser.add_argument('frames',nargs='?',type=int,default=60)
    parser.add_argument('suffix',nargs='?',default='');parser.add_argument('apk',nargs='?');parser.add_argument('--deformation',action='store_true')
    parser.add_argument('--panel',type=int,choices=(0,1,2),default=1,help='Render-only isolated deformation sample')
    parser.add_argument('--fracture',action='store_true',help='Impact-generated closed-volume slab on the same native World')
    parser.add_argument('--app-fracture',action='store_true',help='Ordinary P3 lab fracture,not standalone diagnostic group')
    parser.add_argument('--output-root',type=Path,help='Separate new evidence root; requires compiled lab.jar and APK libs when applicable')
    args=parser.parse_args();frames=args.frames;suffix=args.suffix
    candidate_apk=Path(args.apk).resolve() if args.apk else None
    if args.deformation or args.fracture:BASE=ROOT/'_work/matter_deformation_20261107'
    if args.output_root:BASE=args.output_root.resolve()
    if args.app_fracture and (not candidate_apk or args.fracture or args.deformation):raise RuntimeError('APP_FRACTURE_REQUIRES_APK_ONLY')
    if any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789_-' for c in suffix):raise RuntimeError('BAD_CAPTURE_SUFFIX')
    out=BASE/('capture_'+str(frames)+suffix);out.mkdir(exist_ok=True)
    if (out/'reel.mp4').exists() or (out/'receipt.json').exists():raise RuntimeError('IMMUTABLE_CAPTURE_EXISTS_USE_NEW_SUFFIX')
    receipt={'OWNER':'MATTER_P3_FRACTURE_APK_REEL'if args.app_fracture else('MATTER_RUNTIME_FRACTURE_REEL' if args.fracture else ('MATTER_DEFORMATION_REEL' if args.deformation else 'MATTER_WATER_REEL')),'stage':'STARTED','frames_requested':frames,'performance':'NOT_MEASURED','user_visual_acceptance':'UNAVAILABLE','max_rss_bytes':0}
    try:
        temp=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10))['temperature']
        if temp>=45:raise RuntimeError('THERMAL_PREFLIGHT')
        receipt['temperature_before_c']=temp
        if args.fracture and not candidate_apk:
            build=json.loads((BASE/'build_receipt.json').read_text());lab=json.loads((BASE/'lab_receipt.json').read_text())
            if build['stage']!='PASS' or lab['stage']!='PASS':raise RuntimeError('FRACTURE_SOURCE_BUILD_NOT_VERIFIED')
            native_hash=hashlib.sha256((BASE/'libsolum_jolt_physics.so').read_bytes()).hexdigest()
            if native_hash!=build['library_sha256']:raise RuntimeError('FRACTURE_NATIVE_ARTIFACT_CHANGED')
            for path,digest in {**build['source_sha256'],**lab['source_sha256']}.items():
                if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=digest:raise RuntimeError('FRACTURE_SOURCE_STALE_'+path)
            receipt['native_library_sha256']=native_hash
            receipt['native_source_sha256']=build['source_sha256']
        classes=BASE/'preview_classes';classes.mkdir(exist_ok=True)
        android=SDK/'platforms/android-34/android.jar';core=ROOT/'_work/matter_foundation_20261106/filament_bundle/package/classes.jar'
        sources=[Path(__file__).with_name('WaterPreview.java'),ROOT/'tools/device_reality_lab/probes/SolumReelRecorder.java',ROOT/'tools/device_reality_lab/probes/SolumReelEncoder.java']
        receipt['capture_source_sha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
        subprocess.run(['javac','-J-Xmx192m','-source','8','-target','8','-proc:none','-cp',os.pathsep.join(map(str,(android,core,BASE/'lab.jar'))),'-d',str(classes),*map(str,sources)],check=True,timeout=90)
        subprocess.run(['jar','cf',str(BASE/'preview.jar'),'-C',str(classes),'.'],check=True,timeout=30)
        artifacts=[str(BASE/'preview.jar')]+([] if candidate_apk else [str(BASE/'lab.jar')])
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'),'-JXmx192m','--release','--min-api','26','--lib',str(android),'--output',str(BASE/'preview_overlay.zip'),*artifacts],check=True,timeout=90)
        apk=str(candidate_apk) if candidate_apk else '/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_CPP_20261106.apk'
        env=os.environ.copy();env['CLASSPATH']=str(BASE/'preview_overlay.zip')+os.pathsep+apk
        libdirs=(BASE/'apk_device/libs',) if candidate_apk else (BASE,ROOT/'apps/engine/src/main/jniLibs/arm64-v8a',ROOT/'_work/matter_foundation_20261106/candidate_device/libs')
        env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(*libdirs,'/system/lib64','/vendor/lib64')))
        receipt.update(production_classes_from='APK_ONLY' if candidate_apk else 'SOURCE_OVERLAY',asset_apk=apk,panel_focus=args.panel if args.deformation or args.fracture else None)
        with (out/'run.log').open('w') as log:
            child=subprocess.Popen(['/system/bin/app_process','-Xmx128m','/system/bin','com.solum.engine.vfx.WaterPreview',apk,''if candidate_apk else str(BASE/'water_assets.zip'),str(out),str(frames),'APP_FRACTURE'if args.app_fracture else('FRACTURE' if args.fracture else ('DEFORMATION' if args.deformation else 'WATER')),str(args.panel)],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            started=time.monotonic();next_temp=started+15
            while child.poll() is None:
                if time.monotonic()-started>120:child.terminate();raise RuntimeError('CAPTURE_DEADLINE')
                try:
                    rows=Path('/proc',str(child.pid),'status').read_text().splitlines()
                    rss=next(int(r.split()[1])*1024 for r in rows if r.startswith('VmRSS:'))
                    receipt['max_rss_bytes']=max(rss,receipt['max_rss_bytes'])
                    reserve=next(int(r.split()[1])*1024 for r in Path('/proc/meminfo').read_text().splitlines() if r.startswith('MemAvailable:'))
                    if rss>850*1024**2 or reserve<768*1024**2:child.terminate();raise RuntimeError('MEMORY_STOP')
                except (FileNotFoundError,StopIteration):pass
                if time.monotonic()>next_temp:
                    t=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10))['temperature'];receipt['temperature_latest_c']=t
                    if t>=45:child.terminate();raise RuntimeError('THERMAL_STOP')
                    next_temp=time.monotonic()+15
                time.sleep(.2)
            if child.returncode:raise RuntimeError('CAPTURE_EXIT_'+str(child.returncode))
        meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames,duration','-of','json',str(out/'reel.mp4')],text=True))['streams'][0]
        if int(meta['nb_read_frames'])!=frames:raise RuntimeError('ENCODED_FRAME_COUNT_MISMATCH')
        receipt.update(stage='CAPTURE_PASS_VISUAL_REVIEW_PENDING',video=meta,video_sha256=hashlib.sha256((out/'reel.mp4').read_bytes()).hexdigest())
        print(json.dumps(receipt))
    except Exception as error:receipt.update(stage='FAILED',REASON_CODE=type(error).__name__,INPUT_STATE='bounded_native_water_capture',EXPECTED='complete_reel',ACTUAL=str(error),ACTION_TAKEN='KEEP_PREVIOUS_APK');raise
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=3)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=3)
        (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':main()
