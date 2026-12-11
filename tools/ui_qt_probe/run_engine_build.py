#!/usr/bin/env python3
"""Bounded existing-app Java/APK build. Never installs, deletes or weakens physics gates."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time

ROOT=Path(__file__).resolve().parents[2]
GIB=1024**3
MIB=1024**2

def temperature():
    # termux-battery-status intermittently times out; three reads, still fail-closed.
    for attempt in range(3):
        try:return float(json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=12))['temperature'])
        except (OSError,ValueError,KeyError,subprocess.SubprocessError):time.sleep(2)
    return None

def memory():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):return int(line.split()[1])*1024
    return 0

def process_tree(root):
    # Ninja deliberately starts compiler jobs in other process groups. PGID-only
    # accounting misses those jobs; use ancestry and retain kernel start IDs so
    # cleanup never signals a recycled PID or another account's work.
    rows={}
    for item in Path('/proc').iterdir():
        if not item.name.isdecimal():continue
        try:
            fields=(item/'stat').read_text().rsplit(') ',1)[1].split()
            used=0
            for line in (item/'status').read_text().splitlines():
                if line.startswith('VmRSS:'):used=int(line.split()[1])*1024;break
            rows[int(item.name)]=(int(fields[1]),fields[19],used)
        except (OSError,ValueError,IndexError):pass
    owned={root} if root in rows else set()
    while True:
        added={pid for pid,row in rows.items() if row[0] in owned}-owned
        if not added:break
        owned.update(added)
    return {pid:(rows[pid][1],rows[pid][2]) for pid in owned}

def signal_owned(root,known,signum):
    known.update(process_tree(root))
    for pid,(identity,_) in list(known.items()):
        try:
            fields=Path('/proc',str(pid),'stat').read_text().rsplit(') ',1)[1].split()
            if fields[19]==identity:os.kill(pid,signum)
        except (OSError,ValueError,IndexError):pass

def main():
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['java','apk','payload','native'])
    parser.add_argument('--java-check-without-physics-native',action='store_true',help='java stage only: compile check while the Jolt fixture awaits its own rebuild; never for apk/payload')
    parser.add_argument('--online',action='store_true',help='Allow Gradle to fetch missing cached dependencies (owner-approved 2026-12-06)')
    parser.add_argument('--no-build-cache',action='store_true',help='Do not store another compressed-asset cache on low disk builds')
    parser.add_argument('--temperature-limit-c',type=float,default=45,help='Explicit owner-approved build override only; default45C, hard cap47C')
    parser.add_argument('--label',help='Use a new receipt directory; never replace an earlier named run')
    args=parser.parse_args()
    if not 40<=args.temperature_limit_c<=47:parser.error('temperature limit must be between40 and47C')
    thermal_limit=args.temperature_limit_c
    if args.java_check_without_physics_native and args.stage!='java':parser.error('physics-native bypass is only for the java compile check')
    if args.label and not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,62}',args.label):parser.error('invalid --label')
    out=ROOT/'_work/ui_engine_build'/(args.stage if not args.label else args.stage+'_'+args.label)
    out.mkdir(parents=True,exist_ok=not args.label)
    assets=sum(p.stat().st_size for p in (ROOT/'apps/engine/src/main/assets').rglob('*') if p.is_file())
    if args.stage=='apk' and os.environ.get('SOLUM_APK_A08','').lower()=='true':
        demo=ROOT/'_work/anvil_3d_20261121/gothic_street_01/ue_yellow_parrot_01'
        assets+=sum(p.stat().st_size for p in (
            demo/'apk_a08_sealed_02/YellowParrot_A08.glb',
            demo/'hdr_environment_02/SourceCourtyardIbl.ktx'))
    # Asset merge/compression + APK coexist at peak; preserve disk reserve rather than try ENOSPC.
    required=GIB+(2*assets+160*MIB if args.stage=='apk' else 64*MIB)
    tasks=['assembleDebug'] if args.stage=='apk' else ['compileDebugJavaWithJavac']
    if args.stage=='payload':
        tasks=['compileDebugJavaWithJavac','mergeProjectDexDebug','mergeLibDexDebug',
            'mergeExtDexDebug','mergeDebugJavaResource','processDebugResources']
    command=['gradle',*([] if args.online else ['--offline']),*(['--no-build-cache'] if args.no_build_cache else []),'--no-daemon','--max-workers=1','--no-parallel',
        '-Dorg.gradle.jvmargs=-Xmx512m -XX:MaxMetaspaceSize=256m -Dfile.encoding=UTF-8',
        '-Dandroid.aapt2FromMavenOverride=/data/data/com.termux/files/usr/bin/aapt2',
        *[':apps:engine:'+task for task in tasks]]
    if args.stage=='native':
        command=['cmake','--build','_work/ui_android_cmake_preflight/v3',
            '--target','solum_editor_probe','--parallel','1']
    receipt=dict(owner='QT_ENGINE_BUILD_GUARD',status='STARTED',stage=args.stage,command=command,
        install=False,reserve_bytes=GIB,required_free_bytes=required,free_before=shutil.disk_usage(ROOT).free,
        temperature_before_c=temperature(),max_rss_bytes=0,reason_code='',action_taken='NO_BUILD_YET')
    receipt.update(input_state={'stage':args.stage,'free_bytes':receipt['free_before']},
        expected={'minimum_free_bytes':required,'disk_reserve_bytes':GIB,'temperature_below_c':thermal_limit},
        actual={'free_bytes':receipt['free_before'],'temperature_c':receipt['temperature_before_c']})
    process=None;known={}
    receipt['memory_scope']='OWN_PROCESS_DESCENDANTS_ACROSS_PROCESS_GROUPS'
    try:
        if receipt['free_before']<required:raise RuntimeError('DISK_BUDGET_INSUFFICIENT')
        if memory()<1280*MIB:raise RuntimeError('MEMORY_PREFLIGHT_RESERVE')
        if receipt['temperature_before_c'] is None or receipt['temperature_before_c']>=thermal_limit:raise RuntimeError('THERMAL_PREFLIGHT')
        sdk=Path('/data/data/com.termux/files/home/android-sdk')
        if not (sdk/'platforms/android-34/android.jar').is_file():raise RuntimeError('EXISTING_ANDROID_SDK_UNAVAILABLE')
        env=dict(os.environ,GRADLE_USER_HOME=os.environ.get('GRADLE_USER_HOME','/data/data/com.termux/files/home/.gradle'),SOLUM_QT_EDITOR='true',SOLUM_PHYSICS_NATIVE='false' if args.java_check_without_physics_native else 'true',
            ANDROID_HOME=str(sdk),ANDROID_SDK_ROOT=str(sdk))
        started=time.monotonic();last_temp=started;t=receipt['temperature_before_c']
        receipt['thermal_sensor_recoveries']=0
        with (out/'build.log').open('w') as log:
            process=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            receipt.update(pid=process.pid,action_taken='RUN_SERIAL_EXISTING_APP_TASK')
            while process.poll() is None:
                current=process_tree(process.pid);known.update(current)
                used=sum(row[1] for row in current.values());receipt['max_rss_bytes']=max(receipt['max_rss_bytes'],used)
                if time.monotonic()-last_temp>15:
                    t=temperature();last_temp=time.monotonic()
                    if t is None:
                        # SIGSTOP is not a proven pause under this proot host.
                        # Unknown temperature must stop, not claim a cooldown
                        # while a compiler continues in another session.
                        raise RuntimeError('THERMAL_SENSOR_UNAVAILABLE')
                    # Preserve the actual stopping sample, not the last good one.
                    receipt['temperature_latest_c']=t
                    receipt['actual']['temperature_c']=t
                if shutil.disk_usage(ROOT).free<GIB:raise RuntimeError('DISK_RESERVE_STOP')
                if memory()<512*MIB or used>1100*MIB:raise RuntimeError('MEMORY_RESERVE_STOP')
                if t is None:raise RuntimeError('THERMAL_SENSOR_UNAVAILABLE')
                if t>=thermal_limit:raise RuntimeError('THERMAL_STOP')
                if time.monotonic()-started>600:raise RuntimeError('BOUNDED_BUILD_TIMEOUT')
                receipt.update(temperature_latest_c=t,seconds=round(time.monotonic()-started,1))
                (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
                time.sleep(2)
            receipt.update(exit_code=process.returncode,status='PASS' if process.returncode==0 else 'FAIL',
                reason_code='TASK_COMPLETE' if process.returncode==0 else 'BUILD_FAILED_SEE_LOG',
                action_taken='KEEP_OUTPUT_NO_INSTALL')
    except Exception as error:
        receipt.update(status='BLOCKED',reason_code=str(error)[:200],action_taken='STOP_OWN_BUILD_PRESERVE_SOURCE_AND_OLD_APK')
    finally:
        if process is not None and process.poll() is None:
            signal_owned(process.pid,known,signal.SIGTERM)
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:signal_owned(process.pid,known,signal.SIGKILL);process.wait(timeout=5)
        if process is not None and receipt['status']!='PASS':
            signal_owned(process.pid,known,signal.SIGKILL)
        receipt['free_after']=shutil.disk_usage(ROOT).free
        (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))
    return 0 if receipt['status']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
